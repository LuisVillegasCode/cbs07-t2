"""Hito 4, sección 7.1: comportamiento Break & Repair verificado en el servidor, por perfil.

Sin navegador. La retención/envío real de cookies por SameSite y la ejecución o
bloqueo real de scripts por la CSP son comportamiento del navegador (lo demuestra
el arnés, H2/H4); aquí se verifican los atributos y las políticas emitidos por
el servidor.
"""
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from config.lab import cargar

from .models import Comentario, Perfil, Ticket
from .tests_politica import ATACANTE, HOST, ORIGEN, Base, Token

D2 = "default-src 'self'; script-src 'self' https:; report-uri /csp-report/"


def lab(perfil):
    return override_settings(LAB=cargar({"LAB_PROFILE": perfil}))


class CsrfPerfilesProtegidosTests(Base):
    """B, C y G: sin token y con Origin atacante => 403; legítimo => cambia."""

    def test_estado_bloqueado_y_legitimo(self):
        for perfil in ("B", "C", "G"):
            with self.subTest(perfil=perfil), lab(perfil):
                Ticket.objects.filter(pk=self.ticket.pk).update(estado="abierto")
                tok = self.entrar(self.u)
                self.espera_403(self.estado("cerrado", origin=ATACANTE, sfs="cross-site"))
                self.espera_403(self.estado("cerrado", origin=ATACANTE))
                sfs = "same-origin" if perfil in ("C", "G") else None
                self.espera_cambia(self.estado("cerrado", token=tok, origin=ORIGEN, sfs=sfs))

    def perfil_post(self, datos, origin, sfs=None):
        extra = {"HTTP_HOST": HOST, "HTTP_ORIGIN": origin}
        if sfs:
            extra["HTTP_SEC_FETCH_SITE"] = sfs
        return self.client.post(reverse("perfil"), datos, secure=True, **extra)

    def test_perfil_bloqueado_y_legitimo_en_b_y_c(self):
        for perfil in ("B", "C"):
            with self.subTest(perfil=perfil), lab(perfil):
                self.client.force_login(self.u)
                r = self.client.get(reverse("perfil"), secure=True, HTTP_HOST=HOST)
                self.assertEqual(r.status_code, 200)
                p = Token()
                p.feed(r.content.decode())
                tok = p.valor
                self.assertTrue(tok)
                antes = Perfil.objects.get(usuario=self.u).nombre_visible
                nuevo = f"nuevo_{perfil}"
                r = self.perfil_post({"nombre_visible": nuevo}, ATACANTE, "cross-site")
                self.assertEqual(r.status_code, 403)
                self.assertEqual(Perfil.objects.get(usuario=self.u).nombre_visible, antes)
                r = self.perfil_post({"nombre_visible": nuevo, "csrfmiddlewaretoken": tok},
                                     ORIGEN, "same-origin")
                self.assertEqual(r.status_code, 302)
                self.assertEqual(Perfil.objects.get(usuario=self.u).nombre_visible, nuevo)


class PerfilMTests(Base):
    """M (CT-07 on, CT-06 off): Fetch Metadata con respaldo CSRF."""

    def test_m_fetch_metadata(self):
        with lab("M"):
            self.entrar(self.u)
            self.espera_403(self.estado("cerrado", origin=ATACANTE, sfs="cross-site"))
            self.espera_403(self.estado("cerrado", sfs="same-site"))
            self.espera_403(self.estado("cerrado"))  # sin cabecera ni token: respaldo
            self.espera_cambia(self.estado("cerrado", sfs="same-origin"))  # sin token: CT-06 off


