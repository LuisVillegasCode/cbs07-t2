# CBS07 T2 — Laboratorio de mesa de ayuda (hito 2)

## 1. Descripción y alcance

Aplicación Django de mesa de ayuda con datos ficticios, usada como laboratorio
del T2 de CBS07. Parte del caso del T1 (grupo 4, caso 2) sobre XSS y CSRF.

El **hito 2** entrega un laboratorio y una aplicación funcional **reproducibles**:
autenticación, tickets, comentarios, cambio de estado, vista previa de borradores
en el navegador (FL-03), preparación y restauración controlada de datos, límites
de sesión y un lanzador con diagnóstico. **No incluye debilidades deliberadas**:
los ataques, los perfiles vulnerables o comparativos, la CSP con nonces, Fetch
Metadata y los componentes de IA pertenecen a hitos posteriores.

Indicación de dónde se ejecuta cada comando:

- **PowerShell**: Windows.
- **WSL**: Ubuntu 24.04 (usuario normal, no root).
- **Personal**: terminal dentro del Dev Container «CBS07 T2 - Personal»
  (`node ➜ /workspaces/cbs07-t2`).

## 2. Arquitectura

`compose.yaml` define dos servicios en la red Docker externa `cbs07-t2-net`:

| Servicio | Función | Red |
| --- | --- | --- |
| `app` | Contenedor Personal (imagen Node 24 con feature Python). Aquí se ejecuta Django con el lanzador. Alias de red `cbs07-app`. | `cbs07-t2-net` |
| `caddy` | Proxy HTTPS con CA interna (`tls internal`). Publica solo `127.0.0.1:8443`. Alias `helpdesk.test`, `attacker.test`, `evil.helpdesk.test`. | `cbs07-t2-net` |

- Django escucha en `0.0.0.0:8000` **dentro** del contenedor; ese puerto no se
  publica al anfitrión (el servicio `app` de `compose.yaml` no tiene `ports`) y en
  la red `cbs07-t2-net` solo deben estar `app` y `caddy`. **Pendiente de ejecución
  por el usuario (no comprobado):** en WSL,
  `docker compose --env-file /dev/null port app 8000` debe fallar o no mostrar
  nada, y
  `docker network inspect cbs07-t2-net --format '{{range .Containers}}{{.Name}} {{end}}'`
  debe listar únicamente los contenedores de `app` y `caddy`.
- Estáticos: con `DEBUG=False` (valor por defecto; `LAB_DEBUG`) Django no los sirve.
  `collectstatic` los deja en `staticfiles/` (ignorado por Git; lo ejecuta el
  lanzador) y Caddy los sirve en `https://helpdesk.test:8443/static/` desde el
  montaje de solo lectura `./staticfiles:/var/www/helpdesk-static`. Tras actualizar
  `compose.yaml` hay que recrear Caddy (WSL, con `staticfiles/` ya creado):
  `docker compose --env-file /dev/null up -d caddy`.
- Cabeceras base de Django en todos los perfiles: `X-Content-Type-Options: nosniff`
  y `Referrer-Policy: same-origin`. **No se define HSTS**
  (`SECURE_HSTS_SECONDS`): con una CA local complicaría el cambio entre perfiles y
  hosts del laboratorio; `check --deploy` advertirá `security.W004` a propósito.
- Caddy hace proxy de `helpdesk.test:8443` hacia `cbs07-app:8000` con
  `X-Forwarded-Proto: https`; `attacker.test` y `evil.helpdesk.test` sirven los
  sitios estáticos de `sites/`.
- Tres nombres HTTPS: `https://helpdesk.test:8443`, `https://attacker.test:8443`,
  `https://evil.helpdesk.test:8443`.
- El navegador de Windows llega a Caddy por `127.0.0.1:8443`; hay que resolver los
  tres nombres a `127.0.0.1` (sección 4.9).
- El contenedor se abre con Docker rootless en WSL. No se monta el socket de Docker.

Archivos excluidos de Git (no existen en una copia nueva y deben crearse):
`.venv/`, `.venv-navegador/`, `db.sqlite3*`, `.env*` (salvo `.env.example`),
`.local/` (secretos, CA exportada, credenciales, respaldos, registros y
evidencias) y `.devcontainer/local/`.

## 3. Imágenes y versiones

