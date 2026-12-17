import importlib
import json
import re

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from config.lab import PERFILES, cargar

from .models import Comentario, Perfil, Ticket
from .tests_politica import ATACANTE, HOST, ORIGEN, Token

User = get_user_model()
URL = "/perfil/"
RARO = '<b>"x"&</b>'


def crear_usuarios(cls):
    cls.a = User.objects.create_user(username="per_a")
    cls.b = User.objects.create_user(username="per_b")
    cls.s = User.objects.create_user(username="per_s")
    g, _ = Group.objects.get_or_create(name="Soporte")
    cls.s.groups.add(g)


class CreacionTests(TestCase):
    def test_perfil_automatico_sin_duplicados(self):
        u = User.objects.create_user(username="nuevo_x")
        self.assertEqual(Perfil.objects.filter(usuario=u).count(), 1)
        self.assertEqual(u.perfil.nombre_visible, "nuevo_x")
        self.assertEqual(u.perfil.firma, "")
        u.first_name = "Z"
        u.save()
        self.assertEqual(Perfil.objects.filter(usuario=u).count(), 1)

    def test_nombre_largo_se_trunca(self):
        u = User.objects.create_user(username="u" * 100) if False else User(username="u" * 100)
        u.save()
        self.assertEqual(len(u.perfil.nombre_visible), 60)

    def test_funcion_de_migracion_sin_duplicados(self):
        mod = importlib.import_module("tickets.migrations.0003_perfiles_existentes")
        u = User.objects.create_user(username="sin_perfil")
        Perfil.objects.filter(usuario=u).delete()
        total = User.objects.count()
        mod.crear_perfiles(django_apps, None)
        mod.crear_perfiles(django_apps, None)
        self.assertEqual(Perfil.objects.count(), total)
        self.assertEqual(Perfil.objects.get(usuario=u).nombre_visible, "sin_perfil")

    def test_vista_tolera_usuario_sin_perfil(self):
        u = User.objects.create_user(username="sin_perfil2")
        Perfil.objects.filter(usuario=u).delete()
        c = Client()
        c.force_login(u)
        self.assertEqual(c.get(URL, secure=True).status_code, 200)
        self.assertEqual(Perfil.objects.filter(usuario=u).count(), 1)


class VistaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        crear_usuarios(cls)

    def setUp(self):
        self.client = Client()

    def post(self, datos, **extra):
        return self.client.post(URL, datos, secure=True, **extra)

    def test_url_exacta_y_nombre(self):
        self.assertEqual(reverse("perfil"), URL)

    def test_get_muestra_datos_propios(self):
        Perfil.objects.filter(usuario=self.a).update(nombre_visible="NombreA", firma="FirmaA")
        Perfil.objects.filter(usuario=self.b).update(nombre_visible="NombreB")
        self.client.force_login(self.a)
        html = self.client.get(URL, secure=True).content.decode()
        self.assertIn("NombreA", html)
        self.assertIn("FirmaA", html)
        self.assertNotIn("NombreB", html)

    def test_get_genera_token_csrf(self):
        self.client.force_login(self.a)
        r = self.client.get(URL, secure=True, HTTP_HOST=HOST)
        p = Token()
        p.feed(r.content.decode())
        self.assertTrue(p.valor)

    def test_edita_solo_el_propio_e_ignora_campos_extra(self):
        Perfil.objects.filter(usuario=self.b).update(nombre_visible="B0", firma="fb")
        self.client.force_login(self.a)
        r = self.post({"nombre_visible": "Nuevo A", "firma": "fa", "user": self.b.pk,
                       "usuario": self.b.pk, "id": self.b.perfil.pk, "pk": self.b.perfil.pk})
        self.assertRedirects(r, URL, fetch_redirect_response=False)
        self.a.perfil.refresh_from_db()
        self.assertEqual((self.a.perfil.nombre_visible, self.a.perfil.firma), ("Nuevo A", "fa"))
        self.assertEqual(self.a.perfil.usuario_id, self.a.pk)
        self.b.perfil.refresh_from_db()
        self.assertEqual((self.b.perfil.nombre_visible, self.b.perfil.firma), ("B0", "fb"))

    def test_longitudes(self):
        self.client.force_login(self.a)
        self.assertEqual(self.post({"nombre_visible": "n" * 60, "firma": "f" * 300}).status_code, 302)
        self.a.perfil.refresh_from_db()
        self.assertEqual(len(self.a.perfil.nombre_visible), 60)
        self.assertEqual(len(self.a.perfil.firma), 300)
        r = self.post({"nombre_visible": "m" * 61, "firma": ""})
        self.assertEqual(r.status_code, 400)
        r = self.post({"nombre_visible": "ok", "firma": "f" * 301})
        self.assertEqual(r.status_code, 400)
        self.a.perfil.refresh_from_db()
        self.assertEqual(self.a.perfil.nombre_visible, "n" * 60)
        self.assertEqual(len(self.a.perfil.firma), 300)

    def test_nombre_vacio_o_espacios_rechazado_y_firma_vacia_ok(self):
        self.client.force_login(self.a)
        Perfil.objects.filter(usuario=self.a).update(nombre_visible="orig", firma="x")
        for valor in ("", "   ", " \t "):
            r = self.post({"nombre_visible": valor, "firma": "z"})
            self.assertEqual(r.status_code, 400, repr(valor))
        self.a.perfil.refresh_from_db()
        self.assertEqual((self.a.perfil.nombre_visible, self.a.perfil.firma), ("orig", "x"))
        self.assertEqual(self.post({"nombre_visible": "ok", "firma": ""}).status_code, 302)
        self.a.perfil.refresh_from_db()
        self.assertEqual(self.a.perfil.firma, "")

    def test_caracteres_conservados_y_escapados(self):
        self.client.force_login(self.a)
        nombre = 'Ñandú <b>marcado</b> "q" \'s\' &'
        firma = 'línea 1 <i>x</i>\nlínea "2" & más'
        self.assertEqual(self.post({"nombre_visible": nombre, "firma": firma}).status_code, 302)
        self.a.perfil.refresh_from_db()
        self.assertEqual((self.a.perfil.nombre_visible, self.a.perfil.firma), (nombre, firma))
        html = self.client.get(URL, secure=True).content.decode()
        self.assertNotIn("<b>marcado</b>", html)
        self.assertNotIn("<i>x</i>", html)
        self.assertIn("&lt;b&gt;marcado&lt;/b&gt;", html)
        self.assertIn("Ñandú", html)

    def test_anonimo_redirige_sin_cambios(self):
        for perfil in ("A", "C"):
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                r = self.client.get(URL, secure=True)
                self.assertEqual(r.status_code, 302)
                self.assertIn("/login/", r["Location"])
                r = self.post({"nombre_visible": "hack"})
                self.assertEqual(r.status_code, 302)
                self.assertIn("/login/", r["Location"])
        self.assertFalse(Perfil.objects.filter(nombre_visible="hack").exists())

    def test_enlace_perfil_en_navegacion(self):
        self.client.force_login(self.a)
        html = self.client.get(reverse("tickets:lista"), secure=True).content.decode()
        self.assertIn('href="/perfil/"', html)

    def test_plantilla_sin_inline(self):
        self.client.force_login(self.a)
        html = self.client.get(URL, secure=True).content.decode()
        self.assertIn("csrfmiddlewaretoken", html)
        self.assertNotRegex(html, r"\son[a-z]+\s*=")
        self.assertNotRegex(html, r"\sstyle\s*=")
        self.assertNotIn("<script", html)


class PoliticaPerfilTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        crear_usuarios(cls)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def entrar(self):
        self.client.force_login(self.a)
        r = self.client.get(URL, secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 200)
        p = Token()
        p.feed(r.content.decode())
        self.assertTrue(p.valor)
        Perfil.objects.filter(usuario=self.a).update(nombre_visible="inicial")
        return p.valor

    def enviar(self, token=None, origin=None, sfs=None, valor="cambiado"):
        datos = {"nombre_visible": valor, "firma": ""}
        if token:
            datos["csrfmiddlewaretoken"] = token
        extra = {"HTTP_HOST": HOST}
        if origin:
            extra["HTTP_ORIGIN"] = origin
        if sfs:
            extra["HTTP_SEC_FETCH_SITE"] = sfs
        return self.client.post(URL, datos, secure=True, **extra)

    def nombre(self):
        return Perfil.objects.get(usuario=self.a).nombre_visible

    def cambia(self, r):
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.nombre(), "cambiado")
        Perfil.objects.filter(usuario=self.a).update(nombre_visible="inicial")

    def rechaza(self, r):
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.nombre(), "inicial")

    def test_a(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "A"})):
            self.entrar()
            self.cambia(self.enviar(origin=ATACANTE))

    def test_b(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "B"})):
            tok = self.entrar()
            self.rechaza(self.enviar(origin=ATACANTE))
            self.rechaza(self.enviar(origin=ORIGEN))
            self.rechaza(self.enviar(token=tok, origin=ATACANTE))
            self.cambia(self.enviar(token=tok, origin=ORIGEN))

    def test_m(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "M"})):
            tok = self.entrar()
            self.rechaza(self.enviar(origin=ATACANTE, sfs="cross-site"))
            self.rechaza(self.enviar(sfs="same-site"))
            self.rechaza(self.enviar(origin=ORIGEN))
            self.rechaza(self.enviar(origin=ORIGEN, sfs="none"))
            self.cambia(self.enviar(sfs="same-origin"))
            self.cambia(self.enviar(token=tok, origin=ORIGEN))

    def test_g_y_c(self):
        for perfil in ("G", "C"):
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                tok = self.entrar()
                self.rechaza(self.enviar(origin=ATACANTE, sfs="cross-site"))
                self.rechaza(self.enviar(token=tok, origin=ORIGEN, sfs="same-site"))
                self.rechaza(self.enviar(origin=ORIGEN))
                self.rechaza(self.enviar(origin=ORIGEN, sfs="same-origin"))
                self.rechaza(self.enviar(token=tok, origin=ATACANTE, sfs="same-origin"))
                self.cambia(self.enviar(token=tok, origin=ORIGEN, sfs="same-origin"))

    def test_metodos_seguros_y_otros(self):
        for perfil in PERFILES:
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                self.entrar()
                for metodo in ("get", "head"):
                    r = getattr(self.client, metodo)(URL + "?nombre_visible=cambiado", secure=True,
                                                     HTTP_HOST=HOST, HTTP_SEC_FETCH_SITE="same-origin")
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(self.nombre(), "inicial")
                for metodo in ("put", "delete", "patch"):
                    r = getattr(self.client, metodo)(URL, secure=True, HTTP_HOST=HOST,
                                                     HTTP_SEC_FETCH_SITE="same-origin")
                    self.assertEqual(r.status_code, 405, metodo)
                    self.assertEqual(self.nombre(), "inicial")

    def test_eventos_sin_valores(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "G"})):
            tok = self.entrar()
            with self.assertLogs("seguridad", "INFO") as cm:
                r = self.enviar(token=tok, origin=ORIGEN, sfs="same-origin", valor="VALOR-NUEVO-9")
            self.assertEqual(r.status_code, 302)
            self.assertEqual(self.nombre(), "VALOR-NUEVO-9")
            Perfil.objects.filter(usuario=self.a).update(nombre_visible="inicial")
            texto = cm.output[0].split(":", 2)[2]
            d = json.loads(texto)
            self.assertEqual(d["evento"], "perfil_actualizado")
            self.assertEqual(d["campos"], ["nombre_visible"])
            self.assertNotIn("VALOR-NUEVO-9", texto)
            self.assertNotIn(tok, texto)
            with self.assertLogs("seguridad", "INFO") as cm:
                self.rechaza(self.enviar(origin=ATACANTE, sfs="cross-site"))
            self.assertEqual(json.loads(cm.output[0].split(":", 2)[2])["evento"], "fetch_metadata_reject")
            with self.assertLogs("seguridad", "INFO") as cm:
                self.rechaza(self.enviar(origin=ORIGEN, sfs="same-origin"))
            self.assertEqual(json.loads(cm.output[0].split(":", 2)[2])["evento"], "csrf_reject")


