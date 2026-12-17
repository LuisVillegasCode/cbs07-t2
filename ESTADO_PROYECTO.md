> **OBSOLETO:** este documento describe un estado anterior del proyecto. El estado vigente del hito 2 está en [`HITO2_CIERRE.md`](HITO2_CIERRE.md).

# ESTADO_PROYECTO — CBS07 T2 (Caso 2, XSS y CSRF)

Inspección de solo lectura realizada el 2026-12-17 desde el Dev Container Personal (usuario `node`).
Convención de estados: HECHO / PARCIAL / NO EXISTE / NO VERIFICABLE. No se muestran secretos.
Los resultados del navegador y de `.local/hito2-evidencia/` son de una ejecución previa del 2026-12-17 y NO se re-ejecutaron ahora.

## 1. ENTORNO

| Elemento | Estado | Evidencia |
| --- | --- | --- |
| SO del contenedor | HECHO | `/etc/os-release`: Debian GNU/Linux 12 (bookworm); kernel `6.18.58.1-microsoft-standard-WSL2` |
| Host WSL Ubuntu 24.04 / Windows | NO VERIFICABLE | No es observable desde el contenedor. Solo consta `.local/infraestructura.json` (2026-12-17T00:48Z): contexto Docker `rootless`, seccomp builtin, red `cbs07-t2-net`, volumen CA `cbs07-t2_caddy_data`, imagen Caddy `sha256:ba5419d5…` (ID local). `/mnt` existe pero está vacío (no hay `/mnt/c`). La guía (`Abrir_entorno.txt`) cita `wsl.exe -d Ubuntu-24.04` y un usuario WSL normal: es declaración, no comprobación. |
| Python (.venv) | HECHO | `.venv/bin/python --version` → 3.13.18 |
| Django | HECHO | `pip list`: Django 5.2.20 (también asgiref 3.13.0, packaging 26.4, python-dotenv 1.2.4, sqlparse 0.6.1) |
| django-csp | PARCIAL | Instalado: django-csp 4.0 (`requirements.txt:3`, `pip list`). NO configurado: `grep -rni csp` no halla `csp` en `INSTALLED_APPS`/`MIDDLEWARE` ni `CONTENT_SECURITY_POLICY*` en `config/settings.py`. Solo lo importa `scripts/laboratorio.py:156-159` para verificar la versión. |
| Caddy | PARCIAL | Imagen `caddy:2` (`compose.yaml:25`, `pull_policy: never`, sin digest). Versión exacta NO VERIFICABLE (otro contenedor, no hay docker). Con `curl --cacert .local/caddy-root.crt -I https://attacker.test:8443/`: `HTTP/2 200`, `server: Caddy`, `alt-svc: h3=":8443"` (la cabecera no incluye versión). Caddy está activo ahora. |
| Node | HECHO | `node --version` → v24.22.3 (imagen `javascript-node:24-bookworm@sha256:3c8ce498…`, `compose.yaml:5`) |
| Playwright / Chromium | HECHO | `.venv-navegador`: Python 3.13.18, playwright 1.66.0, greenlet 3.5.6 (`requirements-navegador.txt`). `~/.cache/ms-playwright`: `chromium-1259`, `chromium_headless_shell-1259`, `ffmpeg-1013`. |
| pytest | NO EXISTE | `import pytest` → `ModuleNotFoundError`; no hay `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini` ni `conftest.py`. Se usa el runner de Django. |

