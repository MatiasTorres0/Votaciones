from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('competencia_arcade', '0002_evento_inicio_adviento_inscripcionadviento'),
    ]

    operations = [
        migrations.AlterField(
            model_name='evento',
            name='inicio_adviento',
            field=models.DateField(blank=True, help_text='Opcional. Abre un juego a las 00:00 de Chile continental durante trece días.', null=True, verbose_name='Primer día de Adviento'),
        ),
        migrations.AlterField(
            model_name='intento',
            name='juego',
            field=models.CharField(choices=[('snake', 'Snake'), ('mahjong', 'Mahjong'), ('memoria', 'Memoria'), ('simon', 'Simón dice'), ('reflejos', 'Reflejos'), ('topo', 'Atrapa al topo'), ('tres-en-raya', 'Tres en raya'), ('luces', 'Apaga las luces'), ('puzzle', 'Rompecabezas'), ('pong', 'Pong de pared'), ('bloques', 'Bloques'), ('salto', 'Salta los obstáculos'), ('ultima-puerta', 'La Última Puerta')], max_length=24),
        ),
    ]
