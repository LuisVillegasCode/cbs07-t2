"""Prueba de navegador (Playwright, Chromium headless) de la vista previa de borradores.

Uso (con el servidor y Caddy ya arrancados; normalmente vía scripts/navegador.sh):
    LAB_DB_PATH=.local/bases/navegador.sqlite3 .venv-navegador/bin/python pruebas_navegador/vista_previa.py

LAB_DB_PATH es obligatorio y debe apuntar a una base de .local/bases/: el script
se niega a ejecutarse si no está definido o apunta a db.sqlite3 (la base de
trabajo no se escribe). Los casos asumen CT-03 on (textContent): si la
aplicación publica data-ct03="off", se informan como no aplicables.

HTTPS: Chromium confia en la CA publica de Caddy (.local/caddy-root.crt) mediante
una base NSS temporal en un HOME temporal; no se ignoran errores de certificado.
No imprime ni guarda contraseñas, cookies ni tokens.
"""
import json
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
BASE = "https://helpdesk.test:8443"


def base_de_pruebas():
    bruto = os.environ.get("LAB_DB_PATH", "").strip()
    if not bruto:
        sys.exit("LAB_DB_PATH no está definido: se niega a usar la base de trabajo. "
                 "Usa scripts/navegador.sh o define LAB_DB_PATH=.local/bases/<nombre>.sqlite3.")
    ruta = (RAIZ / bruto).resolve()
    if ruta == (RAIZ / "db.sqlite3").resolve():
        sys.exit("LAB_DB_PATH apunta a db.sqlite3 (base de trabajo): se niega a ejecutarse.")
    if ruta.parent != (RAIZ / ".local" / "bases").resolve() or ruta.suffix != ".sqlite3":
        sys.exit("LAB_DB_PATH debe ser .local/bases/<nombre>.sqlite3.")
    if not ruta.is_file():
        sys.exit(f"No existe la base {ruta.relative_to(RAIZ)}.")
    return ruta


DB = base_de_pruebas()


class NoAplica(Exception):
    pass


CA = RAIZ / ".local" / "caddy-root.crt"
CREDENCIALES = RAIZ / ".local" / "credenciales_laboratorio.json"
MARCA = f"[prueba-navegador {uuid.uuid4()}]"
TEXTO = f'{MARCA} <b>texto</b> "comillas" \'simples\' 100% a+b & c # tildes áéíóú ñ\nsegunda línea'


def enc(texto):
    # Equivalente a encodeURIComponent
    return quote(texto, safe="-_.!~*'()")


def conteos():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return {
            "tickets": con.execute("select count(*) from tickets_ticket").fetchone()[0],
            "comentarios": con.execute("select count(*) from tickets_comentario").fetchone()[0],
        }
    finally:
        con.close()


def preparar_home(destino):
    home = destino / "home"
    nss = home / ".pki" / "nssdb"
    nss.mkdir(parents=True)
    subprocess.run(["certutil", "-d", f"sql:{nss}", "-N", "--empty-password"], check=True)
    subprocess.run(["certutil", "-d", f"sql:{nss}", "-A", "-t", "C,,", "-n", "cbs07-caddy",
                    "-i", str(CA)], check=True)
    return home


resultados = []


def caso(nombre, condicion, detalle=""):
    estado = "PASS" if condicion else "FAIL"
    print(f"{estado} {nombre}" + (f" ({detalle})" if detalle and not condicion else ""), flush=True)
    resultados.append({"caso": nombre, "resultado": estado, "detalle": "" if condicion else detalle})
    return condicion


def login(page, usuario, clave):
    page.goto(f"{BASE}/login/")
    page.fill("#id_username", usuario)
    page.fill("#id_password", clave)
    page.click("button[type=submit]")
    page.wait_for_load_state()


def logout(page):
    page.goto(f"{BASE}/tickets/")
    page.click("button:has-text('Cerrar sesión')")
    page.wait_for_load_state()