### Cómo se levanta (según `Abrir_entorno.txt`, `README.md`, `scripts/*`)
1. PowerShell (Windows): `wsl.exe -d Ubuntu-24.04 --cd <RUTA_DEL_REPOSITORIO>`.
2. WSL: `docker context use rootless`; `docker info --format '{{json .SecurityOptions}}'`; `code .`.
3. VS Code: «Dev Containers: Reopen in Container» (perfil «CBS07 T2 - Personal»). `initializeCommand` ejecuta `scripts/verificar_host.sh` (comprueba Docker rootless, valida Compose, crea la red `cbs07-t2-net` si falta, exige que existan los 4 volúmenes externos y la imagen `caddy:2`, y escribe `.local/infraestructura.json`).
4. Compose (`compose.yaml`): servicio `app` (Node 24, `sleep infinity`, alias `cbs07-app`) y `caddy` (`caddy:2`, alias `helpdesk.test`, `attacker.test`, `evil.helpdesk.test`) en la red externa `cbs07-t2-net`. Los volúmenes (`caddy_data`, `caddy_config`, `claude_personal`, `codex_personal`) son externos.
5. Dentro de Personal: `bash scripts/dev.sh` → `exec .venv/bin/python -u scripts/laboratorio.py` (8 etapas: comprueba contenedor, `.local/django.env`, `pip check`, `check`, migraciones pendientes, DNS/HTTPS con la CA, arranca `manage.py runserver 0.0.0.0:8000 --noreload`, comprueba `/salud/`; `scripts/laboratorio.py:215`).
6. Dependencias: `requirements.in`/`requirements.txt` (versiones fijadas, sin hashes); `.venv-navegador` aparte. La app se ejecuta con `.venv/bin/python` (no hace falta activarlo).
7. Prueba de navegador (con laboratorio activo): `.venv-navegador/bin/python pruebas_navegador/vista_previa.py`.
- `.devcontainer/local/devcontainer.json` es idéntico a la plantilla `infra/devcontainer-personal/devcontainer.json` (`diff -q` sin diferencias); `.devcontainer/local/` está en `.gitignore`.

### Caddyfile (`infra/caddy/Caddyfile`)
- Global (líneas 1-5): `admin off`, `auto_https disable_redirects`, `skip_install_trust`.
- `https://helpdesk.test:8443` (l. 7-13): `tls internal`; `reverse_proxy cbs07-app:8000` con `header_up X-Forwarded-Proto https`.
- `https://attacker.test:8443` (l. 15-19): `tls internal`; `root * /srv/attacker`; `file_server`.
- `https://evil.helpdesk.test:8443` (l. 21-25): `tls internal`; `root * /srv/evil`; `file_server`.
- HECHO: attacker.test y evil.helpdesk.test sirven estáticos de `/srv` (montaje `./sites:/srv:ro`) y NO se enrutan a Django. Comprobado: `curl … https://attacker.test:8443/salud/` → 404 y `/login/` → 404 (en helpdesk.test serían rutas Django); `/` devuelve 200 con el HTML estático. Con Django parado, `https://helpdesk.test:8443/` devolvió 502 (esperado: Django no está en marcha ahora).

### Hosts, resolución y CA
- Archivo hosts de Windows: NO VERIFICABLE (sin `/mnt/c`, Windows no accesible).
- Dentro del contenedor, `getent hosts`: `helpdesk.test`, `attacker.test`, `evil.helpdesk.test` → 172.19.0.2 (Caddy, por alias de red Docker); `cbs07-app` → 172.19.0.3. No hay loopback para esos nombres: se resuelven por el DNS embebido de Docker (127.0.0.11 aparece en `ss`). Es coherente con el lanzador, que usa `cbs07-app:8000` y los nombres sobre la red; en Windows se necesitaría una entrada hosts hacia 127.0.0.1 (no verificable) para acceder vía puerto publicado 127.0.0.1:8443.
- CA (`.local/caddy-root.crt`, 0644 root, 627 bytes): HECHO que existe y que con ella `curl` verifica TLS contra attacker/evil. Confianza en el almacén de Windows: NO VERIFICABLE. En el contenedor NO está en el almacén del sistema: `/usr/local/share/ca-certificates` vacío y sin coincidencias «caddy» en `/etc/ssl/certs`; `~/.pki/nssdb` no existe ahora (el script `pruebas_navegador/vista_previa.py` crea una base NSS en un HOME temporal bajo su directorio de salida, con `certutil`, y lanza Chromium con ese HOME).

