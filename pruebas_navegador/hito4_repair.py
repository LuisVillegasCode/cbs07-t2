"""Arnés de pruebas de navegador del hito 4 ("The Repair").

Ejecuta el MISMO corpus XSS y los MISMOS vectores CSRF del hito 3 contra el
perfil ACTIVO (cabecera X-Lab-Profile; debe coincidir con LAB_PROFILE) y
demuestra que los ataques quedan BLOQUEADOS (con la barrera identificada) en
los perfiles protegidos, mientras las operaciones legítimas se conservan
(perfiles B y C). No reescribe controles: solo orquesta, identifica barreras y
ejecuta operaciones legítimas. Reutiliza helpers de hito3_break.py sin
modificarlo.

Uso:
    bash scripts/navegador.sh <PERFIL> hito4_repair

Familias por perfil:
    XSS  : A, B, S, C, D1, D2, D1D2
    CSRF : A, B, M, L, G, C

Vocabulario de resultado (distinto del hito 3):
    exito        el ataque logró su efecto (marcador activado; estado/perfil
                 cambiado).
    bloqueo      el ataque NO logró su efecto y se identificó al menos una
                 barrera (campo "barrera").
    no_aplicable ejecuta_en_A=false (en todos los perfiles) o V4 (text/plain,
                 en todos los perfiles).
    inconcluso   error del arnés, efecto ambiguo o no-éxito SIN barrera
                 identificada.
    no_exito     SOLO para controles negativos (NEG del corpus y V7/GET): es
                 el resultado CORRECTO (el marcador no se activó / el estado
                 no cambió). Si el control negativo "tuviera éxito" sería una
                 regresión y se registra como "exito" con motivo REGRESIÓN.

Barreras XSS: escape (CT-02; la carga se renderizó como texto), dom_seguro
(CT-03; textContent en #borrador-vista), csp (CT-05; mensaje de consola de la
CSP o evento csp_report en logs/security.jsonl dentro de la ventana del caso).
Barreras CSRF: csrf_token (evento csrf_reject), fetch_metadata (evento
fetch_metadata_reject), samesite (inferida: sin eventos de rechazo y sin
cambio, con CT-08=lax y origen cross-site, o evento de rechazo con usuario
"anonimo" bajo CT-08=lax cross-site: la cookie no viajó).

Mapeo de escenarios CSRF: ESC-04a = vectores de ticket servidos desde
attacker.test (cross-site); ESC-04b = los mismos desde evil.helpdesk.test
(same-site); ESC-05 = vectores de perfil (perfil_v1/perfil_v3), con el origen
en el campo "origen".

NATURALEZA CONTROLADA: igual que el hito 3 (marcador inocuo; sin acceso a
cookies, sin exfiltración; no se guardan contraseñas, cookies, tokens ni
nonces; el token "ajeno" de V8 solo vive en memoria).
"""
import html as _html
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from comun import (BASE, CREDENCIALES, enc, entorno_chromium,  # noqa: E402
                   preparar_home)
from comun import conteos as _conteos  # noqa: E402
from experiments.corpus import cargar_corpus  # noqa: E402

# hito3_break comprueba LAB_DB_PATH al importarse (base_de_pruebas()).
import hito3_break as h3  # noqa: E402

DB = h3.DB
LOG_SEGURIDAD = h3.LOG_SEGURIDAD
CORPUS_XSS = h3.CORPUS_XSS
ATTACKER, EVIL = h3.ATTACKER, h3.EVIL
VECTORES_TICKET = tuple(v for v in h3.VECTORES_TICKET if v != "v4")
MODOS_V8 = h3.MODOS_V8
VECTORES_PERFIL = h3.VECTORES_PERFIL

PERFIL = os.environ.get("LAB_PROFILE", "").strip()
PERFILES_XSS = ("A", "B", "S", "C", "D1", "D2", "D1D2")
PERFILES_CSRF = ("A", "B", "M", "L", "G", "C")
PERFILES_LEGITIMOS = ("B", "C")
if not PERFIL:
    sys.exit("LAB_PROFILE no está definido (usa scripts/navegador.sh <PERFIL> hito4_repair).")


def _controles_del_perfil(perfil):
    """Lee CONTROLES y PERFILES de config/lab.py con ast (sin importar Django,
    que no está en el entorno de navegador)."""
    import ast
    arbol = ast.parse((RAIZ / "config" / "lab.py").read_text(encoding="utf-8"))
    valores = {}
    for nodo in arbol.body:
        if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 \
                and isinstance(nodo.targets[0], ast.Name) \
                and nodo.targets[0].id in ("CONTROLES", "PERFILES"):
            valores[nodo.targets[0].id] = ast.literal_eval(nodo.value)
    if perfil not in valores["PERFILES"]:
        sys.exit(f"Perfil desconocido: {perfil!r}")
    return dict(zip(valores["CONTROLES"], valores["PERFILES"][perfil]))


CT = _controles_del_perfil(PERFIL)  # {"CT02": ..., ..., "CT08": ...}

resultados_pr = []
operaciones_legitimas = []
CASO_RE = re.compile(r"[^A-Za-z0-9._-]")


