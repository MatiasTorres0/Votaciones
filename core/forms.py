from django import forms

from .models import Encuesta, Media, Opcion, Pregunta


class EncuestaForm(forms.ModelForm):
    estado = forms.ChoiceField(
        label='Disponibilidad',
        choices=[('ACTIVA', 'Aceptar votos según el horario'), ('TERMINADA', 'Cerrar votación')],
        help_text='Una fecha de apertura futura la deja programada automáticamente.',
    )

    class Meta:
        model = Encuesta
        fields = ['titulo', 'descripcion', 'estado', 'fecha_inicio', 'fecha_fin']
        labels = {
            'titulo': 'Título',
            'descripcion': 'Descripción',
            'fecha_inicio': 'Apertura',
            'fecha_fin': 'Cierre',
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


class MediaForm(forms.ModelForm):
    class Meta:
        model = Media
        fields = ['nombre', 'tipo_media', 'archivo', 'url_youtube']
        labels = {'tipo_media': 'Origen', 'url_youtube': 'Enlace de YouTube'}
        help_texts = {'archivo': 'Hasta 100 MB. Para reproducir en el navegador usa MP4 o WebM.'}
        widgets = {
            'archivo': forms.ClearableFileInput(attrs={'accept': '.jpg,.jpeg,.png,.gif,.webp,.mp4,.webm,.mov,.avi,.mkv'}),
            'url_youtube': forms.URLInput(attrs={'placeholder': 'https://youtu.be/…'}),
        }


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
