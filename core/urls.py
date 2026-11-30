from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import gestion, views
from .security import PortalAuthenticationForm

router = DefaultRouter()
router.register('pregunta', views.PreguntaViewSet)
router.register('opcion', views.OpcionViewSet)

urlpatterns = [
    path('', views.inicio, name='portada'),
    path('inicio', views.inicio, name='inicio'),
    path('home', views.home, name='home'),
    path('mantenimiento/', views.mantenimiento, name='mantenimiento'),
    path('accounts/login/', LoginView.as_view(authentication_form=PortalAuthenticationForm), name='login'),
    path('accounts/logout/', LogoutView.as_view(), name='accounts_logout'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('votaciones/<int:pregunta_id>/<int:opcion_id>/', views.votaciones, name='votaciones'),
    path('media/archivo/<int:media_id>/', views.archivo_media, name='archivo_media'),
    path('lista_encuestas/', views.lista_encuestas, name='lista_encuestas'),
    path('crear_encuesta/', views.crear_encuesta, name='crear_encuesta'),
    path('editar_encuesta/<int:encuesta_id>/', views.editar_encuesta, name='editar_encuesta'),
    path('eliminar_encuesta/<int:encuesta_id>/', views.eliminar_encuesta, name='eliminar_encuesta'),
    path('lista_preguntas/<int:encuesta_id>/', gestion.lista_preguntas, name='lista_preguntas'),
    path('encuestas/<int:encuesta_id>/importar/', gestion.importar_preguntas, name='importar_preguntas'),
    path('crear_pregunta/<int:encuesta_id>/', views.crear_pregunta, name='crear_pregunta'),
    path('editar_pregunta/<int:pregunta_id>/', views.editar_pregunta, name='editar_pregunta'),
    path('eliminar_pregunta/<int:pregunta_id>/', views.eliminar_pregunta, name='eliminar_pregunta'),
    path('lista_opciones/<int:pregunta_id>/', views.lista_opciones, name='lista_opciones'),
    path('crear_opcion/<int:pregunta_id>/', views.crear_opcion, name='crear_opcion'),
    path('editar_opcion/<int:opcion_id>/', views.editar_opcion, name='editar_opcion'),
    path('opciones/<int:opcion_id>/multimedia/', views.multimedia_opcion, name='multimedia_opcion'),
    path('eliminar_opcion/<int:opcion_id>/', views.eliminar_opcion, name='eliminar_opcion'),
    path('lista_medias/<int:pregunta_id>/', views.lista_medias, name='lista_medias'),
    path('crear_media/<int:pregunta_id>/', views.crear_media, name='crear_media'),
    path('eliminar_media/<int:media_id>/', views.eliminar_media, name='eliminar_media'),
    path('resultados/<int:encuesta_id>/', views.resultados, name='resultados'),
    path('descargar_resultados/<int:encuesta_id>/', views.descargar_resultados, name='descargar_resultados'),
    path('comparar_resultados/', views.comparar_resultados, name='comparar_resultados'),
    path('error_404/', views.error_404, name='error_404'),
    path('api/', include(router.urls)),
]
