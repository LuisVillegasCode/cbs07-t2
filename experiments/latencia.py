"""Instrumentacion de latencia (hito 6: se CONSTRUYE aqui, se MIDE en el hito 7).

Mide el tiempo CLIENTE (urllib) a traves de Caddy (https://helpdesk.test:8443,
CA de .local/caddy-root.crt, verificacion de certificado activa) de las
operaciones LEGITIMAS, con una sesion real (login de la cuenta "soporte"),
cookies de sesion y token CSRF:

  busqueda          GET  /tickets/?q=<texto benigno>
  detalle           GET  /tickets/1/            (con comentarios)
  comentario        POST /tickets/1/comentarios/ (texto benigno)
  cambio_estado     POST /tickets/1/estado/      (alterna cerrado/abierto)
  editar_perfil     POST /perfil/                (texto benigno)

Protocolo: calentamiento (W solicitudes por operacion, no se registran) y N
solicitudes secuenciales por operacion; se reportan p50 y p95 (rango mas
cercano). Los POST no siguen la redireccion (se mide la respuesta de la
operacion; 302 = exito). W y N salen de experiments/protocolo.json
(repeticiones.latencia; --piloto usa latencia_piloto) y se pueden sobrescribir
con --w/--n o LATENCIA_W/LATENCIA_N.

Uso (lo normal es scripts/latencia.sh <PERFIL>, que arranca el lanzador):
    LAB_PROFILE=A LAB_DB_PATH=.local/bases/navegador.sqlite3 \\
        .venv/bin/python experiments/latencia.py [--piloto] [--n 5] [--w 3]
    .venv/bin/python experiments/latencia.py --resumen A,B,C   # sobrecarga C vs A

Resultados: .local/latencia/latencia_<perfil>_<ts>.json. Esto es PILOTAJE: la
medicion definitiva es del hito 7. Sin secretos en la salida (no se guardan
contrasenas, cookies ni tokens).
"""
import argparse
import glob
import http.cookiejar
import json
import math
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
BASE = "https://helpdesk.test:8443"
CA = os.path.join(RAIZ, ".local", "caddy-root.crt")
CREDENCIALES = os.path.join(RAIZ, ".local", "credenciales_laboratorio.json")
SALIDA = os.path.join(RAIZ, ".local", "latencia")
CUENTA = "soporte"
BENIGNO = "Consulta de rendimiento: ¿se puede revisar el acceso? 3 > 2"
BENIGNO_PERFIL = "Soporte Latencia"
OPERACIONES = ("busqueda", "detalle", "comentario", "cambio_estado", "editar_perfil")
TOKEN_RE = re.compile(r'name="csrfmiddlewaretoken"\s+value="([^"]+)"')


def base_de_pruebas():
    bruto = os.environ.get("LAB_DB_PATH", "").strip()
    if not bruto:
        sys.exit("LAB_DB_PATH no esta definido: se niega a usar la base de trabajo.")
    ruta = os.path.realpath(os.path.join(RAIZ, bruto))
    if ruta == os.path.realpath(os.path.join(RAIZ, "db.sqlite3")):
        sys.exit("LAB_DB_PATH apunta a db.sqlite3: se niega a ejecutarse.")
    if os.path.dirname(ruta) != os.path.realpath(os.path.join(RAIZ, ".local", "bases")) \
            or not ruta.endswith(".sqlite3"):
        sys.exit("LAB_DB_PATH debe ser .local/bases/<nombre>.sqlite3.")
    if not os.path.isfile(ruta):
        sys.exit(f"No existe la base {bruto}.")
    return ruta


