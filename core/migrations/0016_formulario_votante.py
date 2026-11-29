import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0015_media_fecha_creacion_media_nombre'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.AddField(
            model_name='formulario',
            name='votante',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL
            ),
        ),
        migrations.AddConstraint(
            model_name='formulario',
            constraint=models.UniqueConstraint(fields=('pregunta', 'votante'), name='un_voto_por_cuenta_y_pregunta'),
        ),
    ]
