"""Utilidades comunes de las pruebas de navegador (Playwright).

Protecciones: LAB_DB_PATH es obligatorio y debe ser .local/bases/<nombre>.sqlite3
(nunca db.sqlite3). Chromium confía en la CA pública de Caddy mediante una base
NSS temporal en un HOME temporal; no se ignoran errores de certificado.
No imprime ni guarda contraseñas, cookies ni tokens.
"""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parent.parent
BASE = "https://helpdesk.test:8443"
CA = RAIZ / ".local" / "caddy-root.crt"
CREDENCIALES = RAIZ / ".local" / "credenciales_laboratorio.json"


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


def enc(texto):
    # Equivalente a encodeURIComponent
    return quote(texto, safe="-_.!~*'()")


def conteos(db):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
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


def entorno_chromium(home):
    entorno = {**os.environ, "HOME": str(home)}
    entorno["PLAYWRIGHT_BROWSERS_PATH"] = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") \
        or str(Path.home() / ".cache" / "ms-playwright")
    return entorno
