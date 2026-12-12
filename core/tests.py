import io
from datetime import timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from PIL import Image

from .gestion import url_editor
from .models import Encuesta, Formulario, Media, Opcion, Pregunta
from .security import LOGIN_LIMIT

User = get_user_model()


class Flujos2026(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user(username='organizacion', is_staff=True)
        cls.votante = User.objects.create_user(username='Finalista', password='cuenta-de-prueba-2026')
        cls.encuesta = Encuesta.objects.create(titulo='Premios de prueba 2026')
        cls.pregunta = Pregunta.objects.create(encuesta=cls.encuesta, pregunta='Mejor clip')
        cls.opcion = Opcion.objects.create(pregunta=cls.pregunta, opcion='Clip Uno')
        cls.alternativa = Opcion.objects.create(pregunta=cls.pregunta, opcion='Clip Dos')
        cls.otra_pregunta = Pregunta.objects.create(encuesta=cls.encuesta, pregunta='Mejor estreno')
        cls.otra_opcion = Opcion.objects.create(pregunta=cls.otra_pregunta, opcion='Estreno Uno')

    def setUp(self):
        cache.clear()

    def votar(self, pregunta=None, opcion=None):
        return reverse('votaciones', args=[(pregunta or self.pregunta).pk, (opcion or self.opcion).pk])

    def test_portada_publica_y_voto_requiere_cuenta(self):
        self.assertContains(self.client.get(reverse('portada')), 'Mejor clip')
        self.assertRedirects(
            self.client.get(self.votar()), f"{reverse('login')}?next={self.votar()}",
        )
        self.assertEqual(self.client.post(reverse('inicio'), {'nombre_twitch': 'Finalista'}).status_code, 405)
        self.assertEqual(Formulario.objects.count(), 0)

    def test_portada_usa_carrusel_y_revelado_progresivo(self):
        respuesta = self.client.get(reverse('portada'))
        self.assertContains(respuesta, 'data-carousel')
        self.assertContains(respuesta, 'data-carousel-slide', count=3)
        self.assertContains(respuesta, 'carousel-2026.js')
        self.assertContains(respuesta, 'data-carousel-progress')
        self.assertContains(respuesta, 'data-reveal')

    def test_voto_usa_la_ruta_y_no_cambia_si_se_reenvia(self):
        self.client.force_login(self.votante)
        self.assertContains(self.client.get(self.votar()), 'Confirmar voto')
        self.assertEqual(Formulario.objects.count(), 0)
        self.assertRedirects(
            self.client.post(self.votar(), {'pregunta': self.otra_pregunta.pk, 'opcion': self.otra_opcion.pk}),
            f"{reverse('inicio')}#categoria-{self.pregunta.pk}",
        )
        voto = Formulario.objects.get()
        self.assertEqual((voto.pregunta, voto.opcion, voto.votante), (self.pregunta, self.opcion, self.votante))
        self.votante.username = 'NuevoNombre'
        self.votante.save()
        self.client.post(self.votar(opcion=self.alternativa))
        self.assertEqual(Formulario.objects.count(), 1)
        portada = self.client.get(reverse('inicio'))
        self.assertContains(portada, '1 de 2 completadas')
        self.assertContains(portada, f'id="categoria-{self.pregunta.pk}"')
        self.assertContains(portada, 'Tu voto')

    def test_voto_rechaza_combinacion_invalida(self):
        self.client.force_login(self.votante)
        self.assertEqual(self.client.post(self.votar(opcion=self.otra_opcion)).status_code, 404)
        self.assertEqual(Formulario.objects.count(), 0)

    def test_integridad_unica_en_base_de_datos(self):
        datos = {'pregunta': self.pregunta, 'opcion': self.opcion, 'votante': self.votante}
        Formulario.objects.create(**datos)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Formulario.objects.create(**datos)

    def test_voto_legacy_del_mismo_apodo_se_respeta(self):
        Formulario.objects.create(pregunta=self.pregunta, opcion=self.opcion, usuario='finalista')
        self.client.force_login(self.votante)
        self.assertRedirects(
            self.client.post(self.votar(opcion=self.alternativa)), f"{reverse('inicio')}#categoria-{self.pregunta.pk}",
        )
        self.assertEqual(Formulario.objects.count(), 1)

    def test_voto_legacy_inconsistente_no_bloquea_una_opcion_valida(self):
        Formulario.objects.create(pregunta=self.pregunta, opcion=self.otra_opcion, usuario='finalista')
        self.client.force_login(self.votante)
        self.client.post(self.votar())
        self.assertTrue(Formulario.objects.filter(votante=self.votante, opcion=self.opcion).exists())
        self.assertContains(self.client.get(reverse('inicio')), '1 de 2 completadas')

    def test_programacion_aplica_sin_guardar_y_cierre_sin_fecha_de_inicio(self):
        ahora = timezone.now()
        self.client.force_login(self.votante)
        self.encuesta.estado = 'PROGRAMADA'
        self.encuesta.fecha_inicio = ahora + timedelta(hours=1)
        self.encuesta.save()
        portada = self.client.get(reverse('inicio'))
        self.assertNotContains(portada, 'Mejor clip')
        self.assertContains(portada, 'Ver fecha de apertura')
        self.client.post(self.votar())
        self.assertFalse(Formulario.objects.exists())
        Encuesta.objects.filter(pk=self.encuesta.pk).update(fecha_inicio=ahora - timedelta(hours=1))
        self.assertContains(self.client.get(reverse('inicio')), 'Mejor clip')
        Encuesta.objects.filter(pk=self.encuesta.pk).update(
            estado='ACTIVA', fecha_inicio=None, fecha_fin=ahora - timedelta(seconds=1)
        )
        self.client.post(self.votar())
        self.assertFalse(Formulario.objects.exists())
        portada = self.client.get(reverse('inicio'))
        self.assertContains(portada, 'Sin votaciones abiertas')
        self.assertNotContains(portada, 'Ver categorías')

    def test_cierre_manual_con_fecha_de_inicio_futura(self):
        self.encuesta.estado = 'TERMINADA'
        self.encuesta.fecha_inicio = timezone.now() + timedelta(hours=1)
        self.encuesta.save()
        self.assertEqual(self.encuesta.estado_actual, 'TERMINADA')
        self.assertNotContains(self.client.get(reverse('inicio')), self.encuesta.titulo)

    def test_panel_api_y_reportes_privados(self):
        rutas_panel = [
            reverse('lista_encuestas'), reverse('comparar_resultados'),
            reverse('descargar_resultados', args=[self.encuesta.pk]),
        ]
        url_resultados = reverse('resultados', args=[self.encuesta.pk])
        for url in rutas_panel:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.get(url_resultados).status_code, 404)
        api = reverse('pregunta-list')
        self.assertEqual(self.client.get(api).status_code, 403)
        self.client.force_login(self.votante)
        for url in rutas_panel:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(url_resultados).status_code, 404)
        self.assertEqual(self.client.get(api).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(api).status_code, 200)
        self.assertEqual(self.client.post(api, {'pregunta': 'Nueva'}).status_code, 405)

    def test_rutas_del_panel_renderizan_y_filtro_selecciona(self):
        self.client.force_login(self.staff)
        for nombre, args in [
            ('lista_encuestas', []), ('crear_encuesta', []), ('editar_encuesta', [self.encuesta.pk]),
            ('lista_preguntas', [self.encuesta.pk]), ('crear_pregunta', [self.encuesta.pk]),
            ('editar_pregunta', [self.pregunta.pk]), ('importar_preguntas', [self.encuesta.pk]),
            ('crear_opcion', [self.pregunta.pk]), ('editar_opcion', [self.opcion.pk]),
            ('lista_medias', [self.pregunta.pk]), ('crear_media', [self.pregunta.pk]),
            ('resultados', [self.encuesta.pk]), ('comparar_resultados', []),
        ]:
            with self.subTest(nombre=nombre):
                self.assertEqual(self.client.get(reverse(nombre, args=args)).status_code, 200)
        self.assertNotContains(
            self.client.get(reverse('lista_encuestas'), {'estado': 'PROGRAMADA'}), self.encuesta.titulo
        )

    def test_dashboard_admin_ofrece_resumen_y_acciones_directas(self):
        self.client.force_login(self.staff)
        respuesta = self.client.get(reverse('lista_encuestas'))
        self.assertContains(respuesta, 'class="admin-workspace-bar"')
        self.assertContains(respuesta, 'core/css/gestion-dashboard-2026.css')
        self.assertContains(respuesta, 'data-route-progress')
        self.assertContains(respuesta, 'ui-2026.js')
        self.assertContains(respuesta, 'Todo tu premio,')
        self.assertContains(respuesta, 'Accesos rápidos')
        self.assertContains(respuesta, 'class="dashboard-metric')
        self.assertContains(respuesta, reverse('editar_encuesta', args=[self.encuesta.pk]))
        self.assertContains(respuesta, f"{reverse('lista_preguntas', args=[self.encuesta.pk])}?nueva=1#editor-categoria")

    def test_crear_encuesta_y_categoria_con_fechas_validadas(self):
        self.client.force_login(self.staff)
        url = reverse('crear_encuesta')
        datos = {
            'titulo': 'Temporada de prueba', 'estado': 'ACTIVA',
            'fecha_inicio': '2099-01-02T13:00', 'fecha_fin': '2099-01-01T14:00',
            'resultados_visibles': 'on',
        }
        self.assertContains(self.client.post(url, datos), 'El cierre debe ser posterior a la apertura.')
        datos['fecha_fin'] = '2099-01-03T14:00'
        respuesta = self.client.post(url, datos)
        encuesta = Encuesta.objects.get(titulo=datos['titulo'])
        self.assertTrue(encuesta.resultados_visibles)
        self.assertRedirects(respuesta, reverse('lista_preguntas', args=[encuesta.pk]))
        self.assertContains(self.client.get(reverse('editar_encuesta', args=[encuesta.pk])), datos['fecha_inicio'])
        respuesta = self.client.post(reverse('crear_pregunta', args=[encuesta.pk]), {'pregunta': 'Nueva categoría'})
        pregunta = encuesta.preguntas.get()
        self.assertRedirects(respuesta, url_editor(encuesta.pk, pregunta.pk))

    def test_eliminacion_csrf_y_metodo(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.staff)
        url = reverse('eliminar_encuesta', args=[self.encuesta.pk])
        self.assertEqual(resolve(url).url_name, 'eliminar_encuesta')
        self.assertContains(self.client.get(url), 'Confirmar eliminación')
        self.assertTrue(Encuesta.objects.filter(pk=self.encuesta.pk).exists())
        self.assertEqual(self.client.post(url).status_code, 403)
        token = self.client.cookies['csrftoken'].value
        self.assertRedirects(self.client.post(url, {'csrfmiddlewaretoken': token}), reverse('lista_encuestas'))
        self.assertFalse(Encuesta.objects.filter(pk=self.encuesta.pk).exists())

    def test_voto_y_cierre_de_sesion_protegidos_por_csrf(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.votante)
        self.assertEqual(self.client.post(self.votar()).status_code, 403)
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertEqual(self.client.post(reverse('logout')).status_code, 403)

    def test_multimedia_valida_archivo_url_y_categoria(self):
        self.client.force_login(self.staff)
        agregar = reverse('crear_media', args=[self.pregunta.pk])
        respuesta = self.client.post(agregar, {
            'tipo_media': 'YOUTUBE', 'url_youtube': 'https://youtube.com.example.org/watch?v=dQw4w9WgXcQ',
        })
        self.assertContains(respuesta, 'Ingresa un enlace válido a un video de YouTube.')
        self.assertContains(self.client.post(agregar, {
            'tipo_media': 'LOCAL', 'archivo': SimpleUploadedFile('miniatura.png', b'contenido invalido'),
        }), 'No se pudo leer la imagen.')
        respuesta = self.client.post(agregar, {
            'tipo_media': 'YOUTUBE', 'url_youtube': 'https://www.youtube.com/watch?feature=share&v=dQw4w9WgXcQ',
        })
        self.assertEqual(respuesta.status_code, 302)
        pieza = Media.objects.get()
        self.assertEqual(pieza.get_youtube_embed_url(), 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0')
        respuesta = self.client.post(reverse('editar_opcion', args=[self.otra_opcion.pk]), {
            'opcion': 'Otra opción', 'color': '#c0ffee', 'medias': [pieza.pk],
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(self.otra_opcion.medias.exists())

    def test_subida_local_y_acceso_solo_cuando_la_opcion_esta_publicada(self):
        self.client.force_login(self.staff)
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            imagen = io.BytesIO()
            Image.new('RGB', (8, 8), 'purple').save(imagen, format='PNG')
            self.assertEqual(self.client.post(reverse('crear_media', args=[self.pregunta.pk]), {
                'tipo_media': 'LOCAL', 'archivo': SimpleUploadedFile('imagen.png', imagen.getvalue()),
            }).status_code, 302)
            pieza = Media.objects.get()
            self.assertEqual(Client().get(pieza.content_url).status_code, 404)
            self.assertEqual(self.client.post(reverse('editar_opcion', args=[self.opcion.pk]), {
                'opcion': self.opcion.opcion, 'color': '#112233', 'medias': [pieza.pk],
            }).status_code, 302)
            respuesta = Client().get(pieza.content_url)
            self.assertEqual(respuesta.headers['Content-Type'], 'image/png')
            self.assertEqual(b''.join(respuesta.streaming_content), imagen.getvalue())
            respuesta.close()
            Encuesta.objects.filter(pk=self.encuesta.pk).update(estado='TERMINADA')
            self.assertEqual(Client().get(pieza.content_url).status_code, 404)
            self.assertEqual(self.client.get(reverse('eliminar_media', args=[pieza.pk])).status_code, 200)
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.client.post(reverse('eliminar_media', args=[pieza.pk])).status_code, 302)
            self.assertFalse(pieza.archivo.storage.exists(pieza.archivo.name))

    def test_excel_conserva_texto_y_porcentajes_y_permite_comparar(self):
        self.client.force_login(self.staff)
        self.pregunta.pregunta = '=1+2'
        self.pregunta.save()
        Formulario.objects.create(pregunta=self.pregunta, opcion=self.opcion, usuario='legacy')
        url = reverse('descargar_resultados', args=[self.encuesta.pk])
        respuesta = self.client.get(url)
        contenido = b''.join(respuesta.streaming_content)
        hoja = load_workbook(io.BytesIO(contenido)).active
        self.assertEqual((hoja['A2'].value, hoja['A2'].data_type), ('=1+2', 's'))
        self.assertEqual((hoja['C2'].value, hoja['D2'].value), (1, 1))
        comparacion = self.client.post(reverse('comparar_resultados'), {
            'encuesta': self.encuesta.pk, 'archivo': SimpleUploadedFile('resultados.xlsx', contenido),
        })
        self.assertContains(comparacion, 'Clip Uno')
        self.assertContains(comparacion, '100%')
        self.assertNotContains(comparacion, 'Se omitieron')

    def test_video_admite_reproduccion_por_rangos(self):
        self.client.force_login(self.staff)
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            video = b'1234ftyp' + bytes(range(30))
            pieza = Media.objects.create(
                pregunta=self.pregunta, archivo=SimpleUploadedFile('video.mp4', video),
            )
            self.opcion.medias.add(pieza)
            respuesta = Client().get(pieza.content_url, headers={'Range': 'bytes=8-12'})
            self.assertEqual(respuesta.status_code, 206)
            self.assertEqual(respuesta.headers['Content-Range'], f'bytes 8-12/{len(video)}')
            self.assertEqual(b''.join(respuesta.streaming_content), video[8:13])
            respuesta.close()
            respuesta = Client().get(pieza.content_url, headers={'Range': 'bytes=-3'})
            self.assertEqual(b''.join(respuesta.streaming_content), video[-3:])
            respuesta.close()
            respuesta = Client().get(pieza.content_url, headers={'Range': 'bytes=1000-'})
            self.assertEqual(respuesta.status_code, 416)

    def test_excel_invalido_devuelve_mensaje(self):
        self.client.force_login(self.staff)
        url = reverse('comparar_resultados')
        respuesta = self.client.post(url, {
            'encuesta': self.encuesta.pk, 'archivo': SimpleUploadedFile('invalido.xlsx', b'no es xlsx'),
        })
        self.assertContains(respuesta, 'No se pudo leer un archivo Excel válido.')
        libro = Workbook()
        libro.active.append(['Pregunta', 'Opción', 'Votos', 'Porcentaje'])
        libro.active.append(['Mejor clip', 'Clip Uno', 0, 'nan'])
        salida = io.BytesIO()
        libro.save(salida)
        respuesta = self.client.post(url, {
            'encuesta': self.encuesta.pk, 'archivo': SimpleUploadedFile('invalido.xlsx', salida.getvalue()),
        })
        self.assertContains(respuesta, 'La fila 2 contiene un valor inválido.')

    def test_login_limitado_y_cabeceras(self):
        url = f"{reverse('login')}?tipo=streamer"
        for _ in range(LOGIN_LIMIT):
            self.client.post(url, {'tipo': 'streamer', 'username': self.votante.username, 'password': 'incorrecta'})
        self.assertContains(self.client.post(url, {
            'tipo': 'streamer', 'username': self.votante.username, 'password': 'cuenta-de-prueba-2026',
        }), 'Demasiados intentos de acceso.')
        respuesta = self.client.get(reverse('portada'))
        self.assertIn("script-src 'self'", respuesta.headers['Content-Security-Policy'])
        self.assertEqual(respuesta.headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(respuesta.headers['X-Frame-Options'], 'DENY')


class BarraDeAccesoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user(username='organizacion', is_staff=True)
        cls.votante = User.objects.create_user(username='Finalista', password='cuenta-de-prueba-2026')

    def test_visitante_llega_al_calendario_tras_ingresar(self):
        respuesta = self.client.get(reverse('portada'))
        self.assertContains(respuesta, 'class="layout nav-bar"')
        self.assertContains(respuesta, f'{reverse("login")}?tipo=espectador&amp;next={reverse("regalo")}')
        self.assertContains(respuesta, '>Votaciones<')
        self.assertContains(respuesta, '>Login<')
        self.assertContains(respuesta, '>Login Twitch<')
        self.assertNotContains(respuesta, '>Resultados<')
        self.assertNotContains(respuesta, 'gift-button')

    def test_menu_movil_tiene_controles_accesibles(self):
        respuesta = self.client.get(reverse('portada'))
        self.assertContains(respuesta, 'aria-controls="nav-movil"')
        self.assertContains(respuesta, 'aria-expanded="false"')
        self.assertContains(respuesta, 'id="nav-movil"')
        self.assertContains(respuesta, "nav-2026.js")

    def test_cuenta_autenticada_abre_el_calendario_directo(self):
        self.client.force_login(self.votante)
        respuesta = self.client.get(reverse('portada'))
        self.assertContains(respuesta, f'href="{reverse("regalo")}"')
        self.assertContains(respuesta, '>Cerrar sesión<')
        self.assertNotContains(respuesta, f'?next={reverse("regalo")}')

    def test_gestion_solo_aparece_para_staff(self):
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse('portada')), reverse('lista_encuestas'))
        self.client.force_login(self.votante)
        self.assertNotContains(self.client.get(reverse('portada')), reverse('lista_encuestas'))

    def test_desplegable_de_acceso_ofrece_login_completo_y_twitch(self):
        respuesta = self.client.get(reverse('login'))
        self.assertContains(respuesta, 'data-dropdown-trigger')
        self.assertContains(respuesta, 'aria-controls="access-options"')
        self.assertContains(respuesta, 'id="access-options"')
        self.assertContains(respuesta, '>Login<')
        self.assertContains(respuesta, '>Login Twitch<')
        self.assertNotContains(respuesta, '>Login Streamer<')
        self.assertNotContains(respuesta, '>Login Espectadores<')
        self.assertNotContains(respuesta, '>Login Admin<')
        self.assertNotContains(respuesta, 'Acceso administrador')
        self.assertNotContains(respuesta, f'href="{reverse("admin:index")}"')
        self.assertContains(respuesta, 'dropdown-2026.js')

    def test_login_sin_tipo_abre_el_acceso_completo(self):
        respuesta = self.client.get(reverse('login'))
        self.assertContains(respuesta, '<h1>Login</h1>')
        self.assertContains(respuesta, 'name="username"')
        self.assertContains(respuesta, 'name="password"')
        self.assertNotContains(respuesta, 'name="twitch"')

    def test_cada_tipo_muestra_solo_sus_campos(self):
        espectador = self.client.get(f"{reverse('login')}?tipo=espectador")
        self.assertContains(espectador, 'name="twitch"')
        self.assertNotContains(espectador, 'name="password"')
        self.assertNotContains(espectador, 'name="username"')

        streamer = self.client.get(f"{reverse('login')}?tipo=streamer")
        self.assertContains(streamer, 'name="username"')
        self.assertContains(streamer, 'name="password"')
        self.assertNotContains(streamer, 'name="twitch"')

    def test_espectador_entra_solo_con_su_usuario_de_twitch(self):
        respuesta = self.client.post(f"{reverse('login')}?tipo=espectador", {
            'tipo': 'espectador', 'twitch': 'Viewer_2026', 'next': reverse('regalo'),
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta.url, reverse('regalo'))
        usuario = User.objects.get(username='twitch_viewer_2026')
        self.assertFalse(usuario.has_usable_password())
        self.assertFalse(usuario.is_staff)
        self.assertEqual(usuario.first_name, 'Viewer_2026')
        self.assertEqual(int(self.client.session['_auth_user_id']), usuario.pk)

        respuesta = self.client.post(f"{reverse('login')}?tipo=espectador", {
            'tipo': 'espectador', 'twitch': 'viewer_2026',
        })
        self.assertEqual(User.objects.filter(username='twitch_viewer_2026').count(), 1)
        self.assertEqual(respuesta.status_code, 302)

    def test_espectador_no_toma_cuentas_con_contrasena(self):
        User.objects.create_user(username='twitch_reservado', password='clave-de-prueba-2026')
        respuesta = self.client.post(f"{reverse('login')}?tipo=espectador", {
            'tipo': 'espectador', 'twitch': 'reservado',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'reservado por una cuenta con contraseña')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_espectador_rechaza_nombres_invalidos(self):
        respuesta = self.client.post(f"{reverse('login')}?tipo=espectador", {
            'tipo': 'espectador', 'twitch': 'nombre con espacios',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Escribe un usuario de Twitch válido')
        self.assertFalse(User.objects.filter(username__startswith='twitch_').exists())

    def test_resultados_aparece_al_publicarlo(self):
        encuesta = Encuesta.objects.create(titulo='Resultados publicados')
        url = reverse('resultados', args=[encuesta.pk])
        self.assertNotContains(self.client.get(reverse('portada')), url)
        self.assertEqual(self.client.get(url).status_code, 404)

        encuesta.resultados_visibles = True
        encuesta.save(update_fields=['resultados_visibles'])

        self.assertContains(self.client.get(reverse('portada')), f'href="{url}"')
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, encuesta.titulo)

    def test_staff_puede_previsualizar_resultados_sin_publicarlos(self):
        encuesta = Encuesta.objects.create(titulo='Resultados privados')
        self.client.force_login(self.staff)
        respuesta = self.client.get(reverse('resultados', args=[encuesta.pk]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, encuesta.titulo)

    def test_streamer_entra_con_usuario_y_contrasena(self):
        respuesta = self.client.post(f"{reverse('login')}?tipo=streamer", {
            'tipo': 'streamer', 'username': 'Finalista', 'password': 'cuenta-de-prueba-2026',
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta.url, reverse('inicio'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.votante.pk)

        self.client.logout()
        respuesta = self.client.post(f"{reverse('login')}?tipo=streamer", {
            'tipo': 'streamer', 'username': 'Finalista', 'password': 'incorrecta',
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_sigue_disponible_solo_por_su_ruta(self):
        respuesta = self.client.get(reverse('admin:index'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/admin/login/', respuesta.url)

    def test_footer_incluye_navegacion_y_derechos(self):
        respuesta = self.client.get(reverse('portada'))
        self.assertContains(respuesta, 'class="layout footer-grid"')
        self.assertContains(respuesta, 'id="footer-explorar"')
        self.assertContains(respuesta, 'id="footer-cuenta"')
        self.assertContains(respuesta, 'id="footer-comunidad"')
        self.assertContains(respuesta, 'Todos los derechos reservados.')
        self.assertContains(respuesta, 'href="#contenido"')
        self.assertContains(respuesta, 'Canales oficiales próximamente.')
