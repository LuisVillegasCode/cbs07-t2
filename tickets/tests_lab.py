import os
import subprocess
import sys
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from config.lab import CONTROLES, PERFILES, cargar

from .models import Comentario, Ticket

HOST = {"HTTP_HOST": "helpdesk.test:8443"}
RAIZ = Path(__file__).resolve().parent.parent


class CargarTests(SimpleTestCase):
    def test_cada_perfil_produce_sus_valores(self):
        self.assertEqual(len(PERFILES), 10)
        for nombre, esperado in PERFILES.items():
            with self.subTest(perfil=nombre):
                lab = cargar({"LAB_PROFILE": nombre})
                self.assertEqual(lab.perfil, nombre)
                self.assertEqual(lab.perfil_base, nombre)
                self.assertEqual(tuple(lab.valores()[c] for c in CONTROLES), esperado)
        tabla = {
            "A": "off off off off off none", "B": "on on off on off none",
            "S": "off off strict off off none", "C": "on on strict on on lax",
            "D1": "d1 off off off off none", "D2": "off off d2 off off none",
            "D1D2": "d1 off d2 off off none", "M": "off off off off on none",
            "L": "off off off off off lax", "G": "off off off on on none",
        }
        for nombre, fila in tabla.items():
            lab = cargar({"LAB_PROFILE": nombre})
            self.assertEqual(" ".join(lab.valores().values()), fila, nombre)

    def test_sin_variables_es_c(self):
        for entorno in ({}, {"LAB_PROFILE": ""}):
            lab = cargar(entorno)
            self.assertEqual((lab.perfil, lab.perfil_base), ("C", "C"))
            self.assertEqual(lab.ct05, "strict")

    def test_perfil_invalido(self):
        for malo in ("Z", "c", "a", "D1 D2", "CUSTOM(A)", "off"):
            with self.subTest(malo=malo), self.assertRaises(ImproperlyConfigured) as e:
                cargar({"LAB_PROFILE": malo})
            self.assertIn("D1D2", str(e.exception))

    def test_sobrescritura_invalida(self):
        for control, malo in (("LAB_CT02", "x"), ("LAB_CT03", "d1"), ("LAB_CT05", "bad"),
                              ("LAB_CT06", "d1"), ("LAB_CT07", "lax"), ("LAB_CT08", "off"),
                              ("LAB_CT02", "ON")):
            with self.subTest(control=control, malo=malo), self.assertRaises(ImproperlyConfigured):
                cargar({control: malo})

    def test_sobrescritura_valida_es_custom(self):
        lab = cargar({"LAB_PROFILE": "A", "LAB_CT05": "strict", "LAB_CT06": ""})
        self.assertEqual(lab.perfil, "CUSTOM(A)")
        self.assertEqual(lab.perfil_base, "A")
        self.assertEqual(lab.ct05, "strict")
        self.assertEqual(lab.ct06, "off")
        self.assertEqual(cargar({"LAB_CT08": "none"}).perfil, "CUSTOM(C)")
        self.assertEqual(cargar({"LAB_CT06": ""}).perfil, "C")

    def test_es_inmutable(self):
        with self.assertRaises(Exception):
            cargar({}).ct02 = "off"

    def _check(self, **extra):
        entorno = {k: v for k, v in os.environ.items() if not k.startswith("LAB_")}
        entorno.setdefault("DJANGO_SECRET_KEY", "clave-solo-para-esta-prueba")
        entorno.update(extra)
        return subprocess.run(
            [sys.executable, "manage.py", "check"], cwd=RAIZ, env=entorno,
            capture_output=True, text=True, timeout=120,
        )

    def test_arranque_real_falla_con_valor_invalido(self):
        for extra in ({"LAB_PROFILE": "Z"}, {"LAB_CT05": "bad"}):
            with self.subTest(extra=extra):
                r = self._check(**extra)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("ImproperlyConfigured", r.stderr)

    def test_arranque_real_valido(self):
        r = self._check(LAB_PROFILE="A")
        self.assertEqual(r.returncode, 0, r.stderr)


