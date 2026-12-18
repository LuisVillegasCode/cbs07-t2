#!/usr/bin/env bash
# Orquestador unico del experimento (desatendido; uso exclusivo en Personal).
# Uso:
#   bash scripts/experimento.sh                 # corrida COMPLETA (10 perfiles)
#   bash scripts/experimento.sh --piloto        # pilotaje reducido (A, B, C; latencia N piloto)
# Variables opcionales:
#   PERFILES="A B C"   sobrescribe la lista de perfiles de seguridad
#   REPETICIONES=N     repeticiones de la etapa de seguridad (defecto: protocolo.json)
#   LATENCIA_N, LATENCIA_W   sobrescriben N y W de la latencia
# Lee experiments/protocolo.json (fuente de verdad). Etapas: seguridad (reutiliza
# scripts/navegador.sh <PERFIL> hito4_repair) -> consolidacion -> IA (modelo si
# Ollama responde; si no, evidencia versionada del hito 5; NUNCA falla por ello)
# -> latencia (scripts/latencia.sh) -> limpieza y verificacion de db.sqlite3.
# Salidas: .local/experimento/<marca>/ (log, resumenes, consolidado) y el
# consolidado de la ultima corrida en .local/experimento/consolidado.json.
set -eu
RAIZ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [ ! -e /.dockerenv ] || [ "$RAIZ" != /workspaces/cbs07-t2 ]; then
    printf 'Ejecuta bash scripts/experimento.sh dentro del Dev Container Personal.\n' >&2
    exit 1
fi
PILOTO=0
for a in "$@"; do
    case "$a" in
        --piloto) PILOTO=1 ;;
        *) printf 'Opcion desconocida: %s\n' "$a" >&2; exit 1 ;;
    esac
done
PY="$RAIZ/.venv/bin/python"
for f in "$PY" "$RAIZ/.venv-navegador/bin/python" "$RAIZ/experiments/protocolo.json"; do
    [ -e "$f" ] || { printf 'Falta %s.\n' "$f" >&2; exit 1; }
done
cd "$RAIZ"
mkdir -p .local
chmod 700 .local

# Lanzador activo: se detecta por el bloqueo (se libera enseguida).
exec 9>>.local/personal.lock
if ! flock -n 9; then
    printf 'Ya hay un lanzador Personal activo. Detenlo (Ctrl+C en su terminal) y reintenta.\n' >&2
    exit 1
fi
exec 9>&-

# Parametros desde protocolo.json.
eval "$("$PY" - "$PILOTO" <<'PYEOF'
import json, sys
p = json.load(open("experiments/protocolo.json", encoding="utf-8"))
piloto = sys.argv[1] == "1"
o = p["orden_ejecucion"]
perfiles = o["perfiles_piloto"] if piloto else o["perfiles"]
print("PERFILES_PROTO='%s'" % " ".join(perfiles))
print("REP_PROTO=%d" % p["repeticiones"]["seguridad"])
print("PERFILES_LAT='%s'" % " ".join(p["repeticiones"]["latencia_perfiles"]))
print("MARCA_IA='amb_20261218'")
PYEOF
)"
PERFILES="${PERFILES:-$PERFILES_PROTO}"
REPETICIONES="${REPETICIONES:-$REP_PROTO}"
case "$REPETICIONES" in ''|*[!0-9]*|0) printf 'REPETICIONES invalido.\n' >&2; exit 1 ;; esac
for p in $PERFILES $PERFILES_LAT; do
    case "$p" in *[!A-Za-z0-9]*|"") printf 'Perfil invalido: %s\n' "$p" >&2; exit 1 ;; esac
done

MARCA="$(date +%Y%m%d-%H%M%S)"
RUN="$RAIZ/.local/experimento/$MARCA"
mkdir -p "$RUN"
chmod 700 .local/experimento "$RUN"
LOG="$RUN/experimento.log"
exec > >(tee -a "$LOG") 2>&1

T0=$(date +%s)
FALLOS=0
SHA_INI="$(sha256sum db.sqlite3 | cut -d' ' -f1)"
echo "== Experimento $MARCA (piloto=$PILOTO) =="
echo "Perfiles de seguridad: $PERFILES; repeticiones: $REPETICIONES"
echo "db.sqlite3 sha256 inicial: $SHA_INI"

# ---------------------------------------------------------------- seguridad
echo "== Etapa 1: seguridad =="
for r in $(seq 1 "$REPETICIONES"); do
    D="$RUN/rep$r"
    mkdir -p "$D"
    for p in $PERFILES; do
        T1=$(date +%s)
        rm -f ".local/hito4/resumen_$p.json"
        est=OK
        if ! bash scripts/navegador.sh "$p" hito4_repair > "$D/seguridad_$p.log" 2>&1; then
            est="FALLO(ver $D/seguridad_$p.log)"
            FALLOS=$((FALLOS + 1))
        fi
        if [ -e ".local/hito4/resumen_$p.json" ]; then
            cp ".local/hito4/resumen_$p.json" "$D/resumen_$p.json"
        else
            est="$est SIN-RESUMEN"
            FALLOS=$((FALLOS + 1))
        fi
        echo "  rep$r perfil $p: $est ($(( $(date +%s) - T1 )) s)"
    done
