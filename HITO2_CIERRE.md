# HITO2_CIERRE — borrador para revisión

Fecha de las comprobaciones: 2026-12-17. Rama de trabajo: `hito2-interruptores` (la línea
base está en `main`). Sin secretos, contraseñas, cookies, tokens ni nonces.

Convenciones:

- Estados: HECHO (hay evidencia verificable citada), PARCIAL (parte hecha, parte
  pendiente o no comprobada), PENDIENTE (no hecho).
- Las rutas `.local/...` están **fuera de Git** (`.gitignore`: `.local/`); son evidencia
  local reproducible con `scripts/navegador.sh`, no se versiona.
- Los números de línea son los de la rama en el momento de redactar este borrador
  (obtenidos con `grep -n`/`cat -n`).
- Lo comprobado por el usuario en WSL (Docker, red, digest) se cita como dato aportado
  por él: desde el contenedor no hay Docker y no se pudo verificar.

## 1. Tabla de puntos del encargo

### Sección 1. Línea base del repositorio

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1.1 `.gitignore` | HECHO | `.gitignore:5` (`.local/`), `:12` (`__pycache__/`), `:16-17` (`.env`, `.env.*`, `!.env.example`), `:21-26` (`db.sqlite3`, `*.sqlite3`, journal/wal/shm), `:29` (`logs/`), `:32-35` (Caddy: datos, config, `*.key`, `*.pem`, `*.crt`), `:39-41` (Playwright: `test-results/`, `playwright-report/`, `blob-report/`), `:44` (`staticfiles/`). `git check-ignore -v db.sqlite3 .env logs/x .local/x tickets/__pycache__/x staticfiles/x test-results/x playwright-report/x`: todos ignorados |
| 1.2 `git status --ignored` | HECHO | Ignorados: `.claude/`, `.devcontainer/`, `.local/`, `.venv*/`, `db.sqlite3`, `logs/`, `staticfiles/` y los `__pycache__/`; sin secretos ni la base en la lista de versionables (`git ls-files` no contiene `*.sqlite3` ni `.env`). Aviso no fatal: `could not open directory '.local/arranques/<marca>/': Permission denied` (un directorio de arranque antiguo, ignorado por Git) |
| 1.3 `.env.example` | HECHO | `.env.example`: `DJANGO_SECRET_KEY`, `LAB_PROFILE`, `LAB_CT02..LAB_CT08` (comentadas), `LAB_DEBUG`, `LAB_SESSION_IDLE_SECONDS`, `LAB_SESSION_MAX_SECONDS`, `LAB_DB_PATH`, con valores de ejemplo no sensibles; `git ls-files` lo incluye; `.gitignore:17` (`!.env.example`) |
| 1.4 Rutas personales | HECHO | `git grep -n -i "/home/[a-z]"` y búsqueda del nombre de usuario personal del anfitrión sobre lo versionado: solo `/home/node/...` (usuario del contenedor, en `compose.yaml:17-18` y `infra/devcontainer-personal/devcontainer.json:13`). `git show HEAD:Abrir_entorno.txt` sin rutas ni usuarios del anfitrión (usa `<RUTA_DEL_REPOSITORIO>`). Ver sección 5: `Abrir_entorno.txt` tiene un cambio local del usuario (`~/proyectos`) no confirmado, que no se tocó |
| 1.5 Permisos de `db.sqlite3` 0600 | HECHO | `stat -c '%a %n' db.sqlite3` → `600 db.sqlite3` |
| 1.6 Commit de línea base | HECHO | `60342fe Línea base: aplicación funcional del hito 2 (antes de interruptores)`; es el único commit de `main` (`git log main --oneline`) |

### Sección 2.1. Configuración

| Punto | Estado | Evidencia |
| --- | --- | --- |
| Módulo que lee una vez, valida y expone `settings.LAB` inmutable | HECHO | `config/lab.py:51-67` (dataclass `frozen=True`), `:75-96` (`cargar`); `config/settings.py:24` (`LAB = lab.cargar(os.environ)`); `tickets/tests_lab.py:69` `test_es_inmutable` |
| Variables `LAB_PROFILE`, `LAB_CT02..CT08` y valores válidos | HECHO | `config/lab.py:25-34` (`VALORES_VALIDOS`), `:76`, `:83-94`; `tickets/tests_lab.py:22` `test_cada_perfil_produce_sus_valores` |
| Tabla de perfiles exacta (A, B, S, C, D1, D2, D1D2, M, L, G) | HECHO | `config/lab.py:36-47`; `tickets/tests_lab.py:22` (subTest por perfil) |
| Perfil por defecto C; `CUSTOM(<base>)` con sobrescrituras | HECHO | `config/lab.py:48`, `:76`, `:95`; `tests_lab.py:41` `test_sin_variables_es_c`, `:60` `test_sobrescritura_valida_es_custom` |
| `ImproperlyConfigured` ante valores inválidos | HECHO | `config/lab.py:77-80`, `:88-92`; `tests_lab.py:47`, `:53`, `:82` `test_arranque_real_falla_con_valor_invalido` |
| Línea de arranque con perfil y seis valores | HECHO | `config/lab.py:225-239` (`LabConfig.ready`, `resumen()` en `:65-67`); visible en la salida de `check` (sección 3) y de `lab_profile` |
| Cabecera `X-Lab-Profile` en todas las respuestas de Django | HECHO | `config/lab.py:199-222` (`LabMiddleware`, primero en `config/settings.py:55`); `tests_lab.py:104` `test_cabecera_en_login_lista_salud_y_redirecciones`; `.local/hito2-cierre-evidencia/cabeceras_C.json` y `cabeceras_A.json` (por Caddy) |
| El perfil no cambia desde la petición | HECHO | `tests_lab.py:121` `test_perfil_no_cambia_desde_la_peticion`; `config/lab.py` solo lee `os.environ` en `cargar` |
| Comando `lab_profile` | HECHO | `tickets/management/commands/lab_profile.py:1-13`; `tests_lab.py:139`; salida en la sección 4 |
| `settings.LAB` leído en tiempo de petición | HECHO | `tickets/templatetags/lab.py:18`, `config/csp.py:61,67`, `config/politica.py:121`, `config/lab.py:185-189,214`; las pruebas usan `override_settings(LAB=...)` (p. ej. `tests_csp.py:66`) |