| Componente | Versión |
| --- | --- |
| Imagen `app` | `mcr.microsoft.com/devcontainers/javascript-node:24-bookworm@sha256:3c8ce4987c62687416c86d803e2bef2a193ed25b370ed4378992c3b154dd65d5` |
| Imagen `caddy` | `caddy:2`, con `pull_policy: never` (etiqueta **local**; hay que tenerla ya en el Docker de WSL) |
| Feature Python | `ghcr.io/devcontainers/features/python:1.8.2` fijada por `devcontainer-lock.json`; Python 3.13.18 |
| Python / Django | 3.13.18 / Django 5.2.20 (ver `requirements.txt`) |
| Pruebas de navegador | Playwright 1.66.0 y Chromium (ver `requirements-navegador.txt`) |

**Pendiente (TODO también en `compose.yaml`):** fijar Caddy por digest real
obtenido en WSL. `caddy:2` es una etiqueta móvil local. `.local/infraestructura.json`
registra el *ID de imagen local* (`sha256:…`), que **no** es un RepoDigest
descargable. Falta fijar Caddy por digest; no se ha comprobado ningún digest
publicable.

### Marcador de XSS

El marcador que usan los laboratorios para demostrar ejecución de script es
**siempre el par**: el atributo `data-lab-xss` en `<html>` y un mensaje de consola
con prefijo `LAB_XSS_MARKER:`. `https://attacker.test:8443/m.js` (servido por
Caddy con `Content-Type: application/javascript`) ejecuta
`document.documentElement.setAttribute('data-lab-xss', 'm.js')` y
`console.log('LAB_XSS_MARKER:m.js')`. Ver ambos distingue la **ejecución** de un
script de la simple **inserción de marcado** (un `<script>` insertado pero no
ejecutado no deja ninguno de los dos).

### Entorno y reproducibilidad

- `LAB_DEBUG`: `true/false/1/0/yes/no/on/off` (sin distinguir mayúsculas); vacío o
  ausente = `False`; otro valor detiene el arranque.
- `LAB_DB_PATH`: solo `db.sqlite3` (por defecto) o `.local/bases/<nombre>.sqlite3`
  con `<nombre>` de 1 a 40 caracteres `[A-Za-z0-9_-]`; relativa al proyecto, sin
  `..`, sin rutas absolutas ni enlaces simbólicos. Es también la única base sobre la
  que opera `restaurar_laboratorio`. El lanzador acepta la base configurada si
  existe (no crea bases).

## 4. Primera preparación (instalación nueva)

Estado de comprobación: los pasos marcados **[probado]** se ejecutaron en este
entorno durante el hito 2. Los marcados **[no reprobado]** se documentan a partir
de la configuración, pero no se repitieron en un entorno limpio (la reproducción
completa corresponde al hito 9).

### 4.1 Contexto Docker y proyecto (WSL) [no reprobado]

```bash
docker context use rootless
docker info --format '{{json .SecurityOptions}}'
```

Debe incluir `name=rootless`. El proyecto vive en WSL, p. ej.
`<RUTA_DEL_REPOSITORIO>`.

### 4.2 Perfil Personal (WSL) [no reprobado]

`.devcontainer/local/` no está en Git. Copia la plantilla:

```bash
cd <RUTA_DEL_REPOSITORIO>
mkdir -p .devcontainer/local && cp infra/devcontainer-personal/devcontainer.json infra/devcontainer-personal/devcontainer-lock.json .devcontainer/local/
```

Detalles en `infra/devcontainer-personal/README.md`. Las herramientas
personales del `postCreateCommand` (Claude Code y Codex) son opcionales y no hace
falta autenticarlas para usar la aplicación.

### 4.3 Red y volúmenes (WSL) [no reprobado en instalación nueva]

`scripts/verificar_host.sh` (lo ejecuta VS Code como `initializeCommand`) **crea
la red** `cbs07-t2-net` si no existe, pero **falla a propósito** si faltan los
volúmenes externos, para no sustituir con volúmenes vacíos los ya existentes.

**Solo en una instalación nueva**, y solo si no existen (`docker volume ls
--filter name=cbs07-t2`), créalos en WSL:

```bash
docker volume create cbs07-t2_caddy_data
docker volume create cbs07-t2_caddy_config
docker volume create cbs07-t2-claude-personal
docker volume create cbs07-t2-codex-personal
```

