import io
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import SuspiciousFileOperation, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Prefetch, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe
from openpyxl import Workbook
from openpyxl.utils.exceptions import IllegalCharacterError
from rest_framework import viewsets

from competencia_arcade.services import preparar_competencia

from .forms import EncuestaForm, MediaForm, OpcionForm, PreguntaForm, VincularMediaForm
from .gestion import url_editor
from .models import Encuesta, Formulario, Media, Opcion, Pregunta
from .reportes import comparar, leer_resultados, resultados_encuesta
from .security import EspectadorLoginForm, PortalAuthenticationForm, staff_required, usuario_espectador
from .serializers import OpcionSerializer, PreguntaSerializer
from .utils import media_byte_range, media_chunks

FORM_METHODS = ['GET', 'POST']
ACCESOS = {'streamer': 'Login', 'espectador': 'Login Twitch'}


def votos_de(user):
    return Formulario.objects.filter(
        Q(votante=user) | Q(votante__isnull=True, usuario__iexact=user.username)
        | Q(votante__isnull=True, usuario__isnull=True, nombre_twitch__iexact=user.username),
        opcion__pregunta_id=F('pregunta_id'),
    )


@never_cache
@require_safe
def inicio(request):
    ahora = timezone.now()
    preguntas = Pregunta.objects.filter(opciones__isnull=False).distinct().order_by('pk')
    preguntas = preguntas.prefetch_related(
        Prefetch('opciones', Opcion.objects.order_by('pk').annotate(total_medias=Count('medias')))
    )
    encuestas = list(
        Encuesta.objects.abiertas(ahora).filter(preguntas__opciones__isnull=False).distinct()
        .order_by('-fecha_creacion', 'pk').prefetch_related(Prefetch('preguntas', preguntas))
    )
    ids = [pregunta.pk for encuesta in encuestas for pregunta in encuesta.preguntas.all()]
    votos = {}
    if request.user.is_authenticated:
        votos = dict(
            votos_de(request.user).filter(pregunta_id__in=ids)
            .order_by('pk').values_list('pregunta_id', 'opcion_id')
        )
    for encuesta in encuestas:
        for pregunta in encuesta.preguntas.all():
            pregunta.opcion_votada = votos.get(pregunta.pk)

    proxima = Encuesta.objects.filter(
        estado__in=('ACTIVA', 'PROGRAMADA'), fecha_inicio__gt=ahora, preguntas__opciones__isnull=False,
    ).filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gt=F('fecha_inicio'))).order_by('fecha_inicio').first()
    return render(request, 'core/inicio.html', {
        'encuestas': encuestas, 'proxima': proxima,
        'total_preguntas': len(ids), 'total_votadas': len(votos),
        'completadas': bool(ids) and len(votos) == len(ids),
    })


