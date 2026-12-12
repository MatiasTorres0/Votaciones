from datetime import timedelta
import json
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Max, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.timezone import now as inicio_intento
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from .adviento import ORDEN, fecha_del_juego, fecha_local, medianoche_local, zona_de, zona_valida
from .catalogo import JUEGOS
from .models import Evento, Intento
from .services import seudonimo, sincronizar_desbloqueos

MAX_SESSION = timedelta(minutes=60)

@login_required
@never_cache
@require_GET
def acceso(request, slug):
    evento = get_object_or_404(Evento, slug=slug)
    own = evento.intentos.filter(usuario=request.user)
    if evento.inicio_adviento is not None:
        return mostrar_adviento(request, evento, own)
    reserved = own.filter(estado=Intento.Estado.RESERVADO).order_by("creado_el")
    recent = request.session.get("arcade_asignado_" + slug)
    assigned = reserved.filter(pk=recent).first() if recent else None
    pending = list(reserved[:12])
    if assigned:
        pending = [assigned] + [i for i in pending if i.pk != assigned.pk]
    confirmed = own.filter(estado=Intento.Estado.APROBADO).aggregate(s=Sum("puntos"))["s"] or 0
    provisional = own.filter(estado=Intento.Estado.ENVIADO).aggregate(s=Sum("puntos"))["s"] or 0
    return render(request, "competencia_arcade/acceso.html", {
        "evento": evento, "pendientes": pending, "activos": evento.estado == Evento.Estado.ABIERTO,
        "confirmados": confirmed, "provisionales": provisional,
        "alias": seudonimo(evento.pk, request.user.pk),
    })

def mostrar_adviento(request, evento, own):
    ahora = timezone.now()
    inscripcion = evento.inscripciones_adviento.filter(usuario=request.user).first()
    inscritos = inscripcion is not None
    zona = zona_de(inscripcion)
    desbloqueos = {}
    if inscritos:
        sincronizar_desbloqueos(inscripcion, ahora)
        desbloqueos = {registro.dia: registro for registro in inscripcion.desbloqueos.all()}
    today = fecha_local(zona, ahora)
    abierto = evento.estado == Evento.Estado.ABIERTO
    used = {row.juego: row for row in own}
    days = []
    for number, game in enumerate(ORDEN, 1):
        fecha = fecha_del_juego(evento.inicio_adviento, number)
        registro = desbloqueos.get(number)
        if inscritos:
            elapsed = registro is not None
        else:
            elapsed = ahora >= medianoche_local(fecha, zona)
        attempt = used.get(game)
        days.append({
            "numero": number, "fecha": fecha, "es_hoy": fecha == today,
            "es_final": number == len(ORDEN), "desbloqueado": elapsed, "titulo": JUEGOS[game][0] if elapsed else None,
            "desbloqueado_en": registro.desbloqueado_en if registro else None,
            "intento": attempt, "jugable": elapsed and inscritos and abierto and attempt is None,
        })
    siguiente = next((day["fecha"] for day in days if not day["desbloqueado"]), None)
    dia_hoy = next((day for day in days if day["es_hoy"]), None)
    totals = {
        row["estado"]: row["total"] for row in own.values("estado").annotate(total=Sum("puntos"))
    }
    return render(request, "competencia_arcade/adviento.html", {
        "evento": evento, "dias": days, "inscrito": inscritos, "abierto": abierto,
        "dia_hoy": dia_hoy,
        "siguiente": siguiente, "total_dias": len(ORDEN), "liberados": sum(day["desbloqueado"] for day in days),
        "zona_horaria": zona.key,
        "confirmados": totals.get(Intento.Estado.APROBADO) or 0,
        "provisionales": totals.get(Intento.Estado.ENVIADO) or 0,
        "alias": seudonimo(evento.pk, request.user.pk),
    })


@login_required
@never_cache
@require_POST
@csrf_protect
def zona_horaria(request, slug):
    evento = get_object_or_404(Evento, slug=slug)
    if request.content_type != "application/json":
        return JsonResponse({"error": "Formato incorrecto."}, status=415)
    if len(request.body) > 512:
        return JsonResponse({"error": "Solicitud demasiado grande."}, status=413)
    try:
        payload = json.loads(request.body)
        nombre = payload["zona_horaria"]
        if type(nombre) is not str:
            raise ValueError
    except (TypeError, ValueError, KeyError, UnicodeError):
        return JsonResponse({"error": "Solicitud inválida."}, status=400)
    zona = zona_valida(nombre)
    if zona is None:
        return JsonResponse({"error": "Zona horaria desconocida."}, status=400)
    with transaction.atomic():
        inscripcion = evento.inscripciones_adviento.select_for_update().filter(usuario=request.user).first()
        if inscripcion is None:
            return JsonResponse({"error": "Primero participa con un voto válido."}, status=409)
        if inscripcion.zona_horaria != zona.key:
            inscripcion.zona_horaria = zona.key
            inscripcion.save(update_fields=("zona_horaria",))
            sincronizar_desbloqueos(inscripcion)
    return JsonResponse({"zona_horaria": zona.key})


def pantalla_partida(request, evento, intento):
    name, unit_points, limit = JUEGOS[intento.juego]
    return render(request, "competencia_arcade/jugar.html", {
        "evento": evento, "intento": intento, "juego": name, "maximo": unit_points * limit,
    })


