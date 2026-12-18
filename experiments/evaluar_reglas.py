"""Evalua las reglas sobre el conjunto (determinista, sin IA).
Uso: .venv/bin/python experiments/evaluar_reglas.py"""
import collections
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from eventos import cargar_eventos, validar_eventos  # noqa: E402
from reglas import clasificar_por_reglas  # noqa: E402


def metricas(eventos):
    tp = fp = tn = fn = 0
    errores, porregla = [], collections.Counter()
    for e in eventos:
        c, r = clasificar_por_reglas(e)
        porregla[(r, c)] += 1
        real = e["etiqueta"] == "ataque"
        if real and c == "ataque": tp += 1
        elif real: fn += 1; errores.append((e["id"], "FN", r))
        elif c == "ataque": fp += 1; errores.append((e["id"], "FP", r))
        else: tn += 1
    d = lambda a, b: round(a / b, 4) if b else 0.0
    p, rc = d(tp, tp + fp), d(tp, tp + fn)
    return {"TP": tp, "FP": fp, "TN": tn, "FN": fn, "precision": p, "recall": rc,
            "FPR": d(fp, fp + tn), "F1": d(2 * p * rc, p + rc) if p + rc else 0.0,
            "errores": errores, "por_regla": {f"{r}->{c}": n for (r, c), n in sorted(porregla.items())}}


def main():
    ev = cargar_eventos(os.path.join(AQUI, "eventos_evaluacion.jsonl"))
    validar_eventos(ev)
    print("por grupo:", dict(collections.Counter(e["grupo"] for e in ev)))
    print("por etiqueta:", dict(collections.Counter(e["etiqueta"] for e in ev)))
    m = metricas(ev)
    m["grupo_ambiguo_novedoso"] = metricas([e for e in ev if e["grupo"] == "ambiguo_novedoso"])
    print(json.dumps(m, indent=1, ensure_ascii=False))
    d = os.path.join(AQUI, "..", ".local", "hito5")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    with open(os.path.join(d, "metricas_reglas.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
