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
from django.test import Client, SimpleTestCase, TestCase, override_settings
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


# === Ciclo de sesión configurable (CT-09) ====================================
import json
import os
import subprocess
import sys
from pathlib import Path

from django.contrib.sessions.models import Session
from django.core.exceptions import ImproperlyConfigured
from django.middleware.csrf import CSRF_SESSION_KEY

from config.lab import sesion_desde_entorno

CORTO = dict(SESION_INACTIVIDAD_MAXIMA=60, SESION_DURACION_MAXIMA=300, SESSION_COOKIE_AGE=60)
SEG = timedelta(seconds=1)
RAIZ = Path(__file__).resolve().parent.parent


class CicloBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(username="cic", password="clave-cic-123")
        cls.ticket = Ticket.objects.create(propietario=cls.usuario, titulo="T", descripcion="D")

    def setUp(self):
        self.client = Client()

    def login(self):
        return self.client.post(reverse("login"), {"username": "cic", "password": "clave-cic-123"}, **RED)

    def eventos(self, cm):
        return [json.loads(r.getMessage()) for r in cm.records]


@override_settings(LAB=cargar({}), **CORTO)
class InactividadTests(CicloBase):
    def test_actividad_dentro_del_limite_mantiene_la_sesion(self):
        with reloj(T0):
            self.login()
        for seg in (59, 118, 177):  # cada 59 s: siempre < 60 s desde la última actividad
            with reloj(T0 + seg * SEG):
                self.assertEqual(self.client.get(reverse("tickets:lista"), **RED).status_code, 200)

    def test_limite_alcanzado_get_con_next_y_evento(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 60 * SEG), self.assertLogs("seguridad", "INFO") as cm:
            r = self.client.get(reverse("tickets:lista"), **RED)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], reverse("login") + "?next=" + reverse("tickets:lista"))
        (e,) = [e for e in self.eventos(cm) if e["evento"] == "sesion_expirada"]
        self.assertEqual((e["motivo"], e["usuario"]), ("inactividad_o_invalida", "anonimo"))

    def test_post_expirado_sin_next_sin_efectos_y_sin_repetir_evento(self):
        with reloj(T0):
            self.login()
        antes = {
            "comentar": (reverse("tickets:comentar", args=[self.ticket.pk]), {"contenido": "hola"}),
            "estado": (reverse("tickets:estado", args=[self.ticket.pk]), {"estado": "cerrado"}),
            "perfil": (reverse("perfil"), {"nombre_visible": "Cambiado", "firma": ""}),
        }
        for nombre, (url, datos) in antes.items():
            with self.subTest(nombre=nombre):
                with reloj(T0):
                    self.login()
                with reloj(T0 + 60 * SEG), self.assertLogs("seguridad", "INFO") as cm:
                    r = self.client.post(url, datos, **RED)
                self.assertEqual((r.status_code, r["Location"]), (302, reverse("login")))
                (e,) = [e for e in self.eventos(cm) if e["evento"] == "sesion_expirada"]
                self.assertEqual((e["motivo"], e["estado_http"]), ("inactividad_o_invalida", 302))
                self.assertIn("Max-Age=0", r.cookies["__Host-helpdesk"].OutputString())
                # La cookie ya se borró: una segunda petición no repite el evento.
                with reloj(T0 + 61 * SEG), self.assertNoLogs("seguridad", "INFO"):
                    self.client.post(url, datos, **RED)
        self.assertEqual(Comentario.objects.count(), 0)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, "abierto")
        self.usuario.refresh_from_db()
        self.assertNotEqual(getattr(self.usuario.perfil, "nombre_visible", None), "Cambiado")

    def test_csp_report_con_sesion_caducada_no_redirige(self):
        with reloj(T0):
            self.login()
        with reloj(T0 + 60 * SEG):  # caduca en Django
            r = self.client.post("/csp-report/", json.dumps({"csp-report": {}}),
                                 content_type="application/csp-report", **RED)
        self.assertEqual(r.status_code, 204)

    def test_csp_report_con_sesion_viva_pero_invalida_en_middleware(self):
        with reloj(T0):
            self.login()
            s = self.client.session
            del s[CLAVE_ACTIVIDAD]
            s.save()
            r = self.client.post("/csp-report/", json.dumps({"csp-report": {}}),
                                 content_type="application/csp-report", **RED)
        self.assertEqual(r.status_code, 204)