class PerfilLTests(TestCase):
    """CT-08: atributos de la cookie de sesión. Que el navegador la retenga o no en
    un POST cross-site según SameSite es comportamiento del navegador (arnés, H2),
    no del servidor; aquí solo se verifica el atributo emitido."""

    @classmethod
    def setUpTestData(cls):
        get_user_model().objects.create_user(username="h4_login", password="x-no-secreta-1Aa")

    def cookie(self, perfil):
        with lab(perfil):
            r = Client().post(reverse("login"), {"username": "h4_login", "password": "x-no-secreta-1Aa"},
                              secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 302)
        return r.cookies["__Host-helpdesk"]

    def test_l_lax(self):
        m = self.cookie("L")
        cab = m.OutputString()
        self.assertEqual(m["samesite"], "Lax")
        self.assertIn("SameSite=Lax", cab)
        self.assertIn("Secure", cab)
        self.assertIn("HttpOnly", cab)
        self.assertIn("Path=/", cab)
        self.assertNotIn("Domain", cab)

    def test_contraste_none(self):
        for perfil in ("A", "M"):
            with self.subTest(perfil=perfil):
                m = self.cookie(perfil)
                self.assertEqual(m["samesite"], "None")
                self.assertIn("SameSite=None", m.OutputString())
                self.assertIn("Secure", m.OutputString())


class CspPorPerfilTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u = get_user_model().objects.create_user(username="h4_csp")

    def cabecera(self, perfil):
        with lab(perfil):
            self.client.force_login(self.u)
            r = self.client.get(reverse("tickets:lista"), secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("Content-Security-Policy-Report-Only", r)
        return r.get("Content-Security-Policy")

    def directiva(self, cab, nombre):
        for d in cab.split(";"):
            d = d.strip()
            if d.split(" ")[0] == nombre:
                return d
        return None

    def test_strict_bloquea_script_externo(self):
        for perfil in ("S", "C"):
            with self.subTest(perfil=perfil):
                cab = self.cabecera(perfil)
                self.assertTrue(cab)
                script = self.directiva(cab, "script-src")
                self.assertRegex(script, r"^script-src 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'$")
                self.assertNotIn("unsafe-inline", cab)
                self.assertNotIn("https:", script)
                self.assertNotIn("attacker", cab)
                self.assertNotIn("*", script)
                self.assertEqual(self.directiva(cab, "object-src"), "object-src 'none'")

    def test_d2_permite_script_externo_https(self):
        cab = self.cabecera("D2")
        self.assertEqual(cab, D2)
        self.assertIn("https:", self.directiva(cab, "script-src"))
        self.assertNotIn("nonce-", cab)
        self.assertNotIn("strict-dynamic", cab)

    def test_off_sin_cabecera(self):
        for perfil in ("A", "B"):
            with self.subTest(perfil=perfil):
                self.assertIsNone(self.cabecera(perfil))


class Ct02PlantillaTests(TestCase):
    """CT-02 a nivel de servidor con texto benigno de apariencia de marcado."""

    TEXTO = '<b>hola</b> "x" & áéí'

    @classmethod
    def setUpTestData(cls):
        cls.u = get_user_model().objects.create_user(username="h4_ct02")
        cls.t = Ticket.objects.create(propietario=cls.u, titulo="T", descripcion="D")
        Comentario.objects.create(ticket=cls.t, autor=cls.u, contenido=cls.TEXTO)

    def html(self, perfil):
        with lab(perfil):
            self.client.force_login(self.u)
            r = self.client.get(reverse("tickets:detalle", args=[self.t.pk]), secure=True, HTTP_HOST=HOST)
        self.assertEqual(r.status_code, 200)
        return r.content.decode()

    def test_escapado_en_b_y_c(self):
        for perfil in ("B", "C"):
            with self.subTest(perfil=perfil):
                h = self.html(perfil)
                self.assertIn("&lt;b&gt;hola&lt;/b&gt;", h)
                self.assertNotIn("<b>hola</b>", h)

    def test_crudo_en_a(self):
        h = self.html("A")
        self.assertIn('<p class="comentario-contenido"><b>hola</b> "x" & áéí</p>', h)
        self.assertNotIn("&lt;b&gt;hola", h)