### Puertos
- Caddy publica `127.0.0.1:8443:8443` (`compose.yaml:27-28`), no 443. Esto no se puede ver con `ss` desde el contenedor (el puerto está en el host).
- Django: `runserver 0.0.0.0:8000 --noreload` DENTRO del contenedor (`scripts/laboratorio.py:208,215`); el puerto 8000 no se publica en Compose (`app` no tiene `ports`) y `devcontainer.json` marca `8000` con `onAutoForward: ignore`. Por tanto la afirmación «Django escucha solo en 127.0.0.1» NO se cumple literalmente: escucha en todas las interfaces del contenedor y es alcanzable desde cualquier contenedor de la red `cbs07-t2-net` (p. ej. Caddy, que lo necesita). No está expuesto al host ni a Windows. README (l. 31, 346) lo describe como «no se publica; solo accesible por la red Docker interna», que sí es exacto. Además `ALLOWED_HOSTS=["helpdesk.test"]` y `SECURE_SSL_REDIRECT=True`.
- `ss -ltnp` ahora: solo sockets en 127.0.0.1 de procesos del entorno (VS Code/herramientas) y el DNS Docker 127.0.0.11; NO hay nada escuchando en el puerto 8000 (Django no está en marcha).

## 2. ESTRUCTURA

Árbol (hasta 3 niveles; sin `.venv`, `.venv-navegador`, `node_modules`, `__pycache__`, `.git`):
```
.
├── .claude/ (agents/, settings.local.json)     ← ignorado por .gitignore
├── .devcontainer/local/ (devcontainer.json, devcontainer-lock.json)  ← ignorado
├── .local/                                      ← IGNORADO (secretos, credenciales, respaldos, evidencias; contenido no listado)
├── .env.example  .gitignore  Abrir_entorno.txt  CLAUDE.md  README.md
├── compose.yaml  manage.py  db.sqlite3 (ignorado)
├── requirements.in  requirements.txt  requirements-navegador.txt
├── config/        (__init__, asgi, health, sesion, settings, urls, wsgi)
├── docs/          Informe_Hito2.md
├── infra/         caddy/Caddyfile; devcontainer-personal/ (README, devcontainer.json, lock)
├── pruebas_navegador/  vista_previa.py
├── scripts/       dev.sh, laboratorio.py, verificar_host.sh
├── sites/         attacker/index.html, evil/index.html
└── tickets/       acceso, admin, apps, forms, laboratorio, models, urls, views,
                   management/commands/{preparar_laboratorio,restaurar_laboratorio}.py,
                   migrations/0001_initial.py, static/tickets/{borrador.js,borrador.css},
                   templates/{registration/login.html, tickets/{base,crear,detalle,lista}.html},
                   tests.py (vacío de pruebas), tests_{acceso,borrador,canal,funcionales,restauracion,sesion}.py
```

### .gitignore (`git check-ignore -v`)
| Ruta | Resultado |
| --- | --- |
| `.env` | ignorado (`.gitignore:7`) |
| `.env.example` | NO ignorado (`!.env.example`, l. 9) — correcto |
| `db.sqlite3` | ignorado (l. 11) |
| `.local/django.env` (SECRET_KEY) | ignorado (`.local/`, l. 19); permisos 0600 node |
| `.local/credenciales_laboratorio.json` | ignorado; 0600 node |
| `.local/caddy-root.crt` | ignorado; 0644 root (certificado público) |
| `.venv`, `.venv-navegador`, `.claude`, `.devcontainer/local/` | ignorados |
- Datos y claves privadas de Caddy: no están en el repositorio; viven en el volumen Docker externo `cbs07-t2_caddy_data` (NO VERIFICABLE su contenido desde aquí).
- `db.sqlite3`: permisos 0644 (contiene hashes de contraseñas y sesiones); fuera de Git por `.gitignore`.

