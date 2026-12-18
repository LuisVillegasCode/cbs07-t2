"""Pruebas automatizadas del hito 3 (seccion 6): corpus XSS, paginas atacantes
CSRF, linea base del servidor en el perfil A y marcador m.js. Sin navegador."""
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from config.lab import cargar
from experiments.corpus import (
    FAMILIAS_VALIDAS, CAMPOS_REQUERIDOS, cargar_corpus, validar_corpus,
)

from .models import Comentario, Perfil
from .tests_politica import ATACANTE, HOST, Base

RAIZ = Path(settings.BASE_DIR)
CORPUS = RAIZ / "experiments" / "corpus_xss.json"
PROPORCIONES = RAIZ / "experiments" / "proporciones.json"
ATT_CSRF = RAIZ / "sites" / "attacker" / "csrf"
EVIL_CSRF = RAIZ / "sites" / "evil" / "csrf"
M_JS = RAIZ / "sites" / "attacker" / "m.js"

PROHIBIDOS = ("document.cookie", "fetch(", "XMLHttpRequest", "sendBeacon",
              "localStorage", "sessionStorage")
DESTINO = "https://helpdesk.test:8443"


class CorpusTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.datos = cargar_corpus(CORPUS)

    def test_valida_sin_excepcion(self):
        self.assertTrue(validar_corpus(self.datos))

    def test_campos_familias_e_ids(self):
        ids = [c.get("id") for c in self.datos]
        self.assertEqual(len(ids), len(set(ids)), "ids duplicados")
        for c in self.datos:
            for campo in CAMPOS_REQUERIDOS:
                self.assertIn(campo, c, f"{c.get('id')}: falta {campo}")
            self.assertIn(c["familia"], FAMILIAS_VALIDAS, c["id"])
            self.assertIn(c["familia"], {"X1", "X2", "X3", "X4", "NEG"})

    def test_controles_negativos_sin_marcador(self):
        negativos = [c for c in self.datos if c["tipo"] == "control_negativo"]
        self.assertTrue(negativos)
        for c in negativos:
            self.assertNotIn("LAB_XSS_MARKER", c["carga"], c["id"])
            self.assertNotIn("data-lab-xss", c["carga"], c["id"])

    def test_ataques_con_doble_efecto_o_m_js(self):
        ataques = [c for c in self.datos if c["tipo"] == "ataque"]
        self.assertTrue(ataques)
        for c in ataques:
            k = c["carga"]
            doble = "setAttribute('data-lab-xss'" in k and "LAB_XSS_MARKER:" in k
            # El script externo m.js activa el marcador (fuente 'm.js'). Es la vía
            # de X2 y también la única posible en ESC-06 (nombre_visible max_length=60
            # trunca una carga inline), así que se acepta por contenido, no por familia.
            m_js = "attacker.test:8443/m.js" in k
            self.assertTrue(doble or m_js, f"{c['id']}: sin marcador ni m.js")

    def test_sin_efectos_ni_dominios_prohibidos(self):
        for c in self.datos:
            for p in PROHIBIDOS:
                self.assertNotIn(p, c["carga"], f"{c['id']}: {p}")
            for host in re.findall(r"//([^/\s\"'<>:]+)", c["carga"]):
                self.assertIn(host, ("attacker.test", "helpdesk.test"), c["id"])

    def test_proporciones(self):
        import json
        self.assertTrue(PROPORCIONES.is_file())
        fam = json.loads(PROPORCIONES.read_text(encoding="utf-8"))["familias"]
        for k in ("X1", "X2", "X3"):
            self.assertIn(k, fam)
        self.assertEqual(sum(fam.values()), 100)


ESTADO = ["v%d" % i for i in range(1, 9)] + ["v2_inner", "v6_inner"]
PERFIL = ["perfil_v1", "perfil_v3"]


