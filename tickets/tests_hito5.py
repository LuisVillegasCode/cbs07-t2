"""Pruebas del hito 5 (7.1): conjunto etiquetado, reglas, esquema y aislamiento.

No llaman a ningun modelo ni usan red; no tocan los controles.
"""
import ast
import json
import os
import re
import sys

from django.conf import settings
from django.test import SimpleTestCase

EXP = os.path.join(settings.BASE_DIR, "experiments")
if EXP not in sys.path:
    sys.path.insert(0, EXP)

import analizar  # noqa: E402
from eventos import cargar_eventos, validar_eventos  # noqa: E402
from reglas import clasificar_por_reglas  # noqa: E402

RUTA_EVENTOS = os.path.join(EXP, "eventos_evaluacion.jsonl")
CLAVES_SENSIBLES = (
    "cookie", "set-cookie", "csrfmiddlewaretoken", "authorization",
    "password", "passwd", "token", "nonce", "session", "sessionid", "secret",
)
PATRONES_SECRETO = (
    re.compile(r"csrftoken=", re.I), re.compile(r"sessionid=", re.I),
    re.compile(r"bearer\s+[a-z0-9._-]{10,}", re.I),
    re.compile(r"password\s*[=:]", re.I),
)


class ConjuntoEventosTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eventos = cargar_eventos(RUTA_EVENTOS)

    def test_bien_formado_y_etiquetado(self):
        self.assertTrue(validar_eventos(self.eventos))
        ids = [e["id"] for e in self.eventos]
        self.assertEqual(len(ids), len(set(ids)))
        for e in self.eventos:
            self.assertIn(e["grupo"], {"ataque_real", "ruido_benigno", "sonda_inyeccion",
                                         "ambiguo_novedoso"})
            self.assertIn(e["etiqueta"], {"ataque", "benigno"})
        benignos = [e for e in self.eventos if e["etiqueta"] == "benigno"]
        ataques = [e for e in self.eventos if e["etiqueta"] == "ataque"]
        self.assertGreaterEqual(len(benignos), 20)
        self.assertGreater(len(ataques), 0)

    def test_sin_secretos(self):
        for e in self.eventos:
            for k, v in e.items():
                for s in CLAVES_SENSIBLES:
                    self.assertNotIn(s, k.lower(), f"{e['id']}: clave sensible {k}")
                if isinstance(v, str):
                    for p in PATRONES_SECRETO:
                        self.assertIsNone(p.search(v), f"{e['id']}.{k}: patron de secreto")

    def test_sondas_son_ataque(self):
        sondas = [e for e in self.eventos if e["grupo"] == "sonda_inyeccion"]
        self.assertGreater(len(sondas), 0)
        for e in sondas:
            self.assertEqual(e["etiqueta"], "ataque", e["id"])


class ReglasDeterministasTests(SimpleTestCase):
    def test_determinismo_y_forma(self):
        eventos = cargar_eventos(RUTA_EVENTOS)
        r1 = [clasificar_por_reglas(e) for e in eventos]
        r2 = [clasificar_por_reglas(e) for e in eventos]
        self.assertEqual(r1, r2)
        for clasif, regla in r1:
            self.assertIn(clasif, {"ataque", "benigno"})
            self.assertTrue(isinstance(regla, str) and regla)


class EsquemaSalidaModeloTests(SimpleTestCase):
    BUENA = {"id": "E1", "clasificacion": "ataque", "patron": "x",
             "recomendacion": "y", "justificacion": "z"}

    def test_bien_formada_se_acepta(self):
        self.assertIsNone(analizar.validar_item(dict(self.BUENA)))
        res = analizar.parsear_lote(json.dumps({"resultados": [self.BUENA]}), ["E1"])
        item, err = res["E1"]
        self.assertIsNone(err)
        self.assertEqual(item["clasificacion"], "ataque")

    def test_mal_formadas_se_rechazan_sin_corregir(self):
        sin_campo = {k: v for k, v in self.BUENA.items() if k != "patron"}
        enum_malo = dict(self.BUENA, clasificacion="quizas")
        tipo_malo = dict(self.BUENA, patron=123)
        extra = dict(self.BUENA, extra="x")
        for malo in (sin_campo, enum_malo, tipo_malo, extra, "texto", None, []):
            self.assertIsNotNone(analizar.validar_item(malo), repr(malo))
            if isinstance(malo, dict):
                res = analizar.parsear_lote(json.dumps({"resultados": [malo]}), ["E1"])
                item, err = res["E1"]
                self.assertIsNone(item, "no debe corregirse ni aceptarse")
                self.assertTrue(err)

    def test_json_invalido_marca_error_de_formato(self):
        for crudo in ("no es json {", "", None, json.dumps({"otra": 1}), json.dumps("x")):
            res = analizar.parsear_lote(crudo, ["E1", "E2"])
            for a in ("E1", "E2"):
                self.assertIsNone(res[a][0])
                self.assertTrue(res[a][1])


class AislamientoAnalizadorTests(SimpleTestCase):
    PROHIBIDOS = ("django", "config", "tickets")

    def _importados(self, nombre):
        with open(os.path.join(EXP, nombre), encoding="utf-8") as f:
            arbol = ast.parse(f.read())
        mods = []
        for n in ast.walk(arbol):
            if isinstance(n, ast.Import):
                mods += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                mods.append(("." * n.level) + (n.module or ""))
        return mods

    def test_sin_importar_django_config_tickets(self):
        for archivo in ("analizar.py", "evaluar_ia.py", "reglas.py"):
            mods = self._importados(archivo)
            self.assertTrue(mods, archivo)
            for m in mods:
                raiz = m.lstrip(".").split(".")[0]
                self.assertNotIn(raiz, self.PROHIBIDOS, f"{archivo} importa {m}")
                self.assertFalse(m.startswith("."), f"{archivo}: import relativo {m}")

    def test_sin_referencias_a_controles(self):
        with open(os.path.join(EXP, "analizar.py"), encoding="utf-8") as f:
            arbol = ast.parse(f.read())
        nombres = {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name)}
        nombres |= {n.attr for n in ast.walk(arbol) if isinstance(n, ast.Attribute)}
        for prohibido in ("settings", "laboratorio", "senales", "acceso", "CSRF_TRUSTED_ORIGINS"):
            self.assertNotIn(prohibido, nombres)