### Sección 2.2. CT-02

| Punto | Estado | Evidencia |
| --- | --- | --- |
| Filtro `lab_out` (`on`/`d1`/`off`/`None`) | HECHO | `tickets/templatetags/lab.py:9-24` (`on` → `conditional_escape`; `d1` → `&`,`<`,`>` en ese orden sin comillas + `mark_safe`; `off` → `mark_safe`; `None` → `""`) |
| ESC-01: `q` en el texto y en `value` entre comillas dobles | HECHO | `tickets/templates/tickets/lista.html:10` (`value="{{ consulta\|lab_out }}"`), `:15`; `tests_lab.py:174` `test_busqueda` (los tres modos, texto y `value`) |
| ESC-02: contenido del comentario | HECHO | `tickets/templates/tickets/detalle.html:32`; `tests_lab.py:195` `test_comentario` |
| ESC-06: `nombre_visible` en `title` del listado de soporte | HECHO | `lista.html:21` (`<span title="{{ ... nombre_visible\|lab_out }}">`, solo si `ver_nombre_visible`); `tests_perfil.py:295` `test_title_segun_ct02`, `:306` `test_usuario_normal_no_ve_span` |
| Sin guardar el contenido escapado | HECHO | `tests_lab.py:211` `test_post_guarda_original`; `tests_perfil.py:312` `test_bd_conserva_original` |
| El resto con autoescape normal | HECHO | `tests_lab.py:204` `test_resto_sigue_escapado_en_off`; `tests_perfil.py:316` `test_comentarios_siempre_escapados`; `lab_out` solo aparece en `lista.html:10,15,21` y `detalle.html:32` (`grep -n lab_out tickets/templates/*/*.html`) |
| `white-space: pre-wrap` en lugar de `linebreaksbr` | HECHO | `tickets/static/tickets/borrador.css:2,13,17`; el comentario (`detalle.html:32`) usa `lab_out` sin `linebreaksbr`; `detalle.html:9` conserva `linebreaksbr` solo en la descripción del ticket, que no es un punto de CT-02 y sigue con escape normal |
| Validación de `q` (200) en todos los perfiles | HECHO | `tickets/forms.py:13` (`max_length=200`), `tickets/views.py:52-64` (400 y lista vacía); `tests_lab.py:184` `test_q_largo_400_y_no_se_pinta` |

### Sección 2.3. CT-03

| Punto | Estado | Evidencia |
| --- | --- | --- |
| JS estático, sin script en línea | HECHO | `tickets/static/tickets/borrador.js`; `detalle.html:65` (`<script src=... nonce=... defer>`); `tests_csp.py:115` `test_plantillas_sin_inline` |
| Atributo `data-ct03` en el HTML | HECHO | `tickets/templates/tickets/base.html:8` (`<body data-ct03="{{ lab.ct03 }}">`); `tests_borrador.py:66` `test_data_ct03_refleja_el_interruptor` |
| Hash `#borrador=`, `decodeURIComponent` en `try/catch`, máximo 2000 | HECHO | `borrador.js:5` (`MAX = 2000`), `:114-118` (`try`/`catch`); navegador: `.local/hito2-cierre-evidencia/B_vista_previa.txt` (28 PASS, incluye 2000/2001) |
| `on` → `textContent`; `off` → `innerHTML` | HECHO | `borrador.js:64-67`; sin `eval`/`new Function`: `tests_borrador.py:48`, `tests_csp.py:130` |
| `hashchange` | HECHO | `borrador.js:181`; `B_vista_previa.txt` (casos de `hashchange`) |
| Sin publicación automática | HECHO | `borrador.js:170` (solo manejador de `submit` del formulario); navegador: `PASS 4 abrir el borrador no genera ningún POST` (`C_flujo_perfiles.txt:12`); `tests_borrador.py:73` `test_get_no_modifica_datos` |

### Sección 2.4. CT-05

