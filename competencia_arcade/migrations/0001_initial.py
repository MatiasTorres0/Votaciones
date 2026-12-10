import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Evento',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=120)),
                ('slug', models.SlugField(max_length=64, unique=True)),
                ('estado', models.CharField(choices=[('abierto', 'Abierto'), ('cerrado', 'Cerrado para revisión'), ('publicado', 'Premiación publicada')], default='abierto', editable=False, max_length=12)),
                ('cerrado_el', models.DateTimeField(blank=True, editable=False, null=True)),
                ('publicado_el', models.DateTimeField(blank=True, editable=False, null=True)),
            ],
        ),
        migrations.CreateModel(
            name='Intento',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('juego', models.CharField(choices=[('snake', 'Snake'), ('mahjong', 'Mahjong'), ('memoria', 'Memoria'), ('simon', 'Simón dice'), ('reflejos', 'Reflejos'), ('topo', 'Atrapa al topo'), ('tres-en-raya', 'Tres en raya'), ('luces', 'Apaga las luces'), ('puzzle', 'Rompecabezas'), ('pong', 'Pong de pared'), ('bloques', 'Bloques'), ('salto', 'Salta los obstáculos')], max_length=24)),
                ('recibo', models.CharField(editable=False, max_length=64)),
                ('estado', models.CharField(choices=[('reservado', 'Reservado'), ('iniciado', 'Iniciado'), ('enviado', 'Puntaje sin verificar'), ('aprobado', 'Aprobado'), ('rechazado', 'Rechazado')], default='reservado', max_length=12)),
                ('unidades', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('puntos', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('motivo', models.CharField(blank=True, max_length=10)),
                ('creado_el', models.DateTimeField(auto_now_add=True)),
                ('iniciado_el', models.DateTimeField(blank=True, null=True)),
                ('enviado_el', models.DateTimeField(blank=True, null=True)),
                ('revisado_el', models.DateTimeField(blank=True, null=True)),
                ('evento', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='intentos', to='competencia_arcade.evento')),
                ('revisado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='intentos_arcade_revisados', to=settings.AUTH_USER_MODEL)),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'indexes': [models.Index(fields=['evento', 'estado', 'juego'], name='arcade_ranking_busqueda')],
                'constraints': [models.UniqueConstraint(fields=('evento', 'usuario', 'juego'), name='arcade_un_intento_por_juego'), models.UniqueConstraint(fields=('evento', 'recibo'), name='arcade_un_juego_por_recibo'), models.CheckConstraint(condition=models.Q(('puntos__lte', 100), ('puntos__isnull', True), _connector='OR'), name='arcade_puntos_maximo_100')],
            },
        ),
    ]
