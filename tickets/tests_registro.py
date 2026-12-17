"""Registro de eventos de seguridad (logger "seguridad", JSON por línea).

Las pruebas capturan el logger con assertLogs/handler en memoria; el ejecutor
config.pruebas.EjecutorAislado impide escribir en logs/security.jsonl.
"""
import json
import logging
import os
import tempfile
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.module_loading import import_string

from config.lab import cargar
from config.seguridad import limpiar, registrar_evento
from config.sesion import CLAVE_ACTIVIDAD, CLAVE_AUTENTICACION

from .models import Ticket
from .tests_politica import ATACANTE, HOST, ORIGEN, Token

COMUNES = {
    "ts", "evento", "perfil", "metodo", "ruta", "estado_http", "usuario", "rol",
    "origin", "referer_origen", "sec_fetch_site", "sec_fetch_mode", "sec_fetch_dest",
    "caso",
}
CLAVE_PRUEBA = "Clave-Secreta-Prueba-123"
CLAVE_OK = "Clave-Correcta-Prueba-456"


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        U = get_user_model()
        cls.u = U.objects.create_user(username="reg_u")
        cls.otro = U.objects.create_user(username="reg_otro")
        cls.soporte = U.objects.create_user(username="reg_soporte")
        g, _ = Group.objects.get_or_create(name="Soporte")
        cls.soporte.groups.add(g)
        cls.conocido = U.objects.create_user(username="reg_conocido", password=CLAVE_OK)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.ticket = Ticket.objects.create(propietario=self.u, titulo="T", descripcion="D")
        self.ajeno = Ticket.objects.create(propietario=self.otro, titulo="X", descripcion="Y")

    def entrar(self, usuario, ticket=None):
        self.client.force_login(usuario)
        r = self.client.get(reverse("tickets:detalle", args=[(ticket or self.ticket).pk]),
                            secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 200)
        p = Token()
        p.feed(r.content.decode())
        return p.valor

    def post_estado(self, ticket, estado, token=None, **extra):
        datos = {"estado": estado}
        if token:
            datos["csrfmiddlewaretoken"] = token
        extra.setdefault("HTTP_HOST", HOST)
        return self.client.post(reverse("tickets:estado", args=[ticket.pk]), datos,
                                secure=True, **extra)

    def eventos(self, cm):
        return [json.loads(r.getMessage()) for r in cm.records]

    def uno(self, cm, evento):
        res = [e for e in self.eventos(cm) if e["evento"] == evento]
        self.assertEqual(len(res), 1, self.eventos(cm))
        self.assertTrue(COMUNES <= set(res[0]))
        return res[0]

    def login(self, usuario, clave, **extra):
        extra.setdefault("HTTP_HOST", HOST)
        return Client().post(reverse("login"), {"username": usuario, "password": clave},
                             secure=True, **extra)


