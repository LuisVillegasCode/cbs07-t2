#!/usr/bin/env bash
# Lo ejecuta VS Code en WSL antes de usar Compose. No se ejecuta en la app.
set -Eeuo pipefail
RAIZ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
fallo() { printf 'ERROR [host]: %s\nAcción: %s\n' "$1" "$2" >&2; exit 1; }
[[ ! -e /.dockerenv ]] || fallo 'La preparación del host se ejecutó dentro de un contenedor.' 'Abre primero la carpeta con VS Code conectado a WSL.'
[[ "$(id -u)" != 0 ]] || fallo 'WSL se está usando como root.' 'Abre Ubuntu con tu usuario normal, sin sudo.'
for herramienta in docker python3; do
    command -v "$herramienta" >/dev/null || fallo "Falta $herramienta en WSL." 'Revisa el host; no instales Docker dentro del Dev Container.'
done
[[ ! -e "$RAIZ/.env" ]] || fallo 'Hay un .env en la raíz que Compose intentaría leer.' 'La configuración adaptada usa .local/django.env; revisa la instalación antes de abrir el contenedor.'
contexto="$(docker context show)"
opciones="$(docker info --format '{{json .SecurityOptions}}')" \
    || fallo 'Docker no responde.' 'Inicia Docker rootless en WSL.'
[[ "$contexto" == rootless && "$opciones" == *name=rootless* ]] \
    || fallo 'El daemon o contexto no corresponde a Docker rootless.' 'En WSL: docker context use rootless'
docker compose version
docker compose --project-directory "$RAIZ" --env-file /dev/null -f "$RAIZ/compose.yaml" config --quiet \
    || fallo 'Compose no es válido.' 'Revisa compose.yaml y los registros de Dev Containers.'
if ! docker network inspect cbs07-t2-net >/dev/null 2>&1; then
    docker network create cbs07-t2-net >/dev/null \
        || fallo 'No se pudo preparar cbs07-t2-net.' 'Revisa Docker rootless en WSL.'
fi
for volumen in cbs07-t2_caddy_data cbs07-t2_caddy_config cbs07-t2-claude-personal cbs07-t2-codex-personal; do
    docker volume inspect "$volumen" >/dev/null 2>&1 \
        || fallo "No existe el volumen anterior $volumen." 'Comprueba el contexto Docker. No se creará un volumen vacío que sustituya tus datos.'
done
# Debe coincidir con la imagen de caddy en compose.yaml (referencia fijada por digest).
REF_CADDY='caddy:2.11.9@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7'
grep -qF -- "image: $REF_CADDY" "$RAIZ/compose.yaml" \
    || fallo 'REF_CADDY de este script no coincide con la imagen de caddy en compose.yaml.' 'Actualiza ambos con la misma referencia.'
imagen_caddy="$(docker image inspect "$REF_CADDY" --format '{{.Id}}')" \
    || fallo "No existe localmente la imagen fijada $REF_CADDY." "En WSL: docker pull $REF_CADDY (solo en una instalación nueva; en la actual la imagen ya existe y no debe descargarse de nuevo)."
mkdir -p "$RAIZ/.local"
python3 - "$RAIZ" "$contexto" "$opciones" "$imagen_caddy" <<'PY'
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

raiz = Path(sys.argv[1])
datos = {
    "verificado_utc": datetime.now(timezone.utc).isoformat(),
    "contexto": sys.argv[2],
    "security_options": json.loads(sys.argv[3]),
    "imagen_caddy": sys.argv[4],
    "red": "cbs07-t2-net",
    "volumen_ca": "cbs07-t2_caddy_data",
}
fd, temporal = tempfile.mkstemp(prefix="infraestructura-", dir=raiz / ".local")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")
    # Contiene solo metadatos públicos de infraestructura, nunca secretos.
    os.chmod(temporal, 0o644)
    os.replace(temporal, raiz / ".local" / "infraestructura.json")
finally:
    Path(temporal).unlink(missing_ok=True)
PY
printf 'OK [host]: rootless, Compose, red y volúmenes existentes verificados.\n'
