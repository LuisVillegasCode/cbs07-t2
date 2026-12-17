#!/usr/bin/env bash
# Uso exclusivo dentro del Dev Container Personal.
set -eu
RAIZ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [ ! -e /.dockerenv ] || [ "$RAIZ" != /workspaces/cbs07-t2 ]; then
    printf 'Ejecuta bash scripts/dev.sh dentro del Dev Container Personal.\n' >&2
    exit 1
fi
if [ ! -x "$RAIZ/.venv/bin/python" ]; then
    printf 'No está disponible .venv/bin/python. Comprueba Python 3.13.18 y .venv dentro del contenedor.\n' >&2
    exit 1
fi
cd "$RAIZ"
exec "$RAIZ/.venv/bin/python" -u scripts/laboratorio.py