| Punto | Estado | Evidencia |
| --- | --- | --- |
| Todo el JS en estáticos con nonce | HECHO | `detalle.html:65` (única etiqueta `<script>`; `grep -n "<script" tickets/templates/*/*.html`); `tests_csp.py:65` (todo `<script>` con `src` y nonce coincidente) |
| Sin `on*=`, `javascript:`, `style` en línea ni `eval`/`new Function` | HECHO | `tests_csp.py:115` `test_plantillas_sin_inline`, `:130` `test_js_sin_eval`; `tests_perfil.py:160` `test_plantilla_sin_inline`; `grep -n "style=\|on[a-z]*=" ` en plantillas: sin coincidencias |
| Subclase de `CSPMiddleware` | HECHO | `config/csp.py:58` (`LabCSPMiddleware(CSPMiddleware)`); `config/settings.py:59` |
| `off`: sin cabecera | HECHO | `config/csp.py:66-78`; `tests_csp.py:46` `test_off_sin_cabecera`; `.local/hito2-cierre-evidencia/cabeceras_A.json` (sin `Content-Security-Policy`) |
| `d2` exacta | HECHO | `config/csp.py:44`; `tests_csp.py:56` `test_d2_cabecera_exacta` |
| `strict` exacta con nonce | HECHO | `config/csp.py:46-51`; `tests_csp.py:65` `test_strict_cabecera_nonce_y_endpoints`; `cabeceras_C.json` (política con nonce redactado) |
| `Reporting-Endpoints` con 8443 desde la petición | HECHO | `config/csp.py:70-72` (`request.build_absolute_uri("/csp-report/")`); `tests_csp.py:65` (`https://helpdesk.test:8443/csp-report/`); `cabeceras_C.json` por Caddy |
| Nonce por respuesta y coincidente con los `<script>` | HECHO | `tests_csp.py:65` (`assertNotEqual` entre respuestas, nonce de cada `<script>` igual al de la cabecera); `:88` `test_strict_nonce_aun_sin_scripts` |
| Modo de bloqueo, nunca Report-Only | HECHO | `config/csp.py:42` (solo `Content-Security-Policy`); `tests_csp.py:96` `test_nunca_report_only_en_ningun_perfil` |
| Sin directivas adicionales (`frame-ancestors`, etc.) | HECHO | Cadenas exactas en `config/csp.py:44-51`, comprobadas por igualdad en `tests_csp.py:56,65` |
| `Cache-Control: no-store` | HECHO | `config/lab.py:218`; `tests_csp.py:104` `test_cache_control_no_store`; `cabeceras_C.json` y `cabeceras_A.json` |

### Sección 2.5. CT-06 y CT-07

| Punto | Estado | Evidencia |
| --- | --- | --- |
| Solo los endpoints de estado y de perfil | HECHO | `tickets/views.py:107` (`@aplicar_politica` en `cambiar_estado`), `:142` (`_perfil_post`); ningún otro uso (`grep -n aplicar_politica tickets/*.py`) |
| Resto de POST con CSRF normal en todos los perfiles | HECHO | `tests_politica.py:145` `test_comentario_sin_token_403_en_todos_los_perfiles`, `:155` `test_crear_y_login_sin_token_403_en_todos_los_perfiles` |
| `csrf_exempt` externo + `csrf_protect` interno | HECHO | `config/politica.py:114-132`; `tests_politica.py:179` `test_csrf_exempt_no_marca_procesado_y_protect_interna_comprueba` |
| Orden CT-07 → CT-06 → respaldo | HECHO | `config/politica.py:121-132` (`same-origin` sigue; `cross-site`/`same-site` → 403 + `fetch_metadata_reject`; ausente u otro valor → CSRF completo aunque CT-06 esté `off`); `tests_politica.py:117` `test_m`, `:127` `test_g_y_c` |
| Autorización después de la política | HECHO | `tickets/views.py:107-108,116-119` (`@aplicar_politica` por fuera de `@login_required`; `puede_cambiar_estado`); `tests_politica.py:188` `test_permisos_en_todos_los_perfiles` |
| Solo POST; GET nunca cambia estado | HECHO | `config/politica.py:119` (`@require_POST`); `tests_politica.py:168` `test_get_head_y_otros_405_sin_cambio`; `tests_perfil.py:244` |
| `CSRF_FAILURE_VIEW` con `csrf_reject` | HECHO | `config/settings.py:174`, `config/politica.py:108-111`; `tests_registro.py:85` `test_csrf_reject`, `tests_politica.py:242` |
| `CSRF_TRUSTED_ORIGINS` vacío | HECHO | `config/settings.py:173` (`[]`) |
| `CSRF_USE_SESSIONS=True` y orden de middleware | HECHO | `config/settings.py:172`; `SessionMiddleware` en `:60`, `CsrfViewMiddleware` en `:62` |
| Origin real vía Caddy (puerto 8443) aceptado | HECHO | Navegador por Caddy en perfil C: `PASS 7 estado Cerrado` y `PASS 8 estado Abierto` (`.local/hito2-cierre-evidencia/C_flujo_perfiles.txt:18,23`), POST legítimos con token y `Origin` real; `SECURE_PROXY_SSL_HEADER` en `config/settings.py:148`; `infra/caddy/Caddyfile:20-22` |
| Sin `USE_X_FORWARDED_HOST` | HECHO | `grep -rn USE_X_FORWARDED_HOST config/` sin coincidencias; Caddy conserva `Host` (Caddyfile `:20-22`) |

### Sección 2.6. CT-08

