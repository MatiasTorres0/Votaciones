from dataclasses import dataclass, field
from unicodedata import normalize

from django.core.exceptions import ValidationError

from .models import Opcion

MAX_BYTES = 128 * 1024
MAX_PREGUNTAS = 200
MAX_OPCIONES = 50
MAX_OPCIONES_TOTAL = 1500
MAX_TITULO = 500
MAX_OPCION = Opcion._meta.get_field('opcion').max_length


@dataclass
class PreguntaImportada:
    linea: int
    texto: str
    opciones: list[str] = field(default_factory=list)


def clave_texto(texto):
    return ' '.join(normalize('NFKC', texto).casefold().split())


def normalizar_texto(texto):
    return texto.replace('\r\n', '\n').replace('\r', '\n').removeprefix('\ufeff')


def leer_txt(archivo):
    if archivo.size > MAX_BYTES:
        raise ValidationError('El archivo debe pesar hasta 128 KB.')
    datos = archivo.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise ValidationError('El archivo debe pesar hasta 128 KB.')
    try:
        codificacion = 'utf-16' if datos.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
        return normalizar_texto(datos.decode(codificacion))
    except UnicodeDecodeError as error:
        raise ValidationError('Guarda el TXT en UTF-8 o en UTF-16 con marca de codificación.') from error


def interpretar_preguntas(texto):
    if len(texto.encode('utf-8')) > MAX_BYTES:
        raise ValidationError('El contenido debe pesar hasta 128 KB.')
    if any(ord(caracter) < 32 and caracter not in '\n\t' for caracter in texto):
        raise ValidationError('El contenido tiene caracteres de control. Usa un archivo de texto plano.')

    preguntas = []
    titulos = set()
    opciones = set()
    actual = None
    total_opciones = 0

    for numero, linea in enumerate(texto.split('\n'), start=1):
        linea = linea.strip()
        if not linea:
            continue
        if linea in ('-', '•') or linea.startswith(('- ', '-\t', '• ', '•\t')):
            if actual is None:
                raise ValidationError(f'Línea {numero}. Escribe una pregunta antes de sus opciones.')
            opcion = linea[1:].strip()
            if not opcion or len(opcion) > MAX_OPCION:
                raise ValidationError(f'Línea {numero}. Escribe una opción de hasta {MAX_OPCION} caracteres.')
            clave = clave_texto(opcion)
            if clave in opciones:
                raise ValidationError(f'Línea {numero}. Esa opción ya existe dentro de esta pregunta.')
            if len(opciones) >= MAX_OPCIONES or total_opciones >= MAX_OPCIONES_TOTAL:
                raise ValidationError(
                    f'Línea {numero}. El límite es {MAX_OPCIONES} opciones por pregunta y '
                    f'{MAX_OPCIONES_TOTAL} en todo el archivo.'
                )
            actual.opciones.append(opcion)
            opciones.add(clave)
            total_opciones += 1
            continue

        if actual and len(actual.opciones) < 2:
            raise ValidationError(f'Línea {actual.linea}. Cada pregunta necesita al menos dos opciones con guion.')
        if linea.casefold().startswith('pregunta:'):
            linea = linea.partition(':')[2].strip()
        if not linea or len(linea) > MAX_TITULO:
            raise ValidationError(f'Línea {numero}. Escribe una pregunta de hasta {MAX_TITULO} caracteres.')
        clave = clave_texto(linea)
        if clave in titulos:
            raise ValidationError(f'Línea {numero}. Esa pregunta aparece más de una vez en el TXT.')
        if len(preguntas) >= MAX_PREGUNTAS:
            raise ValidationError(f'El archivo puede tener hasta {MAX_PREGUNTAS} preguntas.')
        actual = PreguntaImportada(numero, linea)
        preguntas.append(actual)
        titulos.add(clave)
        opciones = set()

    if not preguntas:
        raise ValidationError('Agrega al menos una pregunta con sus opciones.')
    if len(actual.opciones) < 2:
        raise ValidationError(f'Línea {actual.linea}. Cada pregunta necesita al menos dos opciones con guion.')
    return preguntas


def validar_preguntas_nuevas(encuesta, preguntas):
    titulos = {
        clave_texto(texto)
        for texto in encuesta.preguntas.exclude(pregunta__isnull=True).values_list('pregunta', flat=True)
    }
    for pregunta in preguntas:
        if clave_texto(pregunta.texto) in titulos:
            raise ValidationError(f'Línea {pregunta.linea}. La pregunta ya está en esta encuesta.')
