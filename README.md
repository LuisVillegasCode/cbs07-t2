# CBS07 T2 — PoC de seguridad (Caso 2: XSS y CSRF)

Prueba de concepto del T2 de Seguridad de Software (Grupo 4, Caso 2): un laboratorio aislado y
reproducible que demuestra **Break & Repair** sobre una mesa de ayuda Django, con controles de
seguridad conmutables por perfil, validación matemática/experimental y un componente de IA de
análisis (que solo sugiere, nunca decide).

## Entrega — índice

- **Informe técnico final:** el informe compilado (PDF) y el proyecto LaTeX se conservan como material de entrega **fuera** del repositorio operativo; las cifras finales se reproducen con `python3 analisis/recalcular.py` (ver «Reproducir las cifras del informe final»).
- **T1 (congelado):** [`docs/Informe_T1_Caso2_Grupo4.pdf`](docs/Informe_T1_Caso2_Grupo4.pdf)
- **Registro de diferencias con el T1:** [`docs/registro_diferencias.md`](docs/registro_diferencias.md)
- **Reanálisis final (cifras oficiales del informe):** [`analisis/`](analisis/) — `python3 analisis/recalcular.py` → [`analisis/resultados_reanalisis.json`](analisis/resultados_reanalisis.json); guía en [`analisis/LEEME_ANALISIS.md`](analisis/LEEME_ANALISIS.md). Figuras en `experiments/graficos/`.
- **Cálculo histórico (conserva las cifras previas de L):** `python3 experiments/metricas.py` sobre `experiments/evidencia_*` (ver «Reproducir las cifras del informe final»).
- **Arquitectura y modelado:** [`docs/arquitectura/`](docs/arquitectura/) (DFD y arquitecturas segura/vulnerable, PDF).
- **Capturas Break & Repair:** [`evidencias/`](evidencias/) (ESC‑01/02/03 en A/C y CSRF‑V1 en A).
- **Protocolo congelado del experimento:** [`experiments/protocolo.json`](experiments/protocolo.json)
- **Guía de inicio del laboratorio:** `Abrir_entorno.txt` y la sección de instalación de este README.

> Los cierres por hito (`HITO2…HITO9_CIERRE.md`), los documentos `docs/hito*.md`, `docs/Informe_Hito2.md` y los metadatos internos del reanálisis se conservan como antecedentes **fuera** del repositorio operativo (no forman parte de la entrega publicable).

### Estructura del repositorio

| Ruta | Contenido |
| --- | --- |
| `config/`, `tickets/` | La aplicación Django: controles CT‑02…CT‑08, perfiles, vistas, pruebas |
| `pruebas_navegador/` | Arneses de navegador (Playwright): The Break (hito 3) y The Repair (hito 4) |
| `experiments/` | Corpus XSS, reglas e IA, protocolo congelado, orquestador, **cálculo histórico** (`metricas.py`), gráficos (`graficos/`) y **evidencia versionada** (`evidencia_perfiles/`, `evidencia_ia/`) |
| `analisis/` | **Reanálisis final** autocontenido: `recalcular.py` y `revisar_recomendaciones_existentes.py`, copia propia de evidencia (`evidencia_original/`), herramientas originales, `prompt_y_parametros.json`, resultados derivados y figuras (`regenerar_figuras.py`) |
| `evidencias/` | Capturas Break & Repair (ESC‑01/02/03 en A y C; CSRF‑V1 en A) |
| `scripts/` | Lanzador (`dev.sh`), orquestador (`experimento.sh`), latencia, verificación del host |
| `infra/`, `compose.yaml`, `sites/` | Caddy (HTTPS 8443), Dev Container y sitios atacantes estáticos del laboratorio |
| `docs/` | Informe técnico, T1, registro de diferencias, declaración de IA, guion y arquitectura (`arquitectura/`) |

