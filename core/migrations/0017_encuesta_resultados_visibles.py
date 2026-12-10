from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0016_formulario_votante'),
    ]

    operations = [
        migrations.AddField(
            model_name='encuesta',
            name='resultados_visibles',
            field=models.BooleanField(
                default=False,
                help_text='Activa el botón Resultados y permite consultar los resultados de esta encuesta.',
                verbose_name='Mostrar resultados',
            ),
        ),
    ]
