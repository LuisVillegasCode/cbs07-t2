import json
from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from config.lab import PERFILES, cargar

from .models import Comentario, Ticket

HOST = "helpdesk.test:8443"
ORIGEN = "https://helpdesk.test:8443"
ATACANTE = "https://attacker.test"


class Token(HTMLParser):
    valor = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "input" and a.get("name") == "csrfmiddlewaretoken" and self.valor is None:
            self.valor = a.get("value")


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        U = get_user_model()
        cls.u = U.objects.create_user(username="pol_u")
        cls.otro = U.objects.create_user(username="pol_otro")
        cls.soporte = U.objects.create_user(username="pol_soporte")
        g, _ = Group.objects.get_or_create(name="Soporte")
        cls.soporte.groups.add(g)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.ticket = Ticket.objects.create(propietario=self.u, titulo="T", descripcion="D")
        self.ajeno = Ticket.objects.create(propietario=self.otro, titulo="X", descripcion="Y")

    def entrar(self, usuario, ticket=None):
        """Autentica y devuelve un token CSRF válido de la sesión."""
        self.client.force_login(usuario)
        r = self.client.get(reverse("tickets:detalle", args=[(ticket or self.ticket).pk]),
                            secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 200)
        p = Token()
        p.feed(r.content.decode())
        self.assertTrue(p.valor)
        return p.valor

    def estado(self, nuevo, token=None, origin=None, sfs=None, ticket=None):
        datos = {"estado": nuevo}
        if token:
            datos["csrfmiddlewaretoken"] = token
        extra = {"HTTP_HOST": HOST}
        if origin:
            extra["HTTP_ORIGIN"] = origin
        if sfs:
            extra["HTTP_SEC_FETCH_SITE"] = sfs
        return self.client.post(reverse("tickets:estado", args=[(ticket or self.ticket).pk]),
                                datos, secure=True, **extra)

    def recargar(self, ticket=None):
        t = ticket or self.ticket
        t.refresh_from_db()
        return t.estado

    def espera_cambia(self, r):
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.recargar(), "cerrado")

    def espera_403(self, r):
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.recargar(), "abierto")


class PoliticaPorPerfilTests(Base):
    def test_a_sin_token_origen_atacante_cambia(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "A"})):
            self.entrar(self.u)
            self.espera_cambia(self.estado("cerrado", origin=ATACANTE))

    def test_perfiles_sin_csrf_en_estado(self):
        for perfil in ("S", "D1", "D2", "D1D2", "L"):
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                Ticket.objects.filter(pk=self.ticket.pk).update(estado="abierto")
                self.entrar(self.u)
                self.espera_cambia(self.estado("cerrado", origin=ATACANTE))

    def test_b(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "B"})):
            tok = self.entrar(self.u)
            self.espera_403(self.estado("cerrado", origin=ATACANTE))
            self.espera_403(self.estado("cerrado", origin=ORIGEN))  # sin token
            self.espera_403(self.estado("cerrado", token=tok, origin=ATACANTE))
            self.espera_cambia(self.estado("cerrado", token=tok, origin=ORIGEN))

    def test_b_sec_fetch_no_aplica(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "B"})):
            tok = self.entrar(self.u)
            self.espera_cambia(self.estado("cerrado", token=tok, origin=ORIGEN, sfs="cross-site"))

    def matriz_fetch(self, perfil):
        with override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
            tok = self.entrar(self.u)
            self.espera_403(self.estado("cerrado", origin=ATACANTE, sfs="cross-site"))
            self.espera_403(self.estado("cerrado", token=tok, origin=ORIGEN, sfs="cross-site"))
            self.espera_403(self.estado("cerrado", token=tok, origin=ORIGEN, sfs="same-site"))
            self.espera_403(self.estado("cerrado", origin=ORIGEN, sfs="same-origin")
                            if perfil in ("G", "C") else self.estado("cerrado", origin=ORIGEN, sfs="none"))
            self.espera_403(self.estado("cerrado", origin=ORIGEN))  # respaldo: sin cabecera ni token
            self.espera_403(self.estado("cerrado", sfs="none"))  # no concluyente
            self.espera_403(self.estado("cerrado", sfs="valor-raro", origin=ORIGEN))

    def test_m(self):
        self.matriz_fetch("M")
        # M: same-origin sin token cambia (CT-06 off) y sin cabecera con token+Origin cambia.
        with override_settings(LAB=cargar({"LAB_PROFILE": "M"})):
            self.espera_cambia(self.estado("cerrado", sfs="same-origin"))
        Ticket.objects.filter(pk=self.ticket.pk).update(estado="abierto")
        with override_settings(LAB=cargar({"LAB_PROFILE": "M"})):
            tok = self.entrar(self.u)
            self.espera_cambia(self.estado("cerrado", token=tok, origin=ORIGEN))

    def test_g_y_c(self):
        for perfil in ("G", "C"):
            with self.subTest(perfil=perfil):
                Ticket.objects.filter(pk=self.ticket.pk).update(estado="abierto")
                self.matriz_fetch(perfil)
                with override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                    tok = self.entrar(self.u)
                    self.espera_403(self.estado("cerrado", sfs="same-origin", origin=ORIGEN))
                    self.espera_403(self.estado("cerrado", token=tok, sfs="same-origin", origin=ATACANTE))
                    self.espera_cambia(self.estado("cerrado", token=tok, origin=ORIGEN, sfs="same-origin"))

    def test_perfil_c_por_defecto_sin_token_origen_correcto_403(self):
        with override_settings(LAB=cargar({})):
            self.entrar(self.u)
            self.espera_403(self.estado("cerrado", origin=ORIGEN, sfs="same-origin"))


