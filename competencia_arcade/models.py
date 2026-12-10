import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from .catalogo import JUEGOS


class Evento(models.Model):
    class Estado(models.TextChoices):
        ABIERTO = "abierto", "Abierto"
        CERRADO = "cerrado", "Cerrado para revisión"
        PUBLICADO = "publicado", "Premiación publicada"

    nombre = models.CharField(max_length=120)
    slug = models.SlugField(max_length=64, unique=True)
    inicio_adviento = models.DateField(
        "Primer día de Adviento", null=True, blank=True,
        help_text="Opcional. Abre un juego a las 00:00 de la hora local de cada participante durante trece días.",
    )
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.ABIERTO, editable=False)
    cerrado_el = models.DateTimeField(null=True, blank=True, editable=False)
    publicado_el = models.DateTimeField(null=True, blank=True, editable=False)

    def __str__(self):
        return self.nombre


class Intento(models.Model):
    class Estado(models.TextChoices):
        RESERVADO = "reservado", "Reservado"
        INICIADO = "iniciado", "Iniciado"
        ENVIADO = "enviado", "Puntaje sin verificar"
        APROBADO = "aprobado", "Aprobado"
        RECHAZADO = "rechazado", "Rechazado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name="intentos")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    juego = models.CharField(max_length=24, choices=[(k, v[0]) for k, v in JUEGOS.items()])
    recibo = models.CharField(max_length=64, editable=False)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.RESERVADO)
    unidades = models.PositiveSmallIntegerField(null=True, blank=True)
    puntos = models.PositiveSmallIntegerField(null=True, blank=True)
    motivo = models.CharField(max_length=10, blank=True)
    creado_el = models.DateTimeField(auto_now_add=True)
    iniciado_el = models.DateTimeField(null=True, blank=True)
    enviado_el = models.DateTimeField(null=True, blank=True)
    revisado_el = models.DateTimeField(null=True, blank=True)
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="intentos_arcade_revisados")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["evento", "usuario", "juego"], name="arcade_un_intento_por_juego"),
            models.UniqueConstraint(fields=["evento", "recibo"], name="arcade_un_juego_por_recibo"),
            models.CheckConstraint(condition=Q(puntos__lte=100) | Q(puntos__isnull=True), name="arcade_puntos_maximo_100"),
        ]
        indexes = [
            models.Index(fields=["evento", "estado", "juego"], name="arcade_ranking_busqueda"),
        ]

    def __str__(self):
        return f"{self.get_juego_display()} / {self.get_estado_display()}"


class InscripcionAdviento(models.Model):
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name="inscripciones_adviento")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    recibo = models.CharField(max_length=64, editable=False)
    zona_horaria = models.CharField(
        max_length=64, default="America/Santiago",
        help_text="Zona IANA del participante. Se detecta desde su navegador y define cuándo se abren sus casillas.",
    )
    creado_el = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "inscripción de Adviento"
        verbose_name_plural = "inscripciones de Adviento"
        constraints = [
            models.UniqueConstraint(fields=["evento", "usuario"], name="adviento_una_inscripcion"),
            models.UniqueConstraint(fields=["evento", "recibo"], name="adviento_recibo_unico"),
        ]


class DesbloqueoDia(models.Model):
    """Registro del momento exacto en que cada casilla quedó disponible para una persona."""

    inscripcion = models.ForeignKey(
        InscripcionAdviento, on_delete=models.CASCADE, related_name="desbloqueos"
    )
    dia = models.PositiveSmallIntegerField()
    desbloqueado_en = models.DateTimeField(help_text="Medianoche local del día, en UTC.")
    zona_horaria = models.CharField(max_length=64)
    registrado_el = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "desbloqueo diario"
        verbose_name_plural = "desbloqueos diarios"
        ordering = ("inscripcion_id", "dia")
        constraints = [
            models.UniqueConstraint(fields=["inscripcion", "dia"], name="adviento_un_desbloqueo_por_dia"),
        ]

    def __str__(self):
        return f"Día {self.dia} · {self.inscripcion.usuario_id} · {self.zona_horaria}"
