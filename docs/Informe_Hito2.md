> **OBSOLETO:** este documento describe un estado anterior del proyecto. El estado vigente del hito 2 está en [`HITO2_CIERRE.md`](../HITO2_CIERRE.md).

# Informe del hito 2 (borrador para revisión)

Fecha de las comprobaciones: 2026-12-17. Sin secretos, contraseñas, cookies ni tokens.

## 1. Diagnóstico y estado propuesto

**Estado propuesto: parcialmente verificado, con pendientes.** La aplicación, las
pruebas automatizadas (65 OK), la prueba de navegador (28 PASS, 0 FAIL), la
restauración en destino aislado y el canal HTTPS real se comprobaron. No se
reprodujo una instalación en entorno limpio ni la exportación/confianza de la CA
en Windows (ver sección 7, «No verificado»).

## 2. Requisito → implementación → evidencia → estado

### 2.1 Criterios de aceptación

| Criterio | Evidencia | Estado |
| --- | --- | --- |
| A. Funciones anteriores conservadas y sus pruebas pasando | `tests_acceso` (6) y `tests_funcionales` (16) siguen OK dentro de la suite de 65 (línea base previa: 22) | Verificado |
| B. Vista previa desde fragmento, textual, editable, con límite y sin publicación automática | `tests_borrador` (9 OK); navegador real: 28 PASS (carga desde fragmento, edición, 2000/2001, un único POST solo al publicar) | Verificado |
| C. Restauración determinista y comprobada en una base aislada | `tests_restauracion` (12 OK); ejecución en copia aislada con idempotencia, respaldo e `integrity_check` (sección 5) | Verificado |
| D. Condiciones comunes de sesión y canal verificadas | `tests_sesion` (17) y `tests_canal` (5); cabeceras y cookie reales por HTTPS (sección 4) | Verificado (tiempos simulados) |
| E. Arranque trazable y documentación de instalación, ejecución y restauración | Lanzador con registros en `.local/arranques/<marca>/`; `README.md`; instalación nueva no reprobada | Parcialmente verificado |
| F. Material para reproducir el perfil Personal sin secretos | `infra/devcontainer-personal/*` (con lock), `compose.yaml`, `requirements*.txt`, `README.md`; copia a `.devcontainer/local/` no reprobada | Parcialmente verificado |
| G. Sin cambios de negocio o infraestructura ajenos al alcance | Sin cambios en modelos ni migraciones (`makemigrations --check`: No changes detected), `compose.yaml`, `Caddyfile`, `verificar_host.sh` ni `dev.sh`; `scripts/laboratorio.py` solo en el diagnóstico; dependencias de `.venv` sin cambios (Playwright solo en `.venv-navegador`) | Verificado por inspección del alcance |

### 2.2 Requisitos

