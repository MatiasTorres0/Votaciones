from django.urls import path
from . import views
app_name = "competencia_arcade"
urlpatterns = [
    path("<slug:slug>/", views.acceso, name="acceso"),
    path("<slug:slug>/zona-horaria/", views.zona_horaria, name="zona_horaria"),
    path("intentos/<uuid:attempt_id>/empezar/", views.empezar, name="empezar"),
    path("intentos/<uuid:attempt_id>/resultado/", views.resultado, name="resultado"),
    path("<slug:slug>/adviento/<int:dia>/empezar/", views.empezar_dia, name="empezar_dia"),
    path("<slug:slug>/premiacion/", views.premiacion, name="premiacion"),
]
