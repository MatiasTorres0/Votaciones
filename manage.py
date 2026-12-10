#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import subprocess
import sys
from pathlib import Path


def enable_local_runserver():
    """Provide development defaults only for a loopback runserver command."""
    configured = (
        'DJANGO_SETTINGS_MODULE', 'DJANGO_DEBUG', 'DJANGO_SECRET_KEY',
        'DJANGO_ALLOWED_HOSTS', 'DJANGO_TRUST_HTTPS_PROXY',
    )
    if sys.argv[1:2] != ['runserver'] or any(name in os.environ for name in configured):
        return

    from django.contrib.staticfiles.management.commands.runserver import Command

    parser = Command().create_parser('manage.py', 'runserver')
    options = parser.parse_args(sys.argv[2:])
    host = (options.addrport or '').rpartition(':')[0]
    if not options.settings and host in ('', '127.0.0.1', '[::1]'):
        os.environ['DJANGO_DEBUG'] = '1'


def main():
    """Run administrative tasks."""
    try:
        from django.core.management import execute_from_command_line
    except ModuleNotFoundError as exc:
        if exc.name != 'django':
            raise
        script = Path(__file__).resolve()
        venv = script.parent / '.venv'
        python = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        if Path(sys.prefix).resolve() != venv.resolve() and python.is_file():
            try:
                return subprocess.call([str(python), str(script), *sys.argv[1:]])
            except KeyboardInterrupt:
                return 130
        raise SystemExit(
            'Django no está instalado. Instala las dependencias de requirements.txt en .venv.'
        ) from None

    enable_local_runserver()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'votaciones.settings')
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    sys.exit(main())
