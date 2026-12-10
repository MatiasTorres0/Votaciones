import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('competencia_arcade', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='evento',
            name='inicio_adviento',
            field=models.DateField(blank=True, help_text='Opcional. Abre un juego a las 00:00 de Chile continental durante doce días.', null=True, verbose_name='Primer día de Adviento'),
        ),
        migrations.CreateModel(
            name='InscripcionAdviento',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('recibo', models.CharField(editable=False, max_length=64)),
                ('creado_el', models.DateTimeField(auto_now_add=True)),
                ('evento', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='inscripciones_adviento', to='competencia_arcade.evento')),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'inscripción de Adviento',
                'verbose_name_plural': 'inscripciones de Adviento',
                'constraints': [models.UniqueConstraint(fields=('evento', 'usuario'), name='adviento_una_inscripcion'), models.UniqueConstraint(fields=('evento', 'recibo'), name='adviento_recibo_unico')],
            },
        ),
    ]
