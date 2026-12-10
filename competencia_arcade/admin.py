from django.contrib import admin, messages
from django.db import transaction
from django.utils import timezone
from .models import DesbloqueoDia, Evento, InscripcionAdviento, Intento
from .services import revisar, seudonimo


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "slug", "inicio_adviento", "estado", "cerrado_el", "publicado_el")
    prepopulated_fields = {"slug": ("nombre",)}
    readonly_fields = ("estado", "cerrado_el", "publicado_el")
    actions = ("cerrar", "publicar")

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("slug", "inicio_adviento") if obj else ())

    def get_prepopulated_fields(self, request, obj=None):
        return {} if obj else self.prepopulated_fields

    @admin.action(description="Cerrar y pasar a revisión", permissions=["change"])
    def cerrar(self, request, queryset):
        count = queryset.filter(estado=Evento.Estado.ABIERTO).update(
            estado=Evento.Estado.CERRADO, cerrado_el=timezone.now()
        )
        self.message_user(request, f"{count} evento(s) cerrado(s). No ingresarán más resultados.")

    @admin.action(description="Publicar el Top 3 definitivo", permissions=["change"])
    def publicar(self, request, queryset):
        with transaction.atomic():
            ready = queryset.select_for_update().filter(estado=Evento.Estado.CERRADO).order_by("pk")
            for event in ready:
                if event.intentos.filter(estado=Intento.Estado.ENVIADO).exists():
                    self.message_user(request, f"{event}: aún tiene resultados por revisar.", messages.ERROR)
                    continue
                if not event.intentos.filter(estado=Intento.Estado.APROBADO, puntos__gt=0).exists():
                    self.message_user(request, f"{event}: no tiene puntajes positivos aprobados.", messages.ERROR)
                    continue
                event.estado = Evento.Estado.PUBLICADO
                event.publicado_el = timezone.now()
                event.save(update_fields=("estado", "publicado_el"))
                self.message_user(request, f"{event}: premiación publicada.")


@admin.register(InscripcionAdviento)
class InscripcionAdvientoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "evento", "zona_horaria", "creado_el")
    list_filter = ("evento", "zona_horaria")
    search_fields = ("usuario__username",)
    readonly_fields = ("recibo", "creado_el")


@admin.register(DesbloqueoDia)
class DesbloqueoDiaAdmin(admin.ModelAdmin):
    list_display = ("inscripcion", "dia", "desbloqueado_en", "zona_horaria", "registrado_el")
    list_filter = ("zona_horaria", "dia")
    list_select_related = ("inscripcion", "inscripcion__usuario")
    readonly_fields = ("inscripcion", "dia", "desbloqueado_en", "zona_horaria", "registrado_el")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Intento)
class IntentoAdmin(admin.ModelAdmin):
    list_display = ("juego", "alias", "usuario", "evento", "estado", "puntos", "enviado_el")
    list_filter = ("evento", "juego", "estado")
    list_select_related = ("evento", "usuario")
    actions = ("aprobar_verificados", "rechazar_no_verificados")
    fields = ("evento", "usuario", "alias", "juego", "estado", "puntos", "unidades", "motivo",
              "creado_el", "iniciado_el", "enviado_el", "revisado_el", "revisado_por")
    readonly_fields = fields

    @admin.display(description="Seudónimo público")
    def alias(self, obj):
        return seudonimo(obj.evento_id, obj.usuario_id) if obj else ""

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Aprobar solo resultados verificados", permissions=["change"])
    def aprobar_verificados(self, request, queryset):
        count = revisar(list(queryset.values_list("pk", flat=True)), Intento.Estado.APROBADO, request.user)
        self.message_user(request, f"{count} aprobado(s) en eventos cerrados.")

    @admin.action(description="Rechazar resultados no verificados", permissions=["change"])
    def rechazar_no_verificados(self, request, queryset):
        count = revisar(list(queryset.values_list("pk", flat=True)), Intento.Estado.RECHAZADO, request.user)
        self.message_user(request, f"{count} rechazado(s) en eventos cerrados.")