@override_settings(LAB=cargar({"LAB_PROFILE": "C"}))
class RespuestasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u = get_user_model().objects.create_user(username="lab_u", password="x-no-secreta-1Aa")
        cls.t = Ticket.objects.create(propietario=cls.u, titulo="T", descripcion="D")

    def get(self, url, **kw):
        return self.client.get(url, secure=True, **HOST, **kw)

    def test_cabecera_en_login_lista_salud_y_redirecciones(self):
        self.assertEqual(self.get(reverse("login"))["X-Lab-Profile"], "C")
        self.assertEqual(self.get(reverse("salud"))["X-Lab-Profile"], "C")
        r = self.get(reverse("tickets:lista"))  # redirige al login
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["X-Lab-Profile"], "C")
        self.client.force_login(self.u)
        r = self.get(reverse("tickets:lista"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["X-Lab-Profile"], "C")
        self.assertEqual(self.get(reverse("tickets:detalle", args=[999]))["X-Lab-Profile"], "C")
        for perfil in ("A", "D1D2"):
            with override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                self.assertEqual(self.get(reverse("salud"))["X-Lab-Profile"], perfil)
        with override_settings(LAB=cargar({"LAB_PROFILE": "A", "LAB_CT02": "on"})):
            self.assertEqual(self.get(reverse("salud"))["X-Lab-Profile"], "CUSTOM(A)")

    def test_perfil_no_cambia_desde_la_peticion(self):
        self.client.force_login(self.u)
        r = self.get(reverse("tickets:lista") + "?LAB_PROFILE=A&LAB_CT02=off&q=%3Cb%3E",
                     HTTP_X_LAB_PROFILE="A", HTTP_LAB_PROFILE="A")
        self.assertEqual(r["X-Lab-Profile"], "C")
        html = r.content.decode()
        self.assertIn("&lt;b&gt;", html)
        self.assertNotIn("<b>", html)
        self.assertIn('data-ct03="on"', html)
        r = self.client.post(reverse("login"), {"LAB_PROFILE": "A", "username": "x", "password": "y"},
                             secure=True, HTTP_X_LAB_PROFILE="A", **HOST)
        self.assertEqual(r["X-Lab-Profile"], "C")
        r = self.client.post(reverse("tickets:comentar", args=[self.t.pk]),
                             {"contenido": "<i>x</i>", "LAB_PROFILE": "A"}, secure=True, **HOST)
        self.assertEqual(r["X-Lab-Profile"], "C")
        html = self.get(reverse("tickets:detalle", args=[self.t.pk])).content.decode()
        self.assertIn("&lt;i&gt;x&lt;/i&gt;", html)

    def test_comando_lab_profile(self):
        for entorno, esperado in (
            ({}, ["perfil: C", "perfil_base: C", "CT02: on", "CT03: on", "CT05: strict",
                  "CT06: on", "CT07: on", "CT08: lax"]),
            ({"LAB_PROFILE": "A", "LAB_CT08": "lax"},
             ["perfil: CUSTOM(A)", "perfil_base: A", "CT02: off", "CT05: off", "CT08: lax"]),
        ):
            with self.subTest(entorno=entorno), override_settings(LAB=cargar(entorno)):
                salida = StringIO()
                call_command("lab_profile", stdout=salida)
                lineas = salida.getvalue().splitlines()
                for linea in esperado:
                    self.assertIn(linea, lineas)


CARGA = '<b>"x"&</b>'
ESPERADO = {
    "off": CARGA,
    "d1": '&lt;b&gt;"x"&amp;&lt;/b&gt;',
    "on": "&lt;b&gt;&quot;x&quot;&amp;&lt;/b&gt;",
}


class Ct02Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u = get_user_model().objects.create_user(username="ct02_u")
        cls.t = Ticket.objects.create(propietario=cls.u, titulo="Tit", descripcion="Desc")

    def setUp(self):
        self.client.force_login(self.u)

    def get(self, url):
        return self.client.get(url, secure=True, **HOST)

    def test_busqueda(self):
        for modo, esperado in ESPERADO.items():
            with self.subTest(ct02=modo), override_settings(LAB=cargar({"LAB_CT02": modo})):
                r = self.client.get(
                    reverse("tickets:lista"), {"q": CARGA}, secure=True, **HOST)
                html = r.content.decode()
                self.assertEqual(r.status_code, 200)
                self.assertIn(f"Búsqueda: {esperado}</p>", html)
                self.assertIn(f'value="{esperado}"', html)

    def test_q_largo_400_y_no_se_pinta(self):
        largo = "<b>" + "a" * 200
        for modo in ESPERADO:
            with self.subTest(ct02=modo), override_settings(LAB=cargar({"LAB_CT02": modo})):
                r = self.client.get(reverse("tickets:lista"), {"q": largo}, secure=True, **HOST)
                self.assertEqual(r.status_code, 400)
                html = r.content.decode()
                self.assertNotIn("aaaa", html)
                self.assertNotIn("Búsqueda:", html)
                self.assertIn('id="id_q" maxlength="200">', html)

    def test_comentario(self):
        c = Comentario.objects.create(ticket=self.t, autor=self.u, contenido=CARGA)
        for modo, esperado in ESPERADO.items():
            with self.subTest(ct02=modo), override_settings(LAB=cargar({"LAB_CT02": modo})):
                html = self.get(reverse("tickets:detalle", args=[self.t.pk])).content.decode()
                self.assertIn(f'<p class="comentario-contenido">{esperado}</p>', html)
        c.refresh_from_db()
        self.assertEqual(c.contenido, CARGA)

    def test_resto_sigue_escapado_en_off(self):
        t = Ticket.objects.create(propietario=self.u, titulo="<u>tt</u>", descripcion="<s>d</s>")
        with override_settings(LAB=cargar({"LAB_PROFILE": "A"})):
            html = self.get(reverse("tickets:detalle", args=[t.pk])).content.decode()
        self.assertIn("&lt;u&gt;tt&lt;/u&gt;", html)
        self.assertIn("&lt;s&gt;d&lt;/s&gt;", html)

    def test_post_guarda_original(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "C"})):
            self.client.post(reverse("tickets:comentar", args=[self.t.pk]),
                             {"contenido": CARGA}, secure=True, **HOST)
        self.assertEqual(Comentario.objects.get().contenido, CARGA)


class Ct08Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u = get_user_model().objects.create_user(username="ct08_u", password="x-no-secreta-1Aa")

    def test_samesite_segun_perfil(self):
        for perfil, esperado in (("A", "None"), ("C", "Lax"), ("L", "Lax"), ("G", "None")):
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                r = self.client.post(
                    reverse("login"), {"username": "ct08_u", "password": "x-no-secreta-1Aa"},
                    secure=True, **HOST,
                )
                self.assertEqual(r.status_code, 302)
                morsel = r.cookies["__Host-helpdesk"]
                self.assertEqual(morsel["samesite"], esperado)
                cabecera = morsel.OutputString()
                self.assertIn(f"SameSite={esperado}", cabecera)
                self.assertIn("Secure", cabecera)
                self.assertIn("HttpOnly", cabecera)
                self.assertIn("Path=/", cabecera)
                self.assertNotIn("Domain", cabecera)