| Punto | Estado | Evidencia |
| --- | --- | --- |
| `SameSite` según CT-08 (`None`/`Lax`) | HECHO | `config/lab.py:192-196,219-221`; `tests_lab.py:223` `test_samesite_segun_perfil`; `cabeceras_A.json` (`SameSite=None; Secure`) y `cabeceras_C.json` (`SameSite=Lax; Secure`) |
| Atributos fijos en todos los perfiles | HECHO | `config/settings.py:151-157` (`__Host-helpdesk`, Secure, HttpOnly, `Path=/`, sin `Domain`); `tests_sesion.py:212` `test_atributos_de_la_cookie_tras_login` |
| Documentación de reinicio / restauración / nuevo login | HECHO | `README.md:457-466` («Cómo cambiar de perfil», pasos 2-4) |

### Sección 3. Extensión de perfil (FL-05)

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 3.1 Modelo `Perfil` y migración | HECHO | `tickets/models.py:58-65` (OneToOne, `nombre_visible` 60, `firma` 300 opcional); `tickets/migrations/0002_perfil.py`, `0003_perfiles_existentes.py`; `makemigrations --check`: No changes detected |
| 3.2 Creación automática sin duplicados | HECHO | `tickets/senales.py:4-13`, `tickets/apps.py:21-31`; `tests_perfil.py:30` `test_perfil_automatico_sin_duplicados`, `:44` `test_funcion_de_migracion_sin_duplicados` |
| 3.3 Vista `GET/POST /perfil/`, solo el propio, longitudes, caracteres | HECHO | `tickets/views.py:129-163`, `config/urls.py:22`, `tickets/forms.py:45-57`; `tests_perfil.py:93` `test_edita_solo_el_propio_e_ignora_campos_extra`, `:105` `test_longitudes`, `:131` `test_caracteres_conservados_y_escapados` |
| 3.4 Protección del POST según 2.5 | HECHO | `tickets/views.py:142`; `tests_perfil.py:169-259` (`PoliticaPerfilTests`: A, B, M, G/C) |
| 3.5 Visualización (`title` con `lab_out`; cabecera y pie de comentarios con autoescape) | HECHO | `lista.html:21`; `detalle.html:30,33` (nombre visible y firma sin filtro); `tests_perfil.py:281-339` (`Esc06Tests`) |
| 3.6 Restauración crea perfiles benignos | HECHO | `tickets/laboratorio.py:289-310` (`restablecer_perfiles`), `tickets/management/commands/restaurar_laboratorio.py:49,61`, `preparar_laboratorio.py:77-86`; `tests_restauracion.py:268-296` (`PerfilesLaboratorioTests`) |
| 3.7 Sin campos adicionales | HECHO | `tickets/models.py:58-65` y `tickets/forms.py:55-57` (`fields = ["nombre_visible", "firma"]`) |

### Sección 4. Registro de eventos de seguridad

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 4.1 `LOGGING` con logger `seguridad`, JSON por línea a `logs/security.jsonl` y stdout | HECHO | `config/settings.py:192-219`; `config/registro.py` (`ArchivoSeguro`, 0600); `tests_registro.py:306` `test_handler_configurado_escribe_json_por_linea`; `stat -c %a logs logs/security.jsonl` → `700`, `600` |
| 4.2 Campos comunes | HECHO | `config/seguridad.py:62-104` (`registrar_evento`); `tests_registro.py:270` `test_origin_referer`; solo origen en `origin`/`referer_origen` (`seguridad.py:44-60`) |
| 4.3 Eventos mínimos | HECHO | `csrf_reject` `tests_registro.py:85`; `fetch_metadata_reject` `:96`; `csp_report` `tests_csp_report.py:69`; `permiso_denegado` `:106,114`; `cambio_estado` `:147`; `perfil_actualizado` `:157`; `login_ok`/`login_fallido`/`logout` `:168`; `sesion_expirada` `:190` |
| 4.4 Campo `caso` (`X-Lab-Case`, regex) | HECHO | `config/seguridad.py:20,80,95`; `tests_registro.py:263` `test_caso_valido_e_invalidos`; `tests_politica.py:296` |
| 4.5 Prohibido registrar secretos | HECHO | `tests_registro.py:220` `test_ningun_secreto_en_el_registro` (cookie, token, contraseña conocidos); `config/seguridad.py:118-128` (`login_fallido` solo con el nombre de usuario) |
| 4.6 Truncado a 300 y sin caracteres de control | HECHO | `config/seguridad.py:18,28-42`; `tests_registro.py:277` `test_username_largo_saneado`, `:294` `test_limpiar_extras_y_listas`; `tests_politica.py:309` |
| 4.7 El registro no rompe la petición | HECHO | `config/seguridad.py:75-104` (captura de excepciones); `tests_registro.py:337` `test_fallo_en_logger_o_json_no_rompe_la_peticion`, `:349` |

### Sección 5. Endpoint de reportes CSP