**No lo hagas si ya existen**, en particular `cbs07-t2_caddy_data`, que contiene la
CA de Caddy: recrearlo invalida el certificado exportado y la confianza ya
instalada en Windows. La red también puede crearse a mano:
`docker network create cbs07-t2-net`.

### 4.4 Imagen de Caddy (WSL) [no reprobado]

La imagen `caddy:2` debe existir localmente (`docker image inspect caddy:2`); el
Compose no la descarga. Descargarla (`docker pull caddy:2`) es una decisión de la
instalación nueva y queda como pendiente fijarla por digest.

### 4.5 Abrir el contenedor (WSL y VS Code) [probado en el entorno actual]

```bash
cd <RUTA_DEL_REPOSITORIO>
code .
```

En VS Code: Ctrl+Shift+P → **Dev Containers: Reopen in Container** → «CBS07 T2 -
Personal». VS Code levanta `app` y `caddy`. La terminal debe mostrar
`node ➜ /workspaces/cbs07-t2`.

### 4.6 Entorno virtual y dependencias (Personal) [probado]

```bash
cd /workspaces/cbs07-t2
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

Python debe ser 3.13.18. No se actualizan las dependencias existentes.

### 4.7 Secreto local (Personal) [probado el comando equivalente en copia aislada]

El secreto va en `.local/django.env`, nunca en un `.env` de la raíz (Compose lo
leería y `verificar_host.sh` lo rechaza):

```bash
mkdir -p .local && chmod 700 .local
.venv/bin/python -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50))" > .local/django.env
chmod 600 .local/django.env
```

`.env.example` solo documenta el nombre de la variable.

### 4.8 Base de datos y datos iniciales (Personal) [probado en copia aislada]

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py preparar_laboratorio
```

### 4.9 Certificado de la CA y confianza en Windows [no reprobado en este hito]

Caddy crea su CA interna al arrancar con `tls internal`. Exporta **solo el
certificado público** (nunca las claves) a `.local/caddy-root.crt`. En WSL, con
la ruta habitual de Caddy (`/data/caddy/pki/authorities/local/root.crt`; según la
documentación de Caddy, sin comprobarla aquí):

```bash
cd <RUTA_DEL_REPOSITORIO>
mkdir -p .local
docker compose --env-file /dev/null cp caddy:/data/caddy/pki/authorities/local/root.crt .local/caddy-root.crt
chmod 0644 .local/caddy-root.crt
```

(Equivalente con `exec`: `docker compose --env-file /dev/null exec -T caddy cat
/data/caddy/pki/authorities/local/root.crt > .local/caddy-root.crt`.) El `chmod
0644` se aplica solo a ese archivo; el usuario `node` del contenedor debe poder leerlo.

En Windows, añade al archivo `C:\Windows\System32\drivers\etc\hosts` (editor como
administrador):

```
127.0.0.1 helpdesk.test attacker.test evil.helpdesk.test
```

Importa el certificado en «Entidades de certificación raíz de confianza» del
**usuario actual** (PowerShell, sin administrador):

```powershell
certutil -user -addstore Root "\\wsl.localhost\<DISTRIBUCIÓN>\<RUTA_DEL_REPOSITORIO>\.local\caddy-root.crt"
```

Reinicia Chrome o Edge después de importar.

### 4.10 Arranque (Personal) [probado]

```bash
cd /workspaces/cbs07-t2
bash scripts/dev.sh
```

Espera `LABORATORIO ACTIVO` y deja esa terminal abierta. Abre
`https://helpdesk.test:8443/login/` en Chrome o Edge de Windows.

- Credenciales: `.local/credenciales_laboratorio.json` (permisos 0600; no se
  imprimen ni se versionan).
- Registros: `.local/arranques/<marca-de-tiempo>/lanzador.log` y `django.log`.

## 5. Inicio habitual

1. WSL: `cd <RUTA_DEL_REPOSITORIO> && docker context use rootless && code .`
2. VS Code: **Reopen in Container** (Personal).
3. Personal: `bash scripts/dev.sh` (no hace falta activar `.venv`).

## 6. Detención y reinicio

- **Ctrl+C** (Personal, terminal del lanzador): detiene solo su Django.
- Reiniciar, también tras cambiar código (Django corre con `--noreload`): Ctrl+C y
  `bash scripts/dev.sh`.
- Cerrar la ventana Personal solicita detener `app` y `caddy`. Datos y volúmenes se
  conservan.