def cargar_protocolo():
    with open(os.path.join(AQUI, "protocolo.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def percentil(valores, p):
    """Percentil por rango mas cercano (valores no vacios)."""
    orden = sorted(valores)
    k = max(1, math.ceil(p / 100 * len(orden)))
    return orden[k - 1]


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Cliente:
    def __init__(self):
        ctx = ssl.create_default_context(cafile=CA)  # verificacion activa
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies),
            urllib.request.HTTPSHandler(context=ctx), _SinRedireccion())
        self.perfil_activo = None

    def pedir(self, metodo, ruta, datos=None, seguir=False):
        """Devuelve (estado, cuerpo, ms). Mide hasta recibir el cuerpo."""
        cabeceras = {"Accept": "text/html", "Referer": BASE + "/"}
        cuerpo = None
        if datos is not None:
            cuerpo = urllib.parse.urlencode(datos).encode()
            cabeceras["Content-Type"] = "application/x-www-form-urlencoded"
            cabeceras["Origin"] = BASE
            cabeceras["Sec-Fetch-Site"] = "same-origin"
        req = urllib.request.Request(BASE + ruta, data=cuerpo, headers=cabeceras, method=metodo)
        t0 = time.perf_counter()
        try:
            r = self.opener.open(req, timeout=30)
            texto = r.read().decode("utf-8", "replace")
            estado, hdr = r.status, r.headers
        except urllib.error.HTTPError as e:
            texto = e.read().decode("utf-8", "replace")
            estado, hdr = e.code, e.headers
        ms = (time.perf_counter() - t0) * 1000
        self.perfil_activo = hdr.get("X-Lab-Profile") or self.perfil_activo
        return estado, texto, ms

    def token(self, ruta):
        estado, texto, _ = self.pedir("GET", ruta)
        m = TOKEN_RE.search(texto)
        if estado != 200 or not m:
            raise RuntimeError(f"no se pudo obtener el token CSRF de {ruta} (estado {estado})")
        return m.group(1)

    def login(self, usuario, clave):
        token = self.token("/login/")
        estado, _, _ = self.pedir("POST", "/login/", {
            "username": usuario, "password": clave,
            "csrfmiddlewaretoken": token, "next": "/tickets/"})
        if estado != 302:
            raise RuntimeError(f"login fallido (estado {estado})")


def medir(perfil, w, n):
    with open(CREDENCIALES, "r", encoding="utf-8") as f:
        clave = json.load(f)[CUENTA]
    c = Cliente()
    c.login(CUENTA, clave)
    if c.perfil_activo != perfil:
        raise RuntimeError(f"X-Lab-Profile={c.perfil_activo!r} no coincide con LAB_PROFILE={perfil!r}")
    # Token tras el login (la sesion rota la clave al autenticarse).
    tok_ticket = c.token("/tickets/1/")
    tok_perfil = c.token("/perfil/")
    estado_ticket = {"siguiente": "cerrado"}

    def op_busqueda():
        return c.pedir("GET", "/tickets/?" + urllib.parse.urlencode({"q": BENIGNO}))

    def op_detalle():
        return c.pedir("GET", "/tickets/1/")

    def op_comentario():
        return c.pedir("POST", "/tickets/1/comentarios/", {
            "contenido": BENIGNO, "csrfmiddlewaretoken": tok_ticket})

    def op_estado():
        nuevo = estado_ticket["siguiente"]
        r = c.pedir("POST", "/tickets/1/estado/", {
            "estado": nuevo, "csrfmiddlewaretoken": tok_ticket})
        if r[0] == 302:
            estado_ticket["siguiente"] = "abierto" if nuevo == "cerrado" else "cerrado"
        return r

    def op_perfil():
        return c.pedir("POST", "/perfil/", {
            "nombre_visible": BENIGNO_PERFIL, "firma": "", "csrfmiddlewaretoken": tok_perfil})

    ops = {"busqueda": (op_busqueda, 200), "detalle": (op_detalle, 200),
           "comentario": (op_comentario, 302), "cambio_estado": (op_estado, 302),
           "editar_perfil": (op_perfil, 302)}
    resultado = {}
    for nombre in OPERACIONES:
        fn, esperado = ops[nombre]
        for _ in range(w):
            fn()
        muestras, estados = [], {}
        for _ in range(n):
            estado, _, ms = fn()
            estados[str(estado)] = estados.get(str(estado), 0) + 1
            if estado == esperado:
                muestras.append(round(ms, 3))
        entrada = {"estado_esperado": esperado, "estados": estados,
                   "n_validas": len(muestras), "muestras_ms": muestras}
        if muestras:
            entrada.update({"p50_ms": round(percentil(muestras, 50), 3),
                            "p95_ms": round(percentil(muestras, 95), 3)})
        resultado[nombre] = entrada
    return resultado


