"""Pruebas del hito 8: formulas puras de experiments/metricas.py y su resultado
sobre el consolidado real. Sin red, sin navegador, sin base de datos."""
import os
import sys

from django.test import SimpleTestCase

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "experiments"))
import metricas  # noqa: E402


class FormulasPurasTests(SimpleTestCase):
    def test_asr_y_eexp(self):
        self.assertAlmostEqual(metricas.asr(1, 4), 0.25)
        self.assertAlmostEqual(metricas.e_exp(0.25), 0.75)
        self.assertIsNone(metricas.asr(0, 0))
        self.assertIsNone(metricas.e_exp(None))

    def test_reduccion_relativa(self):
        self.assertAlmostEqual(metricas.reduccion_relativa(1.0, 0.25), 0.75)
        self.assertAlmostEqual(metricas.reduccion_relativa(0.5, 0.0), 1.0)
        self.assertEqual(metricas.reduccion_relativa(0.0, 0.0), metricas.NO_DEFINIDO)
        self.assertEqual(metricas.reduccion_relativa(None, 0.1), metricas.NO_DEFINIDO)

    def test_tal_tfr(self):
        self.assertAlmostEqual(metricas.tal(8, 10), 0.8)
        self.assertAlmostEqual(metricas.tfr(1, 10), 0.1)
        self.assertIsNone(metricas.tal(0, 0))

    def test_independencia_caso_simple(self):
        self.assertAlmostEqual(metricas.e_ind(0.5, 0.5), 0.75)
        self.assertAlmostEqual(metricas.interseccion_medida(0.5, 0.5, 0.75), 0.25)
        self.assertAlmostEqual(metricas.interseccion_independiente(0.5, 0.5), 0.25)

    def test_metricas_por_perfil_sin_no_aplicables_en_denominador(self):
        c = {"evaluados": 4, "bloqueados": 3, "exitosos": 1, "inconclusos": 0, "no_aplicables": 5}
        cel = metricas._celda(c, {"evaluados": 4, "bloqueados": 0, "exitosos": 4,
                                  "inconclusos": 0, "no_aplicables": 5})
        self.assertEqual(cel["ASR"], {"num": 1, "den": 4, "valor": 0.25})
        self.assertEqual(cel["E_exp"], 0.75)
        self.assertEqual(cel["R_vs_A"], 0.75)
        self.assertEqual(cel["no_aplicables_excluidos"], 5)


class SobreConsolidadoRealTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.m = metricas.calcular()["valores"]

    def test_independencia_seccion_3_1(self):
        i = self.m["independencia"]
        self.assertEqual(i["casos_xss"], 15)
        self.assertEqual((i["e1_D1"]["num"], i["e1_D1"]["den"]), (11, 15))
        self.assertEqual((i["e2_D2"]["num"], i["e2_D2"]["den"]), (10, 15))
        self.assertAlmostEqual(i["e1_D1"]["valor"], 11 / 15, delta=1e-3)
        self.assertAlmostEqual(i["e2_D2"]["valor"], 10 / 15, delta=1e-3)
        self.assertAlmostEqual(i["E_ind"], 0.911, delta=1e-3)
        self.assertAlmostEqual(i["E_exp_D1D2"]["valor"], 1.0, delta=1e-3)
        self.assertAlmostEqual(i["Delta"], 0.089, delta=1e-3)
        self.assertAlmostEqual(i["P_B1_B2_medida"], 0.4, delta=1e-3)
        self.assertAlmostEqual(i["P_B1_B2_independiente"], 0.489, delta=1e-3)

    def test_linea_base_y_perfil_completo(self):
        seg = self.m["seguridad_por_perfil"]
        self.assertEqual(seg["A"]["total"]["ASR"]["valor"], 1.0)
        self.assertEqual(seg["C"]["total"]["ASR"]["valor"], 0.0)
        self.assertEqual(seg["C"]["total"]["R_vs_A"], 1.0)
        self.assertEqual(seg["A"]["total"]["evaluados"], 35)

    def test_legitimas_cdis_ccon(self):
        self.assertEqual(self.m["legitimas"]["B"]["TAL"], {"num": 6, "den": 6, "valor": 1.0})
        self.assertEqual(self.m["legitimas"]["C"]["TFR"]["valor"], 0.0)
        self.assertEqual(self.m["Cdis"]["Cdis"]["valor"], 1.0)
        self.assertEqual(self.m["Ccon"]["Ccon"]["valor"], 1.0)