| Requisito | Implementación | Prueba / evidencia | Estado |
| --- | --- | --- | --- |
| A. FL-03 vista previa de borradores (texto literal, límite 2000 code points, enlace compartible en fragmento, descartar, sin enviar el borrador en URL/POST) | `tickets/static/tickets/borrador.js`, `borrador.css`, `tickets/templates/tickets/detalle.html` | `tests_borrador` (9 OK); navegador real: 28 PASS | Verificado |
| A. Contrato `encodeURIComponent` y decodificación única del fragmento | `borrador.js`; navegador: enlace compartible cumple el contrato y reproduce el texto | Navegador (28 PASS) | Verificado |
| A. No sobrescribir el formulario con errores | `detalle.html`; `test_re_render_400_conserva_texto_en_textarea_escapado` | `tests_borrador` | Verificado |
| A. `hashchange` | `borrador.js` | Navegador: vacío carga el borrador; con texto avisa sin cambiar el textarea; Reemplazar | Verificado |
| A. Unicode y CRLF coherentes con el backend | Conteo por code points en JS; salto de línea = 2 | `test_crlf_cuenta_como_dos_en_servidor`, `test_2000_code_points_...`; navegador: emoji 2000 y salto = 2001 | Verificado |
| A. Publicación explícita y protección de ticket ajeno | Solo POST del formulario; vistas con ticket autorizado | `test_get_no_modifica_datos`, `test_ticket_ajeno_404`; navegador: un único POST, `usuario_b` 404 | Verificado |
| B. Preparar vs restaurar | `preparar_laboratorio` conserva; `restaurar_laboratorio` restablece | `PrepararIdempotenteTests`, `test_idempotente`, `test_restaura_estado_inicial` | Verificado |
| B. Preservación de contraseñas y credenciales | Hashes y `credenciales_laboratorio.json` intactos | `test_restaura_estado_inicial` (hashes y `check_password`); copia aislada | Verificado |
| B. Transacción y rollback | `transaction.atomic` | `test_rollback_ante_error` | Verificado |
| B. Verificación de ámbito | `verificar_ambito()` | `test_rechaza_usuario_ajeno`, `test_rechaza_superusuario` | Verificado |
| B. Sesiones invalidadas | `invalidar_sesiones()` | Pruebas de restauración; copia aislada: 1 sesión invalidada, 0 tras restaurar | Verificado |
| C. Renovación de sesión al autenticar | Receptor `user_logged_in` | `test_login_rota_la_clave_de_sesion`, `test_force_login_inicializa_las_marcas` | Verificado |
| C. Invalidación al cerrar sesión | `logout` | `test_logout_invalida_la_sesion_anterior` | Verificado |
| C. POST expirado sin persistencia | Middleware | `test_post_comentario_con_sesion_expirada_no_persiste`, `test_post_estado_con_sesion_expirada_no_persiste` | Verificado |
| C. `ALLOWED_HOSTS` y proxy | `config/settings.py` | `test_hosts_no_permitidos_devuelven_400`, `test_con_encabezado_de_proxy_la_solicitud_es_segura`, `test_sin_encabezado_redirige_a_https` | Verificado |
| B. Restauración controlada del laboratorio | `tickets/laboratorio.py`, `restaurar_laboratorio`, `preparar_laboratorio` refactorizado | `tests_restauracion` (12 OK); ejecución en copia aislada (sección 5) | Verificado (en copia aislada) |
| B. Destino no autorizado rechazado | `laboratorio.verificar_destino()` | `test_destino_no_autorizado` (automatizada; no se repite manualmente) | Verificado por prueba automatizada |
| B. Respaldo consistente | API de respaldo de SQLite; 0600 en directorio 0700; `integrity_check` | `test_respaldo`, `test_fallo_de_respaldo`; copia aislada: `ok` | Verificado |
| C. Inactividad 15 min y máximo absoluto 4 h | `config/sesion.py`, `config/settings.py` | `tests_sesion` (17 OK) con tiempo simulado | Verificado por pruebas (sin espera real) |
| C. Cookie `__Host-helpdesk` Secure/HttpOnly/Path=/ /SameSite=Lax sin Domain | `config/settings.py` | Prueba automatizada y Set-Cookie real tras login (sección 4) | Verificado |
| C. HTTPS vía proxy, host y `nosniff` | `config/settings.py` | `tests_canal` (5 OK); `/salud/` y cabeceras reales (sección 4) | Verificado |
| C. Diagnóstico del lanzador (CA ilegible, PEM inválido, DNS, TLS, conexión) | `scripts/laboratorio.py` (`diagnostico`) | Arranque real OK. Clasificación verificada con excepciones simuladas en un script temporal fuera del repositorio durante la implementación; las ramas reales de error no se provocaron | Parcialmente verificado |
| D. Documentación reproducible | `README.md`, `infra/devcontainer-personal/*`, `Abrir_entorno.txt` (una línea) | Revisión contra `compose.yaml`, Caddyfile y scripts; instalación nueva **no** reprobada | Con pendientes |
| D. Exclusiones de Git | `.gitignore` | `git check-ignore -v` (sección 4 del encargo): todos los sensibles ignorados; los versionables no ignorados | Verificado |

## 3. Archivos modificados o creados

- **Vista previa (FL-03):** `tickets/static/tickets/borrador.js`, `borrador.css`,
  `tickets/templates/tickets/detalle.html`, `tickets/tests_borrador.py`.
- **Navegador:** `requirements-navegador.txt`, `pruebas_navegador/vista_previa.py`
  (corregido en esta integración, sección 4). `.venv-navegador/` fuera de Git.
- **Restauración:** `tickets/laboratorio.py`,
  `tickets/management/commands/restaurar_laboratorio.py`,
  `tickets/management/commands/preparar_laboratorio.py`,
  `tickets/tests_restauracion.py`.
- **Sesión y canal:** `config/sesion.py`, `config/settings.py`,
  `tickets/tests_sesion.py`, `tickets/tests_canal.py`, `scripts/laboratorio.py`.
- **Documentación:** `README.md`, `docs/Informe_Hito2.md`,
  `infra/devcontainer-personal/{devcontainer.json,devcontainer-lock.json,README.md}`,
  `Abrir_entorno.txt` (una línea final que remite al README).