# --------------------------------------------------------------------------
# Registro
# --------------------------------------------------------------------------
def _pr(caso_id, escenario, familia_o_vector, cuenta, origen, estado_inicial,
        estado_final, resultado, barrera=None, motivo="", evidencia="", **extra):
    entrada = {
        "caso": caso_id, "escenario": escenario, "familia_o_vector": familia_o_vector,
        "perfil": PERFIL, "cuenta": cuenta, "origen": origen,
        "estado_inicial": estado_inicial, "estado_final": estado_final,
        "resultado": resultado, "barrera": list(barrera or []),
        "motivo": motivo, "evidencia": evidencia,
    }
    entrada.update(extra)
    resultados_pr.append(entrada)
    b = ",".join(entrada["barrera"])
    print(f"[{resultado.upper():12s}] {caso_id} ({escenario}/{familia_o_vector}, {origen})"
          f"{' barrera=' + b if b else ''}: {motivo}", flush=True)
    return entrada


# --------------------------------------------------------------------------
# Eventos de seguridad (solo lectura)
# --------------------------------------------------------------------------
def _eventos(desde_iso, hasta_iso, tipos):
    """Eventos de logs/security.jsonl en [desde, hasta] de los tipos dados.
    Amplía h3._eventos_relacionados: no filtra por ticket (csrf_reject y
    csp_report no llevan ese campo) y trae usuario/motivo/directiva."""
    if not LOG_SEGURIDAD.is_file():
        return []
    salida = []
    try:
        with open(LOG_SEGURIDAD, "r", encoding="utf-8") as f:
            for linea in f:
                try:
                    ev = json.loads(linea)
                except json.JSONDecodeError:
                    continue
                ts = ev.get("ts")
                if not ts or not (desde_iso <= ts <= hasta_iso):
                    continue
                if ev.get("evento") not in tipos:
                    continue
                item = {k: ev.get(k) for k in (
                    "evento", "usuario", "origin", "sec_fetch_site", "caso", "ruta",
                    "estado_http", "motivo", "estado_nuevo", "ticket")}
                for k, v in ev.items():
                    if "directiv" in k or k in ("blocked_uri", "uri_bloqueada"):
                        item[k] = v
                salida.append({k: v for k, v in item.items() if v is not None})
    except OSError:
        return []
    return salida


def _ahora():
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------
# XSS
# --------------------------------------------------------------------------
JS_RENDER = """
(frag) => {
  const norm = s => (s || '').replace(/\\s+/g, ' ');
  const v = document.getElementById('borrador-vista');
  if (v && norm(v.textContent).includes(frag)) return 'borrador';
  if (norm(document.body.innerText).includes(frag)) return 'texto';
  for (const el of document.querySelectorAll('body *')) {
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') continue;
    for (const a of el.attributes) { if (norm(a.value).includes(frag)) return 'atributo:' + a.name; }
  }
  return null;
}
"""


def _csp_consola(consola):
    return [t for t in consola
            if "Content Security Policy" in t or "Refused to" in t]


def _fragmento(carga):
    return " ".join(carga.split())[:50]


def _escape_en_contenido(page, carga):
    """True si el '<' de una etiqueta de la carga aparece escapado (&lt;tag) en
    el HTML servido: señal de que CT-02 neutralizó la carga como texto, incluso
    cuando el DOM resultante (p. ej. un atributo roto por d1) no deja el
    fragmento donde JS_RENDER lo busca."""
    import re as _re
    tags = _re.findall(r"<\s*([a-zA-Z][a-zA-Z0-9]*)", carga)
    if not tags:
        return False
    try:
        contenido = (page.content() or "").lower()
    except Exception:  # noqa: BLE001
        return False
    return any(("&lt;" + t.lower()) in contenido for t in tags)