| Punto | Estado | Evidencia |
| --- | --- | --- |
| `POST /csp-report/` exento de CSRF y de CT-07 | HECHO | `config/reportes.py:92-93` (`@csrf_exempt`), `config/urls.py:13`; `tests_csp_report.py:165` `test_sin_csrf_ni_ct07_en_perfiles_c_y_m` |
| Formatos `application/csp-report` y `application/reports+json` | HECHO | `config/reportes.py:56-86,106-125`; `tests_csp_report.py:69` `test_report_uri_normalizado`, `:99` `test_report_to_solo_csp_violation` |
| Límites y códigos: 413 (64 KB), 405, 400, 204 sin cuerpo | HECHO | `config/reportes.py:29,101-104,106-111,128-130`; `tests_csp_report.py:134` `test_metodos`, `:140` `test_400`, `:150` `test_413_y_limite_exacto` |
| Normalización a campos comunes, un evento `csp_report` por reporte | HECHO | `config/reportes.py:56-86,127-128`; `tests_csp_report.py:69,119` |
| Sin escritura en BD y sin mostrar el contenido en HTML | HECHO | `tests_csp_report.py:230` `test_no_crea_filas`, `:220` `test_respuesta_no_refleja_el_cuerpo` |
| Sin autenticación | HECHO | `tests_csp_report.py:176` `test_autenticado` y pruebas anónimas; `config/sesion.py:72-78` (ruta sin redirección) |

### Sección 6. Ciclo de sesión (CT-09)

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 6.1 Inactividad: `SESSION_COOKIE_AGE`=900 y `SESSION_SAVE_EVERY_REQUEST` | HECHO | `config/settings.py:164-166`; `tests_sesion.py:450` `test_max_age_igual_a_inactividad`; `cabeceras_C.json` (`Max-Age=900`). Ver sección 5: antes 960 |
| 6.2 Vida máxima con middleware propio, `sesion_expirada`, redirección | HECHO | `config/sesion.py:35-39` (marca por `user_logged_in`), `:57-124`; `tests_sesion.py:118` `test_maximo_absoluto_4h_pese_a_actividad_reciente`, `:324-370` (`VidaMaximaTests`) |
| 6.3 Tiempos configurables por entorno | HECHO | `config/lab.py:158-182`; `config/settings.py:164`; `tests_sesion.py:373-420` (`ConfiguracionTests`); `.env.example` |
| 6.4 Rotación de clave de sesión y de secreto CSRF; logout invalida | HECHO | `tests_sesion.py:66` `test_login_rota_la_clave_de_sesion`, `:79` `test_logout_invalida_la_sesion_anterior`, `:427` `test_login_rota_clave_de_sesion_y_secreto_csrf`, `:439` |
| Ajuste: motivos `vida_maxima` / `inactividad_o_invalida` | HECHO | `config/sesion.py:102,108-121`; `tests_registro.py:190` `test_sesion_expirada_por_motivo`; commit `ac9b67d` |

### Sección 7. Laboratorio: páginas atacantes y marcador

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 7.1 `/m.js` con `Content-Type: application/javascript` | HECHO | `sites/attacker/m.js`; `infra/caddy/Caddyfile:33-34`; `.local/hito2-cierre-evidencia/cabeceras_C.json` y `cabeceras_A.json`: `m.js` 200, `application/javascript`, cuerpo con el par de efectos, sin `X-Lab-Profile` |
| 7.2 Índices estáticos de `attacker.test` y `evil.helpdesk.test` | HECHO | `sites/attacker/index.html`, `sites/evil/index.html`; `infra/caddy/Caddyfile:26-41` |
| 7.3 Los dos hosts sin enrutar a Django | HECHO | `cabeceras_C.json`: `https://attacker.test:8443/salud/` y `/login/` → 404, sin `X-Lab-Profile` |
| 7.4 Marcador documentado en el README | HECHO | `README.md:90-101` («Marcador de XSS»), `:478-482` |

### Sección 8. Ajustes de entorno y reproducibilidad

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 8.1 `LAB_DEBUG` (por defecto `False`); estáticos servidos por Caddy; `ALLOWED_HOSTS` solo `helpdesk.test` | HECHO | `config/lab.py:103-117`; `config/settings.py:35,37,138-140`; `infra/caddy/Caddyfile:10-17`; `scripts/laboratorio.py:222-234` (collectstatic); `tests_entorno.py:18-57`; navegador: `PASS 10 borrador.js servido desde /static/ con 200 y sin X-Lab-Profile (Caddy)` (`.local/hito2-cierre-evidencia/C_flujo_perfiles.txt:29`) |
| 8.2 Puerto 8000 no publicado y solo `app`/`caddy` en la red | HECHO | `compose.yaml` (servicio `app` sin `ports`); documentado en `README.md:34-39` y `docs/registro_diferencias.md` (entrada 1). Comprobado por el usuario en WSL el 2026-12-17 (dato aportado por él, no verificable desde el contenedor): `docker compose port app 8000` → no publicado; red `cbs07-t2-net`: `cbs07-t2-caddy-1`, `cbs07-t2-app-1` |
| 8.3 Prueba de navegador sin escribir en la base de trabajo | HECHO | `scripts/navegador.sh:46` (`LAB_DB_PATH=.local/bases/navegador.sqlite3`), `:62` (restaura antes de cada ejecución); `config/lab.py:125-149`; `.local/hito2-cierre-evidencia/db_antes.txt` y `db_despues.txt`: sha256 de `db.sqlite3` idéntico (prefijo `25becfca...`) y mismos conteos |
| 8.4 Caddy por versión y digest | PARCIAL | `compose.yaml` (imagen `caddy:2.11.9@sha256:ba5419d5...1b4ab7`, `pull_policy: never`); `scripts/verificar_host.sh` usa la misma referencia; anotado en `README.md` (sección 3) y `docs/registro_diferencias.md`. El digest y la versión (v2.11.9, `caddy validate` válido) los aportó el usuario desde WSL; el `Id` coincide con el RepoDigest (habitual con containerd). **Pendiente:** el usuario debe confirmar la recreación de Caddy con la imagen fijada (`docker compose --env-file /dev/null up -d caddy`) |
| 8.5 `requirements.txt` con `==`; hashes si hay `pip-tools` | PARCIAL | `requirements.txt` con versiones exactas (`grep -c "==" requirements.txt` → 6); `pip-compile` no está en `.venv/bin` (solo `pip`, `pip3`, `pip3.13`); sin hashes: anotado como pendiente (`README.md` sección 15) |
| 8.6 `Referrer-Policy: same-origin`, `nosniff`; sin HSTS | HECHO | `config/settings.py:167-170`; `tests_entorno.py:118` `test_cabeceras_en_todos_los_perfiles`, `:130` `test_sin_hsts_configurado`; `cabeceras_C.json`; decisión en `docs/registro_diferencias.md` entrada 5 |

