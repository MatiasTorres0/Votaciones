# Awards 2026

Portal de votación de la comunidad con Django y SQLite. La portada pública muestra las categorías abiertas y las fechas de apertura. Las cuentas habilitadas por la organización pueden emitir un voto por categoría. El panel de gestión administra encuestas, opciones, multimedia y reportes.

## Ejecutar en Windows

Ejecuta estos comandos en la carpeta que contiene `manage.py`. Usa Python 3.12 a 3.15.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DEBUG = '1'
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Abre [la portada local](http://127.0.0.1:8000/) y entra con una cuenta de Django. El panel está en `/lista_encuestas/` y las cuentas se gestionan en `/admin/`. En una base nueva, crea una cuenta administradora con `manage.py createsuperuser`. Habilita al personal de gestión con la marca **Staff**. Las fechas se introducen en la zona configurada por `DJANGO_TIME_ZONE` (por defecto, `America/Santiago`).

Los votos nuevos quedan ligados a la cuenta aunque cambie su nombre. Para reconocer un voto histórico sin cuenta asociada, crea la cuenta con el mismo usuario histórico. Las filas históricas con una opción que pertenece a otra pregunta se conservan y quedan fuera del conteo.

## Producción

- Define `DJANGO_SECRET_KEY` con una clave aleatoria de al menos 50 caracteres y `DJANGO_ALLOWED_HOSTS` con los dominios separados por comas. Usa HTTPS. Si el proxy elimina el encabezado recibido y establece por su cuenta `X-Forwarded-Proto`, configura `DJANGO_TRUST_HTTPS_PROXY=1`.
- Sirve `staticfiles/` después de ejecutar `manage.py collectstatic`. Deja los archivos multimedia bajo la ruta controlada por Django `/media/archivo/<id>/`. Configura también el límite de subida en el servidor web.
- `DJANGO_DB_PATH` permite ubicar la base de datos fuera del código. La copia histórica `db.sqlite3` figura en el control de versiones. Antes de compartir o publicar el repositorio, retira esa base y rota las claves y contraseñas que se hayan usado con ella.
- El límite de acceso es por combinación de cuenta e IP y se aplica en la caché local de cada proceso. En despliegues con varios procesos, configura una caché compartida para que el límite sea común.
- La API de preguntas y opciones es de solo lectura para el personal. Para editar o eliminar, usa el panel de gestión.

## Verificación

```powershell
$env:DJANGO_DEBUG = '1'
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

Para comprobar las opciones del servidor, ejecuta `manage.py check --deploy` con los valores de producción y `DJANGO_DEBUG` desactivado.

## Imagen de portada

La fotografía de portada es de Nataliya Vaitkevich. La versión recortada y optimizada se guarda en `core/static/core/img/trofeo-dorado-2026.webp`. [Fotografía original](https://www.pexels.com/photo/gold-and-silver-trophy-on-black-table-6532365/) · [Licencia de Pexels](https://www.pexels.com/license/)