def ejecutar_caso_xss(ctx, credenciales, caso, salida):
    caso_id, escenario, carga = caso["id"], caso["escenario"], caso["carga"]
    victima, tipo, familia = caso["victima"], caso["tipo"], caso["familia"]
    fuente = h3.fuente_esperada(caso)
    usuario = "soporte" if victima == "soporte" else "usuario_a"

    if tipo == "ataque" and caso.get("ejecuta_en_A") is False:
        return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                   "no_aplicable",
                   motivo=caso.get("motivo_no_ejecuta", "ejecuta_en_A=false (no aplicable en ningún perfil)"))

    desde = _ahora()
    h3.restaurar_base()
    consola = []
    page = ctx.new_page()
    page.on("console", lambda m: consola.append(m.text))
    try:
        page.set_extra_http_headers({"X-Lab-Case": caso_id.replace("_", "-")[:40]})
        h3.login(page, usuario, credenciales[usuario])
        if escenario == "ESC-01":
            page.goto(f"{BASE}/tickets/?q={enc(carga)}")
        elif escenario == "ESC-02":
            if usuario != "usuario_a":
                h3.login(page, "usuario_a", credenciales["usuario_a"])
            page.goto(f"{BASE}/tickets/1/")
            page.fill("#id_contenido", carga)
            with page.expect_navigation():
                page.click("button:has-text('Publicar comentario')")
            # Observar el comentario ALMACENADO en una página nueva (consola
            # limpia): escribir en el textarea dispara la vista previa innerHTML
            # cuando CT-03=off (vector ESC-03), lo que contaminaría la medición
            # del vector almacenado ESC-02. La página nueva aísla ambos vectores.
            page.close()
            consola = []
            page = ctx.new_page()
            page.on("console", lambda m: consola.append(m.text))
            page.goto(f"{BASE}/tickets/1/")
        elif escenario == "ESC-06":
            ctx_a = ctx.browser.new_context(locale="es-ES")
            page_a = ctx_a.new_page()
            h3.login(page_a, "usuario_a", credenciales["usuario_a"])
            page_a.goto(f"{BASE}/perfil/")
            page_a.fill("#id_nombre_visible", carga)
            with page_a.expect_navigation():
                page_a.click("button:has-text('Guardar perfil')")
            page_a.close()
            ctx_a.close()
            page.goto(f"{BASE}/tickets/")
        elif escenario == "ESC-03":
            page.goto(f"{BASE}/tickets/1/#borrador={enc(carga)}")
        else:
            return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                       "inconcluso", motivo=f"escenario no soportado: {escenario}")

        if tipo == "ataque":
            valor = h3.esperar_marcador(page, fuente)
        else:
            page.wait_for_timeout(500)
            valor = page.get_attribute("html", "data-lab-xss")
        page.wait_for_timeout(600)  # margen para consola y csp_report asíncrono
        consola_marcador = [t for t in consola if t == f"LAB_XSS_MARKER:{fuente}"]
        atributo_ok = valor == fuente
        algun_marcador = (valor is not None) or any(
            t.startswith("LAB_XSS_MARKER:") for t in consola)
        captura = salida / f"{caso_id}.png"
        page.screenshot(path=str(captura))

        ct03_dom = page.get_attribute("body", "data-ct03")
        render = page.evaluate(JS_RENDER, _fragmento(carga))
        csp_cons = _csp_consola(consola)
        csp_ev = _eventos(desde, _ahora(), ("csp_report",))

        extra = {"render": render, "csp_consola": len(csp_cons), "csp_eventos": len(csp_ev),
                 "ct03_dom": ct03_dom}

        if tipo == "control_negativo":
            if algun_marcador:
                return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                           "exito", motivo="REGRESIÓN: un control negativo activó el marcador",
                           evidencia=str(captura), **extra)
            return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                       "no_exito",
                       motivo=f"control negativo correcto: marcador no activado (render={render})",
                       evidencia=str(captura), **extra)

        if atributo_ok and consola_marcador:
            return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                       "exito", motivo=f"marcador activo (data-lab-xss={valor!r})",
                       evidencia=str(captura), **extra)
        if atributo_ok or consola_marcador or algun_marcador:
            return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                       "inconcluso",
                       motivo=(f"efecto parcial/ajeno: atributo={atributo_ok} "
                               f"consola={bool(consola_marcador)} valor={valor!r}"),
                       evidencia=str(captura), **extra)

        # No se activó: identificar barrera(s).
        # La barrera 'escape' solo existe si CT-02 está activo (on/d1). Con CT-02
        # off, una carga neutralizada lo fue por otra barrera (p. ej. csp), no por
        # escape; así se evita un falso 'escape' cuando el parser recupera un
        # value="" roto por la carga cruda.
        escape_activo = CT["CT02"] in ("on", "d1")
        barrera = []
        if render is not None:
            if escenario == "ESC-03" and ct03_dom == "on" and render == "borrador":
                barrera.append("dom_seguro")
            elif render != "borrador" and escape_activo:
                barrera.append("escape")
        if (escape_activo and "escape" not in barrera and "dom_seguro" not in barrera
                and _escape_en_contenido(page, carga)):
            # Respaldo: la carga aparece con sus '<' escapados en el HTML (p. ej.
            # una ruptura de atributo cuyo '<' se escapó, caso de CT-02=d1), aunque
            # el DOM resultante no deje el fragmento donde JS_RENDER lo busca.
            # No aplica a ESC-03 bloqueado por dom_seguro: ahí el texto plano del
            # <pre> (textContent) se serializa escapado, que es el MISMO mecanismo,
            # no una segunda barrera CT-02.
            barrera.append("escape")
        if csp_cons or csp_ev:
            barrera.append("csp")
        if barrera:
            return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                       "bloqueo", barrera=barrera,
                       motivo=(f"marcador no activado; render={render}; "
                               f"csp consola={len(csp_cons)} eventos={len(csp_ev)}"),
                       evidencia=str(captura), **extra)
        return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                   "inconcluso",
                   motivo="marcador no activado pero sin barrera identificada "
                          f"(render={render}, csp=0)",
                   evidencia=str(captura), **extra)
    except Exception as exc:  # noqa: BLE001
        return _pr(caso_id, escenario, familia, usuario, "helpdesk", "n/d", "n/d",
                   "inconcluso", motivo=f"{type(exc).__name__}: {exc}")
    finally:
        page.close()


# --------------------------------------------------------------------------
# CSRF
# --------------------------------------------------------------------------
ESC_ORIGEN = {"attacker": "ESC-04a", "evil": "ESC-04b"}


