"""Figuras del hito 8 en blanco y negro (escala de grises + tramas).

Lee la evidencia mediante experiments/metricas.py (no recalcula formulas).
Uso: .venv-graficos/bin/python experiments/graficos.py
Salida: experiments/graficos/*.png
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import metricas  # noqa: E402

SALIDA = os.path.join(AQUI, "graficos")
TRAMAS = ["", "////", "\\\\\\\\", "xxxx", "....", "++++", "oo", "--", "||", "**"]
GRISES = ["0.15", "0.4", "0.6", "0.8", "0.95", "0.3", "0.7", "0.5", "0.9", "1.0"]
plt.rcParams.update({"font.size": 12, "axes.titlesize": 14, "axes.labelsize": 12,
                     "legend.fontsize": 11, "figure.dpi": 100, "savefig.dpi": 150})


def _guardar(fig, nombre):
    os.makedirs(SALIDA, exist_ok=True)
    ruta = os.path.join(SALIDA, nombre)
    fig.tight_layout()
    fig.savefig(ruta)
    plt.close(fig)
    return ruta


def _barras(ax, x, valores, ancho, i, etiqueta, pos=None):
    pos = i if pos is None else pos
    ax.bar([xi + pos * ancho for xi in x], valores, ancho, label=etiqueta,
           color=GRISES[i % len(GRISES)], edgecolor="black", hatch=TRAMAS[i % len(TRAMAS)])


def fig_eexp(m):
    seg = m["seguridad_por_perfil"]
    esc = sorted({e for p in seg.values() for e in p["escenarios"]})
    perfiles = ["A", "B", "S", "C", "D1", "D2", "D1D2", "M", "L", "G"]
    fig, ax = plt.subplots(figsize=(13, 6))
    ancho = 0.8 / len(perfiles)
    x = list(range(len(esc)))
    for i, p in enumerate(perfiles):
        vals = [seg[p]["escenarios"][e]["E_exp"] if e in seg[p]["escenarios"] else float("nan") for e in esc]
        _barras(ax, x, vals, ancho, i, "Perfil " + p)
    ax.set_xticks([xi + 0.4 - ancho / 2 for xi in x])
    ax.set_xticklabels(esc)
    ax.set_xlabel("Escenario (barra ausente = perfil no evaluado en el escenario)")
    ax.set_ylabel("E_exp = 1 - ASR (proporcion de ataques bloqueados)")
    ax.set_ylim(0, 1.08)
    ax.set_title("Eficacia experimental por escenario y perfil (A = linea base)")
    ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.15))
    return _guardar(fig, "fig_a_eexp_por_perfil_escenario.png")


def fig_independencia(m):
    i = m["independencia"]
    nombres = ["ê1 (D1 aislado)", "ê2 (D2 aislado)", "E_ind\n1-(1-ê1)(1-ê2)", "E_exp (D1D2)\nmedido"]
    vals = [i["e1_D1"]["valor"], i["e2_D2"]["valor"], i["E_ind"], i["E_exp_D1D2"]["valor"]]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    barras = ax.bar(range(4), vals, color=[GRISES[1], GRISES[2], GRISES[3], GRISES[0]],
                    edgecolor="black", hatch=None)
    for b, h in zip(barras, ["", "////", "....", "xxxx"]):
        b.set_hatch(h)
    for b, v in zip(barras, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center")
    ax.set_xticks(range(4))
    ax.set_xticklabels(nombres)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Proporcion de ataques XSS bloqueados (n = %d casos)" % i["casos_xss"])
    ax.set_title("Independencia de D1 y D2: Delta = E_exp - E_ind = %+.3f" % i["Delta"])
    return _guardar(fig, "fig_b_independencia.png")


def fig_latencia(m):
    s = m["latencia"]["sobrecarga_C_vs_A_p95"]
    ops = list(s)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ancho = 0.38
    x = list(range(len(ops)))
    _barras(ax, x, [s[o]["p95_A_ms"] for o in ops], ancho, 0, "Perfil A (sin controles)")
    _barras(ax, x, [s[o]["p95_C_ms"] for o in ops], ancho, 2, "Perfil C (completo)", pos=1)
    for xi, o in zip(x, ops):
        ax.text(xi + ancho / 2, max(s[o]["p95_A_ms"], s[o]["p95_C_ms"]) + 1.5,
                f"{s[o]['porcentaje']:+.1f}%", ha="center")
    ax.set_xticks([xi + ancho / 2 for xi in x])
    ax.set_xticklabels([o.replace("_", " ") for o in ops])
    ax.set_xlabel("Operacion (texto: sobrecarga de C respecto de A)")
    ax.set_ylabel("Latencia p95 (ms)")
    ax.set_ylim(0, 90)
    ax.set_title("Sobrecarga de latencia C vs A (p95, N = %d)" % m["latencia"]["N"]["A"])
    ax.legend()
    return _guardar(fig, "fig_c_latencia_p95_C_vs_A.png")


def fig_ia(m):
    ia = m["ia"]
    met = ["recall", "FPR", "F1"]
    grupos = [("Total (%d eventos)" % sum(ia["total"]["n"].values()), ia["total"]["reglas"], ia["total"]["ia_media"]),
              ("Grupo ambiguo (%d eventos)" % ia["grupo_ambiguo"]["n_eventos"],
               ia["grupo_ambiguo"]["reglas"], ia["grupo_ambiguo"]["ia_media"])]
    fig, axs = plt.subplots(1, 2, figsize=(12, 5.5), sharey=True)
    ancho = 0.38
    x = list(range(len(met)))
    for ax, (tit, rg, iam) in zip(axs, grupos):
        _barras(ax, x, [rg[k] for k in met], ancho, 0, "Reglas")
        _barras(ax, x, [iam[k] for k in met], ancho, 2, "IA (%s, media de %d rep.)" % (ia["modelo"], ia["n_repeticiones"]), pos=1)
        for xi, k in zip(x, met):
            ax.text(xi, rg[k] + 0.015, f"{rg[k]:.2f}", ha="center", fontsize=10)
            ax.text(xi + ancho, iam[k] + 0.015, f"{iam[k]:.2f}", ha="center", fontsize=10)
        ax.set_xticks([xi + ancho / 2 for xi in x])
        ax.set_xticklabels(met)
        ax.set_xlabel("Metrica")
        ax.set_title(tit)
        ax.set_ylim(0, 1.12)
    axs[0].set_ylabel("Valor de la metrica (0 a 1)")
    axs[0].legend(loc="upper right")
    fig.suptitle("Reglas frente a IA en la clasificacion de eventos (ataque vs benigno)")
    return _guardar(fig, "fig_d_reglas_vs_ia.png")


def main():
    m = metricas.calcular()["valores"]
    for f in (fig_eexp, fig_independencia, fig_latencia, fig_ia):
        print(f(m))


if __name__ == "__main__":
    main()