done

# ------------------------------------------------------------ consolidacion
echo "== Etapa 2: consolidacion =="
mkdir -p .local/experimento
for r in $(seq 1 "$REPETICIONES"); do
    "$PY" experiments/consolidar.py --dir "$RUN/rep$r" --salida "$RUN/rep$r/consolidado.json" \
        || FALLOS=$((FALLOS + 1))
done
cp "$RUN/rep1/consolidado.json" "$RUN/consolidado.json"
cp "$RUN/rep1/consolidado.json" .local/experimento/consolidado.json
echo "Consolidado fijo: .local/experimento/consolidado.json"
for r in $(seq 2 "$REPETICIONES"); do
    if cmp -s "$RUN/rep1/consolidado.json" "$RUN/rep$r/consolidado.json"; then
        echo "  Reproducibilidad rep1 vs rep$r: IDENTICOS"
    else
        echo "  Reproducibilidad rep1 vs rep$r: DIFIEREN"
        FALLOS=$((FALLOS + 1))
    fi
done

# ----------------------------------------------------------------------- IA
echo "== Etapa 3: IA =="
IA_DIR="$RUN/ia"
mkdir -p "$IA_DIR"
IA_MODO=""
if curl -s -m 3 -o /dev/null http://localhost:11434/api/tags; then
    IA_MODO="modelo"
    echo "  Ollama responde: se ejecuta analizar.py (3 repeticiones)."
    if "$PY" experiments/analizar.py --repeticiones 3 --marca "exp_$MARCA" > "$IA_DIR/analizar.log" 2>&1; then
        [ -e .local/hito5/metricas_reglas.json ] || cp experiments/evidencia_ia/metricas_reglas.json .local/hito5/
        "$PY" experiments/evaluar_ia.py --marca "exp_$MARCA" > "$IA_DIR/evaluar.log" 2>&1 \
            || { echo "  AVISO: la evaluacion de la corrida con modelo fallo (ver $IA_DIR/evaluar.log)."; }
    else
        echo "  AVISO: analizar.py fallo; se usa la evidencia versionada."
        IA_MODO=""
    fi
fi
if [ -z "$IA_MODO" ]; then
    IA_MODO="evidencia_versionada"
    echo "  Ollama NO responde en localhost:11434: se usa la evidencia versionada del hito 5"
    echo "  (experiments/evidencia_ia, marca $MARCA_IA); no es un fallo."
    cp experiments/evidencia_ia/* "$IA_DIR/"
    if "$PY" experiments/evaluar_ia.py --marca "$MARCA_IA" --dir "$IA_DIR" > "$IA_DIR/evaluar.log" 2>&1; then
        if cmp -s "$IA_DIR/metricas_ia_$MARCA_IA.json" "experiments/evidencia_ia/metricas_ia_$MARCA_IA.json"; then
            echo "  Metricas de IA reproducidas: IDENTICAS a la evidencia versionada."
        else
            echo "  AVISO: las metricas recalculadas difieren de las versionadas."
        fi
        grep -E "^rep [0-9]" "$IA_DIR/evaluar.log" | sed 's/^/    /' || true
    else
        echo "  AVISO: evaluar_ia.py fallo (ver $IA_DIR/evaluar.log); no se aborta."
    fi
fi
echo "IA modo: $IA_MODO" > "$IA_DIR/modo.txt"

# ------------------------------------------------------------------ latencia
echo "== Etapa 4: latencia (pilotaje; la medicion definitiva es del hito 7) =="
LAT_ARGS=""
[ "$PILOTO" = 1 ] && LAT_ARGS="--piloto"
for p in $PERFILES_LAT; do
    # shellcheck disable=SC2086
    if bash scripts/latencia.sh "$p" $LAT_ARGS > "$RUN/latencia_$p.log" 2>&1; then
        echo "  latencia $p: OK"
    else
        echo "  latencia $p: FALLO (ver $RUN/latencia_$p.log)"
        FALLOS=$((FALLOS + 1))
    fi
done
"$PY" experiments/latencia.py --resumen "$(echo $PERFILES_LAT | tr ' ' ',')" | tee "$RUN/latencia_resumen.txt" \
    || FALLOS=$((FALLOS + 1))

# ------------------------------------------------------------------ limpieza
echo "== Etapa 5: limpieza =="
LAB_DB_PATH=.local/bases/navegador.sqlite3 "$PY" manage.py restaurar_laboratorio --confirmar \
    > "$RUN/restauracion_final.log" 2>&1 \
    && echo "  Base separada restaurada." || { echo "  AVISO: no se pudo restaurar la base separada."; FALLOS=$((FALLOS + 1)); }
SHA_FIN="$(sha256sum db.sqlite3 | cut -d' ' -f1)"
echo "db.sqlite3 sha256 final:   $SHA_FIN"
if [ "$SHA_INI" = "$SHA_FIN" ]; then
    echo "db.sqlite3: SIN CAMBIOS (coincide)."
else
    echo "db.sqlite3: CAMBIO DETECTADO."
    FALLOS=$((FALLOS + 1))
fi
echo "== Resumen: fallos=$FALLOS; duracion=$(( $(date +%s) - T0 )) s; salida=$RUN =="
[ "$FALLOS" -eq 0 ]