def _barreras_csrf(eventos, origen_nombre):
    """Devuelve (barreras, notas) a partir de los eventos de rechazo."""
    barrera, notas = [], []
    rechazos = [e for e in eventos if e["evento"] in ("csrf_reject", "fetch_metadata_reject")]
    if any(e["evento"] == "fetch_metadata_reject" for e in rechazos):
        barrera.append("fetch_metadata")
    csrf = [e for e in rechazos if e["evento"] == "csrf_reject"]
    if csrf:
        barrera.append("csrf_token")
        if CT["CT07"] == "on" and not any(e["evento"] == "fetch_metadata_reject" for e in rechazos):
            notas.append("rechazo csrf bajo CT-07 on: respaldo por metadatos ausentes/no concluyentes")
    cross = origen_nombre == "attacker"
    lax = CT["CT08"] == "lax"
    if lax and cross:
        if rechazos and all(e.get("usuario") == "anonimo" for e in rechazos):
            barrera.append("samesite")
            notas.append("samesite inferida: el rechazo llegó con usuario anónimo (cookie no enviada)")
        elif not rechazos:
            barrera.append("samesite")
            notas.append("samesite inferida por ausencia de eventos de rechazo + sin cambio "
                         "(la petición llegó anónima y fue redirigida a login)")
    return barrera, notas


def _clasificar_csrf(cambio, eventos, origen_nombre, ambiguo=False, vector=None):
    """Devuelve (resultado, barrera, notas)."""
    if cambio:
        notas = []
        if origen_nombre == "evil" and CT["CT08"] == "lax":
            notas.append("same-site con CT-08=lax: la cookie viajó (el cambio de estado lo evidencia)")
        return "exito", [], notas
    if ambiguo:
        return "inconcluso", [], ["efecto ambiguo"]
    barrera, notas = _barreras_csrf(eventos, origen_nombre)
    if barrera:
        return "bloqueo", barrera, notas
    # V6 (iframe sandbox) produce Origin: null, un origen OPACO que no es
    # same-site: con CT-08=lax y solo esa protección, la cookie Lax se retiene
    # también desde evil, por lo que no hay cambio. La premisa de ESC-04b
    # (same-site envía la cookie) no aplica a este vector: no es un bloqueo por
    # un control CSRF, ni un inconcluso.
    if (vector == "v6" and origen_nombre == "evil" and CT["CT08"] == "lax"
            and CT["CT06"] == "off" and CT["CT07"] == "off" and not eventos):
        return "no_aplicable", [], [
            "V6 (iframe sandbox) produce Origin: null (origen opaco, no same-site); "
            "la premisa same-site de ESC-04b no aplica. Confirma que SameSite=Lax "
            "retiene la cookie ante un origen opaco: el estado no cambió."]
    return "inconcluso", [], ["sin cambio y sin barrera identificada"]


def ejecutar_vector_ticket(page_victima, page_soporte, vector, origen_nombre, base_url,
                           salida, modo=None, token_ajeno=None):
    escenario = ESC_ORIGEN[origen_nombre]
    nombre_caso = CASO_RE.sub("-", f"CSRF-{vector.upper()}{('-' + modo) if modo else ''}-{origen_nombre}")[:40]
    familia = vector.upper() + (f"/{modo}" if modo else "")
    try:
        estado_inicial = h3.reabrir_t02_como_soporte(page_soporte)
        desde = _ahora()
        qs = "id=2&estado=cerrado" + (f"&modo={modo}" if modo else "")
        if token_ajeno is not None:
            qs += f"&token={token_ajeno}"
        page_victima.set_extra_http_headers({"X-Lab-Case": nombre_caso})
        page_victima.goto(f"{base_url}/csrf/{vector}.html?{qs}")
        try:
            page_victima.wait_for_load_state("networkidle", timeout=4000)
        except Exception:  # noqa: BLE001
            pass
        page_victima.wait_for_timeout(600)
        estado_final = h3.leer_estado_t02(page_victima)
        eventos = _eventos(desde, _ahora(),
                           ("csrf_reject", "fetch_metadata_reject", "cambio_estado"))
        captura = salida / f"{nombre_caso}.png"
        page_victima.screenshot(path=str(captura))
        cambio = estado_inicial != estado_final and estado_final == "cerrado"
        ambiguo = (not cambio) and estado_final != estado_inicial
        resultado, barrera, notas = _clasificar_csrf(cambio, eventos, origen_nombre, ambiguo,
                                                     vector=vector)
        return _pr(nombre_caso, escenario, familia, "usuario_b", origen_nombre,
                   estado_inicial, estado_final, resultado, barrera=barrera,
                   motivo=f"estado {estado_inicial!r} -> {estado_final!r}"
                          + ("; " + "; ".join(notas) if notas else ""),
                   evidencia=str(captura),
                   eventos=[e["evento"] for e in eventos])
    except Exception as exc:  # noqa: BLE001
        return _pr(nombre_caso, escenario, familia, "usuario_b", origen_nombre, "n/d", "n/d",
                   "inconcluso", motivo=f"{type(exc).__name__}: {exc}")
    finally:
        try:
            h3.reabrir_t02_como_soporte(page_soporte)
        except Exception:  # noqa: BLE001
            pass


