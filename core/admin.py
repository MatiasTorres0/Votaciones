from django.contrib import admin

from .models import Encuesta, Formulario, Media, Opcion, Pregunta

admin.site.register(Encuesta)
admin.site.register(Pregunta)
admin.site.register(Media)


@admin.register(Opcion)
class OpcionAdmin(admin.ModelAdmin):
    exclude = ('medias',)
    list_display = ('opcion', 'pregunta')

    def get_readonly_fields(self, request, obj=None):
        return ('pregunta',) if obj and Formulario.objects.filter(opcion=obj).exists() else ()


@admin.register(Formulario)
class FormularioAdmin(admin.ModelAdmin):
    list_display = ('pregunta', 'opcion', 'usuario', 'fecha_votacion')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
