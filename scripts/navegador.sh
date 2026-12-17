#!/usr/bin/env bash
# Prueba de navegador sin escribir en db.sqlite3 (uso exclusivo en Personal).
# Uso: bash scripts/navegador.sh [PERFIL=C] [prueba=vista_previa]
# prueba: vista_previa | flujo_perfiles (o una ruta pruebas_navegador/<nombre>.py).
# Usa .local/bases/navegador.sqlite3, restaurada antes de cada ejecución, y un
# lanzador propio que se detiene al terminar. No toca procesos ajenos.
set -eu
RAIZ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [ ! -e /.dockerenv ] || [ "$RAIZ" != /workspaces/cbs07-t2 ]; then
    printf 'Ejecuta bash scripts/navegador.sh dentro del Dev Container Personal.\n' >&2
    exit 1
fi
PERFIL="${1:-C}"
PRUEBA="${2:-vista_previa}"
case "$PRUEBA" in
    */*|*.py) ;;
    *[!A-Za-z0-9_]*|"") printf 'Nombre de prueba inválido.\n' >&2; exit 1 ;;
    *) PRUEBA="pruebas_navegador/$PRUEBA.py" ;;
esac
case "$PERFIL" in
    [A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]|[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]) ;;
    *) printf 'Perfil inválido.\n' >&2; exit 1 ;;
esac
case "$PRUEBA" in
    pruebas_navegador/*.py) ;;
    *) printf 'La prueba debe estar en pruebas_navegador/*.py.\n' >&2; exit 1 ;;
esac
PY="$RAIZ/.venv/bin/python"
PYNAV="$RAIZ/.venv-navegador/bin/python"
for f in "$PY" "$PYNAV" "$RAIZ/$PRUEBA"; do
    [ -e "$f" ] || { printf 'Falta %s.\n' "$f" >&2; exit 1; }
done
cd "$RAIZ"
mkdir -p .local
chmod 700 .local

# (a) Rechazar si hay un lanzador activo (lo detecta por el bloqueo; se libera enseguida).
exec 9>>.local/personal.lock
if ! flock -n 9; then
    printf 'Ya hay un lanzador Personal activo. Deténlo (Ctrl+C en su terminal) y reintenta.\n' >&2
    exit 1
fi
exec 9>&-

# (b) Base propia.
export LAB_DB_PATH=.local/bases/navegador.sqlite3
export LAB_PROFILE="$PERFIL"
mkdir -p .local/bases
chmod 700 .local/bases
MARCA="$(date +%Y%m%d-%H%M%S)"
SALIDA="$RAIZ/.local/navegador-$MARCA"
mkdir -p "$SALIDA"
chmod 700 "$SALIDA"
printf 'Perfil: %s; base: %s; salida: .local/navegador-%s\n' "$PERFIL" "$LAB_DB_PATH" "$MARCA"
if [ ! -e "$LAB_DB_PATH" ]; then
    printf 'Creando %s (migrate + preparar_laboratorio)...\n' "$LAB_DB_PATH"
    "$PY" manage.py migrate --noinput > "$SALIDA/preparacion.log" 2>&1
    "$PY" manage.py preparar_laboratorio >> "$SALIDA/preparacion.log" 2>&1
fi

# (c) Restaurar antes de cada ejecución (solo la base configurada).
"$PY" manage.py restaurar_laboratorio --confirmar > "$SALIDA/restauracion.log" 2>&1

# (d) Lanzador propio como hijo; se detiene solo su PID.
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
        printf 'El lanzador terminó antes de activarse. Revisa %s/lanzador.out\n' "$SALIDA" >&2
        exit 1
    fi
    sleep 0.5
done
grep -q "LABORATORIO ACTIVO" "$SALIDA/lanzador.out" || {
    printf 'Tiempo agotado esperando LABORATORIO ACTIVO. Revisa %s/lanzador.out\n' "$SALIDA" >&2
    exit 1
}
printf 'Lanzador activo (PID propio %s).\n' "$PID"

# (e) Prueba y salida en .local/navegador-<ts>/.
set +e
NAVEGADOR_SALIDA="$SALIDA" "$PYNAV" "$PRUEBA" 2>&1 | tee "$SALIDA/prueba.log"
ESTADO=${PIPESTATUS[0]}
set -e
limpiar
printf 'Resultado de la prueba: %s (salida en %s)\n' "$ESTADO" "$SALIDA"
exit "$ESTADO"
