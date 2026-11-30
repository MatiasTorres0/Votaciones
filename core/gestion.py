import json
from contextlib import nullcontext
from hashlib import sha256
from urllib.parse import urlencode

from django.contrib import messages
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .forms import ImportarPreguntasForm, OpcionesEditorFormSet, PreguntaEditorForm
from .importacion import validar_preguntas_nuevas
from .models import Encuesta, Opcion, Pregunta
from .security import staff_required

FIRMA_IMPORTACION = 'gestion-importar-preguntas'


def url_editor(encuesta_id, pregunta_id, *, busqueda='', pagina=1):
    parametros = {'categoria': pregunta_id}
    if busqueda:
        parametros['q'] = busqueda
    if pagina > 1:
        parametros['pagina'] = pagina
    ruta = reverse('lista_preguntas', args=[encuesta_id])
    return f'{ruta}?{urlencode(parametros)}#editor-categoria'


def _revision(pregunta, opciones):
    datos = [pregunta.pregunta, list(opciones.values_list('pk', 'opcion', 'color'))]
    return sha256(json.dumps(datos).encode('utf-8')).hexdigest()


@staff_required
@require_http_methods(['GET', 'HEAD', 'POST'])
def lista_preguntas(request, encuesta_id):
    guardar = request.method == 'POST'
    with transaction.atomic() if guardar else nullcontext():
        encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
        preguntas = encuesta.preguntas.annotate(total_opciones=Count('opciones')).order_by('pk')
        busqueda = request.GET.get('q', '').strip()[:200]
        if busqueda:
            preguntas = preguntas.filter(pregunta__icontains=busqueda)
        pagina = Paginator(preguntas, 15).get_page(request.GET.get('pagina'))
        nueva = request.GET.get('nueva') == '1'
        seleccion = request.GET.get('categoria')
        if nueva:
            pregunta = Pregunta(encuesta=encuesta)
        elif seleccion:
            if not seleccion.isascii() or not seleccion.isdecimal() or len(seleccion) > 18:
                raise Http404
            pregunta = get_object_or_404(encuesta.preguntas, pk=int(seleccion))
        else:
            pregunta = next(iter(pagina), None)

        contexto = {
            'encuesta': encuesta,
            'pagina': pagina,
            'busqueda': busqueda,
            'pregunta': pregunta,
        }
        if pregunta is not None:
            opciones = pregunta.opciones.order_by('pk') if pregunta.pk else Opcion.objects.none()
            revision = _revision(pregunta, opciones)
            datos = request.POST if guardar else None
            form = PreguntaEditorForm(datos, instance=pregunta, initial={'revision': revision})
            opciones = opciones.annotate(
                total_multimedia=Count('medias', filter=Q(medias__pregunta_id=pregunta.pk)),
            )
            formset = OpcionesEditorFormSet(datos, instance=pregunta, queryset=opciones)
            if guardar:
                pregunta_valida = form.is_valid()
                opciones_validas = formset.is_valid()
                if form.cleaned_data.get('revision') != revision:
                    form.add_error(None, 'Otra sesión modificó esta categoría. Recarga el editor antes de guardar.')
                elif pregunta_valida and opciones_validas:
                    pregunta = form.save()
                    formset.save()
                    messages.success(request, 'Categoría y opciones guardadas.')
                    return redirect(url_editor(encuesta.pk, pregunta.pk, busqueda=busqueda, pagina=pagina.number))
            contexto.update(form=form, formset=formset)
        elif guardar:
            raise Http404
    return render(request, 'listar/lista_preguntas.html', contexto)


def _firma_importacion(request, encuesta, texto):
    return [request.user.pk, encuesta.pk, sha256(texto.encode('utf-8')).hexdigest()]


def _importar(encuesta, preguntas):
    with transaction.atomic():
        encuesta = get_object_or_404(Encuesta.objects.select_for_update(), pk=encuesta.pk)
        validar_preguntas_nuevas(encuesta, preguntas)
        creadas = Pregunta.objects.bulk_create(
            [Pregunta(encuesta=encuesta, pregunta=pregunta.texto) for pregunta in preguntas]
        )
        Opcion.objects.bulk_create([
            Opcion(pregunta=creada, opcion=opcion)
            for creada, pregunta in zip(creadas, preguntas)
            for opcion in pregunta.opciones
        ])
    return creadas[0].pk


@staff_required
@require_http_methods(['GET', 'POST'])
def importar_preguntas(request, encuesta_id):
    encuesta = get_object_or_404(Encuesta, pk=encuesta_id)
    form = ImportarPreguntasForm()
    contexto = {'encuesta': encuesta, 'form': form}
    if request.method == 'POST':
        form = ImportarPreguntasForm(request.POST, request.FILES)
        contexto['form'] = form
        if form.is_valid():
            texto = form.cleaned_data['texto']
            preguntas = form.cleaned_data['preguntas']
            firma = _firma_importacion(request, encuesta, texto)
            try:
                if request.POST.get('accion') == 'confirmar':
                    token = request.POST.get('revision', '')
                    if signing.loads(token, salt=FIRMA_IMPORTACION, max_age=1800) != firma:
                        raise signing.BadSignature
                    pregunta_id = _importar(encuesta, preguntas)
                    total = sum(len(pregunta.opciones) for pregunta in preguntas)
                    messages.success(request, f'Se importaron {len(preguntas)} preguntas y {total} opciones.')
                    return redirect(url_editor(encuesta.pk, pregunta_id))

                validar_preguntas_nuevas(encuesta, preguntas)
                contexto.update(
                    form=ImportarPreguntasForm(initial={'texto': texto}),
                    preguntas=preguntas,
                    total_opciones=sum(len(pregunta.opciones) for pregunta in preguntas),
                    revision=signing.dumps(firma, salt=FIRMA_IMPORTACION),
                )
            except signing.BadSignature:
                form.add_error(None, 'El contenido cambió o la vista previa venció. Vuelve a revisarlo antes de importar.')
            except ValidationError as error:
                form.add_error(None, error)
    return render(request, 'gestion/importar.html', contexto)