class Esc06Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        crear_usuarios(cls)
        Perfil.objects.filter(usuario=cls.a).update(nombre_visible=RARO, firma=RARO + "\nlínea2")
        cls.t = Ticket.objects.create(propietario=cls.a, titulo="T", descripcion="D")
        Comentario.objects.create(ticket=cls.t, autor=cls.a, contenido="hola")

    def lista(self, usuario, perfil):
        c = Client()
        c.force_login(usuario)
        with override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
            return c.get(reverse("tickets:lista"), secure=True).content.decode()

    def test_title_segun_ct02(self):
        esperado = {
            "A": f'title="{RARO}"',
            "D1": 'title="&lt;b&gt;"x"&amp;&lt;/b&gt;"',
            "C": 'title="&lt;b&gt;&quot;x&quot;&amp;&lt;/b&gt;"',
        }
        for perfil, texto in esperado.items():
            with self.subTest(perfil=perfil):
                html = self.lista(self.s, perfil)
                self.assertIn(texto + ">per_a</span>", html)

    def test_usuario_normal_no_ve_span(self):
        for perfil in ("A", "C"):
            html = self.lista(self.a, perfil)
            self.assertNotIn("<span title=", html)
            self.assertIn("per_a", html)

    def test_bd_conserva_original(self):
        self.lista(self.s, "A")
        self.assertEqual(Perfil.objects.get(usuario=self.a).nombre_visible, RARO)

    def test_comentarios_siempre_escapados(self):
        for perfil in PERFILES:
            with self.subTest(perfil=perfil):
                c = Client()
                c.force_login(self.s)
                with override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                    html = c.get(reverse("tickets:detalle", args=[self.t.pk]), secure=True).content.decode()
                self.assertNotIn("<b>", html)
                self.assertIn("&lt;b&gt;&quot;x&quot;&amp;&lt;/b&gt;", html)
                self.assertIn("línea2", html)

    def test_sin_n_mas_uno(self):
        for i in range(5):
            u = User.objects.create_user(username=f"nn{i}")
            Ticket.objects.create(propietario=u, titulo="x", descripcion="y")
        c = Client()
        c.force_login(self.s)
        c.get(reverse("tickets:lista"), secure=True)  # calienta caches
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as q:
            c.get(reverse("tickets:lista"), secure=True)
        self.assertFalse([x for x in q.captured_queries if "tickets_perfil" in x["sql"]
                          and "WHERE" in x["sql"] and "tickets_ticket" not in x["sql"]])