### Sección 9. Pruebas obligatorias

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 9.1 Configuración | HECHO | `tickets/tests_lab.py:22-95` (`CargarTests`), `:104` |
| 9.2 CT-02 (`q`, comentario, `nombre_visible`; guardado original) | HECHO | `tests_lab.py:174,195,211`; `tests_perfil.py:295,312` |
| 9.3 CT-03 | HECHO | `tests_borrador.py:48,66`; `tests_csp.py:130` |
| 9.4 CT-05 (incluye recorrido de plantillas) | HECHO | `tests_csp.py:46,56,65,88,96,104,115,130` |
| 9.5 CT-06 y CT-07 (estado y perfil; A, B, M, G, C; comentario sin token 403; GET no cambia) | HECHO | `tests_politica.py:80-186`; `tests_perfil.py:210-257` |
| 9.6 CT-08 | HECHO | `tests_lab.py:223`; `tests_sesion.py:212` |
| 9.7 Permisos | HECHO | `tests_politica.py:189` `test_permisos_en_todos_los_perfiles`; `tests_funcionales.py:114,125,134`; `tests_acceso.py:36-111` |
| 9.8 Perfil | HECHO | `tests_perfil.py:63-167` (`VistaTests`) |
| 9.9 Registro | HECHO | `tests_registro.py:85-367` (JSON válido, secretos, `X-Lab-Case`) |
| 9.10 Endpoint CSP | HECHO | `tests_csp_report.py:65-237` |
| 9.11 Sesión | HECHO | `tests_sesion.py:66-463` |
| Comprobación con navegador en A, B y C (login, ticket, comentario, cerrar, reabrir como soporte, búsqueda con tildes y comillas, vista previa, perfil) | HECHO | `.local/hito2-cierre-evidencia/{A,B,C}_flujo_perfiles.txt`: A 24 PASS / 0 FAIL / 2 N/A, B 26/0/0, C 27/0/0 (resúmenes `.local/navegador-20261217-044055`, `-044100`, `-044123`); `vista_previa`: B 28/0/0, C 28/0/0, A 2 PASS / 0 FAIL / 1 N/A. Chromium headless del contenedor, no Chrome/Edge de Windows |
| Sin errores CSP en consola en C | HECHO | `C_flujo_perfiles.txt:28`: `PASS 9 perfil C: 0 errores CSP/pageerror en consola`; `:30` sin 404 ni peticiones fallidas |

### Sección 10. Documentación

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 10.1 README «Perfiles de laboratorio» (tabla, cambio de perfil, verificación, marcador) | HECHO | `README.md:393-483` (tabla `:400`, cambio `:457-466`, verificación `:468-476`, marcador `:478-482`) |
| 10.2 `docs/registro_diferencias.md` | HECHO | Entradas 1-10 cubren, en orden de 10.2, 0.0.0.0 (1), puerto 8443 (2), `value` de búsqueda (6), perfil (7), perfiles adicionales (8), soporte global (9), CA temporal (3), `DEBUG`/estáticos (4), middleware de vida máxima (10), sin HSTS (5); entradas 11-17 son decisiones adicionales |

### Sección 11. Entrega

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 11.1 Tabla de cada punto | HECHO | Esta sección 1 |
| 11.2 Resultado de `check` y de la suite | HECHO | Sección 2 |
| 11.3 Salida de `lab_profile` en A, B y C | HECHO | Sección 3 |
| 11.4 `git log --oneline` | HECHO | Sección 4 |
| 11.5 Problemas, decisiones y desviaciones | HECHO | Sección 5 |

## 2. Resultado de `check` y de la suite

Comandos ejecutados con `.venv/bin/python`:

- `manage.py check` → `System check identified no issues (0 silenced).`
- `manage.py makemigrations --check --dry-run` → `No changes detected`.
- `manage.py test --verbosity 2` → `Ran 205 tests in 22.998s` / `OK`.
- `manage.py check --deploy` → una advertencia: `security.W004` (`SECURE_HSTS_SECONDS` sin
  definir; decisión: sin HSTS en el laboratorio). Sin otras advertencias.

Pruebas por módulo (de la salida verbosa):