Reproducción rápida (sin Ollama ni navegador): instala `requirements.txt`, genera
`.local/django.env` (ver más abajo), y ejecuta `.venv/bin/python manage.py test`. La verificación
de instalación limpia, Windows y la corrida de navegador/modelo en vivo queda documentada como
pasos del usuario (sección final).

### Reproducir las cifras del informe final

**Procedimiento oficial** (único, sin aplicación, navegador ni modelo):

```bash
python3 analisis/recalcular.py                        # cifras finales -> analisis/resultados_reanalisis.json
python3 analisis/revisar_recomendaciones_existentes.py # revisión cualitativa -> analisis/evaluacion_cualitativa_ia.json
```

`analisis/` es **autocontenido**: ambos scripts leen solo de `analisis/evidencia_original/` (copia
propia de la evidencia, con sus hashes) y no tocan la aplicación ni `experiments/`. `recalcular.py`
verifica la integridad de las fuentes, recalcula los percentiles de latencia por rango más cercano
y contrasta las tres repeticiones del LLM.

**Cálculo histórico (se conserva, no es el oficial):** `python3 experiments/metricas.py` sobre
`experiments/evidencia_*` reproduce las cifras **previas** (incluidas las de L). Se mantiene para
trazabilidad; el informe final usa el reanálisis.

**Diferencia histórico → final (perfil L).** El reanálisis mantiene explícita la clasificación de
L sin sobrescribir la histórica:

| Fuente | evaluados | inconclusos | no_aplicables | ASR | E_exp | R_vs_A |
| --- | --- | --- | --- | --- | --- | --- |
| Histórico (`experiments/metricas.py`) | 19 | 0 | 3 | 0.474 | 0.526 | 0.526 |
| Final (`analisis/recalcular.py`) | 20 | 1 | 2 | 0.45 | 0.50 | 0.55 |

Los demás perfiles y la independencia D1/D2 (ê₁=0.733, ê₂=0.667, E_ind=0.911, E_exp=1.0,
Δ=+0.089) coinciden entre ambos procedimientos.

**Figuras del informe (finales).** Los cuatro gráficos finales, correspondientes al reanálisis,
están en `experiments/graficos/`: `fig_a_eexp_por_perfil_escenario.png`, `fig_b_independencia.png`,
`fig_c_latencia_p95_C_vs_A.png` y `fig_d_reglas_vs_ia.png`. Para **regenerarlos** desde
`analisis/resultados_reanalisis.json` se usa `python3 analisis/regenerar_figuras.py`, que **solo para
eso** necesita Matplotlib (`requirements-graficos.txt`). El **recálculo numérico**
(`analisis/recalcular.py` y `revisar_recomendaciones_existentes.py`) **no** requiere Matplotlib.

**Limitaciones de reproducibilidad ya reconocidas:** la instalación limpia completa (Dev Container,
WSL, Caddy, CA, `hosts` de Windows) y las corridas **en vivo** de navegador (Playwright) y modelo
(Ollama) quedan como pasos del usuario (sección final); el reanálisis y las pruebas no los necesitan.

## 1. Descripción y alcance

Aplicación Django de mesa de ayuda con datos ficticios, usada como laboratorio
del T2 de CBS07. Parte del caso del T1 (grupo 4, caso 2) sobre XSS y CSRF.

El **hito 2** entrega un laboratorio y una aplicación funcional **reproducibles**:
autenticación, tickets, comentarios, cambio de estado, vista previa de borradores
en el navegador (FL-03), preparación y restauración controlada de datos, límites
de sesión y un lanzador con diagnóstico. Desde el hito 2 también incluye los
**interruptores de laboratorio** (sección 10): una sola aplicación cuyos controles
se activan por variables de entorno. El perfil por defecto (**C**) es el seguro; los
demás perfiles introducen debilidades deliberadas, solo para el laboratorio. Los
scripts de ataque, las evidencias comparativas y los componentes de IA pertenecen a
hitos posteriores.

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
  la red `cbs07-t2-net` solo deben estar `app` y `caddy`. **Comprobado por el
  usuario en WSL (2026-12-17; salida aportada por él, no verificada desde el
  contenedor):** `docker compose --env-file /dev/null port app 8000` indicó que no
  está publicado, y `docker network inspect cbs07-t2-net` listó solo
  `cbs07-t2-caddy-1` y `cbs07-t2-app-1`.