## 4. Resultados reales

Evidencias en `.local/hito2-evidencia/` (0700) y `.local/navegador-<marca>/`.

| Comando | Resultado |
| --- | --- |
| `.venv/bin/python manage.py check` | `System check identified no issues (0 silenced).` |
| `.venv/bin/python manage.py makemigrations --check --dry-run` | `No changes detected` |
| `.venv/bin/python manage.py test --verbosity 2` | `Ran 65 tests ... OK` |
| `.venv/bin/python -m pip check` | `No broken requirements found.` |

Pruebas por módulo (suma 65; línea base previa al hito: 22): `tests_acceso` 6,
`tests_borrador` 9, `tests_canal` 5, `tests_funcionales` 16,
`tests_restauracion` 12 (11 de restauración + 1 de preparación idempotente),
`tests_sesion` 17.

**Lanzador** (`bash scripts/dev.sh`, ejecutado por el implementador): las 8
etapas terminaron y mostró `LABORATORIO ACTIVO`; se detuvo con SIGINT (detuvo su
Django; no quedó ningún proceso). Registros en
`.local/arranques/20261217-024722-personal-f38gs8g3/`.

**Navegador real** (Chromium headless, Playwright 1.66.0; la CA se confía con una
base NSS temporal; no se ignoran errores de certificado). Primera ejecución: 27
PASS y 1 FAIL (`sin POST ni borrador en URLs al abrir`). Causa: el script (no la
aplicación) consideraba sospechosa la URL del archivo estático
`/static/tickets/borrador.js`. Corrección localizada en el script (excluye
`/static/` de esa comprobación). Segunda ejecución: **28 PASS, 0 FAIL**:
login, textarea y vista previa idénticos al original, sin `<b>` interpretado,
contador, sin POST ni borrador en URLs, edición, hash estable, enlace compartible
(contrato y reproducción), descartar, recarga, fragmento malformado, 2000 code
points con emoji, 2001 rechazado (error visible, sin truncar, sin POST), hashchange
(vacío y con texto), «Reemplazar», salto de línea = 2, sin cambios en SQLite al
previsualizar, un único POST, redirección sin fragmento, comentario literal, URLs
sin borrador, logout, `usuario_b` recibe 404 sin textarea, conteos finales iguales.
Capturas y `resumen.json` en `.local/navegador-20261217-024734/`
(la primera ejecución, en `...-024725/`).

El lanzador se arrancó después de que todo el código estuviera en su versión final (Django con `--noreload`, sin código obsoleto cargado). La corrección del script de navegador no afectó al código servido.

**Canal real** (urllib con `.local/caddy-root.crt`, verificación activa, a
`https://helpdesk.test:8443`): `/salud/` → 200, `{"https": true, "host":
"helpdesk.test:8443"}`; página HTML → `text/html; charset=utf-8` y
`X-Content-Type-Options: nosniff`; Set-Cookie del login →
`__Host-helpdesk=[REDACTADO]; HttpOnly; Max-Age=960; Path=/; SameSite=Lax; Secure`,
sin `Domain`.

**Efecto en la base de trabajo (no oculto):** el login de las pruebas crea
sesiones y actualiza `last_login` en `db.sqlite3`. Las sesiones pasaron de 4 a 10
y cambió el sha256. Tickets (2) y comentarios (0) volvieron a los conteos
iniciales.

| Momento | sha256 de `db.sqlite3` |
| --- | --- |
| Inicio | `0554f59195a7a6ff1b6e36115821bfdce7dd93a9459b2756a896bc0e1239914f` |
| Tras navegador y canal | `ad9c574d7d41099b543358bab2ff94c12e7b7ee65b76342f25870c4f21788ffc` |

La restauración aislada no modificó esa base (sha256 idéntico antes y después).

## 5. Restauración y destino aislado

Destino usado: `.local/verificacion-restauracion-20261217-024801/proyecto/`
(copia del proyecto sin `.venv`, `.venv-navegador`, `.git`, `.local` ni
`db.sqlite3`; con su propio `.local/django.env` de clave aleatoria nueva, 0600).
Ejecutado con el Python de `/workspaces/cbs07-t2/.venv` y cwd en la copia.
Registro: `.../verificacion.log`.

1. `migrate` y `preparar_laboratorio`: OK (3 usuarios, 2 tickets, 0 comentarios, 0 sesiones).
2. `restaurar_laboratorio` sin `--confirmar`: rechazado (rc=1), sin cambios.
3. Datos extra: 2 tickets nuevos, 2 comentarios, T-01 cerrado, título de T-02
   cambiado, `usuario_a` en Soporte, `usuario_b` inactivo, 1 sesión.
