import re
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from config.lab import cargar
from .models import Comentario, Ticket

HOST = {"HTTP_HOST": "helpdesk.test:8443"}
JS = Path(__file__).resolve().parent / "static" / "tickets" / "borrador.js"


class BorradorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.a = Usuario.objects.create_user(username="borrador_a")
        cls.b = Usuario.objects.create_user(username="borrador_b")
        cls.t1 = Ticket.objects.create(propietario=cls.a, titulo="T A", descripcion="D A")
        cls.t2 = Ticket.objects.create(propietario=cls.b, titulo="T B", descripcion="D B")

    def get(self, url):
        return self.client.get(url, secure=True, **HOST)

    def post(self, contenido):
        return self.client.post(
            reverse("tickets:comentar", args=[self.t1.pk]), {"contenido": contenido},
            secure=True, **HOST,
        )

    def test_detalle_incluye_script_externo_y_elementos(self):
        self.client.force_login(self.a)
        r = self.get(reverse("tickets:detalle", args=[self.t1.pk]))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("tickets/borrador.js", html)
        self.assertRegex(html, r'<script src="[^"]*tickets/borrador\.js" nonce="[^"]+" defer>')
        for ident in ("id_contenido", "borrador-vista", "borrador-estado",
                      "borrador-descartar", "borrador-enlace", "borrador-contador"):
            self.assertIn(f'id="{ident}"', html)
        self.assertIn('role="status"', html)
        self.assertNotRegex(html, r"\son[a-z]+\s*=")
        self.assertNotIn("style=", html)
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")

    def test_js_sin_apis_prohibidas(self):
        codigo = JS.read_text(encoding="utf-8")
        prohibidos = [
            "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
            "new Function", "setTimeout", "setInterval", "fetch(", "XMLHttpRequest",
            "sendBeacon", "localStorage", "sessionStorage", "indexedDB", "document.cookie",
            "location.search =", "location.href",
        ]
        for p in prohibidos:
            with self.subTest(p=p):
                self.assertNotIn(p, codigo)
        # innerHTML solo en la rama off de CT-03
        self.assertEqual(codigo.count("innerHTML"), 1)
        self.assertIn('dataset.ct03 === "off"', codigo)
        self.assertIn("textContent", codigo)
        self.assertIn("Array.from", codigo)
        self.assertIn("decodeURIComponent", codigo)

    def test_data_ct03_refleja_el_interruptor(self):
        self.client.force_login(self.a)
        for valor in ("on", "off"):
            with self.subTest(ct03=valor), override_settings(LAB=cargar({"LAB_CT03": valor})):
                html = self.get(reverse("tickets:detalle", args=[self.t1.pk])).content.decode()
                self.assertIn(f'<body data-ct03="{valor}">', html)

    def test_get_no_modifica_datos(self):
        self.client.force_login(self.a)
        r = self.get(reverse("tickets:detalle", args=[self.t1.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Comentario.objects.count(), 0)
        self.t1.refresh_from_db()
        self.assertEqual((self.t1.estado, self.t1.titulo), ("abierto", "T A"))

    def test_ticket_ajeno_404(self):
        self.client.force_login(self.a)
        r = self.get(reverse("tickets:detalle", args=[self.t2.pk]) + "?x=1")
        self.assertEqual(r.status_code, 404)
        self.assertNotIn("borrador-vista", r.content.decode())

    def test_2000_code_points_aceptados_y_2001_rechazados(self):
        self.client.force_login(self.a)
        r = self.post("a" * 2000)
        self.assertEqual(r.status_code, 302)
        emoji = "😀" * 2000  # 2000 code points; JS .length daria 4000
        self.assertEqual(len(emoji), 2000)
        self.assertEqual(self.post(emoji).status_code, 302)
        self.assertEqual(Comentario.objects.count(), 2)
        for texto in ("a" * 2001, "😀" * 2001):
            r = self.post(texto)
            self.assertEqual(r.status_code, 400)
        self.assertEqual(Comentario.objects.count(), 2)

    def test_rechaza_vacio_y_blancos(self):
        self.client.force_login(self.a)
        for texto in ("", "   ", "\n \r\n"):
            self.assertEqual(self.post(texto).status_code, 400)
        self.assertEqual(Comentario.objects.count(), 0)

    def test_texto_especial_literal_y_escapado(self):
        self.client.force_login(self.a)
        texto = '<b>texto</b> "comillas" 100% a+b & c # d\nlínea dos'
        self.assertEqual(self.post(texto).status_code, 302)
        c = Comentario.objects.get()
        self.assertEqual(c.contenido.replace("\r\n", "\n"), texto)
        html = self.get(reverse("tickets:detalle", args=[self.t1.pk])).content.decode()
        self.assertNotIn("<b>texto</b>", html)
        self.assertIn("&lt;b&gt;texto&lt;/b&gt;", html)

    def test_re_render_400_conserva_texto_en_textarea_escapado(self):
        self.client.force_login(self.a)
        r = self.post("<b>x</b>" + "a" * 2000)
        self.assertEqual(r.status_code, 400)
        html = r.content.decode()
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)

    def test_crlf_cuenta_como_dos_en_servidor(self):
        # El navegador envia los saltos del textarea como CRLF; Python len()
        # los cuenta como 2, igual que el contador cliente
        # (Array.from(valor.replace(/\r\n|\r|\n/g, "\r\n")).length).
        self.client.force_login(self.a)
        exacto = "a" * 1998 + "\r\n"  # 2000
        self.assertEqual(len(exacto), 2000)
        self.assertEqual(self.post(exacto).status_code, 302)
        exceso = "a" * 1999 + "\r\n"  # 2001
        self.assertEqual(self.post(exceso).status_code, 400)
        self.assertEqual(Comentario.objects.count(), 1)
        # con LF solo (2000 'a' + LF = 2001) tambien se rechaza
        self.assertEqual(self.post("a" * 2000 + "\n").status_code, 400)
        self.assertTrue(re.search(r"\\r\\n", JS.read_text(encoding="utf-8")))
