"""Recorrido funcional legítimo de un perfil (Playwright, Chromium headless).

Uso (normalmente vía scripts/navegador.sh, que arranca el lanzador y la base separada):
    bash scripts/navegador.sh A flujo_perfiles
O con el laboratorio ya activo:
    LAB_PROFILE=C LAB_DB_PATH=.local/bases/navegador.sqlite3 \
        .venv-navegador/bin/python pruebas_navegador/flujo_perfiles.py

LAB_DB_PATH es obligatorio y debe ser .local/bases/<nombre>.sqlite3 (nunca
db.sqlite3). LAB_PROFILE es el perfil esperado: el perfil activo se lee de la
cabecera X-Lab-Profile y, si no coincide, la prueba falla. Los textos son
benignos (tildes y comillas, sin marcado ni scripts). Lo creado no se borra:
scripts/navegador.sh restaura la base antes de cada ejecución. No imprime ni
guarda contraseñas, cookies, tokens ni nonces.
"""
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from comun import (BASE, CREDENCIALES, RAIZ, base_de_pruebas, conteos as _conteos, enc,
                   entorno_chromium, preparar_home)

PERFIL = os.environ.get("LAB_PROFILE", "").strip()
if not PERFIL:
    sys.exit("LAB_PROFILE no está definido: indica el perfil esperado (p. ej. LAB_PROFILE=C).")
DB = base_de_pruebas()

ID = str(uuid.uuid4())
TITULO = f'Impresora "sala 3" — no imprime (¿tóner?) [flujo {ID}]'
DESCRIPCION = 'La impresora de la "sala 3" no imprime — ¿falta tóner? Ñandú \'prueba\' áéíóú.'
COMENTARIO = 'Comentario de prueba: "comillas" y \'simples\' — ¿acentuación? áéíóú ñ\nsegunda línea ¡hola!'
BORRADOR = 'Borrador benigno: "comillas" y \'simples\' — áéíóú ñ ¿verdad?'
TERMINO = '"sala 3" — no imprime (¿tóner?)'
NOMBRE = 'Lucía "Lu" O\'Brien — ñandú'
FIRMA = 'Atentamente, Lucía — "firma" \'simple\' (áéíóú ¿ñ?)'

resultados = []
docs = []          # respuestas de documento de la aplicación
estaticos = []     # respuestas bajo /static/
malas = []         # respuestas >= 400 (salvo favicon)
fallidas = []      # peticiones fallidas
errores_csp = []   # errores de consola CSP / pageerror
posts = []


def caso(nombre, condicion, detalle=""):
    estado = "PASS" if condicion else "FAIL"
    print(f"{estado} {nombre}" + (f" ({detalle})" if detalle and not condicion else ""), flush=True)
    resultados.append({"caso": nombre, "resultado": estado, "detalle": "" if condicion else detalle})
    return condicion


def caso_atributo(nombre, condicion, detalle=""):
    """Valor con comillas en un atributo HTML: solo exigible con CT-02 activo.

    En el perfil A (CT-02 off) la salida es cruda por diseño y las comillas rompen
    el atributo: se registra N/A (no es un fallo de la aplicación).
    """
    if PERFIL == "A":
        print(f"N/A {nombre} (CT-02 off: salida cruda por diseño; resultado observado: "
              f"{'coincide' if condicion else 'no coincide'})", flush=True)
        resultados.append({"caso": nombre, "resultado": "N/A",
                           "detalle": "CT-02 off: atributo sin escapar por diseño"})
        return condicion
    return caso(nombre, condicion, detalle)


def info(nombre, detalle):
    print(f"INFO {nombre}: {detalle}", flush=True)
    resultados.append({"caso": nombre, "resultado": "INFO", "detalle": detalle})


def ruta(url):
    return re.sub(r"[?#].*$", "", url.replace(BASE, ""))


def limpio(texto):
    texto = re.sub(r"nonce-[^'\s]+", "nonce-<omitido>", texto or "")
    return texto[:200]


def norm(texto):
    return " ".join((texto or "").split())


def modo_csp(cabecera):
    if cabecera is None:
        return "ausente"
    return "strict (nonce)" if "nonce-" in cabecera else "presente (sin nonce)"


def enganchar(ctx, page):
    def respuesta(r):
        url = r.url
        if not url.startswith(BASE):
            return
        cab = r.headers
        if url.startswith(f"{BASE}/static/"):
            estaticos.append({"ruta": ruta(url), "status": r.status,
                              "x_lab_profile": "x-lab-profile" in cab})
        elif r.request.resource_type == "document":
            docs.append({"ruta": ruta(url), "status": r.status, "perfil": cab.get("x-lab-profile"),
                         "csp": modo_csp(cab.get("content-security-policy"))})
        if r.status >= 400 and not url.endswith("/favicon.ico"):
            malas.append({"ruta": ruta(url), "status": r.status})

    def consola(m):
        t = m.text
        if m.type == "error" and ("Content Security Policy" in t or "Refused to" in t):
            errores_csp.append({"pagina": ruta(page.url), "tipo": "console", "texto": limpio(t)})

    ctx.on("response", respuesta)
    ctx.on("request", lambda r: posts.append(ruta(r.url)) if r.method == "POST" else None)
    ctx.on("requestfailed", lambda r: fallidas.append(ruta(r.url)))
    page.on("console", consola)
    page.on("pageerror", lambda e: errores_csp.append(
        {"pagina": ruta(page.url), "tipo": "pageerror", "texto": limpio(str(e))}))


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


