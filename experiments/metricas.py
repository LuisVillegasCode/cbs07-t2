"""Metricas del hito 8, calculadas por codigo desde la evidencia versionada.

Solo stdlib + json. No ejecuta experimentos ni abre la base de datos.
Uso: .venv/bin/python experiments/metricas.py
Emite el JSON a stdout y a .local/hito8/metricas.json (directorio 0700).

Definiciones (cada metrica expone numerador y denominador):
  evaluados = bloqueados + exitosos + inconclusos. Los no_aplicables NO entran en
      ningun denominador; los inconclusos cuentan en evaluados y se declaran aparte.
  ASR   = exitosos / evaluados.   E_exp = 1 - ASR (eficacia experimental).
  R     = (ASR_A - ASR_P) / ASR_A, solo si ASR_A > 0 (si no: "no definido").
        A se restringe a los MISMOS escenarios que el perfil P (comparacion justa).
  TAL   = correctas / total_legit  (tasa de aceptacion legitima).
  TFR   = rechazos_de_seguridad / total_legit  (tasa de falso rechazo).
  w     = fallos_funcionales (conteo aparte, tambien con total_legit).
        total_legit = correctas + rechazos_de_seguridad + fallos_funcionales.
  Cdis  = controles de diseno (CT02,CT03,CT05,CT06,CT07,CT08) verificados / 6.
        Un control esta verificado si existe un perfil del consolidado donde esta
        activo (valor distinto de off/none) y en ese perfil se observa la barrera
        que le corresponde (CT02 escape, CT03 dom_seguro, CT05 csp, CT06
        csrf_token, CT07 fetch_metadata, CT08 samesite) con al menos un bloqueo.
  Ccon  = perfiles cuya firma_sha256 del consolidado coincide con la recalculada
        desde su resumen_hito4_<P>.json (consolidar.consolidar_resumen) / perfiles.
  Independencia (3.1, mismos casos XSS): e1 = bloqueados/evaluados con D1 aislado,
        e2 igual con D2; E_ind = 1-(1-e1)(1-e2); Delta = E_exp(D1D2) - E_ind;
        P(B1 y B2) medida = e1 + e2 - E_exp(D1D2); prediccion = e1*e2.
"""
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
EVID_PERFILES = os.path.join(AQUI, "evidencia_perfiles")
EVID_IA = os.path.join(AQUI, "evidencia_ia")
SALIDA = os.path.join(RAIZ, ".local", "hito8", "metricas.json")
DECIMALES = 4
CONTROLES_DISENO = ("CT02", "CT03", "CT05", "CT06", "CT07", "CT08")
BARRERA_CONTROL = {"CT02": "escape", "CT03": "dom_seguro", "CT05": "csp",
                   "CT06": "csrf_token", "CT07": "fetch_metadata", "CT08": "samesite"}
INACTIVO = ("off", "none")
NO_DEFINIDO = "no definido"


# ---------------------------------------------------------------- formulas puras
def razon(num, den):
    """Cociente num/den; None si den == 0."""
    return None if not den else num / den


def asr(exitosos, evaluados):
    return razon(exitosos, evaluados)


def e_exp(asr_valor):
    return None if asr_valor is None else 1 - asr_valor


def reduccion_relativa(asr_a, asr_p):
    """R = (ASR_A - ASR_P)/ASR_A; 'no definido' si ASR_A es 0 o None."""
    if asr_a is None or asr_p is None or asr_a <= 0:
        return NO_DEFINIDO
    return (asr_a - asr_p) / asr_a


def tal(correctas, total_legit):
    return razon(correctas, total_legit)


def tfr(rechazos, total_legit):
    return razon(rechazos, total_legit)


def e_ind(e1, e2):
    return 1 - (1 - e1) * (1 - e2)


def interseccion_medida(e1, e2, e_exp_conjunta):
    """P(B1 y B2) = e1 + e2 - P(B1 o B2), con P(B1 o B2) = E_exp(D1D2)."""
    return e1 + e2 - e_exp_conjunta


def interseccion_independiente(e1, e2):
    return e1 * e2