class OtrosPostsYMetodosTests(Base):
    def test_comentario_sin_token_403_en_todos_los_perfiles(self):
        for perfil in PERFILES:
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                self.entrar(self.u)
                r = self.client.post(reverse("tickets:comentar", args=[self.ticket.pk]),
                                     {"contenido": "hola"}, secure=True, HTTP_HOST=HOST,
                                     HTTP_ORIGIN=ATACANTE, HTTP_SEC_FETCH_SITE="same-origin")
                self.assertEqual(r.status_code, 403)
                self.assertEqual(Comentario.objects.count(), 0)

    def test_crear_y_login_sin_token_403_en_todos_los_perfiles(self):
        for perfil in PERFILES:
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                self.entrar(self.u)
                r = self.client.post(reverse("tickets:crear"), {"titulo": "n", "descripcion": "d"},
                                     secure=True, HTTP_HOST=HOST, HTTP_ORIGIN=ATACANTE)
                self.assertEqual(r.status_code, 403)
                self.assertEqual(Ticket.objects.count(), 2)
                self.client.logout()
                r = self.client.post(reverse("login"), {"username": "pol_u", "password": "x"},
                                     secure=True, HTTP_HOST=HOST, HTTP_ORIGIN=ATACANTE)
                self.assertEqual(r.status_code, 403)

    def test_get_head_y_otros_405_sin_cambio(self):
        for perfil in PERFILES:
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                self.entrar(self.u)
                url = reverse("tickets:estado", args=[self.ticket.pk])
                for metodo in ("get", "head", "put", "delete"):
                    r = getattr(self.client, metodo)(url + "?estado=cerrado", secure=True, HTTP_HOST=HOST,
                                                     HTTP_SEC_FETCH_SITE="same-origin")
                    self.assertEqual(r.status_code, 405, metodo)
                    self.assertEqual(self.recargar(), "abierto")

    def test_csrf_exempt_no_marca_procesado_y_protect_interna_comprueba(self):
        # Con CT-06 on, el exento externo no evita la comprobación de la interna.
        with override_settings(LAB=cargar({"LAB_PROFILE": "B"})):
            self.entrar(self.u)
            r = self.estado("cerrado", origin=ORIGEN)
            self.assertEqual(r.status_code, 403)
            self.assertIn("rechazada", r.content.decode().lower())


class PermisosTests(Base):
    def test_permisos_en_todos_los_perfiles(self):
        for perfil in PERFILES:
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                Ticket.objects.filter(pk=self.ticket.pk).update(estado="abierto")
                Ticket.objects.filter(pk=self.ajeno.pk).update(estado="abierto")
                solo_a_sin_tokens = perfil in ("A", "S", "D1", "D2", "D1D2", "L")
                # Petición legítima completa (token + Origin + same-origin).
                def legit(nuevo, tok, ticket=None):
                    return self.estado(nuevo, token=tok, origin=ORIGEN, sfs="same-origin", ticket=ticket)
                tok = self.entrar(self.u)
                # No ve ni modifica tickets ajenos.
                self.assertEqual(legit("cerrado", tok, self.ajeno).status_code, 404)
                self.assertEqual(self.recargar(self.ajeno), "abierto")
                # Cierra el propio.
                self.espera_cambia(legit("cerrado", tok))
                # No puede reabrir (ni siquiera sin protecciones).
                r = legit("abierto", tok)
                self.assertEqual(r.status_code, 403)
                self.assertEqual(self.recargar(), "cerrado")
                if solo_a_sin_tokens:
                    r = self.estado("abierto", origin=ATACANTE)
                    self.assertEqual(r.status_code, 403)
                    self.assertEqual(self.recargar(), "cerrado")
                # Soporte cierra y reabre.
                tok = self.entrar(self.soporte)
                self.assertEqual(legit("abierto", tok).status_code, 302)
                self.assertEqual(self.recargar(), "abierto")
                self.assertEqual(legit("cerrado", tok, self.ajeno).status_code, 302)
                self.assertEqual(self.recargar(self.ajeno), "cerrado")
                self.assertEqual(legit("cerrado", tok).status_code, 302)
                self.assertEqual(legit("abierto", tok).status_code, 302)
                self.assertEqual(self.recargar(), "abierto")

    def test_anonimo_no_cambia_nada(self):
        for perfil in ("A", "C"):
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                r = self.estado("cerrado", origin=ORIGEN, sfs="same-origin")
                self.assertIn(r.status_code, (302, 403))
                self.assertEqual(self.recargar(), "abierto")