def _destino_seguro(request, destino):
    if destino and url_has_allowed_host_and_scheme(
        destino, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        return destino
    return reverse('inicio')


@never_cache
@require_http_methods(FORM_METHODS)
def acceso(request):
    if request.user.is_authenticated:
        return redirect('inicio')

    tipo = request.POST.get('tipo') or request.GET.get('tipo')
    if tipo not in ACCESOS:
        tipo = 'streamer'
    destino = request.POST.get('next') or request.GET.get('next') or ''
    contexto = {
        'tipo': tipo,
        'tipo_label': ACCESOS[tipo],
        'next': destino,
        'form_streamer': None,
        'form_espectador': None,
    }

    if request.method == 'POST':
        if tipo == 'streamer':
            form = PortalAuthenticationForm(request, data=request.POST)
            contexto['form_streamer'] = form
            if form.is_valid():
                auth_login(request, form.get_user())
                return redirect(_destino_seguro(request, destino))
        else:
            form = EspectadorLoginForm(request, data=request.POST)
            contexto['form_espectador'] = form
            if form.is_valid():
                try:
                    usuario = usuario_espectador(form.cleaned_data['twitch'])
                except ValidationError as error:
                    form.add_error('twitch', error)
                else:
                    auth_login(request, usuario, backend='django.contrib.auth.backends.ModelBackend')
                    messages.success(request, f'Ingresaste como espectador: {usuario.first_name}.')
                    return redirect(_destino_seguro(request, destino))

    if contexto['form_streamer'] is None:
        contexto['form_streamer'] = PortalAuthenticationForm(request)
    if contexto['form_espectador'] is None:
        contexto['form_espectador'] = EspectadorLoginForm(request)
    return render(request, 'registration/login.html', contexto)


@never_cache
@login_required
@require_http_methods(FORM_METHODS)
def votaciones(request, pregunta_id, opcion_id):
    regreso = f"{reverse('inicio')}#categoria-{pregunta_id}"
    opciones = Opcion.objects.select_related('pregunta__encuesta').prefetch_related(
        Prefetch('medias', Media.objects.filter(pregunta_id=pregunta_id).order_by('pk'))
    )

    if request.method == 'GET':
        opcion = get_object_or_404(opciones, pk=opcion_id, pregunta_id=pregunta_id, pregunta__encuesta__isnull=False)
        if opcion.pregunta.encuesta.estado_actual != 'ACTIVA':
            messages.warning(request, 'Esta votación está cerrada o todavía no comienza.')
            return redirect('inicio')
        if votos_de(request.user).filter(pregunta_id=pregunta_id).exists():
            messages.info(request, 'Ya registraste un voto en esta categoría.')
            return redirect(regreso)
        return render(request, 'core/votacion.html', {'opcion': opcion, 'pregunta': opcion.pregunta})

    try:
        with transaction.atomic():
            opcion = get_object_or_404(opciones, pk=opcion_id, pregunta_id=pregunta_id, pregunta__encuesta__isnull=False)
            if opcion.pregunta.encuesta.estado_actual != 'ACTIVA':
                messages.warning(request, 'Esta votación está cerrada o todavía no comienza.')
                return redirect('inicio')
            if votos_de(request.user).filter(pregunta_id=pregunta_id).exists():
                messages.info(request, 'Ya registraste un voto en esta categoría.')
                return redirect(regreso)

            nombre = request.user.username[:100]
            apodo = (request.user.get_full_name() or nombre)[:100]
            formulario = Formulario.objects.create(
                pregunta=opcion.pregunta, opcion=opcion, votante=request.user, nombre_twitch=apodo, usuario=nombre
            )
    except IntegrityError:
        if not votos_de(request.user).filter(pregunta_id=pregunta_id).exists():
            raise
        messages.info(request, 'Ya registraste un voto en esta categoría.')
    else:
        messages.success(request, f'Voto registrado por {opcion.opcion}.')
        preparar_competencia(request, settings.ADVIENTO_SLUG, formulario.pk)
    return redirect(regreso)


@staff_required
@require_safe
def lista_encuestas(request):
    filtro = request.GET.get('estado', '')
    busqueda = request.GET.get('q', '').strip()[:200]
    encuestas = Encuesta.objects.annotate(
        total_preguntas=Count('preguntas', distinct=True),
        total_votos=Count('preguntas__formulario', filter=Q(preguntas__formulario__opcion__pregunta=F('preguntas')), distinct=True),
    ).order_by('-fecha_creacion', '-pk')
    if busqueda:
        encuestas = encuestas.filter(titulo__icontains=busqueda)
    grupos = {estado: [] for estado in ('ACTIVA', 'PROGRAMADA', 'TERMINADA')}
    for encuesta in encuestas:
        grupos.get(encuesta.estado_actual, grupos['TERMINADA']).append(encuesta)
    total_votos = sum(encuesta.total_votos for encuesta in encuestas)
    total_categorias = sum(encuesta.total_preguntas for encuesta in encuestas)
    resultados_publicos = sum(bool(encuesta.resultados_visibles) for encuesta in encuestas)
    votos_recientes = Formulario.objects.filter(
        fecha_votacion__gte=timezone.now() - timedelta(days=7),
    ).count()
    if filtro in grupos:
        encuestas = grupos[filtro]
    else:
        filtro = ''
        encuestas = [encuesta for grupo in grupos.values() for encuesta in grupo]

    return render(request, 'listar/lista_encuestas.html', {
        'encuestas': encuestas, 'filtro': filtro, 'busqueda': busqueda,
        'total_encuestas': sum(len(grupo) for grupo in grupos.values()),
        'activas': len(grupos['ACTIVA']), 'programadas': len(grupos['PROGRAMADA']), 'cerradas': len(grupos['TERMINADA']),
        'total_votos': total_votos, 'total_categorias': total_categorias, 'votos_recientes': votos_recientes,
        'resultados_publicos': resultados_publicos,
        'encuesta_activa': grupos['ACTIVA'][0] if grupos['ACTIVA'] else None,
        'encuesta_programada': grupos['PROGRAMADA'][0] if grupos['PROGRAMADA'] else None,
    })


@staff_required
@require_http_methods(FORM_METHODS)
def crear_encuesta(request):
    form = EncuestaForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        encuesta = form.save()
        messages.success(request, 'Encuesta creada. Agrega sus categorías y opciones.')
        return redirect('lista_preguntas', encuesta_id=encuesta.pk)
    return render(request, 'crear/crear_encuesta.html', {'form': form})


@staff_required
@require_http_methods(FORM_METHODS)
def editar_encuesta(request, encuesta_id):
    encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
    form = EncuestaForm(request.POST if request.method == 'POST' else None, instance=encuesta)
    if form.is_valid():
        form.save()
        messages.success(request, 'Cambios guardados.')
        return redirect('lista_preguntas', encuesta_id=encuesta.pk)
    return render(request, 'editar/editar_encuesta.html', {'form': form, 'encuesta': encuesta})


@staff_required
@require_http_methods(FORM_METHODS)
def crear_pregunta(request, encuesta_id):
    encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
    form = PreguntaForm(request.POST if request.method == 'POST' else None, instance=Pregunta(encuesta=encuesta))
    if form.is_valid():
        pregunta = form.save()
        messages.success(request, 'Categoría creada. Agrega las opciones de voto.')
        return redirect(url_editor(encuesta.pk, pregunta.pk))
    return render(request, 'crear/crear_pregunta.html', {'form': form, 'encuesta': encuesta})


@staff_required
@require_http_methods(FORM_METHODS)
def editar_pregunta(request, pregunta_id):
    pregunta = _pregunta(pregunta_id)
    form = PreguntaForm(request.POST if request.method == 'POST' else None, instance=pregunta)
    if form.is_valid():
        form.save()
        messages.success(request, 'Categoría actualizada.')
        return redirect(url_editor(pregunta.encuesta_id, pregunta.pk))
    return render(request, 'editar/editar_pregunta.html', {'form': form, 'pregunta': pregunta})


def _pregunta(pregunta_id):
    return get_object_or_404(Pregunta.objects.select_related('encuesta'), pk=pregunta_id, encuesta__isnull=False)


def _opcion(opcion_id):
    return get_object_or_404(
        Opcion.objects.select_related('pregunta__encuesta'), pk=opcion_id, pregunta__encuesta__isnull=False,
    )


@staff_required
@require_safe
def lista_opciones(request, pregunta_id):
    pregunta = _pregunta(pregunta_id)
    return redirect(url_editor(pregunta.encuesta_id, pregunta.pk))


@staff_required
@require_http_methods(FORM_METHODS)
def crear_opcion(request, pregunta_id):
    pregunta = _pregunta(pregunta_id)
    form = OpcionForm(request.POST if request.method == 'POST' else None, instance=Opcion(pregunta=pregunta), pregunta=pregunta)
    if form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, 'Opción creada.')
        return redirect(url_editor(pregunta.encuesta_id, pregunta.pk))
    return render(request, 'crear/crear_opcion.html', {'form': form, 'pregunta': pregunta})