### Git
- Rama `main`; `git log`: «your current branch 'main' does not have any commits yet» → NO hay commits.
- `git status --short -uall`: 57 archivos sin seguimiento (todos `??`) antes de crear este informe: raíz (`.env.example`, `.gitignore`, `Abrir_entorno.txt`, `CLAUDE.md`, `README.md`, `compose.yaml`, `manage.py`, `requirements*.txt`, `requirements.in`), `config/*` (7), `docs/Informe_Hito2.md`, `infra/*` (4), `pruebas_navegador/vista_previa.py`, `scripts/*` (3), `sites/*` (2), `tickets/*` (código, migración, plantillas, estáticos, 7 módulos de prueba). Nada está bajo control de versiones.

## 3. SETTINGS (`config/settings.py`)

| Ajuste | Valor | Línea |
| --- | --- | --- |
| Lectura de configuración | `load_dotenv(BASE_DIR/".local"/"django.env")` | 19 |
| `SECRET_KEY` | `os.environ["DJANGO_SECRET_KEY"]` (falla si falta; valor no mostrado) | 26 |
| `DEBUG` | `True` | 29 |
| `ALLOWED_HOSTS` | `["helpdesk.test"]` | 31 |
| `INSTALLED_APPS` | `config.sesion.SesionConfig`, `tickets`, admin, auth, contenttypes, sessions, messages, staticfiles (sin `csp`) | 36-45 |
| `DATABASES` | sqlite3, `BASE_DIR/db.sqlite3` | 81-86 |
| `SECURE_PROXY_SSL_HEADER` | `("HTTP_X_FORWARDED_PROTO","https")` | 131 |
| `SECURE_SSL_REDIRECT` | `True` | 132 |
| `SESSION_COOKIE_NAME` | `__Host-helpdesk` | 134 |
| `SESSION_COOKIE_SECURE/HTTPONLY` | `True` / `True` | 135-136 |
| `SESSION_COOKIE_SAMESITE` | `"Lax"` | 137 |
| `SESSION_COOKIE_PATH/DOMAIN` | `"/"` / `None` | 138-139 |
| `SESION_INACTIVIDAD_MAXIMA` / `SESION_DURACION_MAXIMA` | 15·60 / 4·60·60 | 145-146 |
| `SESSION_COOKIE_AGE` | = inactividad (900 s; LAB_SESSION_IDLE_SECONDS) | 157-161 |
| `SESSION_SAVE_EVERY_REQUEST` | `True` | 150 |
| `SECURE_CONTENT_TYPE_NOSNIFF` | `True` | 151 |
| `CSRF_USE_SESSIONS` | `True` (token CSRF en la sesión, sin cookie `csrftoken`) | 153 |
| `CSRF_TRUSTED_ORIGINS` | `[]` | 154 |
| `LOGIN_URL`, `LOGIN_REDIRECT_URL`, `LOGOUT_REDIRECT_URL` | `login`, `tickets:lista`, `login` | 159-161 |
| `LANGUAGE_CODE`, `TIME_ZONE` | `en-us`, `UTC` | 111-113 |
| `STATIC_URL` | `static/` (servido por runserver, sin collectstatic) | 123 |
| `LOGGING` | NO EXISTE (sin la clave; solo logging por defecto de Django) | — |
| `CONTENT_SECURITY_POLICY` / `CSP_*` | NO EXISTE | — |
| HSTS / `X_FRAME_OPTIONS` / Referrer-Policy explícitos | NO EXISTEN (rigen los valores por defecto de Django; `XFrameOptionsMiddleware` activo → `DENY`) | — |

`MIDDLEWARE` (l. 47-56), en orden:
1. `django.middleware.security.SecurityMiddleware`
2. `django.contrib.sessions.middleware.SessionMiddleware`
3. `django.middleware.common.CommonMiddleware`
4. `django.middleware.csrf.CsrfViewMiddleware`
5. `django.contrib.auth.middleware.AuthenticationMiddleware`
6. `config.sesion.LimitesSesionMiddleware`
7. `django.contrib.messages.middleware.MessageMiddleware`
8. `django.middleware.clickjacking.XFrameOptionsMiddleware`
(No hay `csp.middleware.CSPMiddleware`.)

`manage.py check` → «System check identified no issues (0 silenced).» `makemigrations --check --dry-run` → «No changes detected».

## 4. FUNCIONALIDAD

