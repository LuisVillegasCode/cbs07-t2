"""Pruebas de sesión: rotación, logout, inactividad (15 min) y máximo absoluto (4 h).

Semántica con límites ">=": una sesión con exactamente 15 min de inactividad, o
exactamente 4 h desde la autenticación, ya está expirada. El reloj se controla
parcheando django.utils.timezone.now (lo usan el middleware y el backend de
sesiones); no se usa sleep.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone as tz
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from config.lab import cargar
from config.sesion import CLAVE_ACTIVIDAD, CLAVE_AUTENTICACION
from .models import Comentario, Ticket

T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=tz.utc)
MIN = timedelta(minutes=1)
RED = {"secure": True, "HTTP_HOST": "helpdesk.test"}


@contextmanager
def reloj(instante):
    with mock.patch("django.utils.timezone.now", return_value=instante):
        yield


class SesionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(username="ses", password="clave-ses-123")
        cls.ticket = Ticket.objects.create(
            propietario=cls.usuario, titulo="Título secreto", descripcion="Descripción secreta")

    def setUp(self):
        self.client = Client()

    def get(self, url="/salud/", cliente=None):
        return (cliente or self.client).get(url, **RED)

    def login(self, cliente=None):
        cliente = cliente or self.client
        return cliente.post(reverse("login"), {"username": "ses", "password": "clave-ses-123"}, **RED)

    def clave(self):
        return self.client.cookies["__Host-helpdesk"].value

    def url_detalle(self):
        return reverse("tickets:detalle", args=[self.ticket.pk])

    def detalle(self):
        return self.get(reverse("tickets:detalle", args=[self.ticket.pk]))

    def assert_login(self, r, siguiente=None):
        """GET/HEAD: next = ruta solicitada; métodos no seguros: sin next."""
        self.assertEqual(r.status_code, 302)
        if siguiente is None:
            self.assertEqual(r["Location"], reverse("login"))
        else:
            self.assertEqual(r["Location"], reverse("login") + "?next=" + siguiente)

    # --- Rotación e invalidación -------------------------------------------
    def test_login_rota_la_clave_de_sesion(self):
        with reloj(T0):
            self.get(reverse("login"))
            antes = self.clave()
            r = self.login()
            self.assertEqual(r.status_code, 302)
            self.assertNotEqual(antes, self.clave())
            # La clave previa a la autenticación no sirve.
            fijada = Client()
            fijada.cookies["__Host-helpdesk"] = antes
            self.assert_login(self.get(reverse("tickets:lista"), fijada), reverse("tickets:lista"))
            self.assertEqual(self.get(reverse("tickets:lista")).status_code, 200)

    def test_logout_invalida_la_sesion_anterior(self):
        with reloj(T0):
            self.login()
            vieja = self.clave()
            self.assertEqual(self.detalle().status_code, 200)
            r = self.client.post(reverse("logout"), **RED)
            self.assertEqual(r.status_code, 302)
            otro = Client()
            otro.cookies["__Host-helpdesk"] = vieja
            self.assert_login(self.get(reverse("tickets:lista"), otro), reverse("tickets:lista"))

    # --- Inactividad -------------------------------------------------------
    def test_actividad_a_14_minutos_sigue_valida(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 14 * MIN):
            self.assertEqual(self.detalle().status_code, 200)

    def test_inactividad_de_15_minutos_exactos_expira(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 15 * MIN):
            self.assert_login(self.detalle(), self.url_detalle())

    def test_inactividad_mayor_de_15_minutos_expira(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 15 * MIN + timedelta(seconds=1)):
            self.assert_login(self.detalle(), self.url_detalle())

    def test_la_actividad_renueva_la_inactividad(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 10 * MIN):
            self.assertEqual(self.detalle().status_code, 200)
        with reloj(T0 + 24 * MIN):  # 14 min desde la última actividad
            self.assertEqual(self.detalle().status_code, 200)

    # --- Máximo absoluto ---------------------------------------------------
    def test_maximo_absoluto_4h_pese_a_actividad_reciente(self):
        with reloj(T0):
            self.login()
        for minutos in range(10, 240, 10):  # actividad cada 10 min hasta 230 min
            with reloj(T0 + minutos * MIN):
                self.assertEqual(self.detalle().status_code, 200, minutos)
        with reloj(T0 + 239 * MIN):  # 9 min desde la última actividad, < 4 h
            self.assertEqual(self.detalle().status_code, 200)
        with reloj(T0 + 240 * MIN):  # 1 min desde la actividad, pero 4 h exactas
            self.assert_login(self.detalle(), self.url_detalle())

    def test_maximo_absoluto_no_se_reinicia_con_actividad(self):
        with reloj(T0):
            self.login()
            autenticacion = self.client.session[CLAVE_AUTENTICACION]
        with reloj(T0 + 10 * MIN):
            self.detalle()
            self.assertEqual(self.client.session[CLAVE_AUTENTICACION], autenticacion)
            self.assertEqual(self.client.session[CLAVE_ACTIVIDAD], autenticacion + 600)

    # --- Sesión expirada: sin efectos --------------------------------------
    def test_post_comentario_con_sesion_expirada_no_persiste(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 15 * MIN):
            r = self.client.post(reverse("tickets:comentar", args=[self.ticket.pk]),
                                 {"contenido": "hola"}, **RED)
        self.assert_login(r)
        self.assertEqual(Comentario.objects.count(), 0)

    def test_post_estado_con_sesion_expirada_no_persiste(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 15 * MIN):
            r = self.client.post(reverse("tickets:estado", args=[self.ticket.pk]),
                                 {"estado": "cerrado"}, **RED)
        self.assert_login(r)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, "abierto")

    def test_post_estado_con_sesion_vigente_si_persiste(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 14 * MIN):
            r = self.client.post(reverse("tickets:estado", args=[self.ticket.pk]),
                                 {"estado": "cerrado"}, **RED)
        self.assertEqual(r.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, "cerrado")

    def test_get_detalle_expirado_no_revela_datos(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 5 * 60 * MIN):
            r = self.detalle()
        self.assert_login(r, self.url_detalle())
        self.assertNotIn("Título secreto", r.content.decode())
        self.assertNotIn("Descripción secreta", r.content.decode())

    def test_sesion_expirada_queda_cerrada(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 15 * MIN):
            self.detalle()
        with reloj(T0 + 15 * MIN):
            self.assertNotIn("_auth_user_id", self.client.session)

    # --- Marcas ausentes ---------------------------------------------------
    def test_sesion_autenticada_sin_marcas_exige_reautenticacion(self):
        with reloj(T0):
            self.login()
            sesion = self.client.session
            del sesion[CLAVE_AUTENTICACION]
            del sesion[CLAVE_ACTIVIDAD]
            sesion.save()
            self.assert_login(self.detalle(), self.url_detalle())

    def test_sesion_con_una_sola_marca_exige_reautenticacion(self):
        with reloj(T0):
            self.login()
            sesion = self.client.session
            del sesion[CLAVE_ACTIVIDAD]
            sesion.save()
            self.assert_login(self.detalle(), self.url_detalle())

    def test_force_login_inicializa_las_marcas(self):
        with reloj(T0):
            self.client.force_login(self.usuario)
            self.assertEqual(self.detalle().status_code, 200)
        with reloj(T0 + 15 * MIN):
            self.assert_login(self.detalle(), self.url_detalle())

    # --- Cookie ------------------------------------------------------------
    @override_settings(LAB=cargar({}))  # asume el perfil por defecto C (SameSite=Lax)
    def test_atributos_de_la_cookie_tras_login(self):
        with reloj(T0):
            r = self.login()
        self.assertIn("__Host-helpdesk", r.cookies)
        c = r.cookies["__Host-helpdesk"]
        self.assertTrue(c["secure"])
        self.assertTrue(c["httponly"])
        self.assertEqual(c["path"], "/")
        self.assertEqual(c["samesite"], "Lax")
        self.assertEqual(c["domain"], "")
