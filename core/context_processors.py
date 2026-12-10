from django.conf import settings


def comunidad(request):
    """Expone los canales públicos que se editan en settings."""
    return {
        "redes_sociales": getattr(settings, "AWARDS_REDES", []),
        "correo_contacto": getattr(settings, "AWARDS_CONTACTO", ""),
    }
