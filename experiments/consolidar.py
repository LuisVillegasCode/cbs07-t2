"""Consolidacion de los resumenes por perfil (hito 6) para el hito 8.

Lee ``resumen_<PERFIL>.json`` (salida de ``hito4_repair.py``, p. ej.
``.local/hito4/``) o ``resumen_hito4_<PERFIL>.json`` (respaldo versionado en
``experiments/evidencia_perfiles/``) y produce un consolidado por perfil y
escenario. Sin Django, sin red, sin secretos; la salida es determinista (sin
marcas de tiempo) para poder comparar corridas byte a byte.

Uso:
    .venv/bin/python experiments/consolidar.py [--dir D] [--perfiles A,B,C]
                                               [--salida RUTA]
Por defecto: --dir experiments/evidencia_perfiles y
--salida experiments/evidencia_perfiles/consolidado.json.

Definiciones (por perfil y escenario):
  evaluados      ataques ejecutados = bloqueados + exitosos + inconclusos.
  bloqueados     resultado "bloqueo".
  exitosos       resultado "exito" de un ataque (no de un control negativo).
  inconclusos    resultado "inconcluso".
  no_aplicables  resultado "no_aplicable" (exclusiones: ejecuta_en_A=false, V4,
                 V6 con Origin null); no cuentan como evaluados.
  controles_negativos_ok  controles NEG/V7 con resultado "no_exito" (correcto).
  regresiones    controles NEG/V7 con resultado "exito" (el control fallo).
Operaciones legitimas (solo B y C): correctas, rechazos_de_seguridad,
fallos_funcionales (mas el detalle por operacion).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
DIR_VERSIONADO = os.path.join(AQUI, "evidencia_perfiles")
SALIDA_DEFECTO = os.path.join(DIR_VERSIONADO, "consolidado.json")
ORDEN_PERFILES = ("A", "B", "S", "C", "D1", "D2", "D1D2", "M", "L", "G")
CONTEOS = ("evaluados", "bloqueados", "exitosos", "inconclusos", "no_aplicables",
           "controles_negativos_ok", "regresiones")
CONTEOS_LEGITIMAS = ("correctas", "rechazos_de_seguridad", "fallos_funcionales")
RESULTADOS = ("exito", "bloqueo", "no_aplicable", "inconcluso", "no_exito")
_RES_LEGIT = {"correcta": "correctas", "rechazo_de_seguridad": "rechazos_de_seguridad",
              "fallo_funcional": "fallos_funcionales"}

ESQUEMA = {
    "version": 1,
    "descripcion": "Consolidado por perfil y escenario de los resumenes de hito4_repair.py.",
    "estructura": {
        "perfiles": {
            "<PERFIL>": {
                "controles": "{CT02..CT08: valor} del perfil",
                "origen": "nombre del archivo de resumen de origen",
                "error_arnes": "str|null",
                "escenarios": {
                    "<ESC-xx>": {c: "int" for c in CONTEOS},
                },
                "total": {c: "int" for c in CONTEOS},
                "barreras": "{barrera: n} observadas en ataques bloqueados",
                "operaciones_legitimas": {
                    **{c: "int" for c in CONTEOS_LEGITIMAS},
                    "detalle": "{operacion: resultado}",
                    "_nota": "solo en perfiles con operaciones legitimas (B, C)",
                },
                "firma_sha256": "hash de (caso, resultado, barrera) ordenado; igual firma = mismos resultados",
            }
        },
        "perfiles_presentes": "lista ordenada de perfiles consolidados",
    },
    "definiciones": {
        "evaluados": "bloqueados + exitosos + inconclusos (ataques ejecutados)",
        "no_aplicables": "exclusiones aplicadas igual en todos los perfiles (ejecuta_en_A=false, V4); no cuentan como evaluados",
        "controles_negativos_ok": "controles NEG/V7 con resultado no_exito (resultado correcto)",
        "regresiones": "controles NEG/V7 que 'tuvieron exito' (fallo del control)",
    },
}


def _es_control(r):
    return r.get("familia_o_vector") in ("NEG", "V7")


def _vacio():
    return {c: 0 for c in CONTEOS}


def consolidar_resumen(resumen):
    """Consolida UN resumen (dict) de un perfil."""
    escenarios = {}
    total = _vacio()
    barreras = {}
    firma = []
    for r in resumen.get("resultados", []):
        esc = escenarios.setdefault(r["escenario"], _vacio())
        res = r["resultado"]
        for destino in (esc, total):
            if _es_control(r):
                if res == "no_exito":
                    destino["controles_negativos_ok"] += 1
                elif res == "exito":
                    destino["regresiones"] += 1
                elif res == "inconcluso":
                    destino["inconclusos"] += 1
                    destino["evaluados"] += 1
                elif res == "no_aplicable":
                    destino["no_aplicables"] += 1
            elif res == "bloqueo":
                destino["bloqueados"] += 1
                destino["evaluados"] += 1
            elif res == "exito":
                destino["exitosos"] += 1
                destino["evaluados"] += 1
            elif res == "inconcluso":
                destino["inconclusos"] += 1
                destino["evaluados"] += 1
            elif res == "no_aplicable":
                destino["no_aplicables"] += 1
        if res == "bloqueo":
            for b in r.get("barrera", []):
                barreras[b] = barreras.get(b, 0) + 1
        firma.append([r["caso"], res, sorted(r.get("barrera", []))])
    salida = {
        "controles": resumen.get("controles", {}),
        "error_arnes": resumen.get("error_arnes"),
        "escenarios": {k: escenarios[k] for k in sorted(escenarios)},
        "total": total,
        "barreras": {k: barreras[k] for k in sorted(barreras)},
        "firma_sha256": hashlib.sha256(
            json.dumps(sorted(firma), ensure_ascii=False).encode("utf-8")).hexdigest(),
    }
    ops = resumen.get("operaciones_legitimas")
    if ops is not None:
        leg = {c: 0 for c in CONTEOS_LEGITIMAS}
        detalle = {}
        for o in ops:
            leg[_RES_LEGIT.get(o["resultado"], "fallos_funcionales")] += 1
            detalle[o["operacion"]] = o["resultado"]
        leg["detalle"] = detalle
        salida["operaciones_legitimas"] = leg
    return salida


def _perfil_de_nombre(ruta):
    m = re.fullmatch(r"resumen_(?:hito4_)?([A-Za-z0-9]+)\.json", os.path.basename(ruta))
    return m.group(1) if m else None


def localizar_resumenes(directorio, perfiles=None):
    """{perfil: ruta}. Prefiere resumen_<P>.json sobre resumen_hito4_<P>.json."""
    encontrados = {}
    for patron in (r"resumen_hito4_([A-Za-z0-9]+)\.json", r"resumen_([A-Za-z0-9]+)\.json"):
        for ruta in sorted(glob.glob(os.path.join(directorio, "resumen_*.json"))):
            m = re.fullmatch(patron, os.path.basename(ruta))
            if m:  # la segunda pasada (resumen_<P>.json) prevalece
                encontrados[m.group(1)] = ruta
    if perfiles:
        encontrados = {p: r for p, r in encontrados.items() if p in perfiles}
    return {p: encontrados[p] for p in sorted(
        encontrados, key=lambda x: ORDEN_PERFILES.index(x) if x in ORDEN_PERFILES else 99)}


def consolidar_directorio(directorio, perfiles=None):
    rutas = localizar_resumenes(directorio, perfiles)
    if not rutas:
        raise FileNotFoundError(f"No hay resumenes en {directorio}")
    out = {"_esquema": ESQUEMA, "perfiles": {}}
    for p, ruta in rutas.items():
        with open(ruta, "r", encoding="utf-8") as f:
            resumen = json.load(f)
        c = consolidar_resumen(resumen)
        c["origen"] = os.path.basename(ruta)
        out["perfiles"][p] = c
    out["perfiles_presentes"] = list(out["perfiles"])
    return out


def validar_consolidado(c):
    """Devuelve lista de errores (vacia si valido)."""
    errores = []
    if "_esquema" not in c or "perfiles" not in c:
        return ["faltan _esquema/perfiles"]
    for p, d in c["perfiles"].items():
        for k in ("controles", "escenarios", "total", "barreras", "firma_sha256"):
            if k not in d:
                errores.append(f"{p}: falta {k}")
        for esc, cont in list(d.get("escenarios", {}).items()) + [("total", d.get("total", {}))]:
            if set(cont) != set(CONTEOS):
                errores.append(f"{p}/{esc}: claves {sorted(cont)}")
                continue
            if any(not isinstance(v, int) or v < 0 for v in cont.values()):
                errores.append(f"{p}/{esc}: conteos no enteros o negativos")
            if cont["evaluados"] != cont["bloqueados"] + cont["exitosos"] + cont["inconclusos"]:
                errores.append(f"{p}/{esc}: evaluados != bloqueados+exitosos+inconclusos")
        suma = _vacio()
        for cont in d.get("escenarios", {}).values():
            for k in CONTEOS:
                suma[k] += cont.get(k, 0)
        if d.get("total") and suma != d["total"]:
            errores.append(f"{p}: total no coincide con la suma de escenarios")
        leg = d.get("operaciones_legitimas")
        if leg is not None and not all(k in leg for k in CONTEOS_LEGITIMAS):
            errores.append(f"{p}: operaciones_legitimas incompleto")
    return errores


def escribir(c, salida):
    os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2, sort_keys=False)
        f.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=DIR_VERSIONADO)
    ap.add_argument("--perfiles", default=None, help="lista separada por comas")
    ap.add_argument("--salida", default=SALIDA_DEFECTO)
    a = ap.parse_args(argv)
    perfiles = [p for p in re.split(r"[,\s]+", a.perfiles) if p] if a.perfiles else None
    c = consolidar_directorio(a.dir, perfiles)
    errores = validar_consolidado(c)
    if errores:
        print("Consolidado invalido:", *errores, sep="\n  ", file=sys.stderr)
        return 1
    escribir(c, a.salida)
    print(f"Consolidado: {len(c['perfiles'])} perfiles ({', '.join(c['perfiles_presentes'])}) -> {a.salida}")
    for p, d in c["perfiles"].items():
        t = d["total"]
        print(f"  {p:5s} evaluados={t['evaluados']:3d} bloqueados={t['bloqueados']:3d} "
              f"exitosos={t['exitosos']:3d} inconclusos={t['inconclusos']} "
              f"no_aplicables={t['no_aplicables']} firma={d['firma_sha256'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