def resumir(perfiles):
    """Lee el archivo mas reciente por perfil y calcula la sobrecarga de C vs A."""
    datos = {}
    for p in perfiles:
        archivos = sorted(glob.glob(os.path.join(SALIDA, f"latencia_{p}_*.json")))
        if not archivos:
            sys.exit(f"No hay latencia_{p}_*.json en {SALIDA}")
        with open(archivos[-1], "r", encoding="utf-8") as f:
            datos[p] = json.load(f)
    tabla = {p: {op: {k: d["operaciones"][op].get(k) for k in ("p50_ms", "p95_ms")}
                 for op in OPERACIONES} for p, d in datos.items()}
    sobrecarga = {}
    if "A" in datos and "C" in datos:
        for op in OPERACIONES:
            a, cc = tabla["A"][op].get("p95_ms"), tabla["C"][op].get("p95_ms")
            if a and cc is not None:
                sobrecarga[op] = {"p95_A_ms": a, "p95_C_ms": cc,
                                  "diferencia_ms": round(cc - a, 3),
                                  "porcentaje": round((cc - a) / a * 100, 1)}
    salida = {"tipo": "pilotaje" if all(d.get("pilotaje") for d in datos.values()) else "medicion",
              "generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "W": {p: d["W"] for p, d in datos.items()}, "N": {p: d["N"] for p, d in datos.items()},
              "tabla": tabla, "sobrecarga_C_vs_A_p95": sobrecarga,
              "nota": "Pilotaje del hito 6 (N pequenio): NO es la medicion definitiva (hito 7)."}
    os.makedirs(SALIDA, exist_ok=True)
    ruta = os.path.join(SALIDA, "resumen_" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=2)
    print(f"{'operacion':15s}" + "".join(f"{p+' p50/p95 (ms)':>22s}" for p in datos)
          + ("   C vs A p95" if sobrecarga else ""))
    for op in OPERACIONES:
        fila = f"{op:15s}"
        for p in datos:
            t = tabla[p][op]
            fila += f"{str(t['p50_ms']) + ' / ' + str(t['p95_ms']):>22s}"
        if op in sobrecarga:
            s = sobrecarga[op]
            fila += f"   {s['diferencia_ms']:+.2f} ms ({s['porcentaje']:+.1f}%)"
        print(fila)
    print(f"Resumen en {ruta}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--piloto", action="store_true", help="usa latencia_piloto de protocolo.json")
    ap.add_argument("--w", type=int, default=None)
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--resumen", default=None, help="perfiles separados por comas (p. ej. A,B,C)")
    a = ap.parse_args(argv)
    if a.resumen:
        return resumir([p for p in a.resumen.split(",") if p])
    perfil = os.environ.get("LAB_PROFILE", "").strip()
    if not perfil:
        sys.exit("LAB_PROFILE no esta definido (usa scripts/latencia.sh <PERFIL>).")
    base_de_pruebas()
    rep = cargar_protocolo()["repeticiones"]
    cfg = rep["latencia_piloto"] if a.piloto else rep["latencia"]
    w = a.w if a.w is not None else int(os.environ.get("LATENCIA_W") or cfg["calentamiento_W"])
    n = a.n if a.n is not None else int(os.environ.get("LATENCIA_N") or cfg["solicitudes_N"])
    if w < 0 or n < 1:
        sys.exit("W debe ser >= 0 y N >= 1.")
    print(f"Latencia: perfil={perfil} W={w} N={n} {'(PILOTO)' if a.piloto else ''}", flush=True)
    ops = medir(perfil, w, n)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    salida = {"perfil": perfil, "generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "W": w, "N": n, "pilotaje": bool(a.piloto), "cuenta": CUENTA,
              "via": BASE + " (Caddy, verificacion TLS activa)",
              "nota": "Pilotaje del hito 6; la medicion definitiva es del hito 7.",
              "operaciones": ops}
    os.makedirs(SALIDA, mode=0o700, exist_ok=True)
    ruta = os.path.join(SALIDA, f"latencia_{perfil}_{ts}.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=2)
    for op in OPERACIONES:
        o = ops[op]
        print(f"  {op:15s} p50={o.get('p50_ms')} ms p95={o.get('p95_ms')} ms "
              f"(validas {o['n_validas']}/{n}, estados {o['estados']})")
    print(f"Resultados en {ruta}")
    return 0 if all(ops[op]["n_validas"] == n for op in OPERACIONES) else 2


if __name__ == "__main__":
    sys.exit(main())