@staff_required
@require_http_methods(FORM_METHODS)
def editar_opcion(request, opcion_id):
    opcion = _opcion(opcion_id)
    form = OpcionForm(request.POST if request.method == 'POST' else None, instance=opcion, pregunta=opcion.pregunta)
    if form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, 'Opción actualizada.')
        return redirect(url_editor(opcion.pregunta.encuesta_id, opcion.pregunta_id))
    return render(request, 'editar/editar_opcion.html', {'form': form, 'opcion': opcion})


def _guardar_multimedia_opcion(form, opcion):
    pieza = form.save(commit=False)
    try:
        with transaction.atomic():
            pieza.save()
            opcion.medias.add(pieza)
    except Exception:
        if pieza.archivo and pieza.archivo._committed:
            pieza.archivo.delete(save=False)
        raise


@staff_required
@require_http_methods(FORM_METHODS)
def multimedia_opcion(request, opcion_id):
    opcion = _opcion(opcion_id)
    asociado = opcion.medias.filter(pregunta_id=opcion.pregunta_id)
    accion = request.POST.get('accion') if request.method == 'POST' else None
    es_panel = request.headers.get('X-Editor-Dialog') == '1'
    form = MediaForm(
        request.POST if accion == 'crear' else None,
        request.FILES if accion == 'crear' else None,
        instance=Media(pregunta=opcion.pregunta),
    )
    vincular = VincularMediaForm(request.POST if accion == 'vincular' else None, opcion=opcion)
    mensaje = ''
    if accion == 'crear' and form.is_valid():
        _guardar_multimedia_opcion(form, opcion)
        mensaje = 'Multimedia agregada a la opción.'
    elif accion == 'vincular' and vincular.is_valid():
        opcion.medias.add(vincular.cleaned_data['recurso'])
        mensaje = 'Recurso asociado a la opción.'
    elif accion == 'quitar':
        recurso = request.POST.get('recurso', '')
        if not recurso.isascii() or not recurso.isdecimal() or len(recurso) > 18:
            raise Http404
        pieza = get_object_or_404(asociado, pk=int(recurso))
        opcion.medias.remove(pieza)
        mensaje = 'Recurso quitado de la opción. Sigue en la biblioteca de la categoría.'

    if mensaje:
        if not es_panel:
            messages.success(request, mensaje)
            return redirect('multimedia_opcion', opcion_id=opcion.pk)
        form = MediaForm(instance=Media(pregunta=opcion.pregunta))
        vincular = VincularMediaForm(opcion=opcion)

    recursos = list(asociado.order_by('-fecha_creacion', '-pk'))
    plantilla = 'gestion/_multimedia_opcion.html' if es_panel else 'gestion/multimedia_opcion.html'
    return render(request, plantilla, {
        'opcion': opcion,
        'form': form,
        'vincular': vincular,
        'hay_recursos': vincular.fields['recurso'].queryset.exists(),
        'recursos': recursos,
        'mensaje': mensaje,
        'regreso': url_editor(opcion.pregunta.encuesta_id, opcion.pregunta_id),
    })


