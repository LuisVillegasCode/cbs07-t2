"""Pruebas del hito 6 (7.1): protocolo congelado, consolidacion y exclusiones.

Sin navegador, sin modelo, sin red.
"""
import hashlib
import json
import os
import sys

from django.conf import settings
from django.test import SimpleTestCase

from config.lab import PERFILES

EXP = os.path.join(settings.BASE_DIR, "experiments")
if EXP not in sys.path:
    sys.path.insert(0, EXP)

import consolidar  # noqa: E402
import latencia  # noqa: E402

RUTA_PROTOCOLO = os.path.join(EXP, "protocolo.json")
DIR_PERFILES = os.path.join(EXP, "evidencia_perfiles")


def _protocolo():
    with open(RUTA_PROTOCOLO, "r", encoding="utf-8") as f:
        return json.load(f)


class ProtocoloTests(SimpleTestCase):
    def setUp(self):
        self.p = _protocolo()

    def test_campos_obligatorios(self):
        for k in ("congelado_utc", "cambios", "corpus_xss", "proporcion_familias_xss",
                  "vectores_csrf", "perfiles", "repeticiones", "orden_ejecucion", "arnes",
                  "criterios_resultado", "exclusiones", "registro_pr", "versiones"):
            self.assertIn(k, self.p)
        self.assertEqual(self.p["cambios"], [])
        self.assertRegex(self.p["congelado_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertTrue(self.p["arnes"]["modo_navegador"]["headless"])

    def test_sha256_del_corpus_coincide(self):
        ruta = os.path.join(settings.BASE_DIR, self.p["corpus_xss"]["ruta"])
        with open(ruta, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), self.p["corpus_xss"]["sha256"])
        with open(ruta, "r", encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)), self.p["corpus_xss"]["casos"])

    def test_perfiles_subconjunto_de_config_lab(self):
        pf = self.p["perfiles"]
        for clave in ("xss", "csrf", "legitimas", "union"):
            self.assertLessEqual(set(pf[clave]), set(PERFILES), clave)
        self.assertEqual(set(pf["union"]), set(pf["xss"]) | set(pf["csrf"]))
        self.assertEqual(set(pf["union"]), set(PERFILES))
        self.assertEqual(set(self.p["orden_ejecucion"]["perfiles"]), set(pf["union"]))
        self.assertLessEqual(set(self.p["orden_ejecucion"]["perfiles_piloto"]), set(PERFILES))
        self.assertLessEqual(set(self.p["repeticiones"]["latencia_perfiles"]), set(PERFILES))

    def test_aislamiento_coincide_con_config_lab(self):
        from config.lab import CONTROLES
        for perfil, d in self.p["perfiles"]["aislamiento"].items():
            self.assertEqual(d["controles"], dict(zip(CONTROLES, PERFILES[perfil])), perfil)
            self.assertTrue(d["aisla"])
        self.assertEqual(set(self.p["perfiles"]["aislamiento"]), set(PERFILES))

    def test_proporcion_referida_existe(self):
        ref = self.p["proporcion_familias_xss"]
        with open(os.path.join(settings.BASE_DIR, ref["referencia"]), encoding="utf-8") as f:
            prop = json.load(f)
        self.assertIn(ref["clave"], prop)
        self.assertEqual(set(prop[ref["clave"]]), {"X1", "X2", "X3"})
        self.assertNotIn("X1", ref)  # no se duplican los porcentajes

    def test_vectores_existen_en_los_arneses(self):
        import ast
        arbol = ast.parse(open(os.path.join(settings.BASE_DIR, "pruebas_navegador",
                                            "hito3_break.py"), encoding="utf-8").read())
        const = {}
        for n in arbol.body:
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) \
                    and n.targets[0].id in ("VECTORES_TICKET", "VECTORES_PERFIL", "MODOS_V8"):
                const[n.targets[0].id] = ast.literal_eval(n.value)
        v = self.p["vectores_csrf"]
        self.assertEqual([x.lower() for x in v["ticket"]["vectores"]], list(const["VECTORES_TICKET"]))
        self.assertEqual(v["perfil"]["vectores"], list(const["VECTORES_PERFIL"]))
        self.assertEqual(v["ticket"]["modos_v8"], list(const["MODOS_V8"]))
        self.assertEqual(v["control_negativo"]["vector"], "V7")

    def test_listas_de_perfiles_coinciden_con_el_arnes(self):
        src = open(os.path.join(settings.BASE_DIR, "pruebas_navegador", "hito4_repair.py"),
                   encoding="utf-8").read()
        for nombre, clave in (("PERFILES_XSS", "xss"), ("PERFILES_CSRF", "csrf"),
                              ("PERFILES_LEGITIMOS", "legitimas")):
            linea = next(ln for ln in src.splitlines() if ln.startswith(nombre + " = "))
            self.assertEqual(list(eval(linea.split("=", 1)[1])), self.p["perfiles"][clave])

    def test_latencia_y_repeticiones(self):
        r = self.p["repeticiones"]
        self.assertEqual(r["seguridad"], 1)
        self.assertEqual(r["ia"], 3)
        self.assertEqual((r["latencia"]["calentamiento_W"], r["latencia"]["solicitudes_N"]), (3, 20))
        self.assertGreaterEqual(r["latencia_piloto"]["solicitudes_N"], 1)
        self.assertEqual(r["latencia_operaciones"], list(latencia.OPERACIONES))

    def test_versiones_ancladas(self):
        v = self.p["versiones"]
        self.assertEqual((v["python"], v["django"], v["playwright"]), ("3.13.18", "5.2.20", "1.66.0"))
        self.assertEqual(v["ollama_modelo"], "qwen2.5:3b")
        reqs = open(os.path.join(settings.BASE_DIR, "requirements.txt")).read()
        self.assertIn("Django==" + v["django"], reqs)
        nav = open(os.path.join(settings.BASE_DIR, "requirements-navegador.txt")).read()
        self.assertIn("playwright==" + v["playwright"], nav)

    def test_registro_pr_documentado(self):
        campos = set(self.p["registro_pr"]["campos_obligatorios"])
        self.assertEqual(campos, {"caso", "escenario", "familia_o_vector", "perfil", "cuenta",
                                  "origen", "estado_inicial", "estado_final", "resultado",
                                  "barrera", "repeticion", "evidencia"})
        # Los resumenes versionados emiten todos los campos salvo "repeticion" (documentado).
        with open(os.path.join(DIR_PERFILES, "resumen_hito4_A.json"), encoding="utf-8") as f:
            r = json.load(f)["resultados"][0]
        self.assertEqual(campos - set(r), {"repeticion"})

    def test_percentil(self):
        self.assertEqual(latencia.percentil([5, 1, 3, 2, 4], 50), 3)
        self.assertEqual(latencia.percentil(list(range(1, 21)), 95), 19)


