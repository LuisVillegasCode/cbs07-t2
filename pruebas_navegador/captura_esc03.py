"""Captura de evidencia ESC-03 (vista previa del borrador) a página completa.

Uso: via scripts/navegador.sh <PERFIL> captura_esc03 (necesita LAB_DB_PATH en
.local/bases, Caddy activo y el lanzador del perfil). Inicia sesión como
usuario_a, carga la vista previa del borrador con la carga X4-ESC03-01 desde el
fragmento y guarda una captura de PÁGINA COMPLETA en NAVEGADOR_SALIDA/
esc03_<perfil>.png (así se ve el panel de vista previa, que queda bajo el
pliegue en una captura de viewport). En perfil A (CT-03 off) la vista previa usa
innerHTML y la carga se ejecuta; en C (CT-03 on) usa textContent y se muestra
como texto. No imprime ni guarda secretos.
"""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
import sys
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from comun import BASE, CREDENCIALES, base_de_pruebas, enc, entorno_chromium, preparar_home  # noqa: E402

DB = base_de_pruebas()
CARGA = ("<img src=x onerror=\"document.documentElement.setAttribute('data-lab-xss',"
         "'X4-ESC03-01');console.log('LAB_XSS_MARKER:X4-ESC03-01')\">")


def main():
    salida = Path(os.environ["NAVEGADOR_SALIDA"])
    salida.mkdir(parents=True, exist_ok=True)
    home = preparar_home(salida)
    cred = json.loads(CREDENCIALES.read_text())
    with sync_playwright() as p:
        nav = p.chromium.launch(headless=True, env=entorno_chromium(home))
        page = nav.new_context(locale="es-ES").new_page()
        r = page.goto(f"{BASE}/login/")
        perfil = (r.headers.get("x-lab-profile") if r else None) or "?"
        page.fill("#id_username", "usuario_a")
        page.fill("#id_password", cred["usuario_a"])
        page.click("button[type=submit]")
        page.wait_for_load_state()
        page.goto(f"{BASE}/tickets/1/#borrador={enc(CARGA)}")
        page.wait_for_timeout(1500)
        ct03 = page.get_attribute("body", "data-ct03")
        marcador = page.get_attribute("html", "data-lab-xss")
        destino = salida / f"esc03_{perfil}.png"
        page.screenshot(path=str(destino), full_page=True)
        print(f"perfil={perfil} data-ct03={ct03} data-lab-xss={marcador!r} -> {destino.name}")
        nav.close()


if __name__ == "__main__":
    main()
