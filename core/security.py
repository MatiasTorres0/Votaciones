from functools import wraps
from hashlib import sha256
import re

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.http import HttpResponse
from django.utils.text import slugify
from django.views.decorators.cache import never_cache

MAX_REQUEST_BYTES = 101 * 1024 * 1024
LOGIN_LIMIT = 15
LOGIN_WINDOW_SECONDS = 300
ESPECTADOR_LIMIT = 30
ESPECTADOR_PREFIX = 'twitch_'
TWITCH_NAME = re.compile(r'[A-Za-z0-9_]{3,25}')


class LimitRequestBodyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        size = request.META.get('CONTENT_LENGTH', '')
        if size and size.isascii() and size.isdecimal() and (len(size) > 12 or int(size) > MAX_REQUEST_BYTES):
            return HttpResponse('El archivo supera el tamaño permitido.', status=413)
        return self.get_response(request)


def staff_required(view):
    @never_cache
    @login_required
    @wraps(view)
    def protected(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return protected


class LoginRateLimit:
    def clean(self):
        if not self.cleaned_data.get('username') or not self.cleaned_data.get('password'):
            return super().clean()

        address = self.request.META.get('REMOTE_ADDR', 'unknown')
        username = self.cleaned_data['username'].casefold()
        identifier = sha256(f'{address}:{username}'.encode()).hexdigest()
        key = f'votaciones:login:{identifier}'
        if cache.add(key, 1, LOGIN_WINDOW_SECONDS):
            attempts = 1
        else:
            try:
                attempts = cache.incr(key)
            except ValueError:
                cache.add(key, 1, LOGIN_WINDOW_SECONDS)
                attempts = 1
        if attempts > LOGIN_LIMIT:
            raise ValidationError('Demasiados intentos de acceso. Vuelve a intentarlo en unos minutos.')
        return super().clean()


class PortalAuthenticationForm(LoginRateLimit, AuthenticationForm):
    pass


class StaffAuthenticationForm(LoginRateLimit, AdminAuthenticationForm):
    pass


class EspectadorLoginForm(forms.Form):
    twitch = forms.CharField(
        label='Usuario de Twitch',
        max_length=25,
        widget=forms.TextInput(attrs={
            'autocomplete': 'username',
            'autocapitalize': 'none',
            'spellcheck': 'false',
            'placeholder': 'tu_usuario',
        }),
        help_text='Sin @. Solo letras, números y guiones bajos (3 a 25 caracteres).',
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    def clean_twitch(self):
        nombre = self.cleaned_data['twitch'].strip().lstrip('@')
        if not TWITCH_NAME.fullmatch(nombre):
            raise ValidationError('Escribe un usuario de Twitch válido: entre 3 y 25 letras, números o guiones bajos.')

        address = self.request.META.get('REMOTE_ADDR', 'unknown')
        identifier = sha256(f'{address}:espectador'.encode()).hexdigest()
        key = f'votaciones:espectador:{identifier}'
        if cache.add(key, 1, LOGIN_WINDOW_SECONDS):
            intentos = 1
        else:
            try:
                intentos = cache.incr(key)
            except ValueError:
                cache.add(key, 1, LOGIN_WINDOW_SECONDS)
                intentos = 1
        if intentos > ESPECTADOR_LIMIT:
            raise ValidationError('Demasiados accesos desde esta conexión. Espera unos minutos e inténtalo de nuevo.')
        return nombre


def usuario_espectador(nombre):
    """Devuelve la cuenta de espectador asociada al nombre de Twitch, sin contraseña utilizable."""
    Usuario = get_user_model()
    slug = slugify(nombre).replace('-', '_').lower()
    if not slug:
        raise ValidationError('Escribe un usuario de Twitch válido.')
    username = f'{ESPECTADOR_PREFIX}{slug}'[:150]
    try:
        usuario, creado = Usuario.objects.get_or_create(
            username=username, defaults={'first_name': nombre[:150]},
        )
    except IntegrityError:
        usuario = Usuario.objects.get(username=username)
        creado = False

    if not creado and (usuario.is_staff or usuario.has_usable_password()):
        raise ValidationError(
            'Ese nombre está reservado por una cuenta con contraseña. '
            'Si participas como streamer, entra desde "Login Streamer".'
        )
    if creado:
        usuario.set_unusable_password()
        usuario.save(update_fields=['password'])
    return usuario
