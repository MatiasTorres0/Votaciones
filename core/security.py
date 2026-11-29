from functools import wraps
from hashlib import sha256

from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.views.decorators.cache import never_cache

MAX_REQUEST_BYTES = 101 * 1024 * 1024
LOGIN_LIMIT = 15
LOGIN_WINDOW_SECONDS = 300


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
