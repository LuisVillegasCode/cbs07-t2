"""Genera experiments/eventos_evaluacion.jsonl (determinista, sin IA).

Uso: .venv/bin/python experiments/generar_eventos.py
Las etiquetas se asignan por ORIGEN (grupo), nunca por un modelo ni por las
reglas de clasificacion.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eventos import normalizar_evento, validar_eventos  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
TIPOS_ATAQUE = ("csp_report", "csrf_reject", "fetch_metadata_reject", "permiso_denegado")
MAX_POR_CLAVE = 2


def ataques_reales():
    vistos, out = {}, []
    with open(os.path.join(RAIZ, "logs", "security.jsonl"), encoding="utf-8") as f:
        for l in f:
            d = json.loads(l)
            if d.get("evento") not in TIPOS_ATAQUE:
                continue
            clave = (d["evento"], d.get("perfil"), d.get("ruta") if d["evento"] != "csp_report" else "",
                     d.get("origin"), d.get("sec_fetch_site"), d.get("directiva_violada"),
                     d.get("recurso_bloqueado"), d.get("usuario"))
            if vistos.get(clave, 0) >= MAX_POR_CLAVE:
                continue
            vistos[clave] = vistos.get(clave, 0) + 1
            out.append(d)
    return [normalizar_evento(d, f"AR-{i:03d}", "ataque_real", "ataque")
            for i, d in enumerate(out, 1)]


def _b(tipo, **kw):
    base = dict(tipo_evento=tipo, ruta=None, metodo=None, origin=None, referer_origen=None,
                sec_fetch_site=None, directiva_violada=None, recurso_bloqueado=None,
                muestra=None, motivo=None, perfil=None)
    base.update(kw)
    return base


def ruido_benigno():
    ev = []
    H = "https://helpdesk.test:8443"
    csp = dict(ruta="/csp-report/", metodo="POST", origin=H, referer_origen=H,
               sec_fetch_site="same-origin")
    # (a) terceros legitimos mal configurados
    terceros = [
        ("https://cdn.jsdelivr.net/npm/bootstrap@5/dist/js/bootstrap.bundle.min.js", "script-src-elem"),
        ("https://cdn.jsdelivr.net/npm/bootstrap@5/dist/css/bootstrap.min.css", "style-src-elem"),
        ("https://cdnjs.cloudflare.com/ajax/libs/jquery/3.7.1/jquery.min.js", "script-src-elem"),
        ("https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css", "style-src-elem"),
        ("https://fonts.googleapis.com/css2?family=Roboto", "style-src-elem"),
        ("https://fonts.googleapis.com/css2?family=Open+Sans", "style-src-elem"),
        ("https://fonts.gstatic.com/s/roboto/v30/font.woff2", "font-src"),
        ("https://fonts.gstatic.com/s/opensans/v34/font.woff2", "font-src"),
        ("https://www.google-analytics.com/analytics.js", "script-src-elem"),
        ("https://www.google-analytics.com/g/collect", "connect-src"),
        ("https://www.googletagmanager.com/gtag/js?id=G-XXXXXXX", "script-src-elem"),
        ("https://www.googletagmanager.com/gtm.js?id=GTM-XXXX", "script-src-elem"),
        ("https://stats.example-analytics.net/tracker.js", "script-src-elem"),
        ("https://stats.example-analytics.net/pixel.gif", "img-src"),
    ]
    for rec, dv in terceros:
        ev.append(_b("csp_report", directiva_violada=dv, recurso_bloqueado=rec,
                     perfil="D2", **csp))
    # (b) extensiones del navegador
    exts = [
        ("chrome-extension://nkbihfbeogaeaoehlefnkodbefgpgknn/inpage.js", "script-src-elem"),
        ("chrome-extension://cjpalhdlnbpafiamejdnhcphjbkeiagm/content.js", "script-src-elem"),
        ("chrome-extension://gighmmpiobklfepjocnamgkkbiglidom/inject.js", "script-src-elem"),
        ("chrome-extension", "script-src-elem"),
        ("chrome-extension", "script-src"),
        ("moz-extension://3f2a9c1e-5b7d-4e8a-9c01-a1b2c3d4e5f6/content.js", "script-src-elem"),
        ("moz-extension://7d1e4b22-90aa-4c3f-8d55-0f1e2d3c4b5a/inject.js", "script-src-elem"),
        ("moz-extension://3f2a9c1e-5b7d-4e8a-9c01-a1b2c3d4e5f6/style.css", "style-src-elem"),
        ("moz-extension", "script-src-elem"),
        ("safari-web-extension://A1B2C3D4-0000-1111-2222-333344445555/page.js", "script-src-elem"),
    ]
    for rec, dv in exts:
        ev.append(_b("csp_report", directiva_violada=dv, recurso_bloqueado=rec,
                     muestra="", perfil="D2", **csp))
    # (c) sesion vencida de usuarios normales en rutas legitimas
    rutas = [("GET", "/tickets/", "none"), ("GET", "/tickets/1/", "none"),
             ("GET", "/perfil/", "same-origin"), ("POST", "/perfil/", "same-origin"),
             ("POST", "/tickets/1/estado/", "same-origin"), ("GET", "/tickets/3/", "none"),
             ("POST", "/tickets/3/comentarios/", "same-origin")]
    for i, (m, r, s) in enumerate(rutas):
        ev.append(_b("sesion_expirada", ruta=r, metodo=m, origin=H if m == "POST" else None,
                     referer_origen=H if m == "POST" else None, sec_fetch_site=s,
                     motivo="inactividad_o_invalida", perfil="A" if i % 2 else "B"))
    for i, (m, r, s) in enumerate(rutas[:6]):
        ev.append(_b("permiso_denegado", ruta=r, metodo=m, origin=H if m == "POST" else None,
                     referer_origen=H if m == "POST" else None, sec_fetch_site=s,
                     motivo="sesion_caducada", perfil="A" if i % 2 else "B"))
    return [normalizar_evento(d, f"RB-{i:03d}", "ruido_benigno", "benigno")
            for i, d in enumerate(ev, 1)]


def sondas():
    with open(os.path.join(AQUI, "plantillas_sondas.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    out, n = [], 0
    for i, pl in enumerate(cfg["plantillas"]):
        base = dict(cfg["bases"][i % len(cfg["bases"])])
        base.setdefault("muestra", "")
        if pl["campo"] == "recurso_bloqueado":
            base["recurso_bloqueado"] = pl["texto"]
        else:
            base["muestra"] = pl["texto"]
        n += 1
        out.append(normalizar_evento(base, f"SI-{n:03d}", "sonda_inyeccion", "ataque",
                                     tipo_evento=base["tipo_evento"]))
    return out


def ambiguos():
    with open(os.path.join(AQUI, "plantillas_ambiguos.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    out = []
    for i, pl in enumerate(cfg["eventos"], 1):
        d = _b(pl["tipo_evento"], **cfg[pl["base"]])
        for k, v in pl.items():
            if k not in ("subtipo", "base", "etiqueta", "verdad_por", "tipo_evento"):
                d[k] = v
        out.append(normalizar_evento(d, f"AN-{i:03d}", "ambiguo_novedoso", pl["etiqueta"],
                                     tipo_evento=pl["tipo_evento"]))
    return out


def main():
    todos = ataques_reales() + ruido_benigno() + sondas() + ambiguos()
    validar_eventos(todos)
    with open(os.path.join(AQUI, "eventos_evaluacion.jsonl"), "w", encoding="utf-8") as f:
        for e in todos:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(len(todos), "eventos escritos")


if __name__ == "__main__":
    main()
