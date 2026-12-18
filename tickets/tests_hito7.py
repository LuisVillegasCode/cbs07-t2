"""Pruebas del hito 7: evidencia definitiva de latencia y consolidado.

Sin navegador ni modelo: validan la forma de la evidencia versionada que el
hito 8 usará, no vuelven a ejecutar la corrida.
"""
import json
import os

from django.test import SimpleTestCase

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(AQUI, "experiments", "evidencia_perfiles")
PROTOCOLO = os.path.join(AQUI, "experiments", "protocolo.json")

OPERACIONES = {"busqueda", "detalle", "comentario", "cambio_estado", "editar_perfil"}
PERFILES_LATENCIA = {"A", "B", "C"}


class LatenciaEvidenciaTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open(os.path.join(EVID, "latencia.json"), encoding="utf-8") as f:
            cls.lat = json.load(f)
        with open(PROTOCOLO, encoding="utf-8") as f:
            cls.protocolo = json.load(f)

    def test_n_coincide_con_protocolo(self):
        n_prot = self.protocolo["repeticiones"]["latencia"]["solicitudes_N"]
        for p in PERFILES_LATENCIA:
            self.assertEqual(self.lat["N"][p], n_prot, f"N de {p} != protocolo")

    def test_tabla_completa_por_perfil_y_operacion(self):
        for p in PERFILES_LATENCIA:
            self.assertIn(p, self.lat["tabla"], p)
            self.assertEqual(set(self.lat["tabla"][p]), OPERACIONES, p)
            for op, v in self.lat["tabla"][p].items():
                self.assertIn("p50_ms", v, f"{p}/{op}")
                self.assertIn("p95_ms", v, f"{p}/{op}")
                self.assertGreater(v["p95_ms"], 0, f"{p}/{op}")

    def test_sobrecarga_c_vs_a_registrada(self):
        sob = self.lat["sobrecarga_C_vs_A_p95"]
        self.assertEqual(set(sob), OPERACIONES)
        for op, v in sob.items():
            self.assertIn("diferencia_ms", v, op)
            self.assertAlmostEqual(
                v["diferencia_ms"],
                self.lat["tabla"]["C"][op]["p95_ms"] - self.lat["tabla"]["A"][op]["p95_ms"],
                places=2, msg=op)

    def test_sin_secretos(self):
        texto = json.dumps(self.lat).lower()
        for s in ("cookie", "csrfmiddlewaretoken", "sessionid", "password", "token", "secret"):
            self.assertNotIn(s, texto, s)


class ConsolidadoDefinitivoTests(SimpleTestCase):
    def test_consolidado_cubre_los_diez_perfiles(self):
        with open(os.path.join(EVID, "consolidado.json"), encoding="utf-8") as f:
            cons = json.load(f)
        esperados = {"A", "B", "S", "C", "D1", "D2", "D1D2", "M", "L", "G"}
        self.assertEqual(set(cons["perfiles"]), esperados)
        for p, datos in cons["perfiles"].items():
            self.assertIn("firma_sha256", datos, p)
            self.assertIn("escenarios", datos, p)