@override_settings(LAB=cargar({}), **CORTO)
class VidaMaximaTests(CicloBase):
    def test_expira_a_max_pese_a_actividad_reciente(self):
        with reloj(T0):
            self.login()
        for seg in range(50, 300, 50):  # actividad cada 50 s hasta 250 s
            with reloj(T0 + seg * SEG):
                self.assertEqual(self.client.get(reverse("tickets:lista"), **RED).status_code, 200)
        with reloj(T0 + 299 * SEG):
            self.assertEqual(self.client.get(reverse("tickets:lista"), **RED).status_code, 200)
        # La sesión sigue viva en el almacén y la marca de autenticación es la causa.
        from django.contrib.sessions.models import Session
        with reloj(T0 + 299 * SEG):
            marcas = self.client.session
            clave = marcas.session_key
            autenticacion, actividad = marcas[CLAVE_AUTENTICACION], marcas[CLAVE_ACTIVIDAD]
        self.assertTrue(Session.objects.filter(session_key=clave).exists())
        self.assertEqual(autenticacion, int(T0.timestamp()))
        self.assertEqual(actividad, int(T0.timestamp()) + 299)  # actividad reciente
        with reloj(T0 + 300 * SEG), self.assertLogs("seguridad", "INFO") as cm:
            r = self.client.get(reverse("tickets:lista"), **RED)  # 1 s desde la actividad
        self.assertEqual(r["Location"], reverse("login") + "?next=" + reverse("tickets:lista"))
        (e,) = [e for e in self.eventos(cm) if e["evento"] == "sesion_expirada"]
        self.assertEqual((e["motivo"], e["usuario"]), ("vida_maxima", "cic"))
        self.assertEqual([x for x in self.eventos(cm) if x["evento"] == "logout"], [])
        self.assertFalse(Session.objects.filter(session_key=clave).exists())  # logout (flush)

    def test_post_a_max_sin_next_y_sin_efectos(self):
        with reloj(T0):
            self.login()
        for seg in (50, 100, 150, 200, 250, 299):
            with reloj(T0 + seg * SEG):
                self.assertEqual(self.client.get(reverse("tickets:lista"), **RED).status_code, 200)
        with reloj(T0 + 300 * SEG):
            r = self.client.post(reverse("tickets:comentar", args=[self.ticket.pk]),
                                 {"contenido": "x"}, **RED)
        self.assertEqual((r.status_code, r["Location"]), (302, reverse("login")))
        self.assertEqual(Comentario.objects.count(), 0)

    def test_csp_report_a_max_no_redirige(self):
        with reloj(T0):
            self.login()
        for seg in (50, 100, 150, 200, 250, 299):
            with reloj(T0 + seg * SEG):
                self.assertEqual(self.client.get(reverse("tickets:lista"), **RED).status_code, 200)
        with reloj(T0 + 300 * SEG):
            r = self.client.post("/csp-report/", "{}", content_type="application/json", **RED)
        self.assertEqual(r.status_code, 400)  # llega a la vista (no redirige)


