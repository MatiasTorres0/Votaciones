import io
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .gestion import url_editor
from .models import Encuesta, Formulario, Media, Opcion

TXT = (
    '¿Quién merece el premio del público?\n- Estudio Bronce\n- Canal Aurora\n\n'
    '¿Cuál fue el mejor estreno?\n- El regreso del equipo\n- Festival de la comunidad\n'
)


class GestionEncuestasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model()
        cls.staff = usuarios.objects.create_user(username='equipo', is_staff=True)
        cls.visitante = usuarios.objects.create_user(username='votante')
        cls.encuesta = Encuesta.objects.create(titulo='Premios de prueba')
        cls.otra_encuesta = Encuesta.objects.create(titulo='Otra edición')
        cls.pregunta = cls.encuesta.preguntas.create(pregunta='Categoría inicial')
        cls.opcion = cls.pregunta.opciones.create(opcion='Opción inicial')
        cls.otra_pregunta = cls.encuesta.preguntas.create(pregunta='Categoría secundaria')
        cls.otra_opcion = cls.otra_pregunta.opciones.create(opcion='Esta opción se edita por separado')

    def setUp(self):
        self.client.force_login(self.staff)
        self.editor = reverse('lista_preguntas', args=[self.encuesta.pk])
        self.importar = reverse('importar_preguntas', args=[self.encuesta.pk])

    def datos_editor(self, ruta, opciones, iniciales):
        respuesta = self.client.get(ruta)
        prefijo = respuesta.context['formset'].prefix
        datos = {
            'pregunta': 'Pregunta guardada',
            'revision': respuesta.context['form']['revision'].value(),
            f'{prefijo}-TOTAL_FORMS': len(opciones),
            f'{prefijo}-INITIAL_FORMS': iniciales,
        }
        for i, (opcion_id, texto) in enumerate(opciones):
            datos[f'{prefijo}-{i}-id'] = opcion_id
            datos[f'{prefijo}-{i}-opcion'] = texto
            datos[f'{prefijo}-{i}-color'] = '#edbc55'
        return datos

    def test_editor_filtra_opciones_y_mantiene_enlace_anterior(self):
        respuesta = self.client.get(self.editor, {'categoria': self.pregunta.pk})
        self.assertContains(respuesta, self.opcion.opcion)
        self.assertNotContains(respuesta, self.otra_opcion.opcion)
        self.assertRedirects(
            self.client.get(reverse('lista_opciones', args=[self.otra_pregunta.pk])),
            url_editor(self.encuesta.pk, self.otra_pregunta.pk),
        )

    def test_editor_guarda_cambios_y_varias_opciones_en_un_post(self):
        ruta = f'{self.editor}?categoria={self.pregunta.pk}'
        datos = self.datos_editor(ruta, [(self.opcion.pk, 'Actualizada'), ('', 'Nueva A'), ('', 'Nueva B')], 1)
        self.assertRedirects(self.client.post(ruta, datos), url_editor(self.encuesta.pk, self.pregunta.pk))
        self.pregunta.refresh_from_db()
        self.assertEqual(self.pregunta.pregunta, 'Pregunta guardada')
        self.assertEqual(list(self.pregunta.opciones.order_by('pk').values_list('opcion', flat=True)), [
            'Actualizada', 'Nueva A', 'Nueva B',
        ])
        self.otra_opcion.refresh_from_db()
        self.assertEqual(self.otra_opcion.opcion, 'Esta opción se edita por separado')

    def test_editor_crea_categoria_y_opciones_en_la_misma_operacion(self):
        ruta = f'{self.editor}?nueva=1'
        datos = self.datos_editor(ruta, [('', 'Primera'), ('', 'Segunda')], 0)
        respuesta = self.client.post(ruta, datos)
        pregunta = self.encuesta.preguntas.get(pregunta='Pregunta guardada')
        self.assertRedirects(respuesta, url_editor(self.encuesta.pk, pregunta.pk))
        self.assertEqual(pregunta.opciones.count(), 2)

    def test_editor_rechaza_opcion_de_otra_categoria_y_revision_vencida(self):
        ruta = f'{self.editor}?categoria={self.pregunta.pk}'
        datos = self.datos_editor(ruta, [(self.otra_opcion.pk, 'Alterada')], 1)
        self.assertEqual(self.client.post(ruta, datos).status_code, 200)
        self.assertFalse(Opcion.objects.filter(opcion='Alterada').exists())
        datos = self.datos_editor(ruta, [(self.opcion.pk, 'Actualizada')], 1)
        self.pregunta.opciones.create(opcion='Creada en otra sesión')
        respuesta = self.client.post(ruta, datos)
        self.assertContains(respuesta, 'Recarga el editor')
        self.opcion.refresh_from_db()
        self.assertEqual(self.opcion.opcion, 'Opción inicial')

    def test_importa_archivo_utf16_solo_despues_de_confirmar(self):
        cantidad = self.encuesta.preguntas.count()
        previa = self.client.post(self.importar, {
            'archivo': SimpleUploadedFile('premios.txt', TXT.replace('\n', '\r\n').encode('utf-16')),
        })
        self.assertContains(previa, 'Vista previa')
        self.assertContains(previa, 'Canal Aurora')
        self.assertEqual(self.encuesta.preguntas.count(), cantidad)
        datos = {'texto': TXT, 'accion': 'confirmar', 'revision': previa.context['revision']}
        respuesta = self.client.post(self.importar, datos)
        primera = self.encuesta.preguntas.get(pregunta='¿Quién merece el premio del público?')
        self.assertRedirects(respuesta, url_editor(self.encuesta.pk, primera.pk))
        self.assertEqual(list(primera.opciones.order_by('pk').values_list('opcion', flat=True)), [
            'Estudio Bronce', 'Canal Aurora',
        ])
        self.assertEqual(self.encuesta.preguntas.count(), cantidad + 2)
        self.assertFalse(self.otra_encuesta.preguntas.exists())
        self.assertContains(self.client.post(self.importar, datos), 'La pregunta ya está en esta encuesta')
        self.assertEqual(self.encuesta.preguntas.count(), cantidad + 2)

    def test_importacion_valida_lineas_y_lote_completo(self):
        respuesta = self.client.post(self.importar, {'texto': '\n\nPregunta incompleta\n- Una opción'})
        self.assertContains(respuesta, 'Línea 3')
        respuesta = self.client.post(self.importar, {'texto': 'Pregunta\n- Estudio Bronce\n- ESTUDIO BRONCE'})
        self.assertContains(respuesta, 'Esa opción ya existe')
        previa = self.client.post(self.importar, {'texto': TXT})
        self.encuesta.preguntas.create(pregunta='¿Cuál fue el mejor estreno?')
        datos = {'texto': TXT, 'accion': 'confirmar', 'revision': previa.context['revision']}
        self.assertContains(self.client.post(self.importar, datos), 'La pregunta ya está en esta encuesta')
        self.assertFalse(self.encuesta.preguntas.filter(pregunta='¿Quién merece el premio del público?').exists())

    def test_importacion_no_confirma_texto_distinto_u_otra_encuesta(self):
        previa = self.client.post(self.importar, {'texto': TXT})
        datos = {
            'texto': TXT.replace('Canal Aurora', 'Canal distinto'),
            'accion': 'confirmar',
            'revision': previa.context['revision'],
        }
        self.assertContains(self.client.post(self.importar, datos), 'El contenido cambió')
        datos['texto'] = TXT
        otra_url = reverse('importar_preguntas', args=[self.otra_encuesta.pk])
        self.assertContains(self.client.post(otra_url, datos), 'El contenido cambió')
        self.assertEqual(self.encuesta.preguntas.count(), 2)
        self.assertFalse(self.otra_encuesta.preguntas.exists())

    def test_importacion_solo_staff_con_csrf(self):
        self.client.force_login(self.visitante)
        self.assertEqual(self.client.post(self.importar, {'texto': TXT}).status_code, 403)
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.staff)
        self.assertEqual(protegido.post(self.importar, {'texto': TXT}).status_code, 403)

    def test_multimedia_opcion_crea_y_asocia_youtube_en_un_paso(self):
        ruta = reverse('multimedia_opcion', args=[self.opcion.pk])
        respuesta = self.client.post(ruta, {
            'accion': 'crear', 'tipo_media': 'YOUTUBE', 'nombre': 'Video del canal',
            'url_youtube': 'https://youtu.be/M7lc1UVf-VE',
        }, HTTP_X_EDITOR_DIALOG='1')
        self.assertContains(respuesta, 'Multimedia agregada a la opción.')
        self.assertContains(respuesta, 'data-media-total="1"')
        pieza = self.opcion.medias.get()
        self.assertEqual(pieza.pregunta_id, self.pregunta.pk)
        self.assertFalse(self.otra_opcion.medias.exists())
        editor = self.client.get(self.editor, {'categoria': self.pregunta.pk})
        self.assertContains(editor, 'data-media-count>1</span>')

    def test_multimedia_opcion_archivo_directo_y_pagina_sin_dialogo(self):
        ruta = reverse('multimedia_opcion', args=[self.opcion.pk])
        self.assertContains(self.client.get(ruta), 'Volver al editor')
        imagen = io.BytesIO()
        Image.new('RGB', (10, 10), 'gold').save(imagen, format='PNG')
        with TemporaryDirectory() as carpeta, override_settings(MEDIA_ROOT=carpeta):
            self.assertRedirects(self.client.post(ruta, {
                'accion': 'crear', 'tipo_media': 'LOCAL',
                'archivo': SimpleUploadedFile('trofeo.png', imagen.getvalue()),
            }), ruta)
            pieza = self.opcion.medias.get()
            self.assertEqual(pieza.pregunta_id, self.pregunta.pk)
            self.assertTrue(pieza.archivo.storage.exists(pieza.archivo.name))

    def test_multimedia_opcion_restringe_biblioteca_y_quita_solo_el_enlace(self):
        ruta = reverse('multimedia_opcion', args=[self.opcion.pk])
        propia = self.pregunta.medias.create(tipo_media='YOUTUBE', url_youtube='https://youtu.be/M7lc1UVf-VE')
        ajena = self.otra_pregunta.medias.create(tipo_media='YOUTUBE', url_youtube='https://youtu.be/M7lc1UVf-VE')
        respuesta = self.client.post(ruta, {'accion': 'vincular', 'recurso': ajena.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['vincular'].errors)
        self.assertFalse(self.opcion.medias.exists())
        self.assertRedirects(self.client.post(ruta, {'accion': 'vincular', 'recurso': propia.pk}), ruta)
        self.assertEqual(self.opcion.medias.get(), propia)
        self.assertEqual(self.client.post(ruta, {'accion': 'quitar', 'recurso': ajena.pk}).status_code, 404)
        self.assertRedirects(self.client.post(ruta, {'accion': 'quitar', 'recurso': propia.pk}), ruta)
        self.assertFalse(self.opcion.medias.exists())
        self.assertTrue(Media.objects.filter(pk=propia.pk).exists())

    def test_multimedia_opcion_requiere_staff_csrf_y_archivo_valido(self):
        ruta = reverse('multimedia_opcion', args=[self.opcion.pk])
        datos = {
            'accion': 'crear', 'tipo_media': 'YOUTUBE', 'url_youtube': 'https://example.test/video',
        }
        self.assertContains(self.client.post(ruta, datos, HTTP_X_EDITOR_DIALOG='1'), 'enlace válido')
        self.assertFalse(self.opcion.medias.exists())
        self.client.force_login(self.visitante)
        self.assertEqual(self.client.post(ruta, datos).status_code, 403)
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.staff)
        self.assertEqual(protegido.post(ruta, datos).status_code, 403)

    def test_resultados_ordena_votos_y_resuelve_empates_por_categoria(self):
        primera = self.pregunta.opciones.create(opcion='Finalista A')
        empatada = self.pregunta.opciones.create(opcion='Finalista B')
        sin_votos = self.pregunta.opciones.create(opcion='Otra finalista')
        for opcion, cantidad in ((self.opcion, 1), (primera, 3), (empatada, 3)):
            for numero in range(cantidad):
                Formulario.objects.create(
                    pregunta=self.pregunta, opcion=opcion, usuario=f'votante-{opcion.pk}-{numero}',
                )

        respuesta = self.client.get(reverse('resultados', args=[self.encuesta.pk]))
        self.assertContains(respuesta, 'Empate en primer lugar')
        self.assertContains(respuesta, 'Sin votos')
        self.assertEqual(respuesta.context['total_votos'], 7)
        self.assertEqual(respuesta.context['categorias_con_votos'], 1)
        self.assertEqual(respuesta.context['total_opciones'], 5)
        filas = respuesta.context['grupos'][0]['resultados']
        self.assertEqual([(fila['opcion'], fila['puesto']) for fila in filas], [
            (primera, 1), (empatada, 1), (self.opcion, 3), (sin_votos, None),
        ])
        self.assertNotContains(respuesta, 'data-option-color')
        primera.color = '#edbc55'
        primera.save(update_fields=['color'])
        respuesta = self.client.get(reverse('resultados', args=[self.encuesta.pk]))
        self.assertContains(respuesta, 'data-option-color', count=4)

    def test_resultados_destaca_lider_unico_y_muestra_encuesta_vacia(self):
        Formulario.objects.create(pregunta=self.pregunta, opcion=self.opcion, usuario='votante')
        respuesta = self.client.get(reverse('resultados', args=[self.encuesta.pk]))
        self.assertContains(respuesta, 'Opción más votada', count=1)
        self.assertNotContains(respuesta, 'Empate en primer lugar')
        vacia = self.client.get(reverse('resultados', args=[self.otra_encuesta.pk]))
        self.assertContains(vacia, 'Todavía no hay resultados')
        self.assertEqual(vacia.context['total_votos'], 0)