URLs (`config/urls.py`, `tickets/urls.py`): `/admin/`, `/salud/`, `/login/`, `/logout/` (POST con CSRF), `/tickets/` (lista+búsqueda), `/tickets/nuevo/`, `/tickets/<pk>/`, `/tickets/<pk>/comentarios/` (POST), `/tickets/<pk>/estado/` (POST).

| Función | Estado | Evidencia |
| --- | --- | --- |
| Autenticación | HECHO | `LoginView` (`config/urls.py:101-108`), plantilla `registration/login.html` con `{% csrf_token %}`; logout POST (`base.html:17-20`); `@login_required` en todas las vistas de `tickets/views.py`; sesión con límites (`config/sesion.py`) |
| Crear ticket | HECHO | `views.crear` (l. 154-165); `TicketForm` (título ≤120, descripción ≤4000, rechaza solo espacios; `forms.py:71-82`); propietario y estado fijados en servidor (l. 160-161); cualquier usuario autenticado, incluido soporte, puede crear (no hay restricción de rol) |
| Listar / detalle | HECHO | `views.lista`/`detalle` (solo GET/HEAD, `@require_safe`); `tickets_visibles` filtra por propietario salvo soporte; ticket ajeno → 404 (`obtener_ticket`, `acceso.py:239-243`) |
| Búsqueda | HECHO | `GET /tickets/?q=` con `BusquedaForm` (`q` máx. 200); filtra `titulo`/`descripcion` `icontains` sobre los tickets visibles (`views.py:128-144`); formulario inválido → 400 y lista vacía |
| Comentarios | HECHO | `views.comentar` (POST); `ComentarioForm` (≤2000, no vacío); autor y ticket fijados en servidor |
| Cambio de estado | HECHO | `views.cambiar_estado` (POST) + `acceso.puede_cambiar_estado` |
| Vista previa `#borrador=` | HECHO | `tickets/static/tickets/borrador.js` + panel en `detalle.html:43-64`; ver detalle abajo |
| Perfil `POST /perfil/` | NO EXISTE | `grep -rni perfil` solo halla menciones a «perfil Personal» (infra) en docs; ni modelo, ni URL, ni vista, ni plantilla ni formulario |

**Dónde aparece `q` en `tickets/templates/tickets/lista.html`**: (a) en el valor del input, vía `{{ formulario.as_p }}` (l. 6), que renderiza el widget `TextInput` de `BusquedaForm.q` con `value="…"` (formulario enlazado a `request.GET`); (b) en el texto de resultados: `{% if consulta %}<p>Búsqueda: {{ consulta }}</p>{% endif %}` (l. 10). Es decir, en AMBOS. Escape: el autoescapado de Django está activo en las dos ubicaciones (no hay `|safe`, `mark_safe` ni `autoescape off`); el texto convierte `< > & " '` en entidades y el widget escapa el atributo `value`. `consulta` es `cleaned_data["q"]` (con `strip` por defecto del `CharField`, así que se ve recortado, no se normaliza otra cosa).
Resto de salidas con autoescapado: título/propietario en lista (l. 14-16), `ticket.titulo`, `descripcion|linebreaksbr` y `comentario.contenido|linebreaksbr` en `detalle.html` (l. 5, 9, 32; `linebreaksbr` escapa antes de insertar `<br>`).

**Vista previa**: `borrador.js` lee `location.hash` con prefijo `borrador=`, hace `decodeURIComponent` una sola vez, asigna `area.value` y muestra el texto con `vista.textContent` (l. 63) dentro de `<pre>`; no hay `innerHTML` en el código. No publica automáticamente (solo el POST del formulario); límite 2000 code points (CRLF = 2); aviso/«Reemplazar» si el textarea ya tiene texto; botón «Descartar»; botón «Obtener enlace» (`encodeURIComponent`); quita el fragmento tras publicar. Las pruebas de `tests_borrador.py:50` solo mencionan `innerHTML` etc. para comprobar su ausencia.