def estado(page):
    return norm(page.locator("p", has_text="Estado:").first.text_content())


def main():
    marca_tiempo = datetime.now().strftime("%Y%m%d-%H%M%S")
    salida = Path(os.environ["NAVEGADOR_SALIDA"]) if os.environ.get("NAVEGADOR_SALIDA") \
        else RAIZ / ".local" / f"navegador-{marca_tiempo}"
    salida.mkdir(parents=True, exist_ok=True)
    home = preparar_home(salida)
    credenciales = json.loads(CREDENCIALES.read_text())
    inicial = _conteos(DB)
    print(f"Perfil esperado: {PERFIL}; conteos iniciales: {inicial}")
    errores_fatales = None
    perfil_activo = None

    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=True, env=entorno_chromium(home))
            ctx = navegador.new_context(locale="es-ES")
            page = ctx.new_page()
            enganchar(ctx, page)

            # Perfil activo (cabecera X-Lab-Profile) frente al esperado
            r = page.goto(f"{BASE}/login/")
            perfil_activo = r.headers.get("x-lab-profile")
            if not caso("perfil activo (X-Lab-Profile) coincide con LAB_PROFILE",
                        perfil_activo == PERFIL, f"activo={perfil_activo!r} esperado={PERFIL!r}"):
                raise RuntimeError("perfil activo distinto del esperado")

            # 1. Login usuario_a
            login(page, "usuario_a", credenciales["usuario_a"])
            caso("1 login usuario_a", ruta(page.url) == "/tickets/", ruta(page.url))
            page.screenshot(path=str(salida / "01-login.png"))

            # 2. Crear ticket
            page.goto(f"{BASE}/tickets/nuevo/")
            page.fill("#id_titulo", TITULO)
            page.fill("#id_descripcion", DESCRIPCION)
            with page.expect_navigation():
                page.click("button:has-text('Crear ticket')")
            m = re.fullmatch(r"/tickets/(\d+)/", ruta(page.url))
            caso("2 crear ticket: redirección al detalle", m is not None, ruta(page.url))
            pk = m.group(1) if m else None
            if pk is None:
                raise RuntimeError("no se pudo obtener el id del ticket")
            titulo_mostrado = page.locator("main h2").first.text_content()
            caso("2 título mostrado literalmente",
                 norm(titulo_mostrado) == norm(f"T-{int(pk):02d}: {TITULO}"), norm(titulo_mostrado))
            desc = page.locator("h3:has-text('Descripción') + p").text_content()
            caso("2 descripción mostrada literalmente", norm(desc) == norm(DESCRIPCION), norm(desc))
            page.screenshot(path=str(salida / "02-ticket-creado.png"))
            detalle = f"{BASE}/tickets/{pk}/"

            # 3. Comentar
            page.fill("#id_contenido", COMENTARIO)
            with page.expect_navigation():
                page.click("button:has-text('Publicar comentario')")
            contenidos = [norm(t) for t in page.locator("article .comentario-contenido").all_text_contents()]
            caso("3 comentario aparece literal",
                 ruta(page.url) == f"/tickets/{pk}/" and norm(COMENTARIO) in contenidos, str(contenidos))
            page.screenshot(path=str(salida / "03-comentario.png"))

            # 4. Vista previa del borrador (sin publicar)
            page.goto(f"{BASE}/tickets/")  # fuerza carga completa al volver
            posts.clear()
            page.goto(f"{detalle}#borrador={enc(BORRADOR)}")
            page.wait_for_function("document.getElementById('id_contenido').value !== ''")
            caso("4 textarea recibe el borrador", page.input_value("#id_contenido") == BORRADOR)
            caso("4 pre de vista previa muestra el texto", page.text_content("#borrador-vista") == BORRADOR)
            caso("4 abrir el borrador no genera ningún POST", not posts, str(posts))
            page.screenshot(path=str(salida / "04-vista-previa.png"))

            # 5. Búsqueda
            page.goto(f"{BASE}/tickets/?q={enc(TERMINO)}")
            caso("5 la búsqueda encuentra el ticket", page.locator("li a", has_text=ID).count() == 1)
            visible = norm(page.locator("p", has_text="Búsqueda:").first.text_content())
            caso("5 término mostrado como texto", visible == f"Búsqueda: {norm(TERMINO)}", visible)
            caso_atributo("5 value de la caja de búsqueda idéntico", page.locator("#id_q").input_value() == TERMINO)
            page.screenshot(path=str(salida / "05-busqueda.png"))

            # 6. Editar perfil
            page.goto(f"{BASE}/perfil/")
            page.fill("#id_nombre_visible", NOMBRE)
            page.fill("#id_firma", FIRMA)
            with page.expect_navigation():
                page.click("button:has-text('Guardar perfil')")
            caso("6 perfil: redirección", ruta(page.url) == "/perfil/", ruta(page.url))
            caso("6 nombre visible y firma mostrados",
                 page.input_value("#id_nombre_visible") == NOMBRE and page.input_value("#id_firma") == FIRMA)
            page.screenshot(path=str(salida / "06-perfil.png"))

            # 7. Cerrar el propio ticket
            page.goto(detalle)
            with page.expect_navigation():
                page.click("button:has-text('Cerrar ticket')")
            caso("7 estado Cerrado", estado(page) == "Estado: Cerrado", estado(page))
            caso("7 usuario_a no ve «Reabrir»", page.locator("button:has-text('Reabrir')").count() == 0)
            page.screenshot(path=str(salida / "07-cerrado.png"))

            # 8. Soporte reabre
            logout(page)
            caso("8 logout usuario_a", ruta(page.url) == "/login/" or page.locator("#id_username").count() > 0)
            login(page, "soporte", credenciales["soporte"])
            caso("8 login soporte", ruta(page.url) == "/tickets/", ruta(page.url))
            page.goto(detalle)
            caso("8 soporte ve «Reabrir ticket»", page.locator("button:has-text('Reabrir ticket')").count() == 1)
            with page.expect_navigation():
                page.click("button:has-text('Reabrir ticket')")
            caso("8 estado Abierto", estado(page) == "Estado: Abierto", estado(page))
            page.goto(f"{BASE}/tickets/")
            span = page.locator("li", has_text=ID).locator("span[title]")
            titulo_attr = span.first.get_attribute("title") if span.count() else None
            caso_atributo("8 listado de soporte: span con title = nombre visible de usuario_a",
                 titulo_attr == NOMBRE, repr(titulo_attr))
            page.screenshot(path=str(salida / "08-soporte.png"))

            # 11. Logout
            logout(page)
            caso("11 logout final", ruta(page.url) == "/login/" or page.locator("#id_username").count() > 0)

            ctx.close()
            navegador.close()
    except Exception as exc:  # noqa: BLE001
        errores_fatales = f"{type(exc).__name__}: {exc}"
        caso("ejecución sin excepciones", False, errores_fatales)
    finally:
        # 9. CSP: cabecera y errores de consola
        modos = sorted({d["csp"] for d in docs})
        esperado = {"C": "strict (nonce)", "A": "ausente", "B": "ausente"}.get(PERFIL)
        if esperado:
            caso(f"9 cabecera Content-Security-Policy en todas las páginas: {esperado}",
                 bool(docs) and modos == [esperado], str(modos))
        else:
            info("9 modo de Content-Security-Policy (sin expectativa fija para este perfil)", str(modos))
        caso("9 X-Lab-Profile coincide en todas las páginas",
             bool(docs) and all(d["perfil"] == PERFIL for d in docs),
             str(sorted({str(d["perfil"]) for d in docs})))
        if PERFIL == "C":
            caso("9 perfil C: 0 errores CSP/pageerror en consola", not errores_csp, str(errores_csp[:5]))
        else:
            info("9 errores CSP/pageerror en consola (registro)", f"{len(errores_csp)}: {errores_csp[:5]}")
        # 10. Estáticos
        js = [e for e in estaticos if e["ruta"].endswith("/tickets/borrador.js")]
        caso("10 borrador.js servido desde /static/ con 200 y sin X-Lab-Profile (Caddy)",
             bool(js) and all(e["status"] == 200 and not e["x_lab_profile"] for e in js), str(estaticos))
        caso("10 sin 404/errores HTTP en recursos ni peticiones fallidas",
             not malas and not fallidas, f"{malas} {fallidas}")
        # 12. Conteos
        final = _conteos(DB)
        print(f"Conteos finales: {final}")
        info("12 conteos de la base de pruebas (lo creado no se borra; navegador.sh restaura la base)",
             f"{inicial} -> {final}")
        resumen = {
            "perfil_esperado": PERFIL, "perfil_activo": perfil_activo, "ticket_id_marca": ID,
            "conteos_iniciales": inicial, "conteos_finales": final,
            "nota": "Lo creado no se borra: scripts/navegador.sh restaura la base antes de cada ejecución.",
            "paginas": docs, "estaticos": estaticos, "errores_csp": errores_csp,
            "respuestas_http_error": malas, "peticiones_fallidas": fallidas,
            "resultados": resultados,
            "fallos": [r["caso"] for r in resultados if r["resultado"] == "FAIL"],
        }
        (salida / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2))
        print(f"Resumen en {salida / 'resumen.json'}")
    return 1 if any(r["resultado"] == "FAIL" for r in resultados) else 0


if __name__ == "__main__":
    sys.exit(main())