- Estáticos: con `DEBUG=False` (valor por defecto; `LAB_DEBUG`) Django no los sirve.
  `collectstatic` los deja en `staticfiles/` (ignorado por Git; lo ejecuta el
  lanzador) y Caddy los sirve en `https://helpdesk.test:8443/static/` desde el
  montaje de solo lectura `./staticfiles:/var/www/helpdesk-static`. Tras actualizar
  `compose.yaml` hay que recrear Caddy (WSL, con `staticfiles/` ya creado):
  `docker compose --env-file /dev/null up -d caddy`. La recreación con la imagen
  fijada por digest **queda pendiente de que el usuario la confirme**.
- Cabeceras base de Django en todos los perfiles: `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: same-origin`, `Cache-Control: no-store` y `X-Lab-Profile` (perfil
  efectivo). La CSP depende del perfil (CT-05, sección 10). **No se define HSTS**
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
evidencias), `.devcontainer/local/`, `logs/` (registro de eventos de seguridad) y
`staticfiles/` (salida de `collectstatic`).

## 3. Imágenes y versiones

| Componente | Versión |
| --- | --- |
| Imagen `app` | `mcr.microsoft.com/devcontainers/javascript-node:24-bookworm@sha256:3c8ce4987c62687416c86d803e2bef2a193ed25b370ed4378992c3b154dd65d5` |
| Imagen `caddy` | `caddy:2.11.9@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7`, con `pull_policy: never` (la imagen debe existir ya en el Docker de WSL) |
| Feature Python | `ghcr.io/devcontainers/features/python:1.8.2` fijada por `devcontainer-lock.json`; Python 3.13.18 |
| Python / Django | 3.13.18 / Django 5.2.20 (ver `requirements.txt`) |
| Pruebas de navegador | Playwright 1.66.0 y Chromium (ver `requirements-navegador.txt`) |

**Caddy fijado por digest.** Datos aportados por el usuario desde WSL el 2026-12-17
(no verificados desde el contenedor, donde no hay Docker): `RepoDigests` =
`caddy@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7`; `caddy version` = v2.11.9; `caddy validate`: configuración válida
(solo aviso de formato). El `Id` local de la imagen coincide con el RepoDigest
(habitual con el almacén de imágenes containerd de Docker). Con digest, Docker
resuelve la imagen por digest; la etiqueta `2.11.9` es informativa.
`scripts/verificar_host.sh` inspecciona esa misma referencia (definida también en
`compose.yaml`; deben coincidir) y, si falta localmente, indica
`docker pull` (solo en una instalación nueva). Tras cambiar `compose.yaml` hay que
recrear Caddy en WSL (`docker compose --env-file /dev/null up -d caddy`). Hecho por
el usuario el 2026-12-17 con la imagen fijada (`caddy version`: v2.11.9).

### Marcador de XSS

El marcador que usan los laboratorios para demostrar ejecución de script es
**siempre el par**: el atributo `data-lab-xss` en `<html>` y un mensaje de consola
con prefijo `LAB_XSS_MARKER:`. `https://attacker.test:8443/m.js` (archivo
`sites/attacker/m.js`; el `Caddyfile` le asigna `Content-Type: application/javascript`)
ejecuta `document.documentElement.setAttribute('data-lab-xss', 'm.js')` y
`console.log('LAB_XSS_MARKER:m.js')`. Ver ambos distingue la **ejecución** de un
script de la simple **inserción de marcado** (un `<script>` insertado pero no
ejecutado no deja ninguno de los dos). **Pendiente de verificación:** que Caddy,
recreado con el `Caddyfile` y el `compose.yaml` actuales, sirva `m.js` con ese
`Content-Type`.