@login_required
@never_cache
@require_POST
@csrf_protect
def empezar_dia(request, slug, dia):
    with transaction.atomic():
        evento = get_object_or_404(Evento.objects.select_for_update(), slug=slug)
        now = inicio_intento()
        inscripcion = evento.inscripciones_adviento.select_for_update().filter(usuario=request.user).first()
        desbloqueado = False
        if inscripcion is not None and evento.inicio_adviento is not None and 1 <= dia <= len(ORDEN):
            sincronizar_desbloqueos(inscripcion, now)
            desbloqueado = inscripcion.desbloqueos.filter(dia=dia).exists()
        allowed = (
            evento.inicio_adviento is not None and evento.estado == Evento.Estado.ABIERTO
            and 1 <= dia <= len(ORDEN) and desbloqueado
        )
        if not allowed:
            return render(request, "competencia_arcade/bloqueado.html", {
                "evento": evento, "error_dia": True,
            }, status=409)
        game = ORDEN[dia - 1]
        receipt = salted_hmac("arcade-dia-v1", f"{evento.pk}:{request.user.pk}:{dia}", algorithm="sha256").hexdigest()
        intento, created = evento.intentos.get_or_create(
            usuario=request.user, juego=game,
            defaults={"recibo": receipt, "estado": Intento.Estado.INICIADO, "iniciado_el": now},
        )
    if not created:
        return render(request, "competencia_arcade/bloqueado.html", {"evento": evento}, status=409)
    return pantalla_partida(request, evento, intento)


@login_required
@never_cache
@require_POST
@csrf_protect
def empezar(request, attempt_id):
    candidate = get_object_or_404(Intento, pk=attempt_id, usuario=request.user)
    with transaction.atomic():
        evento = Evento.objects.select_for_update().get(pk=candidate.evento_id)
        now = timezone.now()
        ok = evento.inicio_adviento is None and evento.estado == Evento.Estado.ABIERTO and Intento.objects.filter(
            pk=candidate.pk, usuario=request.user, estado=Intento.Estado.RESERVADO
        ).update(estado=Intento.Estado.INICIADO, iniciado_el=now)
    if not ok:
        return render(request, "competencia_arcade/bloqueado.html", {"evento": evento}, status=409)
    return pantalla_partida(request, evento, candidate)

@login_required
@never_cache
@require_POST
@csrf_protect
def resultado(request, attempt_id):
    candidate = get_object_or_404(Intento, pk=attempt_id, usuario=request.user)
    if request.content_type != "application/json":
        return JsonResponse({"error": "Formato incorrecto."}, status=415)
    if len(request.body) > 512:
        return JsonResponse({"error": "Envío demasiado grande."}, status=413)
    try:
        payload = json.loads(request.body)
        units, reason = payload["unidades"], payload["motivo"]
        if type(units) is not int or type(reason) is not str:
            raise ValueError
    except (TypeError, ValueError, KeyError, UnicodeError):
        return JsonResponse({"error": "Resultado inválido."}, status=400)
    _, step, limit = JUEGOS[candidate.juego]
    if not 0 <= units <= limit or reason not in {"fin", "manual"}:
        return JsonResponse({"error": "Resultado fuera del límite."}, status=400)
    with transaction.atomic():
        evento = Evento.objects.select_for_update().get(pk=candidate.evento_id)
        current = Intento.objects.select_for_update().get(pk=candidate.pk, usuario=request.user)
        if current.estado in (Intento.Estado.ENVIADO, Intento.Estado.APROBADO):
            if current.unidades != units or current.motivo != reason:
                return JsonResponse({"error": "El intento ya tiene un resultado distinto."}, status=409)
            return JsonResponse({"puntos": current.puntos, "estado": current.estado})
        if evento.estado != Evento.Estado.ABIERTO or current.estado != Intento.Estado.INICIADO:
            return JsonResponse({"error": "El intento ya no está disponible."}, status=409)
        now = timezone.now()
        if not current.iniciado_el or now > current.iniciado_el + MAX_SESSION:
            return JsonResponse({"error": "Venció el plazo del intento."}, status=409)
        points = units * step
        count = Intento.objects.filter(pk=current.pk, estado=Intento.Estado.INICIADO).update(
            estado=Intento.Estado.ENVIADO, unidades=units, puntos=points, motivo=reason, enviado_el=now
        )
        if not count:
            return JsonResponse({"error": "El intento ya fue enviado."}, status=409)
    return JsonResponse({"puntos": points, "estado": Intento.Estado.ENVIADO})

@login_required
@never_cache
@require_GET
def premiacion(request, slug):
    evento = get_object_or_404(Evento, slug=slug)
    show = evento.estado == Evento.Estado.PUBLICADO
    general, games = [], []
    if show:
        valid = evento.intentos.filter(estado=Intento.Estado.APROBADO, puntos__gt=0)
        rows = valid.values("usuario_id").annotate(total=Sum("puntos"), juegos=Count("id"), ultimo=Max("enviado_el")).order_by("-total", "-juegos", "ultimo", "usuario_id")[:3]
        general = [{"alias": seudonimo(evento.pk, r["usuario_id"]), "puntos": r["total"]} for r in rows]
        for game, (label, _, _) in JUEGOS.items():
            rows = valid.filter(juego=game).order_by("-puntos", "enviado_el", "usuario_id").values("usuario_id", "puntos")[:3]
            ranks = [{"alias": seudonimo(evento.pk, r["usuario_id"]), "puntos": r["puntos"]} for r in rows]
            if ranks:
                games.append((label, ranks))
    return render(request, "competencia_arcade/premiacion.html", {
        "evento": evento, "visible": show, "general": general, "categorias": games,
    })