@staff_required
@require_safe
def lista_medias(request, pregunta_id):
    pregunta = _pregunta(pregunta_id)
    medias = pregunta.medias.order_by('-fecha_creacion', '-pk')
    return render(request, 'listar/lista_medias.html', {'pregunta': pregunta, 'medias': medias})


@staff_required
@require_http_methods(FORM_METHODS)
def crear_media(request, pregunta_id):
    pregunta = _pregunta(pregunta_id)
    form = MediaForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=Media(pregunta=pregunta),
    )
    if form.is_valid():
        form.save()
        messages.success(request, 'Multimedia guardada. Puedes asociarla a una opción.')
        return redirect('lista_medias', pregunta_id=pregunta.pk)
    return render(request, 'crear/crear_media.html', {'form': form, 'pregunta': pregunta})


@never_cache
@require_safe
def archivo_media(request, media_id):
    medios = Media.objects.filter(tipo_media='LOCAL')
    if not request.user.is_staff:
        medios = medios.filter(
            pregunta__encuesta__in=Encuesta.objects.abiertas(),
            opciones_media__pregunta_id=F('pregunta_id'),
        ).distinct()
    media = get_object_or_404(medios, pk=media_id)
    if not media.content_type:
        raise Http404
    try:
        archivo = media.archivo.open('rb')
    except (OSError, SuspiciousFileOperation) as error:
        raise Http404 from error
    response = FileResponse(
        archivo, content_type=media.content_type, filename=Path(media.archivo.name).name,
        as_attachment=request.GET.get('descargar') == '1',
    )
    if media.content_type.startswith('video/'):
        response.headers['Accept-Ranges'] = 'bytes'
        rango = request.headers.get('Range')
        if rango and 'If-Range' not in request.headers:
            longitud = int(response.headers['Content-Length'])
            segmento = media_byte_range(rango, longitud)
            if segmento is None:
                response.close()
                return HttpResponse(status=416, headers={'Content-Range': f'bytes */{longitud}'})
            inicio_byte, fin_byte = segmento
            longitud_segmento = fin_byte - inicio_byte + 1
            archivo.seek(inicio_byte)
            response.streaming_content = media_chunks(archivo, longitud_segmento)
            response.status_code = 206
            response.headers['Content-Range'] = f'bytes {inicio_byte}-{fin_byte}/{longitud}'
            response.headers['Content-Length'] = longitud_segmento
    return response


