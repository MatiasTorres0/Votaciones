from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .utils import media_content_type, validate_media_file, youtube_video_id


class EncuestaQuerySet(models.QuerySet):
    def abiertas(self, at=None):
        at = at or timezone.now()
        return self.filter(
            Q(fecha_inicio__isnull=True, estado='ACTIVA') | Q(fecha_inicio__lte=at),
            Q(fecha_fin__isnull=True) | Q(fecha_fin__gt=at),
            estado__in=('ACTIVA', 'PROGRAMADA'),
        )


class Encuesta(models.Model):
    ESTADO = (
        ('ACTIVA', 'Activa'),
        ('TERMINADA', 'Terminada'),
        ('PROGRAMADA', 'Programada'),
    )
    estado = models.CharField(max_length=10, choices=ESTADO, default='ACTIVA')
    titulo = models.CharField(max_length=200)
    fecha_creacion = models.DateTimeField(default=timezone.now)
    fecha_inicio = models.DateTimeField(null=True, blank=True, help_text='Fecha y hora para activar la encuesta automáticamente.')
    fecha_fin = models.DateTimeField(null=True, blank=True, help_text='Fecha y hora para terminar la encuesta automáticamente.')
    descripcion = models.TextField(blank=True)
    resultados_visibles = models.BooleanField(
        default=False,
        verbose_name='Mostrar resultados',
        help_text='Activa el botón Resultados y permite consultar los resultados de esta encuesta.',
    )
    objects = EncuestaQuerySet.as_manager()

    @property
    def estado_actual(self):
        now = timezone.now()
        if self.estado == 'TERMINADA' or (self.fecha_fin and self.fecha_fin <= now):
            return 'TERMINADA'
        if self.fecha_inicio:
            return 'PROGRAMADA' if self.fecha_inicio > now else 'ACTIVA'
        return self.estado

    def clean(self):
        if self.fecha_inicio and self.fecha_fin and self.fecha_inicio >= self.fecha_fin:
            raise ValidationError({'fecha_fin': 'El cierre debe ser posterior a la apertura.'})

    def __str__(self):
        return self.titulo


class Pregunta(models.Model):
    encuesta = models.ForeignKey(Encuesta, on_delete=models.CASCADE, related_name='preguntas', null=True)
    pregunta = models.TextField(null=True)

    def __str__(self):
        return self.pregunta or 'Pregunta sin título'


class Media(models.Model):
    TIPO_MEDIA = (('LOCAL', 'Archivo Local'), ('YOUTUBE', 'YouTube'))

    nombre = models.CharField(max_length=200, blank=True, null=True)
    tipo_media = models.CharField(max_length=10, choices=TIPO_MEDIA, default='LOCAL')
    archivo = models.FileField(upload_to='media/', blank=True, null=True)
    url_youtube = models.URLField(blank=True, null=True)
    pregunta = models.ForeignKey(Pregunta, on_delete=models.CASCADE, related_name='medias', null=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, null=True)

    def clean(self):
        if self.tipo_media == 'LOCAL':
            if not self.archivo:
                raise ValidationError({'archivo': 'Selecciona una imagen o un video.'})
            if self.url_youtube:
                raise ValidationError({'url_youtube': 'Elimina la URL para usar un archivo local.'})
            if not self.archivo._committed:
                try:
                    validate_media_file(self.archivo)
                except ValidationError as error:
                    raise ValidationError({'archivo': error}) from error
        elif self.tipo_media == 'YOUTUBE':
            if self.archivo:
                raise ValidationError({'archivo': 'Quita el archivo para usar un video de YouTube.'})
            if not youtube_video_id(self.url_youtube):
                raise ValidationError({'url_youtube': 'Ingresa un enlace válido a un video de YouTube.'})

    def get_youtube_embed_url(self):
        video_id = youtube_video_id(self.url_youtube) if self.tipo_media == 'YOUTUBE' else None
        if video_id:
            return f'https://www.youtube-nocookie.com/embed/{video_id}?rel=0'
        return None

    @property
    def youtube_watch_url(self):
        video_id = youtube_video_id(self.url_youtube) if self.tipo_media == 'YOUTUBE' else None
        if video_id:
            return f'https://www.youtube.com/watch?v={video_id}'
        return None

    @property
    def content_type(self):
        return media_content_type(self.archivo.name) if self.tipo_media == 'LOCAL' and self.archivo else None

    @property
    def is_image(self):
        return bool(self.content_type and self.content_type.startswith('image/'))

    @property
    def content_url(self):
        return reverse('archivo_media', args=[self.pk])

    def __str__(self):
        if self.nombre:
            return self.nombre
        if self.tipo_media == 'LOCAL' and self.archivo:
            return Path(self.archivo.name).name
        return self.url_youtube or f'Multimedia {self.pk}'


class Opcion(models.Model):
    pregunta = models.ForeignKey(Pregunta, on_delete=models.CASCADE, related_name='opciones', null=True)
    opcion = models.CharField(max_length=200)
    medias = models.ManyToManyField(Media, related_name='opciones_media', blank=True)
    color = models.CharField(max_length=7, blank=True, default='#28a745', validators=[
        RegexValidator(r'^#[0-9A-Fa-f]{6}$', message='El color debe ser un código hexadecimal válido.'),
    ])

    def __str__(self):
        return self.opcion


class Formulario(models.Model):
    nombre_twitch = models.CharField(max_length=100, null=True)
    pregunta = models.ForeignKey(Pregunta, on_delete=models.CASCADE, null=True)
    opcion = models.ForeignKey(Opcion, on_delete=models.CASCADE, null=True)
    fecha_votacion = models.DateTimeField(auto_now_add=True, null=True)
    usuario = models.CharField(max_length=100, blank=True, null=True)
    votante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['pregunta', 'votante'], name='un_voto_por_cuenta_y_pregunta'),
        ]

    def clean(self):
        if self.opcion_id and self.opcion.pregunta_id != self.pregunta_id:
            raise ValidationError({'opcion': 'La opción debe pertenecer a la pregunta.'})

    def __str__(self):
        return f'Voto de {self.usuario or self.nombre_twitch or self.votante} en {self.pregunta}'