@override_settings(LAB=cargar({}))
class EventosTests(Base):
    def test_csrf_reject(self):
        self.entrar(self.u)
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.post_estado(self.ticket, "cerrado", HTTP_ORIGIN=ORIGEN)
        self.assertEqual(r.status_code, 403)
        e = self.uno(cm, "csrf_reject")
        self.assertEqual(e["estado_http"], 403)
        self.assertEqual(e["usuario"], "reg_u")
        self.assertEqual(e["perfil"], "C")
        self.assertTrue(e["motivo"])

    def test_fetch_metadata_reject(self):
        self.entrar(self.u)
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.post_estado(self.ticket, "cerrado", HTTP_ORIGIN=ATACANTE,
                                 HTTP_SEC_FETCH_SITE="cross-site")
        self.assertEqual(r.status_code, 403)
        e = self.uno(cm, "fetch_metadata_reject")
        self.assertEqual(e["sec_fetch_site"], "cross-site")
        self.assertEqual(e["origin"], ATACANTE)

    def test_permiso_denegado_estado(self):
        tok = self.entrar(self.u)
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.post_estado(self.ticket, "abierto", tok, HTTP_ORIGIN=ORIGEN)
        self.assertEqual(r.status_code, 403)
        e = self.uno(cm, "permiso_denegado")
        self.assertEqual((e["ticket"], e["estado_http"]), (self.ticket.pk, 403))

    def test_permiso_denegado_ticket_ajeno(self):
        self.client = Client()  # sin CSRF: se prueba la visibilidad, no el token
        self.client.force_login(self.u)
        rutas = [
            ("get", reverse("tickets:detalle", args=[self.ajeno.pk])),
            ("post", reverse("tickets:comentar", args=[self.ajeno.pk])),
        ]
        for metodo, ruta in rutas:
            with self.subTest(ruta=ruta), self.assertLogs("seguridad", "INFO") as cm:
                r = getattr(self.client, metodo)(ruta, secure=True, HTTP_HOST=HOST)
                self.assertEqual(r.status_code, 404)
            e = self.uno(cm, "permiso_denegado")
            self.assertEqual((e["ticket"], e["estado_http"]), (self.ajeno.pk, 404))
            self.assertEqual(e["usuario"], "reg_u")
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.client.get(reverse("tickets:detalle", args=[self.ajeno.pk]),
                                secure=True, HTTP_HOST=HOST)
            self.assertEqual(r.status_code, 404)

    def test_ticket_ajeno_en_estado(self):
        tok = self.entrar(self.u)
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.post_estado(self.ajeno, "cerrado", tok, HTTP_ORIGIN=ORIGEN)
        self.assertEqual(r.status_code, 404)
        self.uno(cm, "permiso_denegado")

    def test_ticket_inexistente_no_registra_y_misma_respuesta(self):
        self.client.force_login(self.u)
        with self.assertNoLogs("seguridad", "INFO"):
            r = self.client.get(reverse("tickets:detalle", args=[999999]),
                                secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 404)

    def test_cambio_estado(self):
        tok = self.entrar(self.u)
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.post_estado(self.ticket, "cerrado", tok, HTTP_ORIGIN=ORIGEN)
        self.assertEqual(r.status_code, 302)
        e = self.uno(cm, "cambio_estado")
        self.assertEqual((e["ticket"], e["estado_anterior"], e["estado_nuevo"]),
                         (self.ticket.pk, "abierto", "cerrado"))
        self.assertEqual(e["rol"], "usuario")

    def test_perfil_actualizado_sin_valores(self):
        tok = self.entrar(self.u)
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.client.post(reverse("perfil"), {
                "nombre_visible": "Nombre-Unico-Xyz", "firma": "", "csrfmiddlewaretoken": tok,
            }, secure=True, HTTP_HOST=HOST, HTTP_ORIGIN=ORIGEN)
        self.assertEqual(r.status_code, 302)
        e = self.uno(cm, "perfil_actualizado")
        self.assertEqual(e["campos"], ["nombre_visible"])
        self.assertNotIn("Nombre-Unico-Xyz", json.dumps(e))

    def test_login_ok_fallido_logout(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            r = self.login("reg_conocido", CLAVE_PRUEBA)
        self.assertEqual(r.status_code, 200)
        e = self.uno(cm, "login_fallido")
        self.assertEqual(e["username_intentado"], "reg_conocido")
        self.assertEqual(e["usuario"], "anonimo")

        c = Client()
        with self.assertLogs("seguridad", "INFO") as cm:
            r = c.post(reverse("login"), {"username": "reg_conocido", "password": CLAVE_OK},
                       secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 302)
        e = self.uno(cm, "login_ok")
        self.assertEqual((e["usuario"], e["rol"]), ("reg_conocido", "usuario"))

        with self.assertLogs("seguridad", "INFO") as cm:
            r = c.post(reverse("logout"), secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 302)
        e = self.uno(cm, "logout")
        self.assertEqual(e["usuario"], "reg_conocido")

    def test_sesion_expirada_por_motivo(self):
        casos = {
            "inactividad": lambda s, n: s.update({CLAVE_AUTENTICACION: n - 10_000, CLAVE_ACTIVIDAD: n - 10_000}),
            "duracion_maxima": lambda s, n: s.update({CLAVE_AUTENTICACION: n - 99_999}),
            "sin_marcas": lambda s, n: (s.pop(CLAVE_ACTIVIDAD), s.pop(CLAVE_AUTENTICACION)),
        }
        from django.utils import timezone
        for motivo, alterar in casos.items():
            with self.subTest(motivo=motivo):
                self.client.force_login(self.u)
                s = self.client.session
                alterar(s, int(timezone.now().timestamp()))
                s.save()
                with self.assertLogs("seguridad", "INFO") as cm:
                    r = self.client.get(reverse("tickets:lista"), secure=True, HTTP_HOST=HOST)
                self.assertEqual(r.status_code, 302)
                e = self.uno(cm, "sesion_expirada")
                self.assertEqual((e["motivo"], e["usuario"]), (motivo, "reg_u"))
                self.assertEqual([x for x in self.eventos(cm) if x["evento"] == "logout"], [])

    def test_senales_toleran_request_none(self):
        from django.contrib.auth.signals import user_logged_out, user_login_failed
        with self.assertLogs("seguridad", "INFO") as cm:
            user_login_failed.send(sender="x", credentials={"username": "a"}, request=None)
            user_logged_out.send(sender=get_user_model(), request=None, user=self.u)
        self.assertEqual([e["evento"] for e in self.eventos(cm)], ["login_fallido", "logout"])


@override_settings(LAB=cargar({}))
class SecretosTests(Base):
    def test_ningun_secreto_en_el_registro(self):
        sesion_cookie = settings.SESSION_COOKIE_NAME
        with self.assertLogs("seguridad", "INFO") as cm:
            self.login("reg_conocido", CLAVE_PRUEBA)
            c = Client()
            c.post(reverse("login"), {"username": "reg_conocido", "password": CLAVE_OK},
                   secure=True, HTTP_HOST=HOST)
            clave_sesion = c.session.session_key
            valor_cookie = c.cookies[sesion_cookie].value
            self.client.force_login(self.u)
            r = self.client.get(reverse("tickets:detalle", args=[self.ticket.pk]),
                                secure=True, HTTP_HOST=HOST)
            p = Token()
            p.feed(r.content.decode())
            tok = p.valor
            clave_sesion2 = self.client.session.session_key
            valor_cookie2 = self.client.cookies[sesion_cookie].value
            self.post_estado(self.ticket, "abierto", tok, HTTP_ORIGIN=ORIGEN,
                             HTTP_X_CSRFTOKEN=tok)       # permiso_denegado
            self.post_estado(self.ticket, "cerrado", HTTP_ORIGIN=ORIGEN,
                             HTTP_X_CSRFTOKEN=tok)       # csrf_reject (token solo en cabecera)
            self.post_estado(self.ticket, "cerrado", tok, HTTP_ORIGIN=ORIGEN)  # cambio_estado
            self.client.get(reverse("tickets:detalle", args=[self.ajeno.pk]),
                            secure=True, HTTP_HOST=HOST)
            c.post(reverse("logout"), secure=True, HTTP_HOST=HOST)
        texto = "\n".join(r.getMessage() for r in cm.records)
        self.assertGreaterEqual(len(cm.records), 6)
        for secreto in (CLAVE_PRUEBA, CLAVE_OK, tok, clave_sesion, clave_sesion2,
                        valor_cookie, valor_cookie2):
            self.assertTrue(secreto)
            self.assertNotIn(secreto, texto)
        for palabra in ("csrfmiddlewaretoken", "X-CSRFToken", "password", "nonce", "Cookie"):
            self.assertNotIn(palabra.lower(), texto.lower())


@override_settings(LAB=cargar({}))
class CamposTests(Base):
    def evento(self, **cab):
        with self.assertLogs("seguridad", "INFO") as cm:
            self.client.post(reverse("tickets:estado", args=[self.ticket.pk]), {"estado": "x"},
                             secure=True, HTTP_HOST=HOST, **cab)
        return self.eventos(cm)[0]

    def test_caso_valido_e_invalidos(self):
        self.assertEqual(self.evento(HTTP_X_LAB_CASE="caso_01-A")["caso"], "caso_01-A")
        self.assertIsNone(self.evento()["caso"])
        for malo in ("con espacio", "a" * 41, "a\x01b", "<script>", ""):
            with self.subTest(malo=malo):
                self.assertIsNone(self.evento(HTTP_X_LAB_CASE=malo)["caso"])

    def test_origin_referer(self):
        e = self.evento(HTTP_REFERER="https://helpdesk.test:8443/tickets/3/?q=secreto#x",
                        HTTP_ORIGIN="null")
        self.assertEqual(e["referer_origen"], "https://helpdesk.test:8443")
        self.assertIsNone(e["origin"])
        self.assertNotIn("secreto", json.dumps(e))

    def test_username_largo_saneado(self):
        nombre = ("abcdefgh\n\x00\r\t\u2028\u2029\x85" * 200)[:1000] + "\nfin"
        # El formulario de login rechaza \x00 y limita a 150: se llama a authenticate()
        # directamente (la señal user_login_failed es la misma que dispara el login).
        from django.contrib.auth import authenticate
        from django.test import RequestFactory
        peticion = RequestFactory().post("/login/", secure=True, HTTP_HOST=HOST)
        with self.assertLogs("seguridad", "INFO") as cm:
            authenticate(peticion, username=nombre, password=CLAVE_PRUEBA)
        linea = cm.records[0].getMessage()
        self.assertNotIn("\n", linea)
        e = json.loads(linea)
        valor = e["username_intentado"]
        self.assertEqual(len(valor), 300)
        for c in valor:
            self.assertFalse(ord(c) < 32 or 0x7F <= ord(c) <= 0x9F or c in "\u2028\u2029")

    def test_limpiar_extras_y_listas(self):
        with self.assertLogs("seguridad", "INFO") as cm:
            registrar_evento(None, "x\ny", None, motivo="a\r\nb" * 200, lista=["p\x00q"])
        e = json.loads(cm.records[0].getMessage())
        self.assertEqual(e["evento"], "xy")
        self.assertEqual(len(e["motivo"]), 300)
        self.assertNotIn("\n", e["motivo"])
        self.assertEqual(e["lista"], ["pq"])
        self.assertEqual(limpiar("a\u2028b"), "ab")


class ArchivoTests(TestCase):
    def test_handler_configurado_escribe_json_por_linea(self):
        cfg = settings.LOGGING["handlers"]["seguridad_archivo"]
        clase = import_string(cfg["class"])
        formato = settings.LOGGING["formatters"][cfg["formatter"]]["format"]
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "security.jsonl")
            h = clase(filename=ruta, encoding=cfg["encoding"])
            h.setFormatter(logging.Formatter(formato))
            log = logging.getLogger("seguridad")
            log.addHandler(h)
            try:
                self.assertFalse(os.path.exists(ruta))  # apertura diferida
                with override_settings(LAB=cargar({})):
                    registrar_evento(None, "prueba_archivo", None, dato="ñ")
                    registrar_evento(None, "prueba_archivo", None, dato="2")
            finally:
                log.removeHandler(h)
                h.close()
            with open(ruta, encoding="utf-8") as f:
                lineas = f.read().splitlines()
            self.assertEqual(len(lineas), 2)
            self.assertEqual(json.loads(lineas[0])["dato"], "ñ")
            self.assertEqual(os.stat(ruta).st_mode & 0o777 & ~0o600, 0)

    def test_el_ejecutor_aisla_el_logger(self):
        nombres = [type(h).__name__ for h in logging.getLogger("seguridad").handlers]
        self.assertEqual(nombres, ["NullHandler"])


@override_settings(LAB=cargar({}))
class FalloDelRegistroTests(Base):
    def test_fallo_en_logger_o_json_no_rompe_la_peticion(self):
        self.client.force_login(self.u)
        url = reverse("tickets:detalle", args=[self.ajeno.pk])
        with mock.patch("config.seguridad.logger") as lg:
            lg.info.side_effect = RuntimeError("fallo")
            r = self.client.get(url, secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 404)
        with mock.patch("config.seguridad.json") as js:
            js.dumps.side_effect = TypeError("fallo")
            r = self.client.get(url, secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 404)

    def test_fallo_de_escritura_del_handler_no_propaga(self):
        class Roto(logging.StreamHandler):
            def emit(self, record):
                try:
                    raise OSError("disco lleno")
                except Exception:
                    self.handleError(record)

        log = logging.getLogger("seguridad")
        self.client.force_login(self.u)
        h = Roto()
        log.addHandler(h)
        try:
            with mock.patch("logging.raiseExceptions", False):
                r = self.client.get(reverse("tickets:detalle", args=[self.ajeno.pk]),
                                    secure=True, HTTP_HOST=HOST)
            self.assertEqual(r.status_code, 404)
        finally:
            log.removeHandler(h)
