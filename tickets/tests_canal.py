"""Pruebas de canal: HTTPS tras proxy, hosts, cabeceras y CSRF."""
from django.test import Client, TestCase
from django.urls import reverse


class CanalTests(TestCase):
    def test_con_encabezado_de_proxy_la_solicitud_es_segura(self):
        r = Client().get("/salud/", HTTP_HOST="helpdesk.test:8443", HTTP_X_FORWARDED_PROTO="https")
        self.assertEqual(r.status_code, 200)
        self.assertIs(r.json()["https"], True)

    def test_sin_encabezado_redirige_a_https(self):
        r = Client().get("/salud/", HTTP_HOST="helpdesk.test")
        self.assertEqual(r.status_code, 301)
        self.assertTrue(r["Location"].startswith("https://helpdesk.test"))

    def test_hosts_no_permitidos_devuelven_400(self):
        for host in ("attacker.test", "evil.helpdesk.test"):
            with self.subTest(host=host):
                r = Client().get("/salud/", HTTP_HOST=host, HTTP_X_FORWARDED_PROTO="https")
                self.assertEqual(r.status_code, 400)

    def test_content_type_y_nosniff(self):
        kw = {"HTTP_HOST": "helpdesk.test", "HTTP_X_FORWARDED_PROTO": "https"}
        html = Client().get(reverse("login"), **kw)
        self.assertEqual(html["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(html["X-Content-Type-Options"], "nosniff")
        js = Client().get("/salud/", **kw)
        self.assertEqual(js["Content-Type"], "application/json")
        self.assertEqual(js["X-Content-Type-Options"], "nosniff")

    def test_login_incluye_token_csrf_y_post_sin_token_da_403(self):
        kw = {"secure": True, "HTTP_HOST": "helpdesk.test"}
        c = Client(enforce_csrf_checks=True)
        r = c.get(reverse("login"), **kw)
        self.assertContains(r, "csrfmiddlewaretoken")
        r = c.post(reverse("login"), {"username": "x", "password": "y"}, **kw)
        self.assertEqual(r.status_code, 403)