def _eliminar(request, objeto, tipo, regreso, aviso):
    if request.method == 'POST':
        objeto.delete()
        messages.success(request, 'El elemento se eliminó.')
        return regreso
    return render(request, 'core/eliminar.html', {
        'objeto': objeto, 'tipo': tipo, 'regreso': regreso.url, 'aviso': aviso,
    })


@staff_required
@require_http_methods(FORM_METHODS)
def eliminar_encuesta(request, encuesta_id):
    encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
    return _eliminar(request, encuesta, 'encuesta', redirect('lista_encuestas'),
                     'También se eliminarán sus categorías, opciones, referencias multimedia y votos.')


@staff_required
@require_http_methods(FORM_METHODS)
def eliminar_pregunta(request, pregunta_id):
    pregunta = _pregunta(pregunta_id)
    return _eliminar(request, pregunta, 'categoría', redirect('lista_preguntas', encuesta_id=pregunta.encuesta_id),
                     'También se eliminarán las opciones, referencias multimedia y votos de esta categoría.')


@staff_required
@require_http_methods(FORM_METHODS)
def eliminar_opcion(request, opcion_id):
    opcion = _opcion(opcion_id)
    return _eliminar(request, opcion, 'opción', redirect(url_editor(opcion.pregunta.encuesta_id, opcion.pregunta_id)),
                     'También se eliminarán los votos emitidos por esta opción.')


@staff_required
@require_http_methods(FORM_METHODS)
def eliminar_media(request, media_id):
    media = get_object_or_404(Media, pk=media_id, pregunta__encuesta__isnull=False)
    regreso = redirect('lista_medias', pregunta_id=media.pregunta_id)
    if request.method == 'POST':
        with transaction.atomic():
            archivo = media.archivo
            nombre = archivo.name
            media.delete()
            if nombre and not Media.objects.filter(archivo=nombre).exists():
                transaction.on_commit(lambda: archivo.storage.delete(nombre), robust=True)
        messages.success(request, 'El recurso se eliminó.')
        return regreso
    return _eliminar(request, media, 'pieza multimedia', regreso, 'Se quitará el recurso de todas sus opciones asociadas.')


@never_cache
@require_safe
def resultados(request, encuesta_id):
    encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
    if not encuesta.resultados_visibles and not request.user.is_staff:
        raise Http404
    grupos = resultados_encuesta(encuesta)
    for grupo in grupos:
        filas = grupo['resultados']
        filas.sort(key=lambda fila: -fila['votos'])
        puestos = {}
        for posicion, fila in enumerate(filas, start=1):
            fila['puesto'] = puestos.setdefault(fila['votos'], posicion) if fila['votos'] else None
        grupo['lideres'] = sum(fila['puesto'] == 1 for fila in filas)
        grupo['mostrar_colores'] = len({fila['opcion'].color.lower() for fila in filas}) > 1

    return render(request, 'core/resultados.html', {
        'encuesta': encuesta,
        'grupos': grupos,
        'total_votos': sum(grupo['total_votos'] for grupo in grupos),
        'categorias_con_votos': sum(grupo['total_votos'] > 0 for grupo in grupos),
        'total_opciones': sum(len(grupo['resultados']) for grupo in grupos),
    })