- Caddy detenido (WSL): `docker compose --env-file /dev/null up -d caddy`.

## 7. Preparación de datos

```bash
# Personal
.venv/bin/python manage.py preparar_laboratorio
```

Idempotente y conservadora (no restablece valores modificados ni borra datos; rechaza propietarios o grupos inesperados): crea `usuario_a`, `usuario_b` y `soporte` (grupo
Soporte), los tickets T-01 (de `usuario_a`) y T-02 (de `usuario_b`) y las
credenciales locales si faltan. 

## 8. Restauración del laboratorio

```bash
# Personal
.venv/bin/python manage.py restaurar_laboratorio --confirmar
```

Sin `--confirmar` el comando rechaza y no modifica nada. **Nunca se ejecuta
automáticamente** (ni el lanzador ni las pruebas la invocan sobre la base de trabajo).

- **Qué hace:** comprueba que el destino es la SQLite autorizada (`db.sqlite3`
  del proyecto) y que el ámbito es el del laboratorio; hace un respaldo; y en una
  transacción elimina tickets distintos de T-01/T-02 y todos los comentarios,
  restablece T-01 y T-02 (propietario, título, descripción, estado abierto),
  restablece las cuentas (reactiva las inactivas y deja el grupo Soporte
  solo para `soporte`) e invalida todas las sesiones.
- **Qué conserva:** las contraseñas (hashes) y `.local/credenciales_laboratorio.json`.
- **Respaldo:** `.local/respaldos/restaurar-<marca>.sqlite3` (API de respaldo de
  SQLite, archivo 0600 en directorio 0700, con `integrity_check`).
- Tras restaurar hay que iniciar sesión de nuevo.

## 9. Pruebas

### Backend (Personal)

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test --verbosity 2
.venv/bin/python -m pip check
```

Las pruebas usan una base en memoria y no tocan `db.sqlite3`.

### Navegador real (Personal)

`.venv-navegador/` y Chromium no están en Git. Instalación reproducible
(requiere `certutil`, del paquete `libnss3-tools`):

```bash
sudo apt-get install -y libnss3-tools
python -m venv .venv-navegador
.venv-navegador/bin/python -m pip install -r requirements-navegador.txt
.venv-navegador/bin/python -m playwright install --with-deps chromium
```

Con el laboratorio activo (`bash scripts/dev.sh` en otra terminal):

```bash
.venv-navegador/bin/python pruebas_navegador/vista_previa.py
```

**Sin escribir en la base de trabajo:** usa mejor
`bash scripts/navegador.sh [PERFIL=C]`. Si hay un lanzador activo, se niega. Usa
`.local/bases/navegador.sqlite3` (la crea con `migrate` y `preparar_laboratorio` si
falta, con las credenciales de `.local/credenciales_laboratorio.json`), la restaura
con `restaurar_laboratorio --confirmar` antes de cada ejecución, arranca su propio
lanzador con `LAB_DB_PATH` y `LAB_PROFILE`, ejecuta la prueba, detiene solo ese
lanzador y guarda la salida en `.local/navegador-<marca>/`. `vista_previa.py` exige
`LAB_DB_PATH` y se niega si falta o apunta a `db.sqlite3`; asume CT-03 activo y, si la
página publica `data-ct03="off"`, informa los casos literales como no aplicables.
Requiere Caddy recreado con el compose actualizado (estáticos).

El script crea una base NSS y un HOME temporales bajo `.local/navegador-<marca>/`
para que Chromium confíe en la CA pública de Caddy; **no ignora errores de
certificado**. Guarda capturas y `resumen.json` allí. Solo borra los comentarios
que él mismo crea (marcador único). Hay un efecto que **no** deshace: el inicio de
sesión crea registros de sesión y actualiza `last_login` en `db.sqlite3`; para
limpiar las sesiones, usa la restauración (sección 8).

## 10. Diagnóstico

El lanzador informa `ERROR en etapa N` con causa y acción. Casos tratados:

| Causa | Acción |
| --- | --- |
| `.local/caddy-root.crt` no legible | Personal: `sudo chmod 0644 .local/caddy-root.crt` (solo ese archivo) |
| CA exportada no coincide con la de Caddy (volumen recreado) | Reexportar el certificado público (sección 4.9) |
| Contenido que no es un PEM válido | Reexportar `root.crt` |
| Fallo de DNS (`helpdesk.test` no resuelve) | WSL: `docker compose --env-file /dev/null ps -a`; comprobar alias en `cbs07-t2-net` |
| Sin conexión con Caddy / 8443 | WSL: `docker compose --env-file /dev/null ps -a` y `logs --tail 30 caddy`; `up -d caddy` |
| HTTP 502 | Revisar Caddy → `cbs07-app:8000` y `django.log` |
| Puerto 8000 ocupado | Detener el Django o lanzador anterior (Ctrl+C) |
| Migraciones pendientes | `.venv/bin/python manage.py showmigrations --plan` y `migrate` |
| `DisallowedHost` | Usar `https://helpdesk.test:8443/` |
| Falla la apertura de Personal | Leer la comprobación `[host]` en la salida de Dev Containers |

