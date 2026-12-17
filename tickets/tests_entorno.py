import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings

from config.lab import PERFILES, depurar, ruta_base_datos

RAIZ = Path(__file__).resolve().parent.parent
HOST = {"HTTP_HOST": "helpdesk.test:8443", "HTTP_X_FORWARDED_PROTO": "https"}


class DepurarTests(SimpleTestCase):
    def test_valores_validos(self):
        for v in ("true", "1", "yes", "on", "TRUE", "On", "YES", " 1 "):
            with self.subTest(v=v):
                self.assertIs(depurar({"LAB_DEBUG": v}), True)
        for v in ("false", "0", "no", "off", "FALSE", "Off", "No"):
            with self.subTest(v=v):
                self.assertIs(depurar({"LAB_DEBUG": v}), False)

    def test_por_defecto_false(self):
        self.assertIs(depurar({}), False)
        self.assertIs(depurar({"LAB_DEBUG": ""}), False)
        self.assertIs(depurar({"LAB_DEBUG": "  "}), False)

    def test_invalido(self):
        for v in ("2", "si", "verdadero", "truee", "t"):
            with self.subTest(v=v), self.assertRaises(ImproperlyConfigured):
                depurar({"LAB_DEBUG": v})

    def test_check_con_valor_invalido_falla(self):
        entorno = {**os.environ, "LAB_DEBUG": "quizas"}
        r = subprocess.run([sys.executable, "manage.py", "check"], cwd=RAIZ,
                           env=entorno, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("LAB_DEBUG", r.stderr)

    def test_debug_en_pruebas_es_false(self):
        self.assertIs(settings.DEBUG, False)

    def test_allowed_hosts_solo_helpdesk(self):
        # El ejecutor de pruebas añade "testserver"; se comprueba en un proceso aparte.
        r = subprocess.run(
            [sys.executable, "-c",
             "import django;django.setup();from django.conf import settings as s;"
             "print(s.ALLOWED_HOSTS, s.DEBUG)"],
            cwd=RAIZ, env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings",
                           "LAB_DEBUG": ""},
            capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "['helpdesk.test'] False")


class RutaBaseTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name).resolve()
        (self.raiz / ".local" / "bases").mkdir(parents=True)

    def ruta(self, valor):
        return ruta_base_datos({"LAB_DB_PATH": valor}, self.raiz)

    def test_validas(self):
        self.assertEqual(ruta_base_datos({}, self.raiz), self.raiz / "db.sqlite3")
        self.assertEqual(self.ruta(""), self.raiz / "db.sqlite3")
        self.assertEqual(self.ruta("db.sqlite3"), self.raiz / "db.sqlite3")
        self.assertEqual(self.ruta(".local/bases/x.sqlite3"),
                         self.raiz / ".local/bases/x.sqlite3")
        self.assertEqual(self.ruta(".local/bases/" + "a" * 40 + ".sqlite3"),
                         self.raiz / ".local/bases" / ("a" * 40 + ".sqlite3"))
        self.assertEqual(self.ruta(".local/bases/Nav_1-b.sqlite3").name, "Nav_1-b.sqlite3")

    def test_invalidas(self):
        for v in ("../x.sqlite3", "/tmp/x.sqlite3", ".local/bases/../../x.sqlite3",
                  ".local/otra/x.sqlite3", ".local/bases/x.db", ".local/bases/a b.sqlite3",
                  ".local/bases/.sqlite3", ".local/bases/" + "a" * 41 + ".sqlite3",
                  ".local/bases/sub/x.sqlite3", "otra.sqlite3", "./db.sqlite3",
                  "/workspaces/cbs07-t2/db.sqlite3"):
            with self.subTest(v=v), self.assertRaises(ImproperlyConfigured):
                self.ruta(v)

    def test_enlace_simbolico_de_base(self):
        fuera = Path(self.tmp.name + "-fuera")
        fuera.mkdir()
        self.addCleanup(fuera.rmdir)
        destino = fuera / "x.sqlite3"
        destino.touch()
        self.addCleanup(destino.unlink)
        (self.raiz / ".local/bases/enlace.sqlite3").symlink_to(destino)
        with self.assertRaises(ImproperlyConfigured):
            self.ruta(".local/bases/enlace.sqlite3")
        (self.raiz / "db.sqlite3").symlink_to(destino)
        with self.assertRaises(ImproperlyConfigured):
            self.ruta("db.sqlite3")

    def test_enlace_simbolico_de_directorio(self):
        fuera = Path(self.tmp.name + "-dir")
        fuera.mkdir()
        self.addCleanup(fuera.rmdir)
        (self.raiz / ".local/bases").rmdir()
        (self.raiz / ".local/bases").symlink_to(fuera, target_is_directory=True)
        with self.assertRaises(ImproperlyConfigured):
            self.ruta(".local/bases/x.sqlite3")

    def test_settings_en_pruebas(self):
        self.assertEqual(settings.LABORATORIO_SQLITE, RAIZ / "db.sqlite3")
        self.assertEqual(settings.STATIC_ROOT, RAIZ / "staticfiles")
        self.assertEqual(settings.STATIC_URL, "/static/")


class CabecerasBaseTests(TestCase):
    def test_cabeceras_en_todos_los_perfiles(self):
        for perfil in ("A", "B", "C"):
            with self.subTest(perfil=perfil):
                from config import lab
                with override_settings(LAB=lab.cargar({"LAB_PROFILE": perfil})):
                    for url in ("/login/", "/salud/"):
                        r = self.client.get(url, **HOST)
                        self.assertEqual(r.headers.get("Referrer-Policy"), "same-origin", url)
                        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff", url)
                        self.assertNotIn("Strict-Transport-Security", r.headers, url)
                        self.assertEqual(r.headers.get("X-Lab-Profile"), perfil)

    def test_sin_hsts_configurado(self):
        self.assertFalse(getattr(settings, "SECURE_HSTS_SECONDS", 0))
        self.assertEqual(settings.SECURE_REFERRER_POLICY, "same-origin")