@staff_required
@require_safe
def descargar_resultados(request, encuesta_id):
    encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
    libro = Workbook()
    hoja = libro.active
    hoja.title = 'Resultados'
    hoja.freeze_panes = 'A2'
    hoja.append(['Pregunta', 'Opción', 'Votos Totales', 'Porcentaje'])
    for grupo in resultados_encuesta(encuesta):
        for fila in grupo['resultados']:
            hoja.append([None, None, fila['votos'], fila['porcentaje'] / 100])
            ultima = hoja.max_row
            for columna, texto in enumerate((grupo['pregunta'], fila['opcion']), start=1):
                celda = hoja.cell(ultima, columna)
                try:
                    celda.value = str(texto)
                except IllegalCharacterError:
                    celda.value = ''.join(caracter for caracter in str(texto) if ord(caracter) >= 32 or caracter in '\t\r\n')
                celda.data_type = 's'
            hoja.cell(ultima, 4).number_format = '0.00%'
    for columna, ancho in zip('ABCD', (45, 32, 15, 15)):
        hoja.column_dimensions[columna].width = ancho
    salida = io.BytesIO()
    libro.save(salida)
    salida.seek(0)
    return FileResponse(salida, as_attachment=True, filename=f'resultados-encuesta-{encuesta.pk}.xlsx',
                        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@staff_required
@require_http_methods(FORM_METHODS)
def comparar_resultados(request):
    encuestas = Encuesta.objects.order_by('-fecha_creacion', '-pk')
    contexto = {'encuestas': encuestas, 'seleccion': request.GET.get('encuesta', '')}
    if request.method == 'POST':
        seleccion = request.POST.get('encuesta', '')
        contexto['seleccion'] = seleccion
        archivo = request.FILES.get('archivo')
        if not seleccion.isascii() or not seleccion.isdecimal() or len(seleccion) > 18 or not archivo:
            messages.error(request, 'Selecciona una encuesta y un archivo Excel.')
        else:
            encuesta = get_object_or_404(encuestas, pk=int(seleccion))
            try:
                grupos, omitidas = comparar(encuesta, leer_resultados(archivo))
            except ValidationError as error:
                messages.error(request, error.messages[0])
            else:
                contexto.update(grupos=grupos, omitidas=omitidas, encuesta=encuesta, archivo=archivo.name)
    return render(request, 'core/comparar_resultados.html', contexto)


@require_safe
def home(request):
    return redirect('portada')


@login_required
@require_safe
def regalo(request):
    return redirect('competencia_arcade:acceso', slug=settings.ADVIENTO_SLUG)


@require_safe
def mantenimiento(request):
    return render(request, 'core/mantenimiento.html', status=503)


def error_403(request, exception):
    return render(request, 'core/error.html', {
        'codigo': 403, 'titulo': 'Acceso restringido', 'detalle': 'Esta página requiere permisos de gestión.',
    }, status=403)


def error_csrf(request, reason=''):
    return render(request, 'core/error.html', {
        'codigo': 403, 'titulo': 'No se pudo validar la solicitud',
        'detalle': 'Vuelve a abrir la página antes de enviar el formulario.',
    }, status=403)


def error_404(request, exception=None):
    return render(request, 'core/error.html', {
        'codigo': 404, 'titulo': 'Página no encontrada', 'detalle': 'Revisa el enlace o vuelve a la portada.',
    }, status=404)


def error_500(request):
    return render(request, 'core/error.html', {
        'codigo': 500, 'titulo': 'Ocurrió un error', 'detalle': 'Vuelve a intentarlo en unos minutos.',
    }, status=500)


class PreguntaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Pregunta.objects.order_by('pk').prefetch_related('opciones__medias')
    serializer_class = PreguntaSerializer


class OpcionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Opcion.objects.order_by('pk').prefetch_related('medias')
    serializer_class = OpcionSerializer