class ConfiguracionTests(SimpleTestCase):
    def test_defecto_y_validos(self):
        self.assertEqual(sesion_desde_entorno({}), (900, 14400))
        self.assertEqual(sesion_desde_entorno({"LAB_SESSION_IDLE_SECONDS": " 60 ",
                                               "LAB_SESSION_MAX_SECONDS": "300"}), (60, 300))
        self.assertEqual(sesion_desde_entorno({"LAB_SESSION_IDLE_SECONDS": "",
                                               "LAB_SESSION_MAX_SECONDS": ""}), (900, 14400))
        self.assertEqual(sesion_desde_entorno({"LAB_SESSION_IDLE_SECONDS": "100",
                                               "LAB_SESSION_MAX_SECONDS": "100"}), (100, 100))

    def test_invalidos(self):
        malos = ["abc", "0", "-5", "1.5", "1e3", "10 20", "٣"]
        for nombre in ("LAB_SESSION_IDLE_SECONDS", "LAB_SESSION_MAX_SECONDS"):
            for malo in malos:
                with self.subTest(nombre=nombre, malo=malo), self.assertRaises(ImproperlyConfigured):
                    sesion_desde_entorno({nombre: malo})

    def test_idle_mayor_que_max_es_invalido(self):
        with self.assertRaises(ImproperlyConfigured):
            sesion_desde_entorno({"LAB_SESSION_IDLE_SECONDS": "500", "LAB_SESSION_MAX_SECONDS": "400"})

    def _manage(self, *args, **extra):
        entorno = {k: v for k, v in os.environ.items() if not k.startswith("LAB_")}
        entorno.setdefault("DJANGO_SECRET_KEY", "clave-solo-para-esta-prueba")
        entorno.update(extra)
        return subprocess.run([sys.executable, "manage.py", *args], cwd=RAIZ, env=entorno,
                              capture_output=True, text=True, timeout=120)

    def test_arranque_real_invalido(self):
        for extra in ({"LAB_SESSION_IDLE_SECONDS": "x"}, {"LAB_SESSION_MAX_SECONDS": "0"},
                      {"LAB_SESSION_IDLE_SECONDS": "9", "LAB_SESSION_MAX_SECONDS": "5"}):
            with self.subTest(extra=extra):
                r = self._manage("check", **extra)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("ImproperlyConfigured", r.stderr)

    def test_arranque_real_refleja_valores(self):
        codigo = ("from django.conf import settings as s;"
                  "print(s.SESSION_COOKIE_AGE, s.SESION_INACTIVIDAD_MAXIMA, s.SESION_DURACION_MAXIMA)")
        r = self._manage("shell", "-c", codigo, LAB_SESSION_IDLE_SECONDS="120",
                         LAB_SESSION_MAX_SECONDS="600")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split()[-3:], ["120", "120", "600"])
        r = self._manage("shell", "-c", codigo)
        self.assertEqual(r.stdout.split()[-3:], ["900", "900", "14400"])

    def test_ajustes_por_defecto_del_proceso_de_pruebas(self):
        from django.conf import settings
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertEqual(settings.SESSION_COOKIE_AGE, settings.SESION_INACTIVIDAD_MAXIMA)


@override_settings(LAB=cargar({}))
class RotacionYCookieTests(CicloBase):
    def test_login_rota_clave_de_sesion_y_secreto_csrf(self):
        self.assertTrue(settings_csrf_en_sesion())
        self.client.get(reverse("login"), **RED)
        clave_antes = self.client.cookies["__Host-helpdesk"].value
        secreto_antes = self.client.session[CSRF_SESSION_KEY]
        self.assertTrue(secreto_antes)
        r = self.login()
        self.assertEqual(r.status_code, 302)
        self.assertNotEqual(self.client.cookies["__Host-helpdesk"].value, clave_antes)
        self.assertFalse(Session.objects.filter(session_key=clave_antes).exists())
        self.assertNotEqual(self.client.session[CSRF_SESSION_KEY], secreto_antes)

    def test_logout_elimina_la_sesion(self):
        self.login()
        vieja = self.client.cookies["__Host-helpdesk"].value
        self.assertTrue(Session.objects.filter(session_key=vieja).exists())
        self.client.post(reverse("logout"), **RED)
        self.assertFalse(Session.objects.filter(session_key=vieja).exists())
        otro = Client()
        otro.cookies["__Host-helpdesk"] = vieja
        r = otro.get(reverse("tickets:lista"), **RED)
        self.assertEqual(r["Location"], reverse("login") + "?next=" + reverse("tickets:lista"))

    def test_max_age_igual_a_inactividad(self):
        r = self.login()
        c = r.cookies["__Host-helpdesk"]
        self.assertEqual(c["max-age"], 900)
        with override_settings(SESSION_COOKIE_AGE=60):
            c = self.login().cookies["__Host-helpdesk"]
            self.assertEqual(c["max-age"], 60)
        self.assertTrue(c["secure"] and c["httponly"])
        self.assertEqual((c["path"], c["samesite"], c["domain"]), ("/", "Lax", ""))


def settings_csrf_en_sesion():
    from django.conf import settings
    return settings.CSRF_USE_SESSIONS is True