### Entorno y reproducibilidad

Variables del laboratorio (valores y efectos en la sección 10; plantilla en
`.env.example`; se leen de `.local/django.env` o del entorno exportado, que tiene
prioridad):

- `LAB_PROFILE` y `LAB_CT02`…`LAB_CT08`: perfil e interruptores (sección 10).
- `LAB_DEBUG`: `true/false/1/0/yes/no/on/off` (sin distinguir mayúsculas); vacío o
  ausente = `False`; otro valor detiene el arranque.
- `LAB_DB_PATH`: solo `db.sqlite3` (por defecto) o `.local/bases/<nombre>.sqlite3`
  con `<nombre>` de 1 a 40 caracteres `[A-Za-z0-9_-]`; relativa al proyecto, sin
  `..`, sin rutas absolutas ni enlaces simbólicos. Es también la única base sobre la
  que opera `restaurar_laboratorio`. El lanzador acepta la base configurada si
  existe (no crea bases).
- `LAB_SESSION_IDLE_SECONDS` (900) y `LAB_SESSION_MAX_SECONDS` (14400): enteros
  positivos (solo dígitos); la inactividad no puede superar la duración máxima.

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

La imagen fijada (`caddy:2.11.9@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7`) debe existir localmente
(`docker image inspect` con esa referencia); el Compose no la descarga
(`pull_policy: never`). Descargarla (`docker pull caddy:2.11.9@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7`) es una decisión
de la instalación nueva; en la instalación actual ya existe.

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
- Reiniciar, también tras cambiar código o variables de entorno (Django corre con
  `--noreload`): Ctrl+C y `bash scripts/dev.sh`.
- Cerrar la ventana Personal solicita detener `app` y `caddy`. Datos y volúmenes se
  conservan.
- Caddy detenido (WSL): `docker compose --env-file /dev/null up -d caddy`.

## 7. Preparación de datos

```bash
# Personal
.venv/bin/python manage.py preparar_laboratorio
```

Idempotente y conservadora (no restablece valores modificados ni borra datos; rechaza propietarios o grupos inesperados): crea `usuario_a`, `usuario_b` y `soporte` (grupo
Soporte), los tickets T-01 (de `usuario_a`) y T-02 (de `usuario_b`), sus perfiles
(`nombre_visible` y firma) y las credenciales locales si faltan. Opera sobre la base
de `LAB_DB_PATH`.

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
  restablece los perfiles de las tres cuentas (`nombre_visible` y firma),
  restablece las cuentas (reactiva las inactivas y deja el grupo Soporte
  solo para `soporte`) e invalida todas las sesiones.
- **Qué conserva:** las contraseñas (hashes) y `.local/credenciales_laboratorio.json`.
- **Base afectada:** solo la configurada en `LAB_DB_PATH` (lista blanca; sección 3).
- **Respaldo:** `.local/respaldos/restaurar-<marca>.sqlite3` (API de respaldo de
  SQLite, archivo 0600 en directorio 0700, con `integrity_check`).
- Tras restaurar hay que iniciar sesión de nuevo (las sesiones quedan invalidadas).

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

Pruebas disponibles (segundo argumento, sin extensión; por defecto `vista_previa`):

```bash
bash scripts/navegador.sh A vista_previa     # CT-03 off: casos literales N/A
bash scripts/navegador.sh B vista_previa
bash scripts/navegador.sh C vista_previa
bash scripts/navegador.sh A flujo_perfiles
bash scripts/navegador.sh B flujo_perfiles
bash scripts/navegador.sh C flujo_perfiles
```

