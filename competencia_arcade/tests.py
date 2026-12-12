import json
from datetime import date, datetime, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import DesbloqueoDia, Evento, InscripcionAdviento, Intento
from .services import sincronizar_desbloqueos

UTC = dt_timezone.utc
User = get_user_model()


def utc(day, hour=3, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


class DesbloqueoPorZonaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.evento = Evento.objects.create(
            nombre="Adviento de prueba", slug="adviento", inicio_adviento=date(2026, 12, 12)
        )
        cls.tokio = User.objects.create_user("tokio")
        cls.santiago = User.objects.create_user("santiago")
        cls.ins_tokio = InscripcionAdviento.objects.create(
            evento=cls.evento, usuario=cls.tokio, recibo="recibo-tokio", zona_horaria="Asia/Tokyo"
        )
        cls.ins_santiago = InscripcionAdviento.objects.create(
            evento=cls.evento, usuario=cls.santiago, recibo="recibo-santiago", zona_horaria="America/Santiago"
        )

    def empezar(self, usuario, dia, instante):
        self.client.force_login(usuario)
        url = reverse("competencia_arcade:empezar_dia", args=["adviento", dia])
        with patch("competencia_arcade.views.inicio_intento", return_value=instante):
            return self.client.post(url)

    def test_cada_zona_desbloquea_en_su_propia_medianoche(self):
        antes = utc(12, 2, 59)
        sincronizar_desbloqueos(self.ins_tokio, antes)
        sincronizar_desbloqueos(self.ins_santiago, antes)
        self.assertEqual(list(self.ins_tokio.desbloqueos.values_list("dia", flat=True)), [1])
        self.assertFalse(self.ins_santiago.desbloqueos.exists())

        despues = utc(12, 3, 0)
        sincronizar_desbloqueos(self.ins_santiago, despues)
        self.assertEqual(list(self.ins_santiago.desbloqueos.values_list("dia", flat=True)), [1])

    def test_guarda_la_fecha_exacta_de_desbloqueo_por_usuario(self):
        sincronizar_desbloqueos(self.ins_santiago, utc(13, 3, 5))
        primer_dia = self.ins_santiago.desbloqueos.get(dia=1)
        segundo_dia = self.ins_santiago.desbloqueos.get(dia=2)
        self.assertEqual(primer_dia.desbloqueado_en, utc(12, 3))
        self.assertEqual(segundo_dia.desbloqueado_en, utc(13, 3))
        self.assertEqual(primer_dia.zona_horaria, "America/Santiago")

        sincronizar_desbloqueos(self.ins_tokio, utc(13, 3, 5))
        registro_tokio = self.ins_tokio.desbloqueos.get(dia=1)
        self.assertEqual(registro_tokio.desbloqueado_en, utc(11, 15))

    def test_zonas_con_horario_de_invierno(self):
        neoyorquino = User.objects.create_user("nueva-york")
        inscripcion = InscripcionAdviento.objects.create(
            evento=self.evento, usuario=neoyorquino, recibo="recibo-ny", zona_horaria="America/New_York"
        )
        sincronizar_desbloqueos(inscripcion, utc(12, 4, 59))
        self.assertFalse(inscripcion.desbloqueos.exists())
        sincronizar_desbloqueos(inscripcion, utc(12, 5, 0))
        self.assertEqual(inscripcion.desbloqueos.get(dia=1).desbloqueado_en, utc(12, 5))

    def test_sincronizar_es_idempotente(self):
        sincronizar_desbloqueos(self.ins_santiago, utc(20, 3))
        original = self.ins_santiago.desbloqueos.get(dia=1).desbloqueado_en
        sincronizar_desbloqueos(self.ins_santiago, utc(21, 3))
        self.assertEqual(self.ins_santiago.desbloqueos.filter(dia=1).count(), 1)
        self.assertEqual(self.ins_santiago.desbloqueos.get(dia=1).desbloqueado_en, original)
        self.assertEqual(self.ins_santiago.desbloqueos.count(), 10)

    def test_cambio_de_zona_recalcula_los_dias(self):
        sincronizar_desbloqueos(self.ins_santiago, utc(12, 4))
        self.assertEqual(self.ins_santiago.desbloqueos.count(), 1)

        self.ins_santiago.zona_horaria = "Pacific/Honolulu"
        self.ins_santiago.save(update_fields=["zona_horaria"])
        sincronizar_desbloqueos(self.ins_santiago, utc(12, 4))
        self.assertFalse(self.ins_santiago.desbloqueos.exists())

        self.ins_santiago.zona_horaria = "Asia/Tokyo"
        self.ins_santiago.save(update_fields=["zona_horaria"])
        sincronizar_desbloqueos(self.ins_santiago, utc(12, 4))
        self.assertEqual(self.ins_santiago.desbloqueos.get(dia=1).desbloqueado_en, utc(11, 15))

    def test_calendario_refleja_la_zona_de_cada_usuario(self):
        with patch("competencia_arcade.views.timezone.now", return_value=utc(12, 2, 59)):
            self.client.force_login(self.tokio)
            respuesta = self.client.get(reverse("competencia_arcade:acceso", args=["adviento"]))
            self.assertEqual(respuesta.context["zona_horaria"], "Asia/Tokyo")
            self.assertEqual(respuesta.context["liberados"], 1)
            self.assertEqual(respuesta.context["dias"][0]["desbloqueado_en"], utc(11, 15))
            self.assertContains(respuesta, "Horario local aplicado")
            self.assertContains(respuesta, "three.min.js")
            self.assertContains(respuesta, "GLTFLoader.js")
            self.assertContains(respuesta, "adviento-3d-2026.js")
            self.assertContains(respuesta, "data-house-url=")
            self.assertContains(respuesta, 'id="canvas3d"')
            self.assertContains(respuesta, "data-advent-day=", count=13)

            self.client.force_login(self.santiago)
            respuesta = self.client.get(reverse("competencia_arcade:acceso", args=["adviento"]))
            self.assertEqual(respuesta.context["zona_horaria"], "America/Santiago")
            self.assertEqual(respuesta.context["liberados"], 0)
            self.assertEqual(respuesta.context["siguiente"], date(2026, 12, 12))

        self.assertTrue(DesbloqueoDia.objects.filter(inscripcion=self.ins_tokio, dia=1).exists())
        self.assertFalse(DesbloqueoDia.objects.filter(inscripcion=self.ins_santiago).exists())

    def test_empezar_dia_respeta_la_hora_local(self):
        self.assertEqual(self.empezar(self.santiago, 1, utc(12, 2, 59)).status_code, 409)
        self.assertEqual(self.empezar(self.tokio, 1, utc(12, 2, 59)).status_code, 200)

        self.assertEqual(self.empezar(self.tokio, 2, utc(12, 14, 59)).status_code, 409)
        self.assertEqual(self.empezar(self.tokio, 2, utc(12, 15, 0)).status_code, 200)
        self.assertEqual(self.empezar(self.santiago, 1, utc(12, 3, 0)).status_code, 200)
        self.assertEqual(Intento.objects.filter(usuario=self.tokio).count(), 2)

    def test_endpoint_de_zona_guarda_y_recalcula(self):
        self.client.force_login(self.santiago)
        url = reverse("competencia_arcade:zona_horaria", args=["adviento"])
        with patch("competencia_arcade.views.timezone.now", return_value=utc(12, 4)):
            respuesta = self.client.post(
                url, json.dumps({"zona_horaria": "Asia/Tokyo"}), content_type="application/json"
            )
        self.assertEqual(respuesta.status_code, 200)
        self.ins_santiago.refresh_from_db()
        self.assertEqual(self.ins_santiago.zona_horaria, "Asia/Tokyo")
        self.assertEqual(self.ins_santiago.desbloqueos.get(dia=1).desbloqueado_en, utc(11, 15))

    def test_endpoint_rechaza_zonas_invalidas(self):
        self.client.force_login(self.santiago)
        url = reverse("competencia_arcade:zona_horaria", args=["adviento"])
        for carga in ({"zona_horaria": "Marte/Olympus"}, {"zona_horaria": "x" * 80}, {"zona_horaria": 12}):
            respuesta = self.client.post(url, json.dumps(carga), content_type="application/json")
            self.assertEqual(respuesta.status_code, 400)
        self.ins_santiago.refresh_from_db()
        self.assertEqual(self.ins_santiago.zona_horaria, "America/Santiago")

    def test_endpoint_exige_participacion(self):
        ajeno = User.objects.create_user("sin-voto")
        self.client.force_login(ajeno)
        url = reverse("competencia_arcade:zona_horaria", args=["adviento"])
        respuesta = self.client.post(
            url, json.dumps({"zona_horaria": "Asia/Tokyo"}), content_type="application/json"
        )
        self.assertEqual(respuesta.status_code, 409)
        self.assertFalse(InscripcionAdviento.objects.filter(usuario=ajeno).exists())

    def test_calendario_sin_inscripcion_no_crea_registros(self):
        ajeno = User.objects.create_user("visitante")
        self.client.force_login(ajeno)
        with patch("competencia_arcade.views.timezone.now", return_value=utc(20, 3)):
            respuesta = self.client.get(reverse("competencia_arcade:acceso", args=["adviento"]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.context["inscrito"])
        self.assertFalse(DesbloqueoDia.objects.exists())