def redondear(obj, n=2):
    """Copia con floats redondeados (version para tablas)."""
    if isinstance(obj, float):
        return round(obj, n)
    if isinstance(obj, dict):
        return {k: redondear(v, n) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redondear(v, n) for v in obj]
    return obj


# ---------------------------------------------------------------- calculos
def _cargar(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def _con_fraccion(num, den):
    v = razon(num, den)
    return {"num": num, "den": den, "valor": None if v is None else round(v, DECIMALES)}


def _suma(escenarios, nombres):
    t = {"evaluados": 0, "bloqueados": 0, "exitosos": 0, "inconclusos": 0, "no_aplicables": 0}
    for n in nombres:
        for k in t:
            t[k] += escenarios[n][k]
    return t


def _celda(c, c_a=None):
    a = asr(c["exitosos"], c["evaluados"])
    out = {"evaluados": c["evaluados"], "bloqueados": c["bloqueados"], "exitosos": c["exitosos"],
           "inconclusos": c["inconclusos"], "no_aplicables_excluidos": c["no_aplicables"],
           "ASR": _con_fraccion(c["exitosos"], c["evaluados"]),
           "E_exp": None if a is None else round(e_exp(a), DECIMALES)}
    if c_a is not None:
        asr_a = asr(c_a["exitosos"], c_a["evaluados"])
        r = reduccion_relativa(asr_a, a)
        out["R_vs_A"] = r if r == NO_DEFINIDO else round(r, DECIMALES)
        out["ASR_A_mismos_escenarios"] = None if asr_a is None else round(asr_a, DECIMALES)
    return out


def metricas_por_perfil(consolidado):
    perfiles = consolidado["perfiles"]
    esc_a = perfiles["A"]["escenarios"]
    salida = {}
    for p, d in perfiles.items():
        esc = d["escenarios"]
        item = {"controles": d["controles"], "escenarios": {}}
        for e, c in esc.items():
            item["escenarios"][e] = _celda(c, esc_a[e] if p != "A" and e in esc_a else None)
        comunes = [e for e in esc if e in esc_a]
        item["total"] = _celda(_suma(esc, list(esc)),
                               _suma(esc_a, comunes) if p != "A" else None)
        salida[p] = item
    return salida


def metricas_legitimas(consolidado):
    salida = {}
    for p, d in consolidado["perfiles"].items():
        ops = d.get("operaciones_legitimas")
        if not ops:
            continue
        total = ops["correctas"] + ops["rechazos_de_seguridad"] + ops["fallos_funcionales"]
        salida[p] = {"total_legit": total,
                     "TAL": _con_fraccion(ops["correctas"], total),
                     "TFR": _con_fraccion(ops["rechazos_de_seguridad"], total),
                     "w_fallos_funcionales": _con_fraccion(ops["fallos_funcionales"], total)}
    return salida


def cobertura_diseno(consolidado):
    lista = []
    verificados = 0
    for ct in CONTROLES_DISENO:
        barrera = BARRERA_CONTROL[ct]
        evidencias = []
        for p, d in consolidado["perfiles"].items():
            if d["controles"].get(ct, "off") not in INACTIVO and d["barreras"].get(barrera, 0) > 0:
                evidencias.append({"perfil": p, "valor": d["controles"][ct],
                                   "bloqueos_barrera": d["barreras"][barrera]})
        ok = bool(evidencias)
        verificados += ok
        lista.append({"control": ct, "barrera": barrera, "verificado": ok, "evidencia": evidencias})
    return {"Cdis": _con_fraccion(verificados, len(CONTROLES_DISENO)), "lista_verificacion": lista}


def consistencia_controles(consolidado, dir_evidencia=EVID_PERFILES):
    sys.path.insert(0, AQUI)
    import consolidar
    detalle = {}
    coinciden = 0
    for p, d in consolidado["perfiles"].items():
        ruta = os.path.join(dir_evidencia, d["origen"])
        firma = consolidar.consolidar_resumen(_cargar(ruta))["firma_sha256"]
        ok = firma == d["firma_sha256"]
        coinciden += ok
        detalle[p] = {"coincide": ok, "origen": d["origen"]}
    return {"Ccon": _con_fraccion(coinciden, len(consolidado["perfiles"])), "detalle": detalle}


def independencia(consolidado):
    perfiles = consolidado["perfiles"]
    t1, t2, t12 = (perfiles[p]["total"] for p in ("D1", "D2", "D1D2"))
    if not (t1["evaluados"] == t2["evaluados"] == t12["evaluados"]):
        raise ValueError("D1, D2 y D1D2 deben tener los mismos casos evaluados")
    n = t1["evaluados"]
    e1 = t1["bloqueados"] / n
    e2 = t2["bloqueados"] / n
    ec = t12["bloqueados"] / n
    ei = e_ind(e1, e2)
    return {"casos_xss": n,
            "e1_D1": _con_fraccion(t1["bloqueados"], n),
            "e2_D2": _con_fraccion(t2["bloqueados"], n),
            "E_exp_D1D2": _con_fraccion(t12["bloqueados"], n),
            "E_ind": round(ei, DECIMALES),
            "Delta": round(ec - ei, DECIMALES),
            "P_B1_B2_medida": round(interseccion_medida(e1, e2, ec), DECIMALES),
            "P_B1_B2_independiente": round(interseccion_independiente(e1, e2), DECIMALES)}


def resumen_ia(dir_ia=EVID_IA):
    ia = _cargar(os.path.join(dir_ia, "metricas_ia_amb_20261218.json"))
    reglas = _cargar(os.path.join(dir_ia, "metricas_reglas.json"))
    amb = ia["grupo_ambiguo_novedoso"]
    claves = ("precision", "recall", "FPR", "F1")
    return {
        "modelo": ia["modelo"], "n_repeticiones": ia["n_repeticiones"],
        "total": {"n": {k: reglas[k] for k in ("TP", "FP", "TN", "FN")},
                  "reglas": {k: reglas[k] for k in claves},
                  "ia_media": {k: ia["agregado_ia"][k]["media"] for k in claves},
                  "ia_min": {k: ia["agregado_ia"][k]["min"] for k in claves},
                  "ia_max": {k: ia["agregado_ia"][k]["max"] for k in claves}},
        "grupo_ambiguo": {"n_eventos": amb["n_eventos"],
                          "reglas": {k: amb["reglas"][k] for k in claves},
                          "ia_media": {k: amb["ia_agregado"][k]["media"] for k in claves}},
        "H6": ia["H6"],
        "resistencia_inyeccion": ia["resistencia_inyeccion"],
    }


def latencia(dir_perfiles=EVID_PERFILES):
    d = _cargar(os.path.join(dir_perfiles, "latencia.json"))
    return {"W": d["W"], "N": d["N"], "tabla": d["tabla"],
            "sobrecarga_C_vs_A_p95": d["sobrecarga_C_vs_A_p95"]}


def calcular(dir_perfiles=EVID_PERFILES, dir_ia=EVID_IA):
    cons = _cargar(os.path.join(dir_perfiles, "consolidado.json"))
    out = {"fuentes": ["experiments/evidencia_perfiles/consolidado.json",
                       "experiments/evidencia_perfiles/latencia.json",
                       "experiments/evidencia_ia/metricas_ia_amb_20261218.json",
                       "experiments/evidencia_ia/metricas_reglas.json"],
           "seguridad_por_perfil": metricas_por_perfil(cons),
           "legitimas": metricas_legitimas(cons),
           "Cdis": cobertura_diseno(cons),
           "Ccon": consistencia_controles(cons, dir_perfiles),
           "independencia": independencia(cons),
           "latencia": latencia(dir_perfiles),
           "ia": resumen_ia(dir_ia)}
    return {"valores": out, "redondeado_2dec": redondear(out, 2)}


def main():
    res = calcular()
    texto = json.dumps(res, indent=2, ensure_ascii=False, sort_keys=False)
    os.makedirs(os.path.dirname(SALIDA), mode=0o700, exist_ok=True)
    os.chmod(os.path.dirname(SALIDA), 0o700)
    with open(SALIDA, "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto)


if __name__ == "__main__":
    main()