class RegistroTests(Base):
    def linea(self, cm, evento):
        lineas = []
        for msg in cm.output:
            texto = msg.split(":", 2)[2]
            datos = json.loads(texto)  # JSON válido en una línea
            self.assertNotIn("\n", texto)
            lineas.append((texto, datos))
        r = [x for x in lineas if x[1]["evento"] == evento]
        self.assertEqual(len(r), 1, lineas)
        return r[0]

    def test_csrf_reject_registrado_sin_secretos(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "B"})):
            tok = self.entrar(self.u)
            cookie = self.client.cookies["__Host-helpdesk"].value
            with self.assertLogs("seguridad", "INFO") as cm:
                r = self.estado("cerrado", token=tok + "x", origin=ORIGEN)
            self.assertEqual(r.status_code, 403)
            texto, d = self.linea(cm, "csrf_reject")
            self.assertEqual(d["perfil"], "B")
            self.assertEqual(d["usuario"], "pol_u")
            self.assertEqual(d["rol"], "usuario")
            self.assertEqual(d["metodo"], "POST")
            self.assertEqual(d["estado_http"], 403)
            self.assertEqual(d["origin"], ORIGEN)
            self.assertTrue(d["motivo"])
            self.assertNotIn(tok, texto)
            self.assertNotIn(cookie, texto)
            self.assertNotIn("csrfmiddlewaretoken", texto)

    def test_csrf_reject_origen_atacante_motivo(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "B"})):
            tok = self.entrar(self.u)
            with self.assertLogs("seguridad", "INFO") as cm:
                self.estado("cerrado", token=tok, origin=ATACANTE)
            texto, d = self.linea(cm, "csrf_reject")
            self.assertEqual(d["origin"], ATACANTE)
            self.assertIn("Origin", d["motivo"])
            self.assertNotIn(tok, texto)

    def test_fetch_metadata_reject_registrado(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "M"})):
            tok = self.entrar(self.soporte)
            cookie = self.client.cookies["__Host-helpdesk"].value
            with self.assertLogs("seguridad", "INFO") as cm:
                r = self.client.post(
                    reverse("tickets:estado", args=[self.ticket.pk]),
                    {"estado": "cerrado", "csrfmiddlewaretoken": tok}, secure=True, HTTP_HOST=HOST,
                    HTTP_ORIGIN=ATACANTE + "/ruta?x=1", HTTP_REFERER="https://attacker.test/a/b?s=secreto",
                    HTTP_SEC_FETCH_SITE="cross-site", HTTP_SEC_FETCH_MODE="navigate",
                    HTTP_SEC_FETCH_DEST="document", HTTP_X_LAB_CASE="caso_01")
            self.assertEqual(r.status_code, 403)
            texto, d = self.linea(cm, "fetch_metadata_reject")
            self.assertEqual(d["rol"], "soporte")
            self.assertEqual(d["sec_fetch_site"], "cross-site")
            self.assertEqual(d["sec_fetch_mode"], "navigate")
            self.assertEqual(d["sec_fetch_dest"], "document")
            self.assertEqual(d["origin"], ATACANTE)
            self.assertEqual(d["referer_origen"], ATACANTE)
            self.assertEqual(d["caso"], "caso_01")
            self.assertEqual(d["ruta"], f"/tickets/{self.ticket.pk}/estado/")
            self.assertIn("ts", d)
            for prohibido in (tok, cookie, "secreto", "/a/b"):
                self.assertNotIn(prohibido, texto)

    def test_caso_invalido_y_saneado(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "M"})):
            self.entrar(self.u)
            with self.assertLogs("seguridad", "INFO") as cm:
                self.client.post(reverse("tickets:estado", args=[self.ticket.pk]),
                                 {"estado": "cerrado"}, secure=True, HTTP_HOST=HOST,
                                 HTTP_SEC_FETCH_SITE="same-site", HTTP_X_LAB_CASE="mal caso!",
                                 HTTP_REFERER="https://x.test/" + "a" * 500)
            _, d = self.linea(cm, "fetch_metadata_reject")
            self.assertIsNone(d["caso"])
            self.assertIsNone(d["origin"])
            self.assertEqual(d["referer_origen"], "https://x.test")

    def test_helper_trunca_y_no_rompe(self):
        from django.test import RequestFactory
        from config.seguridad import registrar_evento
        req = RequestFactory().post("/x/?q=1", HTTP_SEC_FETCH_SITE="a\x00b" + "z" * 400)
        with self.assertLogs("seguridad", "INFO") as cm:
            registrar_evento(req, "prueba", 200, dato="q\r\n" + "y" * 500)
        d = json.loads(cm.output[0].split(":", 2)[2])
        self.assertEqual(len(d["sec_fetch_site"]), 300)
        self.assertNotIn("\x00", d["sec_fetch_site"])
        self.assertEqual(len(d["dato"]), 300)
        self.assertNotIn("\n", d["dato"])
        self.assertEqual(d["ruta"], "/x/")
        self.assertEqual(d["usuario"], "anonimo")
        registrar_evento(object(), "x")  # no lanza
