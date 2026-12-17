import re
from html.parser import HTMLParser
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from config.lab import PERFILES, cargar

from .models import Ticket

HOST = {"HTTP_HOST": "helpdesk.test:8443"}
RAIZ = Path(__file__).resolve().parent

D2 = "default-src 'self'; script-src 'self' https:; report-uri /csp-report/"
STRICT = (
    "default-src 'self'; script-src 'nonce-{n}' 'strict-dynamic'; object-src 'none'; "
    "base-uri 'none'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "form-action 'self'; report-uri /csp-report/; report-to csp-endpoint"
)


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.scripts.append(dict(attrs))


class CSPTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u = get_user_model().objects.create_user(username="csp_u")
        cls.t = Ticket.objects.create(propietario=cls.u, titulo="T", descripcion="D")

    def get(self, url):
        return self.client.get(url, secure=True, **HOST)

    def sin_report_only(self, r):
        self.assertNotIn("Content-Security-Policy-Report-Only", r)

    def test_off_sin_cabecera(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "A"})):
            self.client.force_login(self.u)
            for url in (reverse("login"), reverse("tickets:lista"),
                        reverse("tickets:detalle", args=[self.t.pk])):
                r = self.get(url)
                self.assertNotIn("Content-Security-Policy", r)
                self.assertNotIn("Reporting-Endpoints", r)
                self.sin_report_only(r)

    def test_d2_cabecera_exacta(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "D2"})):
            self.client.force_login(self.u)
            r = self.get(reverse("tickets:detalle", args=[self.t.pk]))
            self.assertEqual(r["Content-Security-Policy"], D2)
            self.assertNotIn("Reporting-Endpoints", r)
            self.assertNotIn("nonce-", r["Content-Security-Policy"])
            self.sin_report_only(r)

    def test_strict_cabecera_nonce_y_endpoints(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "C"})):
            self.client.force_login(self.u)
            r1 = self.get(reverse("tickets:detalle", args=[self.t.pk]))
            r2 = self.get(reverse("tickets:detalle", args=[self.t.pk]))
            nonces = []
            for r in (r1, r2):
                cab = r["Content-Security-Policy"]
                n = re.search(r"'nonce-([A-Za-z0-9+/=]+)'", cab).group(1)
                self.assertEqual(cab, STRICT.format(n=n))
                nonces.append(n)
                self.assertEqual(
                    r["Reporting-Endpoints"],
                    'csp-endpoint="https://helpdesk.test:8443/csp-report/"')
                self.sin_report_only(r)
                p = Scripts()
                p.feed(r.content.decode())
                self.assertTrue(p.scripts)
                for s in p.scripts:
                    self.assertEqual(s.get("nonce"), n)
                    self.assertTrue(s.get("src"))
            self.assertNotEqual(nonces[0], nonces[1])

    def test_strict_nonce_aun_sin_scripts(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "S"})):
            for url in (reverse("login"), reverse("salud")):
                r = self.get(url)
                self.assertRegex(r["Content-Security-Policy"], r"script-src 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'")
            r = self.get(reverse("login"))
            self.assertIn("Content-Security-Policy", r)

    def test_nunca_report_only_en_ningun_perfil(self):
        self.client.force_login(self.u)
        for perfil in PERFILES:
            with self.subTest(perfil=perfil), override_settings(LAB=cargar({"LAB_PROFILE": perfil})):
                r = self.get(reverse("tickets:lista"))
                self.sin_report_only(r)
                self.assertEqual(r["Cache-Control"], "no-store")

    def test_cache_control_no_store(self):
        with override_settings(LAB=cargar({"LAB_PROFILE": "C"})):
            self.client.force_login(self.u)
            for url in (reverse("tickets:lista"), reverse("tickets:detalle", args=[self.t.pk]),
                        reverse("tickets:crear"), reverse("login")):
                self.assertEqual(self.get(url)["Cache-Control"], "no-store")


class PlantillasEstaticasTests(TestCase):
    """Ninguna plantilla contiene JS/CSS en línea ni manejadores."""

    def test_plantillas_sin_inline(self):
        archivos = list((RAIZ / "templates").rglob("*.html"))
        self.assertGreaterEqual(len(archivos), 6)
        for f in archivos:
            texto = f.read_text(encoding="utf-8")
            with self.subTest(f=f.name):
                self.assertIsNone(re.search(r"\son[a-z]+\s*=", texto, re.I), "manejador on*=")
                self.assertIsNone(re.search(r"javascript:", texto, re.I))
                self.assertIsNone(re.search(r"\sstyle\s*=", texto, re.I))
                self.assertIsNone(re.search(r"<style", texto, re.I))
                for m in re.finditer(r"<script\b[^>]*>", texto, re.I):
                    etiqueta = m.group(0)
                    self.assertIn("src=", etiqueta, "script en línea")
                    self.assertIn('nonce="{{ request.csp_nonce }}"', etiqueta)

    def test_js_sin_eval(self):
        texto = (RAIZ / "static" / "tickets" / "borrador.js").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\beval\s*\(|new\s+Function|set(Timeout|Interval)\s*\(\s*[\"'`]", texto))