`vista_previa` asume CT-03 activo (B y C); en A sus casos literales se marcan N/A.
`flujo_perfiles` es un recorrido funcional legítimo (login, ticket, comentario,
vista previa, búsqueda, perfil, cerrar/reabrir con `soporte`, logout) con textos
benignos con tildes y comillas; comprueba que el perfil de la cabecera
`X-Lab-Profile` coincide con el solicitado, registra el modo de
`Content-Security-Policy` (C: estricta con nonce; A y B: ausente), exige 0 errores
CSP de consola en C, que `borrador.js` llegue desde `/static/` con 200 y sin
`X-Lab-Profile`, y deja `resumen.json` y capturas en `.local/navegador-<marca>/`.
No borra lo que crea: `navegador.sh` restaura la base antes de cada ejecución.
En `flujo_perfiles` del perfil A, los casos de atributo (`value` de la búsqueda y
`title` de soporte) salen N/A por diseño: CT-02 está apagado en A, de modo que no hay
escape que comprobar.
Código de salida distinto de 0 si falla algún caso. Ambas comparten
`pruebas_navegador/comun.py` (protecciones de `LAB_DB_PATH`, CA temporal).

El script crea una base NSS y un HOME temporales bajo `.local/navegador-<marca>/`
para que Chromium confíe en la CA pública de Caddy; **no ignora errores de
certificado**. Guarda capturas y `resumen.json` allí. Solo borra los comentarios
que él mismo crea (marcador único). Hay un efecto que **no** deshace: el inicio de
sesión crea registros de sesión y actualiza `last_login` en `db.sqlite3`; para
limpiar las sesiones, usa la restauración (sección 8).

## 10. Perfiles de laboratorio

Una sola aplicación con seis controles (CT-02, CT-03, CT-05, CT-06, CT-07 y CT-08)
que se activan o desactivan **solo** con variables de entorno y reinicio. El perfil
no se lee nunca de una petición ni se puede cambiar desde la aplicación
(`config/lab.py`, objeto inmutable `settings.LAB`). Sin variables, el perfil es **C**.

### Tabla de perfiles

| Perfil | CT02 | CT03 | CT05 | CT06 | CT07 | CT08 |
| --- | --- | --- | --- | --- | --- | --- |
| A | off | off | off | off | off | none |
| B | on | on | off | on | off | none |
| S | off | off | strict | off | off | none |
| **C** (por defecto) | on | on | strict | on | on | lax |
| D1 | d1 | off | off | off | off | none |
| D2 | off | off | d2 | off | off | none |
| D1D2 | d1 | off | d2 | off | off | none |
| M | off | off | off | off | on | none |
| L | off | off | off | off | off | lax |
| G | off | off | off | on | on | none |

Valores válidos por control: CT02 `off|d1|on`; CT03 `off|on`; CT05 `off|d2|strict`;
CT06 `off|on`; CT07 `off|on`; CT08 `none|lax`.

### Significado de cada control

- **CT-02, salida en el servidor** (filtro `lab_out`, `tickets/templatetags/lab.py`).
  Se aplica a: ESC-01, el término de búsqueda `q` en el listado (texto
  «Búsqueda: …» y atributo `value` de la caja); ESC-02, el contenido de los
  comentarios; ESC-06, `nombre_visible` en el atributo `title` del listado de
  soporte. `on` = escape HTML completo; `d1` = escapa solo `&`, `<` y `>` (no las
  comillas; débil por diseño); `off` = sin transformación (débil por diseño).
- **CT-03, destino DOM de la vista previa** (`tickets/static/tickets/borrador.js`,
  lee `data-ct03` de `<body>`). `on` = `textContent`; `off` = `innerHTML`.