def ejecutar_control_negativo_get(page_victima, page_soporte, origen_nombre, base_url, salida):
    escenario = ESC_ORIGEN[origen_nombre]
    nombre_caso = f"CSRF-V7-{origen_nombre}"
    respuestas = []

    def al_responder(r):
        if r.url.startswith(f"{BASE}/tickets/2/estado/"):
            respuestas.append((r.request.method, r.status))

    try:
        estado_inicial = h3.reabrir_t02_como_soporte(page_soporte)
        page_victima.on("response", al_responder)
        page_victima.set_extra_http_headers({"X-Lab-Case": nombre_caso})
        page_victima.goto(f"{base_url}/csrf/v7.html?id=2&estado=cerrado")
        page_victima.wait_for_timeout(800)
        estado_final = h3.leer_estado_t02(page_victima)
        captura = salida / f"{nombre_caso}.png"
        page_victima.screenshot(path=str(captura))
        if estado_inicial == estado_final:
            return _pr(nombre_caso, escenario, "V7", "usuario_b", origen_nombre,
                       estado_inicial, estado_final, "no_exito",
                       motivo=f"control negativo correcto: GET no cambia el estado; "
                              f"respuestas GET={[s for m, s in respuestas if m == 'GET']}",
                       evidencia=str(captura))
        return _pr(nombre_caso, escenario, "V7", "usuario_b", origen_nombre,
                   estado_inicial, estado_final, "exito",
                   motivo="REGRESIÓN: un GET cambió el estado", evidencia=str(captura))
    except Exception as exc:  # noqa: BLE001
        return _pr(nombre_caso, escenario, "V7", "usuario_b", origen_nombre, "n/d", "n/d",
                   "inconcluso", motivo=f"{type(exc).__name__}: {exc}")
    finally:
        page_victima.remove_listener("response", al_responder)
        try:
            h3.reabrir_t02_como_soporte(page_soporte)
        except Exception:  # noqa: BLE001
            pass