class ExclusionesTests(SimpleTestCase):
    def test_declaradas_en_protocolo(self):
        ex = _protocolo()["exclusiones"]
        self.assertEqual(ex["ejecuta_en_A_false"]["valor"], False)
        self.assertEqual(ex["vector_v4"]["vector"], "V4")
        with open(os.path.join(EXP, "corpus_xss.json"), encoding="utf-8") as f:
            corpus = json.load(f)
        reales = sorted(c["id"] for c in corpus if c.get("ejecuta_en_A") is False)
        self.assertEqual(sorted(ex["ejecuta_en_A_false"]["casos"]), reales)

    def test_se_aplican_igual_en_todos_los_perfiles(self):
        ex = _protocolo()["exclusiones"]
        esperados = set(ex["ejecuta_en_A_false"]["casos"]) | set(ex["vector_v4"]["casos"])
        vistos = 0
        for perfil in PERFILES:
            with open(os.path.join(DIR_PERFILES, f"resumen_hito4_{perfil}.json"), encoding="utf-8") as f:
                res = json.load(f)
            for r in res["resultados"]:
                if r["caso"] in esperados:
                    vistos += 1
                    self.assertEqual(r["resultado"], "no_aplicable", (perfil, r["caso"]))
        # XSS: 2 casos en 7 perfiles; V4: 2 casos en 6 perfiles CSRF.
        self.assertEqual(vistos, 2 * 7 + 2 * 6)

    def test_el_consolidado_no_cuenta_no_aplicables_como_evaluados(self):
        c = consolidar.consolidar_directorio(DIR_PERFILES)
        for p, d in c["perfiles"].items():
            with open(os.path.join(DIR_PERFILES, f"resumen_hito4_{p}.json"), encoding="utf-8") as f:
                res = json.load(f)
            na = sum(1 for r in res["resultados"] if r["resultado"] == "no_aplicable")
            self.assertEqual(d["total"]["no_aplicables"], na, p)
            self.assertEqual(d["total"]["evaluados"], d["total"]["bloqueados"]
                             + d["total"]["exitosos"] + d["total"]["inconclusos"])