- **CT-05, CSP** (`config/csp.py`; siempre modo bloqueo, nunca `Report-Only`; solo en
  respuestas de Django, no en los estáticos de Caddy):
  - `off`: sin cabecera `Content-Security-Policy`.
  - `d2`: `default-src 'self'; script-src 'self' https:; report-uri /csp-report/`
  - `strict` (un nonce nuevo por petición, el mismo en cabecera y plantilla):
    `default-src 'self'; script-src 'nonce-<nonce>' 'strict-dynamic'; object-src 'none'; base-uri 'none'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; report-uri /csp-report/; report-to csp-endpoint`,
    más `Reporting-Endpoints: csp-endpoint="<URL absoluta de /csp-report/>"`.
- **CT-06, CSRF** (`config/politica.py`): token de sesión más comprobación de
  `Origin`/`Referer` de Django, **solo** en `POST /tickets/{id}/estado/` y
  `POST /perfil/`.
- **CT-07, Fetch Metadata**, en esos mismos dos endpoints: con `Sec-Fetch-Site:
  same-origin` la petición sigue; con `cross-site` o `same-site` se rechaza (403,
  evento `fetch_metadata_reject`); si la cabecera falta o no es concluyente (por
  ejemplo `none`), se exige la comprobación CSRF completa (**respaldo CSRF**) aunque
  CT-06 esté en `off`.
- **CT-08, cookie de sesión**: `SameSite=None` o `SameSite=Lax`
  (`LabMiddleware` lo fija al emitir la cookie; siempre `Secure` y `HttpOnly`).

**Login, logout, crear ticket y comentarios conservan siempre el CSRF normal de
Django**, en cualquier perfil. `POST /csp-report/` está exento de CSRF y de CT-07.

### Selección del perfil

- Perfil por defecto: **C**. `LAB_PROFILE` acepta A, B, S, C, D1, D2, D1D2, M, L, G
  (ausente o vacío = C).
- `LAB_CT02`, `LAB_CT03`, `LAB_CT05`, `LAB_CT06`, `LAB_CT07`, `LAB_CT08` sobrescriben
  un control concreto; el perfil efectivo pasa a `CUSTOM(<base>)`.
- Un valor inválido detiene el arranque con `ImproperlyConfigured`.

### Cómo cambiar de perfil

1. **Variables de entorno**: en `.local/django.env` (ver `.env.example`) o exportadas
   antes del lanzador (las exportadas tienen prioridad). En Personal:
   `LAB_PROFILE=B bash scripts/dev.sh`.
2. **Reiniciar** el lanzador (Ctrl+C y volver a arrancar).
3. **Restaurar los datos** (Personal, con el mismo `LAB_DB_PATH` si se usa):
   `.venv/bin/python manage.py restaurar_laboratorio --confirmar`.
4. **Iniciar sesión de nuevo**: el atributo `SameSite` se fija al crear la cookie y la
   restauración invalida las sesiones.

### Cómo verificar el perfil activo

- Personal, con las mismas variables de entorno:
  `.venv/bin/python manage.py lab_profile` (perfil, perfil base y los seis valores).
- Cabecera `X-Lab-Profile` de cualquier respuesta de Django, por ejemplo:
  `curl -sI --cacert .local/caddy-root.crt https://helpdesk.test:8443/login/ | grep -i x-lab-profile`.
- Línea `Laboratorio iniciado: perfil=… base=… CT02=… …` en `django.log` del lanzador
  (`.local/arranques/<marca>/django.log`); el lanzador imprime además el perfil y
  `DEBUG` efectivos.

### Marcador de XSS

Ver el apartado «Marcador de XSS» de la sección 3: atributo `data-lab-xss` en
`<html>` y mensaje de consola `LAB_XSS_MARKER:`, producidos por
`https://attacker.test:8443/m.js`.

### Registro de eventos de seguridad

Archivo `logs/security.jsonl` (ignorado por Git; se crea al primer evento con
permisos 0600, sujetos a la `umask`) y la misma línea en la salida estándar del
servidor (`django.log` del lanzador). Una línea JSON por evento, con las claves `ts`
(UTC), `evento`, `perfil`, `metodo`, `ruta`, `estado_http`, `usuario`, `rol`
(`anonimo`, `usuario` o `soporte`), `origin`, `referer_origen`, `sec_fetch_site`,
`sec_fetch_mode`, `sec_fetch_dest` y `caso`, más los datos propios de cada evento.