### Matriz de permisos
Real (de `tickets/acceso.py` y `views.py`):
| Acción | `usuario_a`/`usuario_b` (sin grupo) | `soporte` (grupo «Soporte») | Anónimo/inactivo |
| --- | --- | --- | --- |
| Ver lista/detalle | solo tickets propios (ajeno → 404) | todos los tickets | redirige a login / sin acceso |
| Crear ticket | sí (propio) | sí (propietario = soporte; sin restricción) | no |
| Comentar | solo en tickets visibles (propios); NO se comprueba el estado del ticket | en cualquier ticket; no se comprueba el estado | no |
| Cerrar | solo propios | cualquiera | no |
| Reabrir | NO (403 `PermissionDenied`) | sí, cualquiera | no |
`es_soporte` depende exclusivamente del grupo «Soporte»; `is_staff` no concede el rol (`test_staff_no_concede_el_rol_soporte`).
Esperada (encargo): usuario crea/ve/comenta/cierra sus tickets y no reabre; soporte ve/comenta/cierra/reabre los de su ámbito. Coincide, con estos matices comprobados en el código:
1. Se puede comentar en un ticket CERRADO (`views.comentar` l. 168-180 no valida `ticket.estado`; la plantilla muestra siempre el formulario). Discrepancia si se esperaba bloquearlo.
2. El «ámbito» de soporte es TODOS los tickets, sin delimitación adicional.
3. Soporte puede crear tickets (puede ser deseado o no; no hay prueba que lo prohíba).
4. Un usuario con estado cerrado no puede reabrir; cerrar un ticket ya cerrado es no-op (redirige sin cambio).
Cobertura: `tests_acceso` (6) y `tests_funcionales` (16), incluidas `test_usuario_cierra_propio_pero_no_lo_reabre`, `test_soporte_cierra_y_reabre_ambos_tickets`, `test_post_sin_token_csrf_se_rechaza` (403 sin token, cliente con `enforce_csrf_checks=True`). No hay prueba de comentar en ticket cerrado.

## 5. INFRAESTRUCTURA EXPERIMENTAL

| Elemento | Estado | Evidencia |
| --- | --- | --- |
| Interruptores CT02/CT03/CT05/CT06/CT07/CT08 | NO EXISTE | `grep -rniI "CT0[0-9]"` en código/config/scripts/docs (sin `.venv*`, `.local`): 0 coincidencias; no hay variables de entorno ni ajustes equivalentes |
| `\|safe`, `mark_safe`, `autoescape off` | NO EXISTE | 0 coincidencias en código y plantillas |
| `innerHTML`, `insertAdjacentHTML`, `document.write` | NO EXISTE en código | Solo `tickets/tests_borrador.py:50` (prueba que verifica su ausencia en `borrador.js`) |
| `csrf_exempt` | NO EXISTE | 0 coincidencias |
| `SameSite=None` / `SAMESITE` | NO EXISTE como debilidad | Único ajuste: `config/settings.py:137` `"Lax"` (más menciones en `tests_sesion.py:218`, README y informe) |
| Debilidades deliberadas | NO EXISTE | El README declara que el hito 2 «no incluye debilidades deliberadas» |
| Restauración | HECHO | `.venv/bin/python manage.py restaurar_laboratorio --confirmar` (rechaza sin `--confirmar`; respaldo 0600 en 0700; transaccional; solo sobre `db.sqlite3` autorizada). Definición en `tickets/laboratorio.py`: usuarios `usuario_a`, `usuario_b`, `soporte` (grupo «Soporte»); T-01 de `usuario_a` («Problema de acceso al correo») y T-02 de `usuario_b` («Consulta sobre una solicitud»), ambos abiertos, 0 comentarios. Los nombres son `usuario_a`/`usuario_b` (no «usuario_a/b» genéricos). `preparar_laboratorio` es la provisión idempotente que conserva datos. NO se ejecutó ahora. |
| Registro de eventos de seguridad | NO EXISTE | Sin `LOGGING` ni `getLogger` en el proyecto; el lanzador escribe `lanzador.log`/`django.log` en `.local/arranques/…` (registro de arranque, no de eventos de seguridad) |
| Endpoint de reportes CSP | NO EXISTE | Sin `report-uri`/`report-to`/`csp-report` en `urls.py` ni en ninguna parte |
| `sites/attacker/index.html` | HECHO | Página estática mínima: título «Atacante externo», `<h1>attacker.test</h1>`, «Sitio externo del laboratorio CBS07». Sin scripts ni formularios |
| `sites/evil/index.html` | HECHO | Estática: «Subdominio atacante», `<h1>evil.helpdesk.test</h1>`, «Subdominio del mismo sitio, con un origen diferente». Sin scripts ni formularios |
| Sesión 4 h / 15 min | HECHO | `config/sesion.py`: marcas del servidor `sesion_autenticacion`/`sesion_actividad`; expira si `ahora-inicio >= 4 h` o `ahora-actividad >= 15 min`; marcas ausentes/futuras → inválida; logout y redirección a login (sin `next` en métodos no seguros); middleware en posición 6 (tras `AuthenticationMiddleware`); `SesionConfig` registra el receptor de `user_logged_in`. Pruebas: `tests_sesion` (17), con tiempo simulado (no se esperó tiempo real) |
| `/salud/` | HECHO | `config/health.py` devuelve servicio, `https` y `host` en JSON |