4. `restaurar_laboratorio --confirmar`: eliminó 2 tickets, 2 comentarios y 1
   sesión; corrigió 2 cuentas; creó respaldo. Estado final comprobado por consulta:
   roles y grupo correctos, T-01 abierto con propietario original, T-02 con su
   título original, 2 tickets, 0 comentarios, 0 sesiones, **hashes de contraseña
   iguales**.
5. Repetición (idempotencia): conteos 0 en todos.
6. Respaldos: directorio 0700, archivos 0600, `integrity_check` = `ok`
   (4 tickets el primero, 2 el segundo).
7. Destino no autorizado: cubierto por la prueba automatizada
   `test_destino_no_autorizado`; no se probó manualmente.

`restaurar_laboratorio` y `preparar_laboratorio` **nunca** se ejecutaron contra
`/workspaces/cbs07-t2/db.sqlite3`.

## 6. Inactividad y duración absoluta

Comprobadas con tiempo simulado en `tests_sesion` (17 OK): actividad a 14 min
sigue válida; 15 min exactos expira (`>=`); más de 15 min expira; la actividad
renueva la inactividad pero no el máximo absoluto; a 4 h expira pese a actividad
reciente; sesión sin marcas o con una sola marca exige reautenticación; POST de
comentario o estado con sesión expirada no persiste y redirige a `/login/` sin
`next`; GET expirado no revela datos; el login rota la clave de sesión. No se
esperaron 15 minutos ni 4 horas reales.

## 7. Diferencias con el T1 y pendientes

Diferencias deducidas de la configuración: HTTPS en 8443 (no 443) solo en
`127.0.0.1`; Django sin publicar en red interna `cbs07-t2-net`; Caddy con CA
interna; lanzador desde Personal; sin debilidades deliberadas.

Observación: `SESSION_COOKIE_AGE` = 960 s (15 min + 60 s) es un respaldo deliberado; el límite exacto de 15 min lo aplica el middleware. Por eso la cookie muestra `Max-Age=960`.

Pendientes materiales: fijar `caddy` por digest (el ID local de
`.local/infraestructura.json` no es un RepoDigest descargable); reproducción
completa en entorno limpio (hito 9).

### No verificado

- Instalación nueva completa: creación de red y volúmenes en un Docker vacío,
  `docker pull caddy:2`, apertura del contenedor desde cero.
- Exportación de la CA con `docker compose cp/exec` (ruta
  `/data/caddy/pki/authorities/local/root.crt` tomada de la documentación de Caddy)
  y su `chmod 0644`; hosts y confianza de la CA en Windows (`certutil -user -addstore Root`).
- Acceso desde Chrome o Edge de Windows (el navegador probado es Chromium headless
  del contenedor con la CA confiada vía NSS temporal).
- Ramas de error del diagnóstico del lanzador (CA ilegible, PEM inválido, DNS, TLS,
  conexión): no se provocaron en esta integración.
- Copia de la plantilla `infra/devcontainer-personal/` a `.devcontainer/local/`
  y apertura con ella.
- Expiración con relojes reales (15 min, 4 h).
- Rechazo de destino no autorizado fuera de la prueba automatizada.
- Pruebas ofensivas (XSS/CSRF), perfiles vulnerables, CSP con nonces, Fetch
  Metadata e IA: **no incluidos en este hito**.

## 8. Comandos finales

Iniciar:

```text
WSL:       cd <RUTA_DEL_REPOSITORIO> && docker context use rootless && code .
VS Code:   Dev Containers: Reopen in Container (Personal)
Personal:  cd /workspaces/cbs07-t2 && bash scripts/dev.sh
```

Probar:

```text
Personal:  .venv/bin/python manage.py check
Personal:  .venv/bin/python manage.py makemigrations --check --dry-run
Personal:  .venv/bin/python manage.py test --verbosity 2
Personal:  .venv/bin/python -m pip check
Personal (con el laboratorio activo, otra terminal):
           .venv-navegador/bin/python pruebas_navegador/vista_previa.py
```

Restaurar (nunca automático):

```text
Personal:  .venv/bin/python manage.py restaurar_laboratorio --confirmar
```

El navegador de Windows (PowerShell no interviene salvo para importar la CA):
`https://helpdesk.test:8443/login/`. Instalación y diagnóstico: `README.md`.