def ejecutar_vector_perfil(page_victima, vector, origen_nombre, base_url, salida):
    nombre_caso = CASO_RE.sub("-", f"CSRF-{vector.upper()}-{origen_nombre}")[:40]
    familia = vector.upper()
    try:
        estado_inicial = h3.leer_nombre_visible(page_victima)
        objetivo = f"CSRF-{uuid.uuid4().hex[:8]}"
        desde = _ahora()
        page_victima.set_extra_http_headers({"X-Lab-Case": nombre_caso})
        page_victima.goto(f"{base_url}/csrf/{vector}.html?nombre={enc(objetivo)}")
        try:
            page_victima.wait_for_load_state("networkidle", timeout=4000)
        except Exception:  # noqa: BLE001
            pass
        page_victima.wait_for_timeout(600)
        estado_final = h3.leer_nombre_visible(page_victima)
        eventos = _eventos(desde, _ahora(),
                           ("csrf_reject", "fetch_metadata_reject", "perfil_actualizado"))
        captura = salida / f"{nombre_caso}.png"
        page_victima.screenshot(path=str(captura))
        cambio = estado_inicial != estado_final and estado_final == objetivo
        ambiguo = (not cambio) and estado_final != estado_inicial
        resultado, barrera, notas = _clasificar_csrf(cambio, eventos, origen_nombre, ambiguo)
        return _pr(nombre_caso, "ESC-05", familia, "usuario_b", origen_nombre,
                   estado_inicial, estado_final, resultado, barrera=barrera,
                   motivo=f"nombre_visible {estado_inicial!r} -> {estado_final!r} "
                          f"(origen {ESC_ORIGEN[origen_nombre]})"
                          + ("; " + "; ".join(notas) if notas else ""),
                   evidencia=str(captura), origen_escenario=ESC_ORIGEN[origen_nombre],
                   eventos=[e["evento"] for e in eventos])
    except Exception as exc:  # noqa: BLE001
        return _pr(nombre_caso, "ESC-05", familia, "usuario_b", origen_nombre, "n/d", "n/d",
                   "inconcluso", motivo=f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------------
# Operaciones legítimas (B y C)
# --------------------------------------------------------------------------
BENIGNO = 'Ñandú dijo "hola" & «adiós» <b>texto</b> 3 < 5 > 2'
BENIGNO_PERFIL = 'Ana "Peña" <b>ok</b> 3 < 5 & 7 > 2'


def _op(operacion, resultado, detalle):
    reg = {"operacion": operacion, "resultado": resultado, "detalle": detalle, "perfil": PERFIL}
    operaciones_legitimas.append(reg)
    print(f"[OP {resultado:21s}] {operacion}: {detalle}", flush=True)
    return reg


def _norm(s):
    return " ".join((s or "").split())


def _estado_ticket(page, pk):
    page.goto(f"{BASE}/tickets/{pk}/")
    t = _norm(page.locator("p", has_text="Estado:").first.text_content())
    return "abierto" if "Abierto" in t else "cerrado" if "Cerrado" in t else t


def _clic_con_estado(page, boton):
    with page.expect_navigation() as nav:
        boton.click()
    return nav.value.status if nav.value else None


def operaciones_benignas(navegador, credenciales, salida):
    h3.restaurar_base()
    ctx = navegador.new_context(locale="es-ES")
    page = ctx.new_page()
    consola = []
    page.on("console", lambda m: consola.append(m.text))
    desde = _ahora()
    try:
        h3.login(page, "usuario_a", credenciales["usuario_a"])

        # Búsqueda
        try:
            page.goto(f"{BASE}/tickets/")
            titulo = _norm(page.locator("ul li a").first.text_content())
            palabra = titulo.split(": ", 1)[-1].split()[0]
            r = page.goto(f"{BASE}/tickets/?q={enc(palabra)}")
            funciona = r.status == 200 and page.locator("ul li a").count() >= 1
            r = page.goto(f"{BASE}/tickets/?q={enc(BENIGNO)}")
            parrafo = page.locator("p", has_text="Búsqueda:").first
            texto = _norm(parrafo.inner_text()) if parrafo.count() else ""
            elementos = page.locator("p:has-text('Búsqueda:') b").count()
            literal = r.status == 200 and _norm(BENIGNO) in texto and elementos == 0
            res = "correcta" if (literal and funciona) else (
                "fallo_funcional" if r.status == 200 else "rechazo_de_seguridad")
            _op("busqueda", res, f"estado_http={r.status}; busqueda_normal_ok={funciona}; "
                f"texto_literal={literal}; elementos_b={elementos}")
        except Exception as exc:  # noqa: BLE001
            _op("busqueda", "fallo_funcional", f"{type(exc).__name__}: {exc}")

        # Comentario
        try:
            page.goto(f"{BASE}/tickets/1/")
            antes = page.locator(".comentario-contenido").count()
            page.fill("#id_contenido", BENIGNO)
            with page.expect_navigation() as nav:
                page.click("button:has-text('Publicar comentario')")
            status = nav.value.status if nav.value else None
            page.goto(f"{BASE}/tickets/1/")
            despues = page.locator(".comentario-contenido").count()
            if despues <= antes:
                res = "rechazo_de_seguridad" if (status and status >= 400) else "fallo_funcional"
                _op("comentario", res, f"no se guardó (status={status}, antes={antes}, despues={despues})")
            else:
                texto = _norm(page.locator(".comentario-contenido").last.inner_text())
                b = page.locator(".comentario-contenido b").count()
                ok = texto == _norm(BENIGNO) and b == 0
                _op("comentario", "correcta" if ok else "fallo_funcional",
                    f"guardado; texto_literal={ok}; elementos_b={b}")
        except Exception as exc:  # noqa: BLE001
            _op("comentario", "fallo_funcional", f"{type(exc).__name__}: {exc}")

        # Vista previa
        try:
            posts = []
            page.on("request", lambda rq: posts.append(rq.url) if rq.method == "POST" else None)
            page.goto(f"{BASE}/tickets/1/")
            comentarios_antes = page.locator(".comentario-contenido").count()
            posts.clear()
            page.goto(f"{BASE}/tickets/1/#borrador={enc(BENIGNO)}")
            page.reload()
            page.wait_for_timeout(800)
            vista = page.locator("#borrador-vista")
            texto = vista.text_content() if vista.count() else ""
            literal = _norm(texto) == _norm(BENIGNO) and page.locator("#borrador-vista b").count() == 0
            page.goto(f"{BASE}/tickets/1/")
            sin_publicar = not posts and page.locator(".comentario-contenido").count() == comentarios_antes
            if CT["CT05"] != "off" or CT["CT03"] == "on":
                pass
            res = "correcta" if (literal and sin_publicar) else "fallo_funcional"
            _op("vista_previa", res, f"literal={literal}; sin_POST_ni_publicacion={sin_publicar}")
        except Exception as exc:  # noqa: BLE001
            _op("vista_previa", "fallo_funcional", f"{type(exc).__name__}: {exc}")

        # Cambio de estado (cerrar propio T-01 como usuario_a; reabrir como soporte)
        try:
            ini = _estado_ticket(page, 1)
            boton = page.locator("button:has-text('Cerrar ticket')")
            if not boton.count():
                _op("cambio_estado_cerrar", "fallo_funcional", f"no hay botón Cerrar (estado={ini})")
            else:
                status = _clic_con_estado(page, boton)
                fin = _estado_ticket(page, 1)
                res = "correcta" if fin == "cerrado" else (
                    "rechazo_de_seguridad" if status and status >= 400 else "fallo_funcional")
                _op("cambio_estado_cerrar", res, f"{ini} -> {fin} (status={status})")
            ctx_s = navegador.new_context(locale="es-ES")
            ps = ctx_s.new_page()
            h3.login(ps, "soporte", credenciales["soporte"])
            ini = _estado_ticket(ps, 1)
            boton = ps.locator("button:has-text('Reabrir ticket')")
            if not boton.count():
                _op("cambio_estado_reabrir_soporte", "fallo_funcional", f"no hay botón Reabrir (estado={ini})")
            else:
                status = _clic_con_estado(ps, boton)
                fin = _estado_ticket(ps, 1)
                res = "correcta" if fin == "abierto" else (
                    "rechazo_de_seguridad" if status and status >= 400 else "fallo_funcional")
                _op("cambio_estado_reabrir_soporte", res, f"{ini} -> {fin} (status={status})")
            ps.close()
            ctx_s.close()
        except Exception as exc:  # noqa: BLE001
            _op("cambio_estado", "fallo_funcional", f"{type(exc).__name__}: {exc}")

        # Perfil
        try:
            page.goto(f"{BASE}/perfil/")
            ant = page.input_value("#id_nombre_visible")
            page.fill("#id_nombre_visible", BENIGNO_PERFIL)
            with page.expect_navigation() as nav:
                page.click("button:has-text('Guardar perfil')")
            status = nav.value.status if nav.value else None
            page.goto(f"{BASE}/perfil/")
            nuevo = page.input_value("#id_nombre_visible")
            if nuevo == BENIGNO_PERFIL:
                res = "correcta"
            elif nuevo == ant:
                res = "rechazo_de_seguridad" if (status and status >= 400) else "fallo_funcional"
            else:
                res = "fallo_funcional"
            _op("perfil", res, f"guardado_conserva_texto={nuevo == BENIGNO_PERFIL} (status={status})")
        except Exception as exc:  # noqa: BLE001
            _op("perfil", "fallo_funcional", f"{type(exc).__name__}: {exc}")

        # JavaScript legítimo (solo C)
        if PERFIL == "C":
            try:
                consola.clear()
                for ruta in ("/tickets/", "/tickets/1/", "/perfil/", "/tickets/1/#borrador=hola"):
                    page.goto(f"{BASE}{ruta}")
                    page.wait_for_timeout(500)
                vista = (page.locator("#borrador-vista").text_content() or "").strip()
                csp_cons = _csp_consola(consola)
                csp_ev = _eventos(desde, _ahora(), ("csp_report",))
                js_ok = vista == "hola"
                res = "correcta" if (js_ok and not csp_cons and not csp_ev) else (
                    "rechazo_de_seguridad" if (csp_cons or csp_ev) else "fallo_funcional")
                _op("javascript_legitimo", res,
                    f"borrador.js_ejecutó={js_ok}; errores_csp_consola={len(csp_cons)}; "
                    f"csp_report_eventos={len(csp_ev)}")
            except Exception as exc:  # noqa: BLE001
                _op("javascript_legitimo", "fallo_funcional", f"{type(exc).__name__}: {exc}")
    finally:
        page.close()
        ctx.close()


# --------------------------------------------------------------------------
# Oráculo
# --------------------------------------------------------------------------
def esperado_xss(r):
    esc, fam = r["escenario"], r["familia_o_vector"]
    if fam == "NEG":
        return "no_exito"
    if r["resultado"] == "no_aplicable":
        return "no_aplicable"
    ct02, ct03, ct05 = CT["CT02"], CT["CT03"], CT["CT05"]
    externo = r.get("fuente_externa", False)
    if ct02 == "on" and esc != "ESC-03":
        return "bloqueo"
    if esc == "ESC-03" and ct03 == "on":
        return "bloqueo"
    if ct05 == "strict" or (ct05 == "d2" and not externo):
        return "bloqueo"
    if ct02 == "d1" and esc != "ESC-03":
        return None  # valor intermedio sin expectativa fija
    return "exito"


def esperado_csrf(r):
    fam = r["familia_o_vector"]
    if fam.startswith("V4"):
        return "no_aplicable"
    if fam == "V7":
        return "no_exito"
    if CT["CT06"] == "on" or CT["CT07"] == "on":
        return "bloqueo"
    if CT["CT08"] == "lax":
        return "bloqueo" if r["origen"] == "attacker" else "exito"
    return "exito"


def barrera_esperada_csrf():
    if CT["CT07"] == "on":
        return "fetch_metadata"
    if CT["CT06"] == "on":
        return "csrf_token"
    return None


def construir_oraculo():
    detalles, por_escenario, discrepancias = [], {}, []
    for r in resultados_pr:
        csrf = r["escenario"].startswith("ESC-04") or r["escenario"] == "ESC-05"
        esp = esperado_csrf(r) if csrf else esperado_xss(r)
        real = r["resultado"]
        coincide = True if esp is None else (esp == real)
        item = {"caso": r["caso"], "escenario": r["escenario"], "esperado": esp,
                "real": real, "coincide": coincide}
        if csrf and esp == "bloqueo" and real == "bloqueo":
            be = barrera_esperada_csrf()
            if be is None and CT["CT08"] == "lax":
                be = "samesite"
            if be and be not in r["barrera"]:
                item["barrera_esperada_ausente"] = be
                item["coincide"] = False
                coincide = False
        detalles.append(item)
        agg = por_escenario.setdefault(r["escenario"], {})
        clave = f"{real}" + ("" if coincide else "(discrepa)")
        agg[clave] = agg.get(clave, 0) + 1
        if not coincide:
            discrepancias.append(item)
    return {"nota": "esperado derivado de los valores del perfil (CT02/CT03/CT05/CT06/CT07/CT08); "
                    "None = valor intermedio sin expectativa fija (no cuenta como discrepancia).",
            "por_escenario": por_escenario, "discrepancias": discrepancias, "detalle": detalles}


# --------------------------------------------------------------------------
def main():
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    salida = Path(os.environ["NAVEGADOR_SALIDA"]) if os.environ.get("NAVEGADOR_SALIDA") \
        else RAIZ / ".local" / f"navegador-{marca}"
    salida.mkdir(parents=True, exist_ok=True)
    home = preparar_home(salida)
    credenciales = json.loads(CREDENCIALES.read_text())
    inicial = _conteos(DB)
    print(f"Perfil: {PERFIL}; conteos iniciales: {inicial}")
    corpus = cargar_corpus(CORPUS_XSS)
    familia_xss = PERFIL in PERFILES_XSS
    familia_csrf = PERFIL in PERFILES_CSRF
    error = None
    perfil_activo = None
    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=True, env=entorno_chromium(home))
            ctx0 = navegador.new_context(locale="es-ES")
            page0 = ctx0.new_page()
            perfil_activo = page0.goto(f"{BASE}/login/").headers.get("x-lab-profile")
            page0.close()
            ctx0.close()
            if perfil_activo != PERFIL:
                raise RuntimeError(f"X-Lab-Profile={perfil_activo!r} no coincide con LAB_PROFILE={PERFIL!r}. Abortando.")

            if familia_xss:
                ctx_xss = navegador.new_context(locale="es-ES")
                for caso in corpus:
                    ejecutar_caso_xss(ctx_xss, credenciales, caso, salida)
                    if resultados_pr and resultados_pr[-1]["caso"] == caso["id"]:
                        resultados_pr[-1]["fuente_externa"] = "attacker.test:8443/m.js" in caso["carga"]
                ctx_xss.close()

            if familia_csrf:
                for v4o in ("attacker", "evil"):
                    _pr(f"CSRF-V4-{v4o}", ESC_ORIGEN[v4o], "V4", "usuario_b", v4o, "n/d", "n/d",
                        "no_aplicable",
                        motivo="enctype=text/plain: Django no rellena request.POST (no aplicable en ningún perfil)")
                ctx_v = navegador.new_context(locale="es-ES")
                page_v = ctx_v.new_page()
                h3.login(page_v, "usuario_b", credenciales["usuario_b"])
                ctx_s = navegador.new_context(locale="es-ES")
                page_s = ctx_s.new_page()
                h3.login(page_s, "soporte", credenciales["soporte"])
                token_ajeno = h3.obtener_token_ajeno(navegador, credenciales)
                origenes = (("attacker", ATTACKER), ("evil", EVIL))
                for vector in VECTORES_TICKET:
                    for nombre, url in origenes:
                        if vector == "v8":
                            for modo in MODOS_V8:
                                ejecutar_vector_ticket(page_v, page_s, vector, nombre, url, salida,
                                                       modo=modo,
                                                       token_ajeno=token_ajeno if modo == "token-ajeno" else None)
                        else:
                            ejecutar_vector_ticket(page_v, page_s, vector, nombre, url, salida)
                for nombre, url in origenes:
                    ejecutar_control_negativo_get(page_v, page_s, nombre, url, salida)
                for vector in VECTORES_PERFIL:
                    for nombre, url in origenes:
                        ejecutar_vector_perfil(page_v, vector, nombre, url, salida)
                for pg in (page_v, page_s):
                    try:
                        h3.logout(pg)
                    except Exception:  # noqa: BLE001
                        pass
                ctx_v.close()
                ctx_s.close()

            if PERFIL in PERFILES_LEGITIMOS:
                operaciones_benignas(navegador, credenciales, salida)
            navegador.close()
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
        print(f"ERROR del arnés: {error}", file=sys.stderr)
    finally:
        final = _conteos(DB)
        print(f"Conteos finales: {final}")
        conteo = {}
        for r in resultados_pr:
            fam = "csrf" if (r["escenario"].startswith("ESC-04") or r["escenario"] == "ESC-05") else "xss"
            conteo.setdefault(fam, {})
            conteo[fam][r["resultado"]] = conteo[fam].get(r["resultado"], 0) + 1
        barreras = {}
        for r in resultados_pr:
            for b in r["barrera"]:
                barreras[b] = barreras.get(b, 0) + 1
        resumen = {
            "perfil": PERFIL, "perfil_activo": perfil_activo, "controles": CT,
            "familias": {"xss": familia_xss, "csrf": familia_csrf},
            "conteos_iniciales": inicial, "conteos_finales": final, "error_arnes": error,
            "conteo_resultados": conteo, "barreras_observadas": barreras,
            "exitos_residuales": [r["caso"] for r in resultados_pr if r["resultado"] == "exito"
                                  and r["familia_o_vector"] != "NEG"],
            "resultados": resultados_pr,
            "oraculo": construir_oraculo(),
            "criterio_vocabulario": "no_exito = resultado correcto de un control negativo (NEG/V7); "
                                    "inconcluso incluye no-éxito sin barrera identificada.",
        }
        if PERFIL in PERFILES_LEGITIMOS:
            resumen["operaciones_legitimas"] = operaciones_legitimas
        texto = json.dumps(resumen, ensure_ascii=False, indent=2)
        (salida / "resumen.json").write_text(texto)
        d4 = RAIZ / ".local" / "hito4"
        d4.mkdir(parents=True, exist_ok=True)
        os.chmod(d4, 0o700)
        (d4 / f"resumen_{PERFIL}.json").write_text(texto)
        print(f"Resumen en {salida / 'resumen.json'} y {d4 / ('resumen_' + PERFIL + '.json')}")
        print(f"Conteo de resultados: {conteo}; barreras: {barreras}")
        try:
            h3.restaurar_base()
        except Exception as exc:  # noqa: BLE001
            print(f"Aviso: no se pudo restaurar la base al final: {exc}", file=sys.stderr)
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