### Pruebas (ejecutadas ahora)
- `sha256sum db.sqlite3` antes y después: idéntico (`ad9c574d…788ffc`).
- `.venv/bin/python manage.py test --verbosity 2` → `Ran 65 tests in 11.411s … OK`, rc=0, base en memoria destruida. Por módulo: `tests_acceso` 6, `tests_borrador` 9, `tests_canal` 5, `tests_funcionales` 16, `tests_restauracion` 12, `tests_sesion` 17 (suma 65; `tests.py` sin pruebas).
- `.venv/bin/python manage.py check` → sin incidencias; `makemigrations --check --dry-run` → «No changes detected».
- pytest: NO EXISTE (no instalado ni configurado).
- Playwright (NO re-ejecutado): `.local/navegador-20261217-024734/resumen.json` registra 28 resultados, 28 PASS, 0 fallos (ejecución del 2026-12-17; en la primera, `…-024725`, hubo 27 PASS y 1 FAIL por el script, corregido según `docs/Informe_Hito2.md`). Chromium headless con la CA confiada vía NSS temporal. Usa la base de trabajo (dejó 10 sesiones y cambió el sha256, documentado en el informe).

## 6. RESUMEN FINAL

### Tabla punto → estado → evidencia
| Punto | Estado | Evidencia |
| --- | --- | --- |
| SO contenedor Debian 12; Python 3.13.18; Django 5.2.20 | HECHO | `os-release`, `pip list` |
| Windows/WSL/hosts de Windows/CA en Windows | NO VERIFICABLE | Sin `/mnt/c` ni acceso al host; solo `.local/infraestructura.json` |
| Versión exacta de Caddy | NO VERIFICABLE | Otro contenedor; cabecera `server: Caddy` sin versión |
| Caddy activo, estáticos separados de Django | HECHO | curl con CA: 200 estáticos; 404 en `/salud/` y `/login/` de attacker.test |
| Django activo ahora | NO (parado) | `ss -ltnp` sin :8000; helpdesk.test → 502 |
| django-csp | PARCIAL | Instalado 4.0; sin configurar |
| Autenticación, tickets, búsqueda, comentarios, estado, vista previa | HECHO | vistas/plantillas; 65 pruebas OK; 28 PASS previos |
| Perfil `POST /perfil/` | NO EXISTE | grep |
| Interruptores CT02-CT08 | NO EXISTE | grep |
| Debilidades deliberadas (`safe`, `csrf_exempt`, SameSite None…) | NO EXISTE | grep |
| CSP / endpoint de reportes / LOGGING de seguridad | NO EXISTE | grep, settings |
| Restauración | HECHO (no re-ejecutada) | `restaurar_laboratorio`, `tests_restauracion` 12 |
| Sesión 15 min / 4 h | HECHO | `config/sesion.py`, `tests_sesion` 17 |
| Git | PARCIAL | Rama `main` sin commits; 57 archivos sin seguimiento |
| pytest | NO EXISTE | — |

