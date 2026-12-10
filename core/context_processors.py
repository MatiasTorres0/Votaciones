from django.conf import settings

from .models import Encuesta


def comunidad(request):
    """Expone los canales públicos que se editan en settings."""
    return {
        "redes_sociales": getattr(settings, "AWARDS_REDES", []),
        "correo_contacto": getattr(settings, "AWARDS_CONTACTO", ""),
        "resultado_publicado": (
            Encuesta.objects.filter(resultados_visibles=True)
            .order_by("-fecha_fin", "-fecha_creacion", "-pk")
            .first()
        ),
    }
