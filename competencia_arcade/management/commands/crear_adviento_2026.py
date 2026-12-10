from datetime import date
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_slug
from competencia_arcade.models import Evento

class Command(BaseCommand):
    help = "Crea, sin sobrescribir, el Adviento del 12 al 24 de diciembre de 2026."

    def add_arguments(self, parser):
        parser.add_argument("--slug", default="adviento-2026")

    def handle(self, *args, **kwargs):
        slug = kwargs["slug"]
        try:
            validate_slug(slug)
        except ValidationError as err:
            raise CommandError("El slug debe usar letras, números, guiones o guion bajo.") from err
        if len(slug) > 64:
            raise CommandError("El slug no puede exceder 64 caracteres.")
        start = date(2026, 12, 12)
        event, created = Evento.objects.get_or_create(
            slug=slug, defaults={"nombre": "Adviento 2026", "inicio_adviento": start}
        )
        if event.inicio_adviento != start:
            raise CommandError("Ese slug ya está en uso con otra fecha. No cambié el evento existente.")
        self.stdout.write(self.style.SUCCESS(
            ("Evento creado" if created else "Evento existente sin cambios")
            + f": {event.slug} · 12/12/2026 a 24/12/2026"
        ))