Registros: `tail -n 60 .local/arranques/<marca>/lanzador.log` y `django.log`.

## 11. Seguridad de sesión

- Inactividad máxima de **15 minutos** y duración absoluta de **4 horas** desde el
  inicio de sesión. La actividad no reinicia el límite absoluto. Se usa el reloj del
  servidor; el límite se cumple al alcanzarse (`>=`).
- **Cuenta como actividad** toda solicitud de un usuario autenticado y vigente que
  llegue al middleware (vistas, login, logout, `/salud/`). Los estáticos que sirve
  `runserver` no pasan por él.
- Sesión caducada: se cierra y se redirige a `/login/`; un POST caducado no
  ejecuta la vista ni conserva `next`.
- Cookie `__Host-helpdesk`: `Secure`, `HttpOnly`, `Path=/`, `SameSite=Lax`, sin
  `Domain`. Respaldo en servidor: `SESSION_COOKIE_AGE` = inactividad + 60 s.
- Cabecera `X-Content-Type-Options: nosniff`; HTML con
  `Content-Type: text/html; charset=utf-8`.

## 12. Credenciales y registros (ubicaciones, sin valores)

| Dato | Ubicación | Notas |
| --- | --- | --- |
| Secreto de Django | `.local/django.env` | 0600; no en `.env` de la raíz |
| Credenciales de las cuentas | `.local/credenciales_laboratorio.json` | 0600 |
| Certificado público de la CA | `.local/caddy-root.crt` | 0644 |
| Metadatos de infraestructura | `.local/infraestructura.json` | públicos |
| Respaldos de restauración | `.local/respaldos/` | directorio 0700, archivos 0600 |
| Registros del lanzador | `.local/arranques/<marca>/` | `lanzador.log`, `django.log` |
| Evidencias de pruebas | `.local/hito2-evidencia/`, `.local/navegador-<marca>/` | sin secretos |

Todo `.local/` está excluido de Git.

## 13. Diferencias prácticas respecto del T1

Solo las que se deducen de la configuración:

- HTTPS en el puerto **8443** (publicado únicamente en `127.0.0.1`), no en 443.
- Django (8000) **no se publica**; solo es accesible por la red Docker interna
  `cbs07-t2-net` mediante Caddy.
- Caddy usa una **CA interna** (`tls internal`) cuyo certificado público debe
  confiarse en Windows.
- Tres nombres de laboratorio con hosts locales de Windows.
- El lanzador (`scripts/dev.sh` → `scripts/laboratorio.py`) se ejecuta desde
  Personal y verifica CA, DNS, Caddy y Django antes de declarar «LABORATORIO ACTIVO».
- Hito 2 sin debilidades deliberadas.

## 14. Pendientes

- Fijar `caddy` por digest (obtenido en WSL).
- Generar `requirements.txt` con `pip-tools` (no instalado): pendiente; los
  requisitos usan `==` de forma manual.
- Comprobar en WSL que `app:8000` no se publica y la red solo tiene `app` y `caddy`
  (sección 2).
- Reproducción completa en un entorno limpio: hito 9.
- Pasos de instalación **no reprobados** en este hito: 4.1–4.4 (red/volúmenes/imagen
  en instalación nueva), 4.9 (exportación y confianza de la CA, hosts de Windows),
  copia de la plantilla del perfil (4.2) y apertura del contenedor desde cero.
- Probados: backend (65 pruebas), navegador (vista previa), restauración en copia
  aislada, lanzador y canal HTTPS. Detalles en `docs/Informe_Hito2.md`.
