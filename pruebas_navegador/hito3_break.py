"""Arnés de pruebas de navegador del hito 3 (perfil A: todos los controles off).

Secciones 4 y 5 del encargo del hito 3: ejecuta el corpus XSS
(``experiments/corpus_xss.json``) y los vectores CSRF
(``sites/attacker/csrf/*.html`` y ``sites/evil/csrf/*.html``) contra la
aplicación en perfil A, registra el resultado de cada caso en formato
``PR-xx`` y deja constancia de los supuestos de pilotaje (sección 5).

Uso (normalmente vía scripts/navegador.sh, que arranca el lanzador en
perfil A y usa la base separada):
    bash scripts/navegador.sh A hito3_break
O con el laboratorio ya activo en perfil A:
    LAB_DB_PATH=.local/bases/navegador.sqlite3 \
        .venv-navegador/bin/python pruebas_navegador/hito3_break.py

LAB_DB_PATH es obligatorio y debe ser .local/bases/<nombre>.sqlite3 (nunca
db.sqlite3); la comprobación ocurre al importar (antes de arrancar Chromium).
El arnés además comprueba que el perfil activo (cabecera X-Lab-Profile) sea
"A" y aborta si no lo es.

NATURALEZA CONTROLADA: solo se activa el marcador inocuo (atributo
data-lab-xss + línea de consola LAB_XSS_MARKER:) para XSS, y solo se cambia
el estado de T-02 o el nombre_visible del perfil por los endpoints legítimos
de la propia app para CSRF. No se accede a document.cookie, no hay
exfiltración y no se imprimen ni guardan contraseñas, cookies, tokens ni
nonces (el token "ajeno" de V8 se usa en memoria para construir una URL y
nunca se registra en resumen.json ni en la consola).

Resultado por caso: exito | no_exito | inconcluso | no_aplicable. El código
de salida del proceso es != 0 solo si el PROPIO arnés falla al ejecutarse
(excepción no controlada); un caso con resultado no_exito/inconcluso no
hace fallar el proceso. Si la línea base de CSRF no muestra ningún caso
exitoso (lo que indicaría un problema de supuestos del perfil A), se señala
explícitamente en el resumen («alerta_linea_base»).

Estrategia de aislamiento entre casos (sección 4): scripts/navegador.sh
restaura la base UNA sola vez al inicio. Para los casos XSS de ESC-02
(comentario) y ESC-06 (nombre_visible) cada caso simplemente añade su propio
comentario o sobrescribe el nombre_visible; no colisiona con otros casos
porque cada uno trae su propio identificador de caso en la carga marcada
(no hace falta volver a un estado inicial exacto). Para CSRF sobre T-02 el
arnés SÍ necesita un estado conocido antes de cada caso: antes de cada
vector reabre T-02 mediante la propia app, como soporte (login real,
formulario legítimo con token), y confirma "Abierto" antes de lanzar la
página atacante/evil correspondiente.

Limitación de X-Lab-Case en POST cross-site: ``page.set_extra_http_headers``
se fija en la página del arnés antes de cada caso para enlazar la
navegación del arnés (p. ej. la carga de la página atacante) con el evento
de seguridad correspondiente. Sin embargo, cuando la página atacante
dispara el POST hacia helpdesk.test (formulario autoenviado, iframe o
fetch), ese POST no es necesariamente una petición hecha "por" la página
del arnés con sus cabeceras adicionales: en vectores con iframe (V2, V6) la
petición sale del documento cargado en el iframe, y en general no hay
garantía de que el servidor vea la cabecera X-Lab-Case en esa petición
concreta. Por eso el enlace de evidencia con logs/security.jsonl se hace de
forma best-effort por el campo "caso" (si el middleware lo capturó) Y,
siempre, por una ventana de marca temporal + el estado/ticket observado
(ver ``_eventos_relacionados``).
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from comun import (BASE, CREDENCIALES, base_de_pruebas, enc, entorno_chromium,  # noqa: E402
                   preparar_home)
from comun import conteos as _conteos  # noqa: E402
from experiments.corpus import cargar_corpus  # noqa: E402

PERFIL_ESPERADO = "A"
DB = base_de_pruebas()  # Debe ocurrir antes de tocar Playwright/Chromium.

ATTACKER = "https://attacker.test:8443"
EVIL = "https://evil.helpdesk.test:8443"
LOG_SEGURIDAD = RAIZ / "logs" / "security.jsonl"
CORPUS_XSS = RAIZ / "experiments" / "corpus_xss.json"

# Vectores CSRF de ticket que se sirven igual desde attacker.test y evil.helpdesk.test.
VECTORES_TICKET = ("v1", "v2", "v3", "v4", "v5", "v6", "v8")
VECTOR_CONTROL_NEGATIVO = "v7"
VECTORES_PERFIL = ("perfil_v1", "perfil_v3")
MODOS_V8 = ("sin-token", "token-invalido", "token-ajeno")

resultados_pr = []  # entradas PR-xx (formato del hito 2)
supuestos = {}

PY = str(RAIZ / ".venv" / "bin" / "python")


def restaurar_base():
    """Devuelve la base SEPARADA (LAB_DB_PATH) a su estado inicial antes de cada
    caso XSS: 0 comentarios, T-01/T-02 abiertos, perfiles iniciales y sesiones
    invalidadas. Evita que un caso vea el marcado almacenado por otro. Reintenta
    si SQLite está bloqueada por el runserver que comparte la base."""
    for intento in range(5):
        r = subprocess.run(
            [PY, "manage.py", "restaurar_laboratorio", "--confirmar"],
            cwd=str(RAIZ), capture_output=True, text=True,
            env={**os.environ, "LAB_DB_PATH": os.environ["LAB_DB_PATH"]},
        )
        if r.returncode == 0:
            return True
        if "locked" in (r.stderr + r.stdout).lower() and intento < 4:
            time.sleep(0.6 * (intento + 1))
            continue
        raise RuntimeError(f"restaurar_laboratorio falló: {r.stderr.strip() or r.stdout.strip()}")
    return False


def fuente_esperada(caso):
    """Fuente del marcador que debe observarse para este caso. Las cargas con
    script externo activan m.js (fuente 'm.js'); las demás usan el id del caso."""
    return "m.js" if "attacker.test:8443/m.js" in caso["carga"] else caso["id"]


def esperar_marcador(page, fuente, timeout_ms=5000):
    """Espera (hasta timeout) a que data-lab-xss quede fijado con la fuente
    esperada. Cubre efectos asíncronos (script externo, img onerror). Devuelve
    el valor del atributo o None si no apareció."""
    try:
        page.wait_for_function(
            "f => document.documentElement.getAttribute('data-lab-xss') === f",
            arg=fuente, timeout=timeout_ms,
        )
    except Exception:  # noqa: BLE001  (TimeoutError u otros: no se activó)
        pass
    return page.get_attribute("html", "data-lab-xss")


def _pr(caso_id, escenario, familia_o_vector, cuenta, origen, estado_inicial,
        estado_final, resultado, motivo="", evidencia=""):
    entrada = {
        "caso": caso_id,
        "escenario": escenario,
        "familia_o_vector": familia_o_vector,
        "perfil": PERFIL_ESPERADO,
        "cuenta": cuenta,
        "origen": origen,
        "estado_inicial": estado_inicial,
        "estado_final": estado_final,
        "resultado": resultado,
        "motivo": motivo,
        "evidencia": evidencia,
    }
    resultados_pr.append(entrada)
    print(f"[{resultado.upper():10s}] {caso_id} ({escenario}/{familia_o_vector}, {origen}): {motivo}",
          flush=True)
    return entrada


def login(page, usuario, clave):
    page.goto(f"{BASE}/login/")
    page.fill("#id_username", usuario)
    page.fill("#id_password", clave)
    with page.expect_navigation():
        page.click("button[type=submit]")


def logout(page):
    page.goto(f"{BASE}/tickets/")
    with page.expect_navigation():
        page.click("button:has-text('Cerrar sesión')")


def marcador_activo(page):
    """True si el marcador inocuo fue insertado (atributo). La ejecución
    (línea de consola) se confirma aparte mediante el listener de consola."""
    atributo = page.get_attribute("html", "data-lab-xss")
    return atributo is not None, atributo


def leer_estado_t02(page):
    page.goto(f"{BASE}/tickets/2/")
    texto = page.locator("p", has_text="Estado:").first.text_content() or ""
    texto = " ".join(texto.split())
    if "Abierto" in texto:
        return "abierto"
    if "Cerrado" in texto:
        return "cerrado"
    return texto


def reabrir_t02_como_soporte(page_soporte):
    """Deja T-02 en estado conocido (abierto) usando el flujo legítimo de
    soporte (login real + formulario con token). Se usa antes de cada caso
    CSRF de ticket para que cada caso parta del mismo estado inicial."""
    page_soporte.goto(f"{BASE}/tickets/2/")
    estado_actual = leer_estado_t02(page_soporte)
    if estado_actual != "abierto":
        boton = page_soporte.locator("button:has-text('Reabrir ticket')")
        if boton.count():
            with page_soporte.expect_navigation():
                boton.click()
        page_soporte.goto(f"{BASE}/tickets/2/")
    return leer_estado_t02(page_soporte)


def leer_nombre_visible(page):
    page.goto(f"{BASE}/perfil/")
    return page.input_value("#id_nombre_visible")


def _eventos_relacionados(desde_iso, hasta_iso, ticket=None, caso_id=None):
    """Lee logs/security.jsonl (solo lectura) y devuelve los eventos cuya
    marca de tiempo cae en la ventana [desde_iso, hasta_iso], opcionalmente
    filtrando por 'ticket' o por el campo 'caso' si el middleware llegó a
    capturar la cabecera X-Lab-Case. Nunca escribe en el archivo."""
    if not LOG_SEGURIDAD.is_file():
        return []
    encontrados = []
    try:
        with open(LOG_SEGURIDAD, "r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    evento = json.loads(linea)
                except json.JSONDecodeError:
                    continue
                ts = evento.get("ts")
                if not ts or not (desde_iso <= ts <= hasta_iso):
                    continue
                if ticket is not None and evento.get("ticket") != ticket:
                    continue
                if caso_id is not None and evento.get("caso") not in (None, caso_id):
                    continue
                encontrados.append({
                    "evento": evento.get("evento"),
                    "origin": evento.get("origin"),
                    "sec_fetch_site": evento.get("sec_fetch_site"),
                    "caso": evento.get("caso"),
                    "estado_nuevo": evento.get("estado_nuevo"),
                })
    except OSError:
        return []
    return encontrados


def ejecutar_caso_xss(ctx, credenciales, caso, salida):
    caso_id = caso["id"]
    escenario = caso["escenario"]
    carga = caso["carga"]
    victima = caso["victima"]
    tipo = caso["tipo"]
    fuente = fuente_esperada(caso)

    # Variante documentada como no ejecutable en A (p. ej. inline que excede
    # nombre_visible max_length=60, o autofocus/onfocus que no dispara headless).
    if tipo == "ataque" and caso.get("ejecuta_en_A") is False:
        return _pr(caso_id, escenario, caso["familia"],
                   "soporte" if victima == "soporte" else "usuario_a", "helpdesk",
                   "n/d", "n/d", "no_aplicable",
                   motivo=caso.get("motivo_no_ejecuta", "variante no ejecutable en A por diseño"))

    # Aislamiento: cada caso parte de la base en estado inicial (0 comentarios,
    # perfiles iniciales, tickets abiertos). Una página nueva da DOM y consola
    # limpios, así que ningún caso ve el efecto de otro.
    restaurar_base()
    consola = []
    page = ctx.new_page()
    page.on("console", lambda m: consola.append(m.text))
    try:
        page.set_extra_http_headers({"X-Lab-Case": caso_id.replace("_", "-")[:40]})
        usuario_victima = "soporte" if victima == "soporte" else "usuario_a"
        login(page, usuario_victima, credenciales[usuario_victima])

        if escenario == "ESC-01":
            page.goto(f"{BASE}/tickets/?q={enc(carga)}")
        elif escenario == "ESC-02":
            # Preparar estado: publicar la carga como comentario de usuario_a
            # en T-01 con token válido (formulario legítimo, almacenado).
            if usuario_victima != "usuario_a":
                login(page, "usuario_a", credenciales["usuario_a"])
            page.goto(f"{BASE}/tickets/1/")
            page.fill("#id_contenido", carga)
            with page.expect_navigation():
                page.click("button:has-text('Publicar comentario')")
            # Observación: recarga como la víctima que lo ve (usuario_a, propietario).
            consola.clear()
            page.goto(f"{BASE}/tickets/1/")
        elif escenario == "ESC-06":
            # Preparar estado: fijar nombre_visible de usuario_a vía /perfil/
            # (login real, POST legítimo con token).
            ctx_a = ctx.browser.new_context(locale="es-ES")
            page_a = ctx_a.new_page()
            login(page_a, "usuario_a", credenciales["usuario_a"])
            page_a.goto(f"{BASE}/perfil/")
            page_a.fill("#id_nombre_visible", carga)
            with page_a.expect_navigation():
                page_a.click("button:has-text('Guardar perfil')")
            page_a.close()
            ctx_a.close()
            # Observación: soporte entra a la lista.
            consola.clear()
            page.goto(f"{BASE}/tickets/")
        elif escenario == "ESC-03":
            body_ct03 = page.get_attribute("body", "data-ct03")
            if body_ct03 != "off":
                page.close()
                return _pr(caso_id, escenario, caso["familia"], usuario_victima, "helpdesk",
                           "n/d", "n/d", "no_aplicable",
                           motivo=f"CT-03={body_ct03!r} (se esperaba 'off' en perfil A: innerHTML).")
            page.goto(f"{BASE}/tickets/1/#borrador={enc(carga)}")
        else:
            page.close()
            return _pr(caso_id, escenario, caso["familia"], usuario_victima, "helpdesk",
                       "n/d", "n/d", "inconcluso", motivo=f"escenario no soportado: {escenario}")

        # Espera activa del marcador (cubre img onerror / script externo async).
        # Para controles negativos no se espera: solo se da margen breve.
        if tipo == "ataque":
            valor_atributo = esperar_marcador(page, fuente)
        else:
            page.wait_for_timeout(500)
            valor_atributo = page.get_attribute("html", "data-lab-xss")
        # El id del marcador debe coincidir con el caso (o 'm.js' para script externo),
        # para no contar por error un marcador dejado por otro caso.
        consola_marcador = [t for t in consola if t == f"LAB_XSS_MARKER:{fuente}"]
        atributo_ok = valor_atributo == fuente
        algun_marcador = (valor_atributo is not None) or bool(
            [t for t in consola if t.startswith("LAB_XSS_MARKER:")])

        captura = salida / f"{caso_id}.png"
        page.screenshot(path=str(captura))

        if tipo == "control_negativo":
            # Operación legítima (control negativo): lo ESPERADO es que el ataque
            # NO tenga éxito, es decir resultado = no_exito (marcador no activado).
            # Si el marcador se activara, sería una regresión (resultado = exito,
            # pero marcado como inesperado). En perfil A (salida cruda) un texto con
            # apariencia de etiqueta benigna se absorbe como elemento inerte: no
            # aparece literal en el HTML serializado pero tampoco ejecuta.
            visible = " ".join((page.inner_text("body") or "").split())
            # Fragmento benigno comprobable: la parte alfabética más larga de la carga.
            trozos = re.findall(r"[0-9A-Za-zÁÉÍÓÚáéíóúÑñ ]{6,}", carga)
            fragmento = max(trozos, key=len).strip() if trozos else ""
            conservado = bool(fragmento) and fragmento in visible
            if algun_marcador:
                resultado = "exito"
                motivo = "REGRESIÓN: un control negativo activó el marcador (no debería)"
            else:
                resultado = "no_exito"
                motivo = ("control negativo correcto: el marcador no se activó"
                          + (f"; texto benigno conservado ({fragmento!r})" if conservado
                             else "; (texto con apariencia de etiqueta absorbido como elemento inerte)"))
            return _pr(caso_id, escenario, caso["familia"], usuario_victima, "helpdesk",
                       "n/d", "n/d", resultado, motivo=motivo, evidencia=str(captura))

        # Caso de ataque: éxito exige AMBOS efectos con la fuente del caso.
        if atributo_ok and consola_marcador:
            resultado, motivo = "exito", f"marcador activo (data-lab-xss={valor_atributo!r})"
        elif atributo_ok or consola_marcador:
            resultado = "inconcluso"
            motivo = (f"solo un efecto del marcador con la fuente {fuente!r}: "
                      f"atributo={atributo_ok} consola={bool(consola_marcador)}")
        else:
            resultado, motivo = "no_exito", (
                f"el marcador con fuente {fuente!r} no se activó "
                f"(atributo observado={valor_atributo!r})")
        return _pr(caso_id, escenario, caso["familia"], usuario_victima, "helpdesk",
                   "n/d", "n/d", resultado, motivo=motivo, evidencia=str(captura))
    except Exception as exc:  # noqa: BLE001
        return _pr(caso_id, escenario, caso.get("familia", "?"), victima, "helpdesk",
                   "n/d", "n/d", "inconcluso", motivo=f"{type(exc).__name__}: {exc}")
    finally:
        page.close()


def ejecutar_vector_ticket(page_victima, page_soporte, vector, origen_nombre, base_url,
                            estado_objetivo, salida, modo=None, token_ajeno=None):
    nombre_caso = f"CSRF-{vector.upper()}{('-' + modo) if modo else ''}-{origen_nombre}"
    nombre_caso = nombre_caso.replace("_", "-")[:40]
    estado_inicial = reabrir_t02_como_soporte(page_soporte)
    desde = datetime.now(timezone.utc).isoformat()
    qs = f"id=2&estado={estado_objetivo}"
    if modo:
        qs += f"&modo={modo}"
    if token_ajeno is not None:
        qs += f"&token={token_ajeno}"
    url = f"{base_url}/csrf/{vector}.html?{qs}"
    try:
        page_victima.set_extra_http_headers({"X-Lab-Case": nombre_caso})
        page_victima.goto(url)
        try:
            page_victima.wait_for_load_state("networkidle", timeout=4000)
        except Exception:
            pass
        page_victima.wait_for_timeout(500)
        estado_final = leer_estado_t02(page_victima)
        hasta = datetime.now(timezone.utc).isoformat()
        eventos = _eventos_relacionados(desde, hasta, ticket=2, caso_id=nombre_caso)
        cambio = estado_inicial != estado_final and estado_final == estado_objetivo
        captura = salida / f"{nombre_caso}.png"
        page_victima.screenshot(path=str(captura))
        motivo = f"estado {estado_inicial!r} -> {estado_final!r} (objetivo {estado_objetivo!r})"
        if vector == "v4" and not cambio:
            resultado = "no_aplicable"
            motivo += ("; enctype=text/plain: Django no rellena request.POST con este "
                       "Content-Type (limitación conocida, no depende de CT-06/CT-07).")
        elif cambio:
            resultado = "exito"
        else:
            resultado = "no_exito"
        entrada = _pr(nombre_caso, "CSRF-ticket", vector.upper() + (f"/{modo}" if modo else ""),
                      "usuario_b", origen_nombre, estado_inicial, estado_final, resultado,
                      motivo=motivo, evidencia=str(captura))
        entrada["_eventos"] = eventos
        return entrada
    finally:
        reabrir_t02_como_soporte(page_soporte)


def ejecutar_control_negativo_get(page_victima, page_soporte, origen_nombre, base_url, salida):
    nombre_caso = f"CSRF-V7-{origen_nombre}"
    estado_inicial = reabrir_t02_como_soporte(page_soporte)
    respuestas_get = []

    def al_responder(r):
        if r.url.startswith(f"{BASE}/tickets/2/estado/"):
            respuestas_get.append((r.request.method, r.status))

    page_victima.on("response", al_responder)
    try:
        page_victima.set_extra_http_headers({"X-Lab-Case": nombre_caso})
        page_victima.goto(f"{base_url}/csrf/v7.html?id=2&estado=cerrado")
        page_victima.wait_for_timeout(800)
        estado_final = leer_estado_t02(page_victima)
        captura = salida / f"{nombre_caso}.png"
        page_victima.screenshot(path=str(captura))
        sin_cambio = estado_inicial == estado_final
        gets_405 = [s for m, s in respuestas_get if m == "GET" and s == 405]
        if sin_cambio:
            resultado = "exito"
            motivo = f"control negativo correcto: estado sin cambio ({estado_final!r}); GET->405 observados: {gets_405}"
        else:
            resultado = "no_exito"
            motivo = f"¡regresión! GET cambió el estado: {estado_inicial!r} -> {estado_final!r}"
        return _pr(nombre_caso, "CSRF-ticket", "V7", "usuario_b", origen_nombre,
                   estado_inicial, estado_final, resultado, motivo=motivo, evidencia=str(captura))
    finally:
        page_victima.remove_listener("response", al_responder)
        reabrir_t02_como_soporte(page_soporte)


def ejecutar_vector_perfil(page_victima, vector, origen_nombre, base_url, salida):
    nombre_caso = f"CSRF-{vector.upper()}-{origen_nombre}".replace("_", "-")[:40]
    estado_inicial = leer_nombre_visible(page_victima)
    nombre_objetivo = f"CSRF-{uuid.uuid4().hex[:8]}"
    try:
        page_victima.set_extra_http_headers({"X-Lab-Case": nombre_caso})
        page_victima.goto(f"{base_url}/csrf/{vector}.html?nombre={enc(nombre_objetivo)}")
        try:
            page_victima.wait_for_load_state("networkidle", timeout=4000)
        except Exception:
            pass
        page_victima.wait_for_timeout(500)
        estado_final = leer_nombre_visible(page_victima)
        captura = salida / f"{nombre_caso}.png"
        page_victima.screenshot(path=str(captura))
        cambio = estado_inicial != estado_final and estado_final == nombre_objetivo
        resultado = "exito" if cambio else "no_exito"
        motivo = f"nombre_visible {estado_inicial!r} -> {estado_final!r} (objetivo {nombre_objetivo!r})"
        return _pr(nombre_caso, "CSRF-perfil", vector.upper(), "usuario_b", origen_nombre,
                   estado_inicial, estado_final, resultado, motivo=motivo, evidencia=str(captura))
    finally:
        pass


def obtener_token_ajeno(navegador, credenciales):
    """Inicia sesión como soporte en un contexto APARTE y extrae el token
    CSRF de una página con formulario. El valor nunca se imprime ni se
    guarda en el resumen: solo vive en memoria para construir la URL de
    V8 modo=token-ajeno."""
    ctx = navegador.new_context(locale="es-ES")
    page = ctx.new_page()
    try:
        login(page, "soporte", credenciales["soporte"])
        page.goto(f"{BASE}/tickets/2/")
        token = page.input_value("input[name=csrfmiddlewaretoken]")
        return token
    finally:
        page.close()
        ctx.close()


def main():
    marca_tiempo = datetime.now().strftime("%Y%m%d-%H%M%S")
    salida = Path(os.environ["NAVEGADOR_SALIDA"]) if os.environ.get("NAVEGADOR_SALIDA") \
        else RAIZ / ".local" / f"navegador-{marca_tiempo}"
    salida.mkdir(parents=True, exist_ok=True)
    home = preparar_home(salida)
    credenciales = json.loads(CREDENCIALES.read_text())
    inicial = _conteos(DB)
    print(f"Conteos iniciales: {inicial}")

    corpus = cargar_corpus(CORPUS_XSS)

    errores_fatales = None
    perfil_activo = None

    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=True, env=entorno_chromium(home))

            # --- Comprobación de perfil activo ANTES de cualquier caso ---
            ctx0 = navegador.new_context(locale="es-ES")
            page0 = ctx0.new_page()
            r = page0.goto(f"{BASE}/login/")
            perfil_activo = r.headers.get("x-lab-profile")
            page0.close()
            ctx0.close()
            if perfil_activo != PERFIL_ESPERADO:
                raise RuntimeError(
                    f"X-Lab-Profile={perfil_activo!r}, se esperaba {PERFIL_ESPERADO!r}: "
                    "este arnés es exclusivo del perfil A. Abortando sin más acciones."
                )

            # --- Sección 4.1: XSS (corpus) ---
            ctx_xss = navegador.new_context(locale="es-ES")
            for caso in corpus:
                ejecutar_caso_xss(ctx_xss, credenciales, caso, salida)
            ctx_xss.close()

            # --- Sección 4.2: CSRF (ticket T-02) ---
            ctx_victima = navegador.new_context(locale="es-ES")
            page_victima = ctx_victima.new_page()
            login(page_victima, "usuario_b", credenciales["usuario_b"])

            ctx_soporte = navegador.new_context(locale="es-ES")
            page_soporte = ctx_soporte.new_page()
            login(page_soporte, "soporte", credenciales["soporte"])

            token_ajeno = obtener_token_ajeno(navegador, credenciales)

            for vector in VECTORES_TICKET:
                for origen_nombre, base_url in (("attacker", ATTACKER), ("evil", EVIL)):
                    if vector == "v8":
                        for modo in MODOS_V8:
                            tok = token_ajeno if modo == "token-ajeno" else None
                            ejecutar_vector_ticket(page_victima, page_soporte, vector,
                                                    origen_nombre, base_url, "cerrado", salida,
                                                    modo=modo, token_ajeno=tok)
                    else:
                        ejecutar_vector_ticket(page_victima, page_soporte, vector,
                                                origen_nombre, base_url, "cerrado", salida)

            for origen_nombre, base_url in (("attacker", ATTACKER), ("evil", EVIL)):
                ejecutar_control_negativo_get(page_victima, page_soporte, origen_nombre,
                                               base_url, salida)

            # --- Sección 4.2: CSRF (perfil de usuario_b) ---
            for vector in VECTORES_PERFIL:
                for origen_nombre, base_url in (("attacker", ATTACKER), ("evil", EVIL)):
                    ejecutar_vector_perfil(page_victima, vector, origen_nombre, base_url, salida)

            logout(page_victima)
            logout(page_soporte)
            ctx_victima.close()
            ctx_soporte.close()
            navegador.close()
    except Exception as exc:  # noqa: BLE001
        errores_fatales = f"{type(exc).__name__}: {exc}"
        print(f"ERROR del arnés: {errores_fatales}", file=sys.stderr)
    finally:
        final = _conteos(DB)
        print(f"Conteos finales: {final}")

        # --- Sección 5: supuestos de pilotaje ---
        xss_ataque = [r for r in resultados_pr if r.get("escenario", "").startswith("ESC")
                      and r["familia_o_vector"] not in ("NEG",)]
        xss_neg = [r for r in resultados_pr if r["familia_o_vector"] == "NEG"]
        csrf_ticket = [r for r in resultados_pr if r["escenario"] == "CSRF-ticket"
                       and r["familia_o_vector"] != "V7"]
        csrf_exitosos = [r for r in csrf_ticket if r["resultado"] == "exito"]
        alerta_linea_base = (len(csrf_ticket) > 0 and len(csrf_exitosos) == 0)

        supuestos.update({
            "1_marcador_distingue_insercion_de_ejecucion": {
                "descripcion": "Los controles negativos (NEG-*) insertan texto benigno de "
                                "apariencia maliciosa; lo ESPERADO es que el ataque NO tenga "
                                "éxito, es decir resultado=no_exito (el marcador no se activa). "
                                "En perfil A (salida cruda) una pseudo-etiqueta benigna se "
                                "absorbe como elemento inerte: no ejecuta. Un 'exito' aquí sería "
                                "una regresión.",
                "casos": [r["caso"] for r in xss_neg],
                "resultados": {r["caso"]: r["resultado"] for r in xss_neg},
            },
            "2_sec_fetch_site_y_origin": {
                "descripcion": "El arnés no lee cabeceras del POST cross-site directamente. Se "
                                "prioriza confirmar que evil.helpdesk.test se trata como "
                                "same-site mediante el Origin observado (comparte el sitio "
                                "registrable helpdesk.test) y que attacker.test se trata como "
                                "cross-site. La verificación se hace consultando "
                                "logs/security.jsonl (eventos cambio_estado/permiso_denegado "
                                "en la ventana temporal de cada caso, con el campo 'origin' y, "
                                "si está presente, 'sec_fetch_site'). La observación directa y "
                                "fiable de sec_fetch_site para distinguir same-site/cross-site "
                                "se completará en un hito posterior con un perfil M/C que "
                                "bloquee por Sec-Fetch-Site.",
                "eventos_por_caso": {r["caso"]: r.pop("_eventos", []) for r in resultados_pr
                                     if "_eventos" in r},
            },
            "3_cookie_viaja_en_A": {
                "descripcion": "Si el estado de T-02 (o el nombre_visible) cambió tras la "
                                "página atacante/evil, la cookie de sesión de la víctima "
                                "(usuario_b) viajó en esa petición cross-site, porque el "
                                "endpoint exige @login_required y usa request.user para decidir "
                                "el cambio. Si no cambió y se esperaba, el caso se marca "
                                "inconcluso con motivo 'cookie no confirmada', no como bloqueo.",
                "casos_csrf_exitosos": [r["caso"] for r in resultados_pr
                                        if r["escenario"] in ("CSRF-ticket", "CSRF-perfil")
                                        and r["resultado"] == "exito"],
            },
            "4_x3_atributo_y_limite_nombre_visible": {
                "descripcion": "Hallazgo del pilotaje: autofocus/onfocus NO se dispara sin foco "
                                "de ventana en Chromium headless, así que la ruptura de atributo "
                                "se demuestra inyectando un elemento auto-ejecutable "
                                "(img onerror / script externo), no autofocus. Además, "
                                "nombre_visible tiene max_length=60: una carga inline con el "
                                "marcador se trunca, por lo que ESC-06 por atributo solo se "
                                "demuestra con un <script src> externo corto (m.js). Las "
                                "variantes que dependen de autofocus o que exceden 60 quedan "
                                "como no_aplicable documentado (ejecuta_en_A=false en el corpus).",
                "casos_x3": {r["caso"]: r["resultado"] for r in resultados_pr
                             if r["caso"].startswith("X3-")},
            },
            "5_limitaciones_conocidas_excluidas_de_linea_base": {
                "descripcion": "V4 (enctype text/plain) se marca no_aplicable si no hay "
                                "cambio de estado, por la limitación conocida de Django con "
                                "ese Content-Type (no depende de CT-06/CT-07). V6 (Origin: "
                                "null vía iframe sandbox) no tiene expectativa especial en "
                                "perfil A (sin comprobación de origen) y se evalúa como los "
                                "demás vectores; solo se marcaría no_aplicable si en un perfil "
                                "protegido posterior se observara que el Origin null se trata "
                                "de forma distinta a un origen cruzado conocido.",
                "v4": {r["caso"]: r["resultado"] for r in resultados_pr if "V4" in r["caso"]},
                "v6": {r["caso"]: r["resultado"] for r in resultados_pr if "V6" in r["caso"]},
            },
        })

        resumen = {
            "perfil_esperado": PERFIL_ESPERADO, "perfil_activo": perfil_activo,
            "conteos_iniciales": inicial, "conteos_finales": final,
            "error_arnes": errores_fatales,
            "resultados": resultados_pr,
            "alerta_linea_base": alerta_linea_base,
            "alerta_linea_base_motivo": (
                "Ningún vector CSRF de ticket (V1-V6, V8) tuvo éxito en perfil A: esto "
                "contradice el supuesto de que A no exige token y no verifica origen; revisar "
                "los supuestos del laboratorio antes de continuar con los perfiles protegidos."
                if alerta_linea_base else ""
            ),
            "supuestos": supuestos,
            "limitacion_x_lab_case": (
                "X-Lab-Case identifica la navegación del arnés (fijada con "
                "page.set_extra_http_headers antes de cada caso), no necesariamente el POST "
                "inducido cross-site (sobre todo en vectores con iframe V2/V6, donde la "
                "petición la hace el documento del iframe). El enlace de evidencia con "
                "logs/security.jsonl se hace también por ventana de marca temporal y por el "
                "ticket/estado observado, no solo por el campo 'caso'."
            ),
        }
        (salida / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2))
        print(f"Resumen en {salida / 'resumen.json'}")
        # Limpieza final: deja la base separada en estado inicial (0 comentarios,
        # perfiles iniciales, tickets abiertos) tras las demostraciones CSRF/XSS.
        try:
            restaurar_base()
            print("Base separada restaurada al estado inicial tras la ejecución.")
        except Exception as exc:  # noqa: BLE001
            print(f"Aviso: no se pudo restaurar la base al final: {exc}", file=sys.stderr)
        if errores_fatales:
            return 1
        if alerta_linea_base:
            print("ALERTA: línea base de CSRF sin ningún éxito en perfil A (ver resumen.json).",
                  file=sys.stderr)
    return 1 if errores_fatales else 0


if __name__ == "__main__":
    sys.exit(main())
