"""Calendario fijo de 13 juegos; cada desbloqueo ocurre a medianoche local de cada participante."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from django.utils import timezone
from .catalogo import JUEGOS

ZONA = ZoneInfo("America/Santiago")
ORDEN = (
    "snake", "memoria", "reflejos", "luces", "salto", "topo",
    "tres-en-raya", "puzzle", "bloques", "pong", "mahjong", "simon", "ultima-puerta",
)
assert len(ORDEN) == 13 and set(ORDEN) == set(JUEGOS)


def zona_valida(nombre):
    """Devuelve la zona IANA o None si el nombre no es válido."""
    if not isinstance(nombre, str) or not nombre or len(nombre) > 64:
        return None
    try:
        return ZoneInfo(nombre)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def zona_de(inscripcion=None):
    """Zona del participante, con Chile continental como respaldo."""
    if inscripcion is not None:
        return zona_valida(inscripcion.zona_horaria) or ZONA
    return ZONA


def fecha_chile(instante=None):
    return (instante if instante is not None else timezone.now()).astimezone(ZONA).date()


def fecha_local(zona, instante=None):
    return (instante if instante is not None else timezone.now()).astimezone(zona).date()


def fecha_del_juego(inicio, numero):
    if not 1 <= numero <= len(ORDEN):
        raise ValueError("Día fuera del calendario.")
    return inicio + timedelta(days=numero - 1)


def medianoche_local(fecha, zona):
    """Instante UTC en que empieza la fecha en la zona indicada (maneja cambios de horario)."""
    return datetime.combine(fecha, time.min, tzinfo=zona)