| Módulo | Pruebas |
| --- | --- |
| `tickets.tests_acceso` | 6 |
| `tickets.tests_borrador` | 10 |
| `tickets.tests_canal` | 5 |
| `tickets.tests_csp` | 8 |
| `tickets.tests_csp_report` | 17 |
| `tickets.tests_entorno` | 13 |
| `tickets.tests_funcionales` | 16 |
| `tickets.tests_lab` | 17 |
| `tickets.tests_perfil` | 25 |
| `tickets.tests_politica` | 18 |
| `tickets.tests_registro` | 20 |
| `tickets.tests_restauracion` | 16 |
| `tickets.tests_sesion` | 34 |
| **Total** | **205** (`tickets/tests.py` sin pruebas) |

Evidencia de navegador (`.local/hito2-cierre-evidencia/`, fuera de Git; los resultados
salen de los `resumen.json` y de las salidas de `navegador.sh`):

| Ejecución | PASS | FAIL | N/A |
| --- | --- | --- | --- |
| A `flujo_perfiles` | 24 | 0 | 2 |
| B `flujo_perfiles` | 26 | 0 | 0 |
| C `flujo_perfiles` | 27 | 0 | 0 |
| A `vista_previa` | 2 | 0 | 1 |
| B `vista_previa` | 28 | 0 | 0 |
| C `vista_previa` | 28 | 0 | 0 |

- En `A_flujo_perfiles.txt` los dos N/A son los casos de atributo (`value` de la búsqueda y
  `title` de soporte): CT-02 está apagado en A, la salida es cruda por diseño.
- En `A_vista_previa.txt` el N/A es el bloque de casos literales (`textContent`): CT-03 está
  apagado en A (`data-ct03="off"`).
- `A_flujo_perfiles_intento1_con_FAIL_script.txt` conserva un primer intento con 2 FAIL (el
  script esperaba el literal en A); se corrigió el script para informar N/A y se repitió.
- `vista_previa` B/C: `resumen.json` con 28 resultados y `fallos: []`; A: 3 resultados y
  `fallos: []`.
- `cabeceras_C.json` y `cabeceras_A.json`: cabeceras y `Set-Cookie` reales por Caddy
  (valores de cookie y nonce redactados por el script).
- `db_antes.txt` y `db_despues.txt`: sha256 idéntico y mismos conteos (`tickets_ticket` 2,
  `tickets_comentario` 0, `django_session` 10).

## 3. Salida de `check` (líneas de arranque) y de `lab_profile`

La línea de arranque del laboratorio aparece al ejecutar `check`:

```
Laboratorio iniciado: perfil=C base=C CT02=on CT03=on CT05=strict CT06=on CT07=on CT08=lax
System check identified no issues (0 silenced).
```

`lab_profile` con `LAB_PROFILE=A`, `B` y `C` (variable de entorno en la llamada; no escribe
en BD):

```
== A
perfil: A
perfil_base: A
CT02: off
CT03: off
CT05: off
CT06: off
CT07: off
CT08: none
== B
perfil: B
perfil_base: B
CT02: on
CT03: on
CT05: off
CT06: on
CT07: off
CT08: none
== C
perfil: C
perfil_base: C
CT02: on
CT03: on
CT05: strict
CT06: on
CT07: on
CT08: lax
```

## 4. `git log --oneline`

```
ac9b67d Sección 6 (ajuste) y 9: motivo vida_maxima y pruebas de navegador
924c01f Sección 9: recorrido funcional en navegador por perfil
725d3c7 Sección 10: documentación de perfiles y registro de diferencias
87fef72 Secciones 7 y 8: marcador de XSS, estáticos por Caddy y entorno
7ffc5d0 Sección 6: ciclo de sesión (CT-09)
597fc62 Sección 5: endpoint de reportes CSP
394c3ac Sección 4: registro de eventos de seguridad
c3e3fb8 Sección 3: extensión de perfil (FL-05)
9280b30 Sección 2: interruptores por control y perfiles de laboratorio
60342fe Línea base: aplicación funcional del hito 2 (antes de interruptores)
```

Los cambios posteriores a `ac9b67d` (fijación del digest de Caddy, `verificar_host.sh`,
README, registro de diferencias y este documento) se confirman en un commit final
«Sección 8.4 y 11: digest de Caddy y cierre del hito 2», encima de `ac9b67d` en la rama
`hito2-interruptores` (su identificador se obtiene con `git log --oneline -1`).
`Abrir_entorno.txt` conserva un cambio local del usuario que no se incluyó.

## 5. Problemas encontrados, decisiones y desviaciones

1. **Secciones 7 y 8 en un único commit** (`87fef72`): comparten `Caddyfile` y `README.md`
   (estáticos por Caddy, `m.js` y documentación del marcador); separarlas habría obligado a
   commits con archivos a medias. El **ajuste de la sección 6** (motivo `vida_maxima` frente a
   `inactividad_o_invalida`) se hizo después, en `ac9b67d`, junto con las pruebas de
   navegador.
2. **Ramas:** la línea base (`60342fe`) está en `main` y el resto de commits en
   `hito2-interruptores`, por la regla de no trabajar en la rama por defecto.
3. **`SESSION_COOKIE_AGE`:** una decisión previa lo había dejado en 960 s (15 min + 60 s,
   con el límite exacto aplicado por el middleware); el encargo pide 900, y se cambió a 900
   (`config/settings.py:165`), con detección de sesión caducada en el middleware. Nota:
   `docs/Informe_Hito2.md` (informe previo) sigue citando `Max-Age=960` y no se actualizó;
   `ESTADO_PROYECTO.md` describe el estado anterior a los interruptores.