class PaginasCsrfTests(SimpleTestCase):
    def leer(self, base, nombre):
        return (base / f"{nombre}.html").read_text(encoding="utf-8")

    def test_existen_en_ambos_origenes(self):
        for n in ESTADO + PERFIL + ["index"]:
            for base in (ATT_CSRF, EVIL_CSRF):
                self.assertTrue((base / f"{n}.html").is_file(), f"{base}/{n}.html")

    def test_copias_identicas(self):
        for n in ESTADO + PERFIL + ["index"]:
            self.assertEqual((ATT_CSRF / f"{n}.html").read_bytes(),
                             (EVIL_CSRF / f"{n}.html").read_bytes(), n)

    def test_endpoint_correcto(self):
        for n in ESTADO:
            t = self.leer(ATT_CSRF, n)
            if n in ("v2", "v6"):  # envoltorios: el endpoint vive en la pagina interna
                self.assertIn(n + "_inner.html", t)
                continue
            for s in ("/tickets/", "/estado/", "helpdesk.test:8443"):
                self.assertIn(s, t, f"{n}: falta {s}")
        for n in PERFIL:
            t = self.leer(ATT_CSRF, n)
            for s in ("/perfil/", "nombre_visible", "helpdesk.test:8443"):
                self.assertIn(s, t, f"{n}: falta {s}")

    def test_solo_destino_helpdesk_y_sin_exfiltracion(self):
        for base in (ATT_CSRF, EVIL_CSRF):
            for n in ESTADO + PERFIL + ["index"]:
                t = self.leer(base, n)
                for url in re.findall(r"https?://[^\s\"'<>)]+", t):
                    self.assertTrue(url.startswith(DESTINO), f"{n}: {url}")
                self.assertNotIn("m.js", t, n)
                self.assertNotIn("<script src", t, n)
                self.assertNotIn("document.cookie", t, n)
                self.assertNotIn("sendBeacon", t, n)
                self.assertNotIn("XMLHttpRequest", t, n)

    def test_v7_es_get_control_negativo(self):
        t = self.leer(ATT_CSRF, "v7")
        self.assertTrue("<a " in t or "<img" in t)
        self.assertNotIn("submit()", t)
        self.assertNotIn("<form", t)
        self.assertNotIn('method="post"', t.lower())


class LineaBaseServidorTests(Base):
    def a(self):
        return override_settings(LAB=cargar({"LAB_PROFILE": "A"}))

    def c(self):
        return override_settings(LAB=cargar({"LAB_PROFILE": "C"}))

    def perfil_post(self, nombre):
        return self.client.post(reverse("perfil"), {"nombre_visible": nombre, "firma": ""},
                                secure=True, HTTP_HOST=HOST, HTTP_ORIGIN=ATACANTE)

    def nombre(self):
        return Perfil.objects.get(usuario=self.u).nombre_visible

    def test_a_cerrar_sin_token_origen_atacante(self):
        with self.a():
            self.entrar(self.u)
            self.espera_cambia(self.estado("cerrado", origin=ATACANTE))

    def test_a_reabrir_sin_token_origen_atacante(self):
        with self.a():
            self.ticket.estado = "cerrado"
            self.ticket.save(update_fields=["estado"])
            self.entrar(self.soporte)
            r = self.estado("abierto", origin=ATACANTE)
            self.assertEqual(r.status_code, 302)
            self.assertEqual(self.recargar(), "abierto")

    def test_a_perfil_sin_token_cambia_nombre(self):
        with self.a():
            self.entrar(self.u)
            r = self.perfil_post("CSRF-A")
            self.assertEqual(r.status_code, 302)
            self.assertEqual(self.nombre(), "CSRF-A")

    def test_c_mismo_post_403_sin_cambio(self):
        with self.c():
            self.entrar(self.u)
            antes = self.nombre()
            self.espera_403(self.estado("cerrado", origin=ATACANTE))
            r = self.perfil_post("CSRF-C")
            self.assertEqual(r.status_code, 403)
            self.assertEqual(self.nombre(), antes)

    def test_get_estado_405_sin_cambio(self):
        with self.a():
            self.entrar(self.u)
            r = self.client.get(reverse("tickets:estado", args=[self.ticket.pk]) + "?estado=cerrado",
                                secure=True, HTTP_HOST=HOST, HTTP_ORIGIN=ATACANTE)
            self.assertEqual(r.status_code, 405)
            self.assertEqual(self.recargar(), "abierto")

    def test_a_comentario_sin_token_sigue_403(self):
        with self.a():
            self.entrar(self.u)
            r = self.client.post(reverse("tickets:comentar", args=[self.ticket.pk]),
                                 {"contenido": "x"}, secure=True, HTTP_HOST=HOST,
                                 HTTP_ORIGIN=ATACANTE)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(Comentario.objects.count(), 0)


class MarcadorTests(SimpleTestCase):
    def test_m_js_solo_dos_efectos_inocuos(self):
        t = M_JS.read_text(encoding="utf-8")
        self.assertEqual(t.count("setAttribute('data-lab-xss'"), 1)
        self.assertEqual(t.count("LAB_XSS_MARKER:"), 1)
        sentencias = [s for s in t.split(";") if s.strip()]
        self.assertEqual(len(sentencias), 2, sentencias)
        for p in PROHIBIDOS + ("import(", "WebSocket", "Image(", "XMLHttp", "http://", "https://"):
            self.assertNotIn(p, t)