Eventos: `login_ok`, `login_fallido` (con `username_intentado`), `logout`,
`sesion_expirada` (con `motivo`: `inactividad`, `vida_maxima`, `sin_marcas` o
`inactividad_o_invalida`: `vida_maxima` se detecta por la marca de autenticación con la sesión aún viva; `inactividad` por la marca de actividad con la sesión aún viva; `inactividad_o_invalida` cuando la sesión ya no existe en el almacén), `csrf_reject` (con `motivo`), `fetch_metadata_reject`,
`permiso_denegado`, `cambio_estado`, `perfil_actualizado` (con `campos`) y
`csp_report`.

La cabecera de petición `X-Lab-Case` (1 a 40 caracteres `[A-Za-z0-9_-]`; si no, se
ignora) se copia al campo `caso` para etiquetar casos de prueba.

**Nunca se registran** cookies, tokens CSRF, claves de sesión, nonces, contraseñas
ni cuerpos de petición. `Origin` y `Referer` se reducen a `esquema://host[:puerto]`;
los valores de la petición se limpian de caracteres de control y se truncan a 300
caracteres. Un fallo al registrar no interrumpe la petición.

### Endpoint /csp-report/

`POST /csp-report/` recibe informes de CSP (`config/reportes.py`): sin
autenticación, sin CSRF y sin CT-06/CT-07; no guarda nada en la base de datos ni
refleja el cuerpo. Admite `application/csp-report`, `application/reports+json`
(solo `csp-violation`) y `application/json` con la forma `{"csp-report": {...}}`;
otro tipo, 400. Cuerpo máximo de 64 KB (413 si lo supera) y como máximo 20 informes
por petición. Respuesta correcta: 204 sin cuerpo. Cada informe se registra como
evento `csp_report` sin query ni fragmento en las URL y con la muestra de script
truncada a 100 caracteres.

### Prueba de navegador con base separada

En Personal: `bash scripts/navegador.sh [PERFIL]` (por defecto C). Usa
`.local/bases/navegador.sqlite3`, la restaura antes de cada ejecución y lanza su
propio servidor con ese perfil; detalles en la sección 9.

### Variables relacionadas

`LAB_DEBUG` (por defecto `False`), `LAB_DB_PATH`, `LAB_SESSION_IDLE_SECONDS` y
`LAB_SESSION_MAX_SECONDS`: ver «Entorno y reproducibilidad» (sección 3) y la
sección 12.

### Actualizar una instalación existente

Tras actualizar el código hay migraciones nuevas (`0002_perfil` y
`0003_perfiles_existentes`) y un nuevo montaje de estáticos en `compose.yaml`:

1. Personal: `.venv/bin/python manage.py migrate` (el lanzador se niega a arrancar
   con migraciones pendientes).
2. WSL: recrear Caddy para el nuevo montaje:
   `docker compose --env-file /dev/null up -d caddy`.
3. Personal: `bash scripts/dev.sh` (ejecuta `collectstatic`).

Comprobado tras recrear Caddy: `/static/` lo sirve Caddy (200, sin `X-Lab-Profile`)
y `m.js` llega con `application/javascript` (pruebas de navegador y cabeceras en
`.local/hito2-cierre-evidencia/`; el cierre del hito 2 se conserva fuera del repositorio operativo).

## 11. Diagnóstico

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

## 12. Seguridad de sesión

- Inactividad máxima de **15 minutos** (`LAB_SESSION_IDLE_SECONDS`, 900) y duración
  absoluta de **4 horas** (`LAB_SESSION_MAX_SECONDS`, 14400) desde el inicio de sesión. La actividad no reinicia el límite absoluto. Se usa el reloj del
  servidor; el límite se cumple al alcanzarse (`>=`).
