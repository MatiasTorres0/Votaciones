import re
import warnings
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from django.core.exceptions import ValidationError

MAX_MEDIA_BYTES = 100 * 1024 * 1024
IMAGE_FORMATS = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.gif': 'GIF', '.webp': 'WEBP'}
VIDEO_TYPES = {
    '.mp4': 'video/mp4', '.webm': 'video/webm', '.mov': 'video/quicktime',
    '.avi': 'video/x-msvideo', '.mkv': 'video/x-matroska',
}


def youtube_video_id(url):
    if not url:
        return None
    try:
        parsed = urlsplit(url.strip())
        if parsed.scheme not in ('http', 'https') or parsed.username is not None or parsed.port is not None:
            return None
    except ValueError:
        return None
    parts = parsed.path.strip('/').split('/')
    host = parsed.hostname
    video_id = None
    if host == 'youtu.be' and len(parts) == 1:
        video_id = parts[0]
    elif host in {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'}:
        if parts == ['watch']:
            values = parse_qs(parsed.query).get('v', [])
            video_id = values[0] if len(values) == 1 else None
        elif len(parts) == 2 and parts[0] in {'embed', 'shorts', 'live', 'v'}:
            video_id = parts[1]
    elif host in {'youtube-nocookie.com', 'www.youtube-nocookie.com'}:
        if len(parts) == 2 and parts[0] == 'embed':
            video_id = parts[1]
    if video_id and re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        return video_id
    return None


def media_content_type(name):
    suffix = Path(name).suffix.lower()
    if suffix in IMAGE_FORMATS:
        return f'image/{IMAGE_FORMATS[suffix].lower()}'
    return VIDEO_TYPES.get(suffix)


def media_byte_range(header, filesize):
    match = re.fullmatch(r'bytes=([0-9]{0,20})-([0-9]{0,20})', header)
    if not match or filesize <= 0:
        return None
    first, last = match.groups()
    if not first:
        suffix = int(last or 0)
        return (max(0, filesize - suffix), filesize - 1) if suffix else None
    start = int(first)
    end = min(int(last), filesize - 1) if last else filesize - 1
    return (start, end) if start <= end else None


def media_chunks(file, remaining):
    while remaining > 0:
        chunk = file.read(min(64 * 1024, remaining))
        if not chunk:
            break
        remaining -= len(chunk)
        yield chunk


def validate_media_file(file):
    suffix = Path(file.name).suffix.lower()
    if suffix not in IMAGE_FORMATS and suffix not in VIDEO_TYPES:
        raise ValidationError('Usa JPG, PNG, GIF, WebP, MP4, WebM, MOV, AVI o MKV.')
    if not 0 < file.size <= MAX_MEDIA_BYTES:
        raise ValidationError('El archivo debe tener contenido y pesar hasta 100 MB.')

    try:
        if suffix in IMAGE_FORMATS:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(file, formats=[IMAGE_FORMATS[suffix]]) as image:
                    image.verify()
            return

        header = file.read(32)
        if suffix in {'.mp4', '.mov'}:
            valid = header[4:8] in {b'ftyp', b'moov', b'mdat', b'wide'}
        elif suffix == '.avi':
            valid = header[:4] == b'RIFF' and header[8:12] == b'AVI '
        else:
            valid = header.startswith(b'\x1a\x45\xdf\xa3')
        if not valid:
            raise ValidationError('El contenido del video no coincide con el formato indicado.')
    except (OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValidationError('No se pudo leer la imagen.') from error
    finally:
        file.seek(0)
