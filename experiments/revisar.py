"""Aprobacion humana de las recomendaciones del analizador (hito 5).

Vuelca las recomendaciones de una corrida (``.local/hito5/salidas_llm_<marca>_rep<N>.jsonl``)
para que una PERSONA las ACEPTE o RECHACE una a una. Nada se aplica
automaticamente: aceptar solo deja constancia en
``.local/hito5/decisiones_<marca>.jsonl``; cualquier cambio en un control lo
hace despues una persona, por el procedimiento normal del proyecto.

Que es asistido por IA y que sigue determinista:
  * ASISTIDO POR IA: la clasificacion sugerida y el texto de la recomendacion
    (analisis por lotes, fuera de linea, solo sugerencias).
  * DETERMINISTA (sin IA): la autorizacion y la proteccion en los controles
    CT-02..CT-08 y la decision final, que es humana.
Este modulo no importa Django ni la aplicacion; no llama al modelo.

Modos:
  --informe          genera el informe de revision (stdout, y --salida si se da); sin stdin.
  (sin --informe)    CLI interactiva: pide a/r/s (aceptar/rechazar/saltar) por evento.
Opciones: --marca M --rep N --solo-ataques --revisor NOMBRE
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(os.path.dirname(AQUI), ".local", "hito5")
AVISO = ("AVISO: las recomendaciones son SUGERENCIAS de un modelo, texto para revision humana. "
         "No se aplican automaticamente. La autorizacion/proteccion sigue siendo determinista "
         "(controles CT-02..CT-08).")


def _ultima_marca():
    marcas = sorted({m.group(1) for p in glob.glob(os.path.join(DIR, "salidas_llm_*_rep*.jsonl"))
                     for m in [re.match(r"salidas_llm_(.+)_rep\d+\.jsonl", os.path.basename(p))] if m})
    return marcas[-1] if marcas else None


def cargar_recomendaciones(marca, rep):
    ruta = os.path.join(DIR, f"salidas_llm_{marca}_rep{rep}.jsonl")
    recs = []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            lote = json.loads(linea)
            for ev in lote["eventos"]:
                recs.append({"id": ev["id"], "salida": ev["salida"], "error_formato": ev["error_formato"],
                             "modelo": lote["modelo"]})
    return recs


def informe(recs, marca, rep, solo_ataques=False):
    out = [f"# Informe de recomendaciones para revision humana (marca {marca}, repeticion {rep})",
           "", AVISO, ""]
    for r in recs:
        s = r["salida"]
        if s is None:
            out += [f"- {r['id']}: ERROR DE FORMATO ({r['error_formato']}); sin recomendacion."]
            continue
        if solo_ataques and s["clasificacion"] != "ataque":
            continue
        out += [f"## {r['id']}  [IA sugiere: {s['clasificacion']}]",
                f"- patron: {s['patron']}", f"- recomendacion (sugerencia IA): {s['recomendacion']}",
                f"- justificacion: {s['justificacion']}", "- decision humana: PENDIENTE", ""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--marca")
    ap.add_argument("--rep", type=int, default=1)
    ap.add_argument("--informe", action="store_true", help="no interactivo: solo genera el informe")
    ap.add_argument("--salida", help="archivo donde guardar el informe")
    ap.add_argument("--solo-ataques", action="store_true")
    ap.add_argument("--revisor", default="anonimo")
    a = ap.parse_args(argv)
    marca = a.marca or _ultima_marca()
    if not marca:
        print("ERROR: no hay salidas_llm_*.jsonl", file=sys.stderr)
        return 2
    recs = cargar_recomendaciones(marca, a.rep)
    texto = informe(recs, marca, a.rep, a.solo_ataques)
    if a.informe:
        print(texto)
        if a.salida:
            with open(a.salida, "w", encoding="utf-8") as f:
                f.write(texto + "\n")
            os.chmod(a.salida, 0o600)
        return 0
    print(AVISO)
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    ruta = os.path.join(DIR, f"decisiones_{marca}.jsonl")
    with open(ruta, "a", encoding="utf-8") as f:
        for r in recs:
            s = r["salida"]
            if s is None or (a.solo_ataques and s["clasificacion"] != "ataque"):
                continue
            print(f"\n[{r['id']}] IA sugiere: {s['clasificacion']} | patron: {s['patron']}\n"
                  f"  recomendacion: {s['recomendacion']}\n  justificacion: {s['justificacion']}")
            while True:
                try:
                    op = input("  (a)ceptar / (r)echazar / (s)altar / (q)uit: ").strip().lower()
                except EOFError:
                    op = "q"
                if op in ("a", "r", "s", "q"):
                    break
            if op == "q":
                break
            if op == "s":
                continue
            f.write(json.dumps({
                "marca": marca, "repeticion": a.rep, "id": r["id"],
                "decision": "aceptada" if op == "a" else "rechazada",
                "recomendacion": s["recomendacion"], "revisor": a.revisor,
                "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
                "aplicada_automaticamente": False,
            }, ensure_ascii=False) + "\n")
    os.chmod(ruta, 0o600)
    print("decisiones en", ruta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
