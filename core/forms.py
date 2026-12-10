from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.forms import BaseInlineFormSet, inlineformset_factory

from .importacion import MAX_BYTES, interpretar_preguntas, leer_txt, normalizar_texto
from .models import Encuesta, Media, Opcion, Pregunta


class EncuestaForm(forms.ModelForm):
    estado = forms.ChoiceField(
        label='Disponibilidad',
        choices=[('ACTIVA', 'Aceptar votos según el horario'), ('TERMINADA', 'Cerrar votación')],
        help_text='Una fecha de apertura futura la deja programada automáticamente.',
    )

    class Meta:
        model = Encuesta
        fields = ['titulo', 'descripcion', 'estado', 'fecha_inicio', 'fecha_fin', 'resultados_visibles']
        labels = {
            'titulo': 'Título',
            'descripcion': 'Descripción',
            'fecha_inicio': 'Apertura',
            'fecha_fin': 'Cierre',
            'resultados_visibles': 'Publicar resultados en el menú',
        }
        widgets = {
            'titulo': forms.TextInput(attrs={'placeholder': 'Ej. Premios de la comunidad 2026'}),
            'descripcion': forms.Textarea(attrs={'rows': 4}),
            'fecha_inicio': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'fecha_fin': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.initial.get('estado') == 'PROGRAMADA':
            self.initial['estado'] = 'ACTIVA'
        for field in ('fecha_inicio', 'fecha_fin'):
            self.fields[field].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S']


class PreguntaForm(forms.ModelForm):
    pregunta = forms.CharField(label='Pregunta', widget=forms.Textarea(attrs={'rows': 3}))

    class Meta:
        model = Pregunta
        fields = ['pregunta']


class PreguntaEditorForm(PreguntaForm):
    revision = forms.CharField(widget=forms.HiddenInput, max_length=64)


class OpcionesEditorBase(BaseInlineFormSet):
    def add_fields(self, form, index):
        super().add_fields(form, index)
        form.fields['id'].queryset = self.get_queryset()

    def clean(self):
        super().clean()
        if any(self.errors) or not self.management_form.is_valid():
            return
        esperadas = {opcion.pk for opcion in self.get_queryset()}
        recibidas = [form.cleaned_data['id'].pk for form in self.initial_forms if form.cleaned_data.get('id')]
        if (
            len(recibidas) != len(esperadas)
            or set(recibidas) != esperadas
            or any(form.cleaned_data.get('id') for form in self.extra_forms)
        ):
            raise ValidationError('Las opciones cambiaron. Recarga el editor y vuelve a intentarlo.')


OpcionesEditorFormSet = inlineformset_factory(
    Pregunta,
    Opcion,
    formset=OpcionesEditorBase,
    fields=('opcion', 'color'),
    labels={'opcion': 'Texto de la opción', 'color': 'Color'},
    widgets={'color': forms.TextInput(attrs={'type': 'color'})},
    extra=1,
    can_delete=False,
    max_num=200,
)


class ImportarPreguntasForm(forms.Form):
    archivo = forms.FileField(
        label='Archivo TXT',
        required=False,
        validators=[FileExtensionValidator(['txt'], message='Selecciona un archivo .txt.')],
        widget=forms.ClearableFileInput(attrs={'accept': '.txt,text/plain'}),
    )
    texto = forms.CharField(
        label='O pega el contenido',
        required=False,
        strip=False,
        max_length=MAX_BYTES,
        widget=forms.Textarea(attrs={'rows': 10, 'spellcheck': 'false'}),
    )

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        archivo = datos.get('archivo')
        texto = datos.get('texto', '')
        tiene_texto = bool(texto.strip())
        if archivo and tiene_texto:
            raise ValidationError('Adjunta un archivo o pega el contenido. Usa una sola fuente.')
        if not archivo and not tiene_texto:
            raise ValidationError('Adjunta un TXT o pega las preguntas con sus opciones.')
        texto = leer_txt(archivo) if archivo else normalizar_texto(texto)
        datos['texto'] = texto
        datos['preguntas'] = interpretar_preguntas(texto)
        return datos


class MediaForm(forms.ModelForm):
    class Meta:
        model = Media
        fields = ['tipo_media', 'archivo', 'url_youtube', 'nombre']
        labels = {
            'tipo_media': 'Origen',
            'archivo': 'Archivo de imagen o video',
            'url_youtube': 'Enlace de YouTube',
            'nombre': 'Nombre (opcional)',
        }
        help_texts = {'archivo': 'Hasta 100 MB. Para reproducir en el navegador usa MP4 o WebM.'}
        widgets = {
            'archivo': forms.ClearableFileInput(attrs={'accept': '.jpg,.jpeg,.png,.gif,.webp,.mp4,.webm,.mov,.avi,.mkv'}),
            'url_youtube': forms.URLInput(attrs={'placeholder': 'https://youtu.be/…'}),
        }


class VincularMediaForm(forms.Form):
    recurso = forms.ModelChoiceField(
        label='Recurso de esta categoría',
        queryset=Media.objects.none(),
        empty_label='Selecciona un recurso',
    )

    def __init__(self, *args, opcion, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['recurso'].queryset = opcion.pregunta.medias.exclude(opciones_media=opcion).order_by(
            '-fecha_creacion', 'pk',
        )


class OpcionForm(forms.ModelForm):
    class Meta:
        model = Opcion
        fields = ['opcion', 'medias', 'color']
        labels = {'opcion': 'Opción', 'medias': 'Multimedia asociada', 'color': 'Color'}
        widgets = {
            'medias': forms.CheckboxSelectMultiple,
            'color': forms.TextInput(attrs={'type': 'color'}),
        }

    def __init__(self, *args, pregunta=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['medias'].queryset = (
            pregunta.medias.order_by('-fecha_creacion', 'pk') if pregunta else Media.objects.none()
        )

    def clean_color(self):
        return self.cleaned_data['color'] or '#28a745'
