from difflib import SequenceMatcher
from math import isfinite
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from django.core.exceptions import ValidationError
from django.db.models import Count, F
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .models import Formulario

MAX_XLSX_BYTES = 5 * 1024 * 1024
MAX_XLSX_EXPANDED = 30 * 1024 * 1024
MAX_ROWS = 2000


def resultados_encuesta(encuesta):
    grupos = []
    preguntas = encuesta.preguntas.order_by('pk').prefetch_related('opciones')
    conteos = {
        (fila['pregunta_id'], fila['opcion_id']): fila['votos']
        for fila in Formulario.objects.filter(
            pregunta__encuesta=encuesta, opcion__pregunta_id=F('pregunta_id')
        ).order_by().values('pregunta_id', 'opcion_id').annotate(votos=Count('pk'))
    }
    for pregunta in preguntas:
        opciones = sorted(pregunta.opciones.all(), key=lambda opcion: opcion.pk)
        total = sum(conteos.get((pregunta.pk, opcion.pk), 0) for opcion in opciones)
        resultados = [
            {
                'opcion': opcion,
                'votos': conteos.get((pregunta.pk, opcion.pk), 0),
                'porcentaje': round(conteos.get((pregunta.pk, opcion.pk), 0) * 100 / total, 2) if total else 0,
            }
            for opcion in opciones
        ]
        grupos.append({'pregunta': pregunta, 'resultados': resultados, 'total_votos': total})
    return grupos


def leer_resultados(archivo):
    if Path(archivo.name).suffix.lower() != '.xlsx' or archivo.size > MAX_XLSX_BYTES:
        raise ValidationError('Selecciona un archivo .xlsx de hasta 5 MB.')

    try:
        with ZipFile(archivo) as paquete:
            partes = paquete.infolist()
            if len(partes) > 200 or sum(parte.file_size for parte in partes) > MAX_XLSX_EXPANDED:
                raise ValidationError('El archivo contiene demasiados datos.')
        archivo.seek(0)
        libro = load_workbook(archivo, read_only=True, keep_links=False)
        try:
            return _leer_hoja(libro.worksheets[0])
        finally:
            libro.close()
    except (BadZipFile, DefusedXmlException, InvalidFileException, IndexError, KeyError,
            ValueError, OSError, SyntaxError, OverflowError, NotImplementedError) as error:
        raise ValidationError('No se pudo leer un archivo Excel válido.') from error


def _leer_hoja(hoja):
    filas = hoja.iter_rows(min_row=1, min_col=1, max_col=20, max_row=MAX_ROWS + 2)
    encabezados = [str(celda.value or '').strip() for celda in next(filas, ())]
    col_votos = 'Votos Totales' if 'Votos Totales' in encabezados else 'Votos'
    requeridos = ('Pregunta', 'Opción', col_votos, 'Porcentaje')
    if any(encabezados.count(columna) != 1 for columna in requeridos):
        raise ValidationError('El Excel debe incluir Pregunta, Opción, Votos o Votos Totales, y Porcentaje.')

    indices = [encabezados.index(columna) for columna in requeridos]
    datos = []
    for numero_fila, fila in enumerate(filas, start=2):
        pregunta, opcion, votos, porcentaje = [fila[indice] for indice in indices]
        if all(celda.value is None for celda in (pregunta, opcion, votos, porcentaje)):
            continue
        if numero_fila > MAX_ROWS + 1:
            raise ValidationError(f'El archivo puede tener hasta {MAX_ROWS} filas de datos.')
        try:
            if pregunta.data_type != 's' or opcion.data_type != 's':
                raise ValueError
            titulo, alternativa = pregunta.value.strip(), opcion.value.strip()
            if not titulo or not alternativa or len(titulo) > 2000 or len(alternativa) > 200:
                raise ValueError
            cantidad = float(votos.value)
            valor = porcentaje.value
            proporcion = float(str(valor).rstrip('%').strip().replace(',', '.'))
            if isinstance(valor, (float, int)) and '%' in porcentaje.number_format:
                proporcion *= 100
            if not cantidad.is_integer() or not 0 <= cantidad <= 1_000_000_000:
                raise ValueError
            if not isfinite(proporcion) or not 0 <= proporcion <= 100:
                raise ValueError
        except (TypeError, ValueError, AttributeError, OverflowError) as error:
            raise ValidationError(f'La fila {numero_fila} contiene un valor inválido.') from error
        datos.append((titulo, alternativa, int(cantidad), proporcion))
    if not datos:
        raise ValidationError('El archivo no contiene filas de resultados.')
    return datos


def _buscar(texto, elementos, umbral):
    texto = texto.casefold()
    exactos = [elemento for nombre, elemento in elementos if nombre == texto]
    if exactos:
        return exactos[0] if len(exactos) == 1 else None

    coincidencias = sorted(
        ((SequenceMatcher(None, texto, nombre).ratio(), indice, elemento)
         for indice, (nombre, elemento) in enumerate(elementos)),
        reverse=True,
    )
    if not coincidencias or coincidencias[0][0] < umbral:
        return None
    if len(coincidencias) > 1 and coincidencias[0][0] - coincidencias[1][0] < 0.03:
        return None
    return coincidencias[0][2]


def comparar(encuesta, datos):
    grupos = resultados_encuesta(encuesta)
    preguntas = [(str(grupo['pregunta']).strip().casefold(), grupo) for grupo in grupos]
    opciones = {
        grupo['pregunta'].pk: [(str(fila['opcion']).strip().casefold(), fila) for fila in grupo['resultados']]
        for grupo in grupos
    }
    comparacion = {}
    usadas = set()
    omitidas = 0

    for titulo, alternativa, votos_antes, porcentaje_antes in datos:
        grupo = _buscar(titulo, preguntas, 0.7)
        if not grupo:
            omitidas += 1
            continue
        pregunta = grupo['pregunta']
        fila = _buscar(alternativa, opciones[pregunta.pk], 0.75)
        if not fila or fila['opcion'].pk in usadas:
            omitidas += 1
            continue
        usadas.add(fila['opcion'].pk)
        grupo_visible = comparacion.setdefault(pregunta.pk, {'titulo': str(pregunta), 'opciones': []})
        grupo_visible['opciones'].append({
            'opcion': fila['opcion'],
            'original': alternativa,
            'votos_antes': votos_antes,
            'votos': fila['votos'],
            'diferencia': fila['votos'] - votos_antes,
            'porcentaje_antes': porcentaje_antes,
            'porcentaje': fila['porcentaje'],
            'diferencia_pp': round(fila['porcentaje'] - porcentaje_antes, 2),
        })
    return list(comparacion.values()), omitidas
