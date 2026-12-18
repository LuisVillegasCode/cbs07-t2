#!/usr/bin/env bash
# Medicion de latencia (cliente, a traves de Caddy) sin escribir en db.sqlite3
# (uso exclusivo en Personal). Analogo a navegador.sh.
# Uso: bash scripts/latencia.sh [PERFIL=C] [--piloto] [--n N] [--w W]
# Usa .local/bases/navegador.sqlite3, restaurada antes y despues, y un
# lanzador propio que se detiene al terminar. No toca procesos ajenos.
set -eu
RAIZ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [ ! -e /.dockerenv ] || [ "$RAIZ" != /workspaces/cbs07-t2 ]; then
    printf 'Ejecuta bash scripts/latencia.sh dentro del Dev Container Personal.\n' >&2
    exit 1
fi
PERFIL="${1:-C}"
[ "$#" -gt 0 ] && shift
case "$PERFIL" in
    [A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]) ;;
    *) printf 'Perfil invalido.\n' >&2; exit 1 ;;
esac
PY="$RAIZ/.venv/bin/python"
[ -e "$PY" ] || { printf 'Falta %s.\n' "$PY" >&2; exit 1; }
cd "$RAIZ"
mkdir -p .local
chmod 700 .local

exec 9>>.local/personal.lock
if ! flock -n 9; then
    printf 'Ya hay un lanzador Personal activo. Detenlo (Ctrl+C en su terminal) y reintenta.\n' >&2
    exit 1
fi
exec 9>&-

export LAB_DB_PATH=.local/bases/navegador.sqlite3
export LAB_PROFILE="$PERFIL"
mkdir -p .local/bases .local/latencia
chmod 700 .local/bases .local/latencia
MARCA="$(date +%Y%m%d-%H%M%S)"
SALIDA="$RAIZ/.local/latencia/lanzador-$PERFIL-$MARCA"
mkdir -p "$SALIDA"
printf 'Perfil: %s; base: %s; salida: %s\n' "$PERFIL" "$LAB_DB_PATH" "$SALIDA"
if [ ! -e "$LAB_DB_PATH" ]; then
    "$PY" manage.py migrate --noinput > "$SALIDA/preparacion.log" 2>&1
    "$PY" manage.py preparar_laboratorio >> "$SALIDA/preparacion.log" 2>&1
fi
"$PY" manage.py restaurar_laboratorio --confirmar > "$SALIDA/restauracion.log" 2>&1

PID=""
limpiar() {
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
        kill -TERM "$PID" 2>/dev/null || true
        wait "$PID" 2>/dev/null || true
    fi
    PID=""
}
trap limpiar EXIT
trap 'exit 130' INT TERM HUP
bash scripts/dev.sh > "$SALIDA/lanzador.out" 2>&1 &
PID=$!
for _ in $(seq 1 180); do
    grep -q "LABORATORIO ACTIVO" "$SALIDA/lanzador.out" && break
    if ! kill -0 "$PID" 2>/dev/null; then
        printf 'El lanzador termino antes de activarse. Revisa %s/lanzador.out\n' "$SALIDA" >&2
        exit 1
    fi
    sleep 0.5
done
grep -q "LABORATORIO ACTIVO" "$SALIDA/lanzador.out" || {
    printf 'Tiempo agotado esperando LABORATORIO ACTIVO. Revisa %s/lanzador.out\n' "$SALIDA" >&2
    exit 1
}
printf 'Lanzador activo (PID propio %s).\n' "$PID"

set +e
"$PY" experiments/latencia.py "$@" 2>&1 | tee "$SALIDA/latencia.log"
ESTADO=${PIPESTATUS[0]}
set -e
limpiar
# Limpieza: devuelve la base separada a su estado inicial (comentarios, perfil, estado).
"$PY" manage.py restaurar_laboratorio --confirmar > "$SALIDA/restauracion_final.log" 2>&1 || \
    printf 'Aviso: no se pudo restaurar la base al final.\n' >&2
printf 'Resultado de latencia: %s\n' "$ESTADO"
exit "$ESTADO"