### Problemas, riesgos y desviaciones comprobados
1. Django escucha en `0.0.0.0:8000` dentro del contenedor (no solo en 127.0.0.1); sin publicar al host, accesible desde la red Docker `cbs07-t2-net`.
2. HTTPS en el puerto 8443, no 443 (Caddyfile y `compose.yaml:28`); publicado solo en 127.0.0.1.
3. `DEBUG = True` (`settings.py:29`) con `ALLOWED_HOSTS` restringido; sirve estáticos con runserver y muestra trazas de depuración.
4. django-csp instalado pero no configurado (sin middleware, sin app, sin política).
5. `caddy:2` sin digest y `pull_policy: never`; versión no fijada ni comprobable. Pendiente reconocido en el informe.
6. Git sin ningún commit: no hay historial ni línea base versionada.
7. Hosts y confianza de la CA en Windows no verificables; la ruta de exportación de la CA se tomó de la documentación de Caddy (informe, sección 7).
8. `db.sqlite3` con permisos 0644 (contiene hashes) y es la base de trabajo; la prueba de navegador la modifica (sesiones, `last_login`).
9. Se puede comentar en tickets cerrados; soporte puede crear tickets; el ámbito de soporte es global. No son discrepancias con lo documentado (revisión de Opus): el alcance del bloque anterior indica que cerrar/reabrir «no introduce una restricción nueva sobre la publicación de comentarios» (`.local/funciones-tickets/README.md`), crear ticket está permitido a cualquier usuario autenticado (propietario = él mismo) y el ámbito del laboratorio es una única mesa de ayuda ficticia. Se listan solo como decisiones a tener presentes.
10. Reproducibilidad: `requirements.txt` sin hashes; no se reprobó instalación limpia ni la copia a `.devcontainer/local/`; `Abrir_entorno.txt` cita rutas y usuario del host (rutas absolutas de ejemplo).
11. Sin registro de eventos de seguridad (`LOGGING` ausente); sin cabeceras HSTS/Referrer-Policy explícitas (solo valores por defecto).
12. `CSRF_TRUSTED_ORIGINS=[]` y `CSRF_USE_SESSIONS=True`: el CSRF depende de la sesión; compatible con pruebas existentes (403 sin token), pero relevante para el caso de estudio (cookie `__Host-helpdesk`, `SameSite=Lax`).

### Qué falta para completar el hito 2 (según `docs/Informe_Hito2.md` y `README.md`)
Estado propuesto por el informe: «parcialmente verificado, con pendientes». Pendientes del propio hito 2:
- Reproducción en entorno limpio de la instalación completa (red, volúmenes, `docker pull caddy:2`, apertura desde cero) y de la copia de la plantilla a `.devcontainer/local/`.
- Exportación y confianza de la CA en Windows, y acceso con Chrome/Edge de Windows (hosts incluidos).
- Ramas reales de error del diagnóstico del lanzador; expiración con relojes reales; rechazo manual del destino no autorizado.
- Fijar Caddy por digest (el informe lo asigna al «hito 9» como reproducción completa; el digest como tal figura como pendiente material).
- Crear los primeros commits (no está en el informe; observación propia).
Corresponden explícitamente a hitos posteriores (README l. 11-13 e informe, sección 7: «no incluidos en este hito»): ataques XSS/CSRF, perfiles vulnerables o comparativos, CSP con nonces, Fetch Metadata y componentes de IA. Por tanto, la ausencia de `perfil`, interruptores CT, configuración CSP y debilidades deliberadas es coherente con el alcance del hito 2. NO se puede determinar, con la documentación del repositorio, en qué hito concreto entran el endpoint de reportes CSP, el logging de eventos de seguridad ni los interruptores CT02-CT08 (no se mencionan fuera de la lista genérica anterior).