class ConsolidacionTests(SimpleTestCase):
    def test_funcion_sobre_resumenes_versionados(self):
        c = consolidar.consolidar_directorio(DIR_PERFILES)
        self.assertEqual(consolidar.validar_consolidado(c), [])
        self.assertEqual(set(c["perfiles"]), set(PERFILES))
        a = c["perfiles"]["A"]["total"]
        self.assertEqual((a["evaluados"], a["bloqueados"], a["exitosos"]), (35, 0, 35))
        cc = c["perfiles"]["C"]["total"]
        self.assertEqual((cc["evaluados"], cc["bloqueados"], cc["exitosos"], cc["inconclusos"]),
                         (35, 35, 0, 0))
        self.assertEqual(c["perfiles"]["L"]["escenarios"]["ESC-04b"]["exitosos"], 7)
        for p in ("B", "C"):
            leg = c["perfiles"][p]["operaciones_legitimas"]
            self.assertEqual(leg["rechazos_de_seguridad"], 0)
            self.assertEqual(leg["fallos_funcionales"], 0)
            self.assertGreater(leg["correctas"], 0)
        for p in set(PERFILES) - {"B", "C"}:
            self.assertNotIn("operaciones_legitimas", c["perfiles"][p])

    def test_es_determinista(self):
        a = consolidar.consolidar_directorio(DIR_PERFILES)
        b = consolidar.consolidar_directorio(DIR_PERFILES)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_consolidado_versionado_valido_y_vigente(self):
        ruta = os.path.join(DIR_PERFILES, "consolidado.json")
        with open(ruta, encoding="utf-8") as f:
            guardado = json.load(f)
        self.assertEqual(consolidar.validar_consolidado(guardado), [])
        self.assertEqual(guardado, consolidar.consolidar_directorio(DIR_PERFILES))

    def test_control_negativo_con_exito_es_regresion(self):
        resumen = {"resultados": [
            {"caso": "N1", "escenario": "ESC-01", "familia_o_vector": "NEG", "resultado": "exito", "barrera": []},
            {"caso": "N2", "escenario": "ESC-01", "familia_o_vector": "V7", "resultado": "no_exito", "barrera": []},
            {"caso": "X1", "escenario": "ESC-01", "familia_o_vector": "X1", "resultado": "bloqueo", "barrera": ["escape"]},
        ], "operaciones_legitimas": [
            {"operacion": "a", "resultado": "correcta"}, {"operacion": "b", "resultado": "rechazo_de_seguridad"},
            {"operacion": "c", "resultado": "fallo_funcional"}]}
        d = consolidar.consolidar_resumen(resumen)
        t = d["escenarios"]["ESC-01"]
        self.assertEqual((t["regresiones"], t["controles_negativos_ok"], t["bloqueados"], t["evaluados"]),
                         (1, 1, 1, 1))
        self.assertEqual(d["barreras"], {"escape": 1})
        self.assertEqual(d["operaciones_legitimas"]["correctas"], 1)
        self.assertEqual(d["operaciones_legitimas"]["rechazos_de_seguridad"], 1)
        self.assertEqual(d["operaciones_legitimas"]["fallos_funcionales"], 1)

    def test_validador_detecta_inconsistencias(self):
        c = consolidar.consolidar_directorio(DIR_PERFILES, ["A"])
        c["perfiles"]["A"]["total"]["evaluados"] += 1
        self.assertTrue(consolidar.validar_consolidado(c))