4. **Sesión expirada en `/csp-report/`:** no redirige (el navegador envía el informe con la
   cookie caducada y un 302 lo perdería); el middleware cierra la sesión y continúa
   (`config/sesion.py:72-78,114-115`; `tests_sesion.py:304,362`).
5. **CSP construida a mano** (`config/csp.py`): `build_policy` de django-csp 4.0 ordena las
   directivas con un `set` (orden no determinista) y la cadena debe ser exacta; se reutiliza
   solo el mecanismo de nonce y la subclase de `CSPMiddleware`.
6. **`Cache-Control: no-store` en todas las respuestas de Django** (no solo las
   autenticadas): decisión de implementación para no reutilizar nonces ni páginas
   (`config/lab.py:218`; `docs/registro_diferencias.md` entrada 14).
7. **`permiso_denegado` también en accesos a un ticket ajeno**, con respuesta 404 que no
   revela la existencia (ids inexistentes: 404 sin registro) (`tickets/views.py:18-29`).
8. **`login_fallido` registra solo el nombre de usuario intentado**, nunca la contraseña
   (`config/seguridad.py:118-128`).
9. **`LAB_DB_PATH` con lista blanca** (`db.sqlite3` o `.local/bases/<nombre>.sqlite3`, sin
   rutas absolutas, `..` ni enlaces simbólicos) para que una variable de entorno no pueda
   dirigir la restauración a una base arbitraria (`config/lab.py:125-149`).
10. **`navegador.sh` y base separada:** la prueba de navegador usa
    `.local/bases/navegador.sqlite3`, restaurada antes de cada ejecución; la base de trabajo
    no se toca (sha256 idéntico antes y después, `db_antes.txt`/`db_despues.txt`).
11. **N/A en el perfil A por CT-02/CT-03 apagados:** los casos de atributo en `flujo_perfiles`
    y los literales de `vista_previa` se informan como N/A por diseño, no como fallo. Quedó
    documentado en el README.
12. **`collectstatic` lo ejecuta el lanzador** (`scripts/laboratorio.py:222-234`) y Caddy sirve
    `/static/` desde `staticfiles/` (ignorado por Git).
13. **Digest de Caddy aportado por el usuario** (WSL, 2026-12-17): `caddy:2.11.9@sha256:ba5419d5...`
    (v2.11.9; `caddy validate` válido, solo aviso de formato). El `Id` de la imagen coincide con
    el RepoDigest, habitual con el almacén de imágenes containerd de Docker. No se verificó
    desde el contenedor (sin Docker). **La recreación de Caddy con la imagen fijada queda
    pendiente de confirmación del usuario.**
14. **`pip-tools` no disponible:** `requirements.txt` tiene versiones exactas (`==`) pero sin
    hashes; pendiente anotado.
15. **HSTS no configurado**, por decisión (CA local y cambios entre perfiles); `check --deploy`
    advierte `security.W004` a propósito.
16. **`Abrir_entorno.txt` con un cambio local del usuario no confirmado:** sustituye el
    marcador `<RUTA_DEL_REPOSITORIO>` por `~/proyectos`. No se tocó ni se confirmó; la versión
    versionada (`HEAD`) no contiene rutas ni usuarios del anfitrión.
17. **Alcance de las pruebas de navegador:** validan Chromium headless del contenedor con la
    CA de Caddy en una base NSS temporal; **no** validan Chrome ni Edge de Windows, ni el
    archivo `hosts` de Windows.
18. **Base de trabajo:** las migraciones `0002_perfil` y `0003_perfiles_existentes` figuran
    aplicadas en `db.sqlite3` (aplicadas por el usuario; lectura de `django_migrations` en modo
    de solo lectura). El sha256 de `db.sqlite3` no cambió durante las pruebas de navegador y
    el actual coincide con el de `db_despues.txt` (prefijo `25becfca`).
19. **Aviso no fatal** de `git status --ignored`: un directorio antiguo de `.local/arranques/`
    no es legible para el usuario actual; está ignorado por Git y no afecta al resultado.

## 6. No verificado / pendiente

- **Recreación de Caddy con la imagen fijada por digest** (`docker compose --env-file
  /dev/null up -d caddy`) y su arranque correcto: pendiente de confirmación del usuario en
  WSL. Los datos del digest y de la versión son los aportados por el usuario, no verificados
  desde el contenedor.
- **Comprobaciones de WSL** (puerto 8000 no publicado y contenido de la red `cbs07-t2-net`):
  solo constan como salida aportada por el usuario; no son reproducibles desde el contenedor.
- **Hashes en `requirements.txt`** (`pip-tools` no disponible).
- **Pruebas en Chrome/Edge de Windows** y comprobación del `hosts` y de la confianza de la CA
  en Windows: no realizadas.
- **Reproducción en una instalación limpia** (red, volúmenes, imagen, apertura del
  contenedor desde cero, copia de la plantilla del perfil): no reprobada (pendiente del hito 9
  del proyecto según el README).
- **`Abrir_entorno.txt`:** cambio local del usuario sin confirmar.
- **Commit de los cambios posteriores a `ac9b67d`** (digest, `verificar_host.sh`, README,
  registro de diferencias y este documento): no realizado, por indicación expresa.
- **Revisión por Opus** de este borrador: pendiente.