def main():
    marca_tiempo = datetime.now().strftime("%Y%m%d-%H%M%S")
    salida = Path(os.environ["NAVEGADOR_SALIDA"]) if os.environ.get("NAVEGADOR_SALIDA") \
        else RAIZ / ".local" / f"navegador-{marca_tiempo}"
    salida.mkdir(parents=True, exist_ok=True)
    home = preparar_home(salida)
    credenciales = json.loads(CREDENCIALES.read_text())
    inicial = conteos()
    print(f"Conteos iniciales: {inicial}")
    peticiones = []
    errores_fatales = None

    entorno = {**os.environ, "HOME": str(home)}
    navegadores = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path.home() / ".cache" / "ms-playwright")
    entorno["PLAYWRIGHT_BROWSERS_PATH"] = navegadores

    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=True, env=entorno)
            ctx = navegador.new_context(locale="es-ES")
            ctx.on("request", lambda r: peticiones.append((r.method, r.url)))
            page = ctx.new_page()
            login(page, "usuario_a", credenciales["usuario_a"])
            caso("login usuario_a", page.url.startswith(f"{BASE}/tickets"), page.url)
            ct03 = page.get_attribute("body", "data-ct03")
            if ct03 != "on":
                raise NoAplica(f"data-ct03={ct03!r}")

            def borrar_peticiones():
                peticiones.clear()

            # 1. Carga del borrador desde el fragmento
            borrar_peticiones()
            page.goto(f"{BASE}/tickets/1/#borrador={enc(TEXTO)}")
            caso("textarea.value idéntico al original",
                 page.input_value("#id_contenido") == TEXTO)
            caso("pre.textContent idéntico al original",
                 page.text_content("#borrador-vista") == TEXTO)
            caso("sin elemento <b> dentro del pre", page.locator("#borrador-vista b").count() == 0)
            caso("contador visible", page.text_content("#borrador-contador").endswith("/ 2000"))
            caso("sin POST ni borrador en URLs al abrir",
                 not any(m == "POST" for m, _ in peticiones)
                 and not any(("borrador" in u.split("#")[0].lower() and "/static/" not in u) or MARCA in u
                             for _, u in peticiones),
                 str([m for m, _ in peticiones]))
            page.screenshot(path=str(salida / "01-carga.png"))

            # 2. Edición
            page.fill("#id_contenido", "otro <i>texto</i>\nnuevo")
            caso("edición actualiza la vista previa",
                 page.text_content("#borrador-vista") == "otro <i>texto</i>\nnuevo"
                 and page.locator("#borrador-vista i").count() == 0)
            caso("la edición no cambia el hash", page.evaluate("location.hash").startswith("#borrador="))

            # 3. Enlace compartible
            page.fill("#id_contenido", TEXTO)
            page.click("#borrador-enlace-boton")
            enlace = page.input_value("#borrador-enlace")
            esperado = f"{BASE}/tickets/1/#borrador={enc(TEXTO)}"
            caso("enlace compartible cumple el contrato", enlace == esperado)
            p2 = ctx.new_page()
            p2.goto(enlace)
            caso("enlace compartible reproduce el texto",
                 p2.input_value("#id_contenido") == TEXTO and p2.text_content("#borrador-vista") == TEXTO)
            p2.close()

            # 4. Descartar y recargar
            page.click("#borrador-descartar")
            caso("descartar vacía textarea, vista previa y hash",
                 page.input_value("#id_contenido") == ""
                 and (page.text_content("#borrador-vista") or "") == ""
                 and page.evaluate("location.hash") == "")
            page.reload()
            caso("recargar tras descartar no reaparece",
                 page.input_value("#id_contenido") == "" and (page.text_content("#borrador-vista") or "") == "")

            # 5. Fragmento malformado
            page.goto(f"{BASE}/tickets/1/#borrador=%E0%A4%A")
            page.reload()
            caso("fragmento malformado: mensaje y sin carga",
                 page.locator("#borrador-error").is_visible()
                 and page.input_value("#id_contenido") == ""
                 and "mal formado" in page.text_content("#borrador-error"))
            page.goto(f"{BASE}/tickets/1/")

            # 6. Límite de longitud
            emoji = "😀" * 2000
            page.goto(f"{BASE}/tickets/1/#borrador={enc(emoji)}")
            page.reload()
            caso("2000 code points con emoji sin error",
                 page.input_value("#id_contenido") == emoji
                 and not page.locator("#borrador-error").is_visible()
                 and page.text_content("#borrador-contador").strip() == "2000 / 2000")
            borrar_peticiones()
            largo = "😀" * 2001
            page.goto(f"{BASE}/tickets/2/")  # navega fuera para forzar carga completa
            page.goto(f"{BASE}/tickets/1/#borrador={enc(largo)}")
            page.reload()
            visible = page.locator("#borrador-error").is_visible()
            caso("2001 code points: error visible y sin truncar",
                 visible and page.input_value("#id_contenido") == largo)
            page.click("button:has-text('Publicar comentario')")
            time.sleep(0.5)
            caso("2001: submit bloqueado sin POST",
                 not any(m == "POST" for m, _ in peticiones), str(peticiones[-3:]))
            page.screenshot(path=str(salida / "02-limite.png"))

            # 6b. Cambio de hash en la misma página (hashchange)
            page.goto(f"{BASE}/tickets/1/")
            nuevo = "desde hashchange <u>x</u> 50% a+b\nfin"
            page.evaluate("h => { location.hash = h; }", f"borrador={enc(nuevo)}")
            page.wait_for_function("document.getElementById('id_contenido').value !== ''")
            caso("hashchange con textarea vacío carga el borrador",
                 page.input_value("#id_contenido") == nuevo
                 and page.text_content("#borrador-vista") == nuevo)
            page.fill("#id_contenido", "texto previo del usuario")
            otro = "otro borrador por hashchange"
            page.evaluate("h => { location.hash = h; }", f"borrador={enc(otro)}")
            page.wait_for_selector("#borrador-aviso", state="visible")
            caso("hashchange con texto: aviso visible y textarea sin cambios",
                 page.input_value("#id_contenido") == "texto previo del usuario")
            page.click("#borrador-reemplazar")
            caso("Reemplazar carga el borrador del nuevo hash",
                 page.input_value("#id_contenido") == otro
                 and page.text_content("#borrador-vista") == otro
                 and not page.locator("#borrador-aviso").is_visible())
            page.goto(f"{BASE}/tickets/1/")

            # 7. CRLF: 1999 'a' + salto = 2001 con el criterio del servidor
            page.goto(f"{BASE}/tickets/1/")
            page.fill("#id_contenido", "a" * 1999 + "\n")
            caso("salto de línea cuenta como 2 (2001)",
                 page.text_content("#borrador-contador").strip() == "2001 / 2000"
                 and page.locator("#borrador-error").is_visible())

            caso("abrir/previsualizar no cambia SQLite", conteos() == inicial, str(conteos()))

            # 8. Publicación explícita
            borrar_peticiones()
            page.goto(f"{BASE}/tickets/1/#borrador={enc(TEXTO)}")
            page.reload()
            with page.expect_navigation():
                page.click("button:has-text('Publicar comentario')")
            posts = [(m, u) for m, u in peticiones if m == "POST"]
            caso("un único POST a /tickets/1/comentarios/",
                 len(posts) == 1 and posts[0][1] == f"{BASE}/tickets/1/comentarios/", str(posts))
            caso("redirección a /tickets/1/ sin fragmento",
                 page.url == f"{BASE}/tickets/1/" and page.evaluate("location.hash") == "", page.url)
            articulos = page.locator("article").all_inner_texts()
            caso("comentario renderizado literal",
                 any("<b>texto</b>" in a and MARCA in a for a in articulos)
                 and page.locator("article b").count() == 0)
            caso("ninguna URL contiene el borrador",
                 not any(MARCA in u or "borrador=" in u.split("#")[0] for _, u in peticiones))
            page.screenshot(path=str(salida / "03-publicado.png"))
            logout(page)
            caso("logout usuario_a", "/login" in page.url or page.locator("#id_username").count() > 0)

            # 9. Usuario ajeno
            ctx_b = navegador.new_context(locale="es-ES")
            pb = ctx_b.new_page()
            login(pb, "usuario_b", credenciales["usuario_b"])
            r = pb.goto(f"{BASE}/tickets/1/#borrador={enc(TEXTO)}")
            caso("usuario_b: 404 y sin textarea",
                 r.status == 404 and pb.locator("#id_contenido").count() == 0, str(r.status))
            logout(pb)
            ctx_b.close()
            ctx.close()
            navegador.close()
    except NoAplica as motivo:
        print(f"N/A: CT-03 no está activo ({motivo}); los casos literales (textContent) no aplican.")
        resultados.append({"caso": "casos literales de la vista previa", "resultado": "N/A",
                           "detalle": f"CT-03 no activo: {motivo}"})
    except Exception as exc:  # noqa: BLE001
        errores_fatales = f"{type(exc).__name__}: {exc}"
        caso("ejecución sin excepciones", False, errores_fatales)
    finally:
        # Limpieza: solo comentarios con la marca única de esta ejecución
        con = sqlite3.connect(DB)
        try:
            con.execute("delete from tickets_comentario where contenido like ?", (f"%{MARCA}%",))
            con.commit()
        finally:
            con.close()
        final = conteos()
        print(f"Conteos finales: {final}")
        caso("conteos finales iguales a los iniciales", final == inicial, f"{inicial} -> {final}")
        resumen = {
            "marca": MARCA, "conteos_iniciales": inicial, "conteos_finales": final,
            "resultados": resultados,
            "fallos": [r["caso"] for r in resultados if r["resultado"] == "FAIL"],
        }
        (salida / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2))
        print(f"Resumen en {salida / 'resumen.json'}")
    return 1 if any(r["resultado"] == "FAIL" for r in resultados) else 0


if __name__ == "__main__":
    sys.exit(main())
