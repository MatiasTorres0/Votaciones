import logging
from random import SystemRandom
from django.db import DatabaseError, transaction
from django.utils.crypto import salted_hmac
from django.utils import timezone
from .adviento import ORDEN, fecha_del_juego, medianoche_local, zona_de
from .catalogo import JUEGOS_CLASICOS
from .models import DesbloqueoDia, Evento, InscripcionAdviento, Intento

log = logging.getLogger(__name__)
pick = SystemRandom()

def sincronizar_desbloqueos(inscripcion, ahora=None):
    """Registra los días que ya alcanzaron su medianoche en la zona del participante.

    Es idempotente: si el registro existe se conserva su fecha original. Si la
    persona cambió de zona, se recalculan los registros con su nuevo horario.
    """
    if inscripcion.evento.inicio_adviento is None:
        return []
    ahora = ahora or timezone.now()
    zona = zona_de(inscripcion)
    if inscripcion.desbloqueos.exclude(zona_horaria=zona.key).exists():
        inscripcion.desbloqueos.all().delete()
    vigentes = []
    for numero in range(1, len(ORDEN) + 1):
        limite = medianoche_local(fecha_del_juego(inscripcion.evento.inicio_adviento, numero), zona)
        if ahora >= limite:
            vigentes.append((numero, limite))
    for numero, limite in vigentes:
        DesbloqueoDia.objects.get_or_create(
            inscripcion=inscripcion, dia=numero,
            defaults={"desbloqueado_en": limite, "zona_horaria": zona.key},
        )
    return list(inscripcion.desbloqueos.all())

def seudonimo(evento_id, usuario_id):
    key = salted_hmac("arcade-alias-v1", f"{evento_id}:{usuario_id}", algorithm="sha256").hexdigest()
    return "Jugador " + key[:8].upper()

def asignar_intento(evento_slug, usuario_id, recibo_participacion):
    """Solo se llama en el servidor tras confirmar una participación válida."""
    if recibo_participacion is None or str(recibo_participacion).strip() == "":
        raise ValueError("Se requiere un recibo único de participación")
    with transaction.atomic():
        event = Evento.objects.select_for_update().filter(slug=evento_slug).first()
        if event is None or event.estado != Evento.Estado.ABIERTO:
            return None
        receipt = salted_hmac("arcade-recibo-v1", f"{event.pk}:{recibo_participacion}", algorithm="sha256").hexdigest()
        if event.inicio_adviento is not None:
            # Un voto confirmado habilita el calendario completo para esta cuenta.
            prior_enrollment = event.inscripciones_adviento.filter(recibo=receipt).first()
            if not prior_enrollment:
                InscripcionAdviento.objects.get_or_create(
                    evento=event, usuario_id=usuario_id, defaults={"recibo": receipt}
                )
            return None
        prior = event.intentos.filter(recibo=receipt).first()
        if prior:
            return prior if prior.usuario_id == usuario_id else None
        used = set(event.intentos.filter(usuario_id=usuario_id).values_list("juego", flat=True))
        remaining = [game for game in JUEGOS_CLASICOS if game not in used]
        if not remaining:
            return None
        return event.intentos.create(usuario_id=usuario_id, juego=pick.choice(remaining), recibo=receipt)

def preparar_competencia(request, evento_slug, recibo_participacion, *, using=None):
    """Llamar solo en la rama del POST que ya guardó un voto nuevo y válido."""
    if not request.user.is_authenticated:
        return
    user_id = request.user.pk
    receipt = str(recibo_participacion) if recibo_participacion is not None else None
    def grant():
        try:
            attempt = asignar_intento(evento_slug, user_id, receipt)
            if attempt:
                request.session["arcade_asignado_" + evento_slug] = str(attempt.pk)
            else:
                request.session.pop("arcade_asignado_" + evento_slug, None)
        except (DatabaseError, ValueError):
            # No mostrar fallo al votar cuando el voto ya quedó confirmado.
            log.exception("No se pudo reservar un juego después de la participación")
    transaction.on_commit(grant, using=using)

def revisar(ids, veredicto, revisor):
    assert veredicto in (Intento.Estado.APROBADO, Intento.Estado.RECHAZADO)
    with transaction.atomic():
        selection = Intento.objects.filter(pk__in=ids)
        events = list(Evento.objects.select_for_update().filter(
            pk__in=selection.values("evento_id"), estado=Evento.Estado.CERRADO
        ).order_by("pk").values_list("pk", flat=True))
        return selection.filter(evento_id__in=events, estado=Intento.Estado.ENVIADO).update(
            estado=veredicto, revisado_el=timezone.now(), revisado_por=revisor
        )