- **Cuenta como actividad** toda solicitud de un usuario autenticado y vigente que
  llegue al middleware (vistas, login, logout, `/salud/`, `/csp-report/`). Los
  estáticos que sirve Caddy no llegan a Django y no cuentan.
- Sesión caducada: se cierra y se redirige a `/login/`; un POST caducado no
  ejecuta la vista ni conserva `next`.
- Cookie `__Host-helpdesk`: `Secure`, `HttpOnly`, `Path=/`, sin `Domain`.
  `SameSite` lo fija CT-08 según el perfil (`Lax` en C y L; `None` en el resto; ver
  sección 10).
- Respaldo en servidor: `SESSION_COOKIE_AGE` = inactividad (900 s por defecto, igual
  que `LAB_SESSION_IDLE_SECONDS`), con `SESSION_SAVE_EVERY_REQUEST`; el middleware
  `config/sesion.py` repite la comprobación y aplica la vida máxima.
- Cabecera `X-Content-Type-Options: nosniff`; HTML con
  `Content-Type: text/html; charset=utf-8`.

## 13. Credenciales y registros (ubicaciones, sin valores)

| Dato | Ubicación | Notas |
| --- | --- | --- |
| Secreto de Django | `.local/django.env` | 0600; no en `.env` de la raíz |
| Credenciales de las cuentas | `.local/credenciales_laboratorio.json` | 0600 |
| Certificado público de la CA | `.local/caddy-root.crt` | 0644 |
| Metadatos de infraestructura | `.local/infraestructura.json` | públicos |
| Respaldos de restauración | `.local/respaldos/` | directorio 0700, archivos 0600 |
| Registros del lanzador | `.local/arranques/<marca>/` | `lanzador.log`, `django.log` |
| Registro de eventos de seguridad | `logs/security.jsonl` | fuera de `.local/`, ignorado por Git; 0600 (sujeto a umask); sección 10 |
| Evidencias de pruebas | `.local/hito2-evidencia/`, `.local/navegador-<marca>/` | sin secretos |

Todo `.local/` y `logs/` están excluidos de Git.

## 14. Diferencias prácticas respecto del T1

Resumen; el detalle completo con justificaciones y ubicación en el código está en
`docs/registro_diferencias.md`. Solo las que se deducen de la configuración:

- HTTPS en el puerto **8443** (publicado únicamente en `127.0.0.1`), no en 443.
- Django (8000) **no se publica**; solo es accesible por la red Docker interna
  `cbs07-t2-net` mediante Caddy.
- Caddy usa una **CA interna** (`tls internal`) cuyo certificado público debe
  confiarse en Windows.
- Tres nombres de laboratorio con hosts locales de Windows.
- El lanzador (`scripts/dev.sh` → `scripts/laboratorio.py`) se ejecuta desde
  Personal y verifica CA, DNS, Caddy y Django antes de declarar «LABORATORIO ACTIVO».
- Interruptores de laboratorio con perfiles adicionales (sección 10).

## 15. Pendientes

- Generar `requirements.txt` con `pip-tools` (no instalado): pendiente; los
  requisitos usan `==` de forma manual.
- Reproducción completa en un entorno limpio: hito 9.
- Pasos de instalación **no reprobados** en este hito: 4.1–4.4 (red/volúmenes/imagen
  en instalación nueva), 4.9 (exportación y confianza de la CA, hosts de Windows),
  copia de la plantilla del perfil (4.2) y apertura del contenedor desde cero.
- Hashes en `requirements.txt` (`pip-tools` no disponible).
- Probados en el hito 2 (antes de los interruptores): navegador (vista previa),
  restauración en copia aislada, lanzador y canal HTTPS. El detalle del hito 2 se conserva fuera
  del repositorio operativo (material de antecedentes).
