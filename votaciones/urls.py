from django.contrib import admin
from django.urls import include, path

from core.security import StaffAuthenticationForm

admin.site.site_header = 'Administración de Votaciones 2026'
admin.site.site_title = 'Votaciones 2026'
admin.site.login_form = StaffAuthenticationForm

urlpatterns = [
    path('admin/', admin.site.urls),
    path('competencia/', include('competencia_arcade.urls')),
    path('', include('core.urls')),
]

handler403 = 'core.views.error_403'
handler404 = 'core.views.error_404'
handler500 = 'core.views.error_500'
