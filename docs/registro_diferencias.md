# Registro de diferencias respecto del diseño del T1

Cada entrada indica la diferencia, su justificación y dónde está en el código o la
configuración. Solo se atribuye al «diseño del T1» lo que el encargo del proyecto
enumera como tal; el resto se declara como **decisión de implementación**. Las
afirmaciones que dependen de Caddy recreado en WSL (estáticos, `m.js`, recreación con la imagen fijada)
figuran como **pendientes de verificación**.

## A. Diferencias de infraestructura

### 1. Django escucha en 0.0.0.0:8000 y Caddy lo alcanza por la red Docker

- **Diferencia:** en lugar de loopback, Django escucha en `0.0.0.0:8000` dentro del
  contenedor `app` y Caddy llega a `cbs07-app:8000` por la red `cbs07-t2-net`.
- **Justificación:** `app` y `caddy` son contenedores distintos; el loopback de uno
  no es alcanzable desde el otro.
- **Dónde:** `scripts/laboratorio.py` (`runserver 0.0.0.0:8000 --noreload`);
  `infra/caddy/Caddyfile` (`reverse_proxy cbs07-app:8000`); `compose.yaml` (alias
  `cbs07-app`).
- **Exposición:** el servicio `app` no define `ports`, de modo que 8000 no se publica
  al anfitrión. **Comprobado por el usuario en WSL (2026-12-17; salida aportada
  por él):** el puerto 8000 de `app` no está publicado y la red `cbs07-t2-net` solo
  contiene `cbs07-t2-caddy-1` y `cbs07-t2-app-1`.

### 2. HTTPS en el puerto 8443 (en lugar de 443)

- **Diferencia:** HTTPS en `8443`, publicado solo en `127.0.0.1`.
- **Justificación:** decisión de implementación (puerto sin privilegios en Docker
  rootless).
- **Efecto:** `Origin` y `Referer` incluyen `:8443` (relevante para CT-06 y para el
  registro de eventos, que los reduce a `esquema://host:puerto`) y la URL de
  `Reporting-Endpoints` también. **No afecta a SameSite (CT-08)**: este depende del
  sitio registrable, no del puerto.
- **Dónde:** `compose.yaml` (`127.0.0.1:8443:8443`); `infra/caddy/Caddyfile`;
  `config/csp.py` (`Reporting-Endpoints` con la URL absoluta de la petición).

### 3. Confianza en la CA mediante una base NSS temporal en el navegador de pruebas

- **Diferencia:** el navegador de pruebas confía en la CA pública de Caddy por una
  base de certificados NSS y un `HOME` temporales, **sin ignorar errores de
  certificado**.
- **Justificación:** decisión de implementación; evita tocar el almacén del usuario y
  mantiene la validación TLS real.
- **Dónde:** `pruebas_navegador/vista_previa.py` (`preparar_home`); salida en
  `.local/navegador-<marca>/`.

### 4. Estáticos servidos por Caddy y DEBUG configurable

- **Diferencia:** `DEBUG` se controla con `LAB_DEBUG` (por defecto `False`) y, con
  `DEBUG=False`, Caddy sirve `/static/` desde `collectstatic` (`staticfiles/`).
- **Justificación:** decisión de implementación; evita depender de `runserver` para
  los estáticos y de `DEBUG=True` para los experimentos.
- **Dónde:** `config/lab.py` (`depurar`); `config/settings.py` (`DEBUG`,
  `STATIC_ROOT`); `compose.yaml` (montaje `./staticfiles:/var/www/helpdesk-static:ro`);
  `infra/caddy/Caddyfile` (`handle_path /static/*`); `scripts/laboratorio.py`
  (`collectstatic` y `comprobar_estatico_caddy`).
- **Pendiente de verificación:** requiere recrear Caddy en WSL
  (`docker compose --env-file /dev/null up -d caddy`); el servicio de `/static/` por
  Caddy no se ha comprobado aquí. Tampoco se ha comprobado el `Content-Type` de
  `https://attacker.test:8443/m.js` (regla `@mjs` del `Caddyfile`).
- **Imagen de Caddy fijada:** `caddy:2.11.9@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7`
  (`compose.yaml`; `scripts/verificar_host.sh` usa la misma referencia). Origen:
  salida de WSL aportada por el usuario el 2026-12-17 (no verificada desde el
  contenedor): `RepoDigests` = `caddy@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7`, `caddy version` v2.11.9, `caddy
  validate` válido (solo aviso de formato). Observación: el `Id` de la imagen
  coincide con el RepoDigest, habitual con el almacén de imágenes containerd de
  Docker.
- **Pendiente:** que el usuario confirme la recreación de Caddy con la imagen fijada
  (`docker compose --env-file /dev/null up -d caddy`).

### 5. Sin HSTS

- **Diferencia:** no se define `SECURE_HSTS_SECONDS`.
- **Justificación:** decisión de implementación; con una CA local y cambios entre
  perfiles y hosts del laboratorio, HSTS dificultaría la recuperación. `check
  --deploy` advertirá `security.W004` a propósito.
- **Dónde:** `config/settings.py` (comentario tras `SECURE_REFERRER_POLICY`).

## B. Diferencias de la aplicación

### 6. El término de búsqueda también se muestra en el `value` de la caja (ESC-01)

- **Diferencia:** además del texto «Búsqueda: …», `q` se refleja en el atributo
  `value` del campo de búsqueda.
- **Justificación:** ofrece un segundo contexto de salida (atributo) para ESC-01,
  sensible a CT-02 (en `d1` las comillas no se escapan).
- **Dónde:** `tickets/templates/tickets/lista.html` (`value="{{ consulta|lab_out }}"`);
  `tickets/templatetags/lab.py`.

### 7. Extensión de perfil (FL-05, ESC-05, ESC-06)

- **Diferencia:** modelo `Perfil` con `nombre_visible` y `firma`, editable en
  `/perfil/`. ESC-06 es `nombre_visible` en el atributo `title` del listado de
  soporte.
- **Justificación:** incorpora FL-05, ESC-05 y ESC-06 al laboratorio; el segundo
  endpoint protegido por CT-06/CT-07.
- **Dónde:** `tickets/models.py`; `tickets/migrations/0002_perfil.py` y
  `0003_perfiles_existentes.py`; `tickets/views.py` (`perfil`);
  `tickets/templates/tickets/lista.html` (`title`) y `detalle.html` (nombre visible y
  firma junto a cada comentario).

### 8. Perfiles adicionales S, D1, D2, D1D2, M, L y G (T1 §8.4)

- **Diferencia:** además de A, B y C, existen los perfiles S, D1, D2, D1D2, M, L y G,
  con un valor concreto de CT02, CT03, CT05, CT06, CT07 y CT08.
- **Justificación:** diseño del T1 (§8.4), implementados como interruptores.
- **Dónde:** `config/lab.py` (`PERFILES`, `VALORES_VALIDOS`); tabla en el `README.md`
  (sección 10).

### 9. Soporte con ámbito global, creación de tickets y comentarios en tickets cerrados

- **Diferencia:** el rol Soporte ve todos los tickets (única mesa de ayuda ficticia);
  los usuarios pueden crear tickets; se permite comentar en tickets cerrados.
- **Justificación:** decisión de implementación para simplificar el modelo de datos y
  los escenarios.
- **Dónde:** `tickets/acceso.py` (`tickets_visibles`, `puede_cambiar_estado`);
  `tickets/views.py` (`crear`, `comentar`, sin comprobar el estado del ticket).

## C. Diferencias técnicas de implementación

### 10. Middleware propio para la vida máxima de la sesión

- **Diferencia:** además de la caducidad de Django por inactividad
  (`SESSION_COOKIE_AGE` = `LAB_SESSION_IDLE_SECONDS`, 900), un middleware propio
  aplica la vida máxima absoluta (`LAB_SESSION_MAX_SECONDS`, 14400), repite la
  comprobación de inactividad y detecta sesiones caducadas por inactividad
  (cookie presente con sesión inexistente; motivo `inactividad_o_invalida`). Motivos de `sesion_expirada`: `vida_maxima` (marca de autenticación con la sesión aún viva), `inactividad` (middleware con la sesión aún viva), `inactividad_o_invalida` (sesión ya inexistente en el almacén) y `sin_marcas`.
- **Justificación:** Django no ofrece una vida máxima absoluta; la actividad no debe
  reiniciarla.
- **Dónde:** `config/sesion.py` (`LimitesSesionMiddleware`); `config/settings.py`;
  `config/lab.py` (`sesion_desde_entorno`).

### 11. La CSP se construye en una subclase propia de `CSPMiddleware`

- **Diferencia:** `LabCSPMiddleware` escribe la cabecera directamente en lugar de usar
  `build_policy` de django-csp 4.0.
- **Justificación:** `build_policy` no garantiza el orden exacto de las directivas
  (las ordena con un `set` y mueve `report-uri` al final) y aquí la cadena debe ser
  exacta. Se reutiliza su mecanismo de nonce (uno por petición).
- **Dónde:** `config/csp.py`; `config/settings.py` (`MIDDLEWARE`; no hay
  `CONTENT_SECURITY_POLICY`).

### 12. CT-06 y CT-07: `csrf_exempt` externo y `csrf_protect` interno

- **Diferencia:** el decorador `aplicar_politica` envuelve la vista con `csrf_exempt`
  (para que `CsrfViewMiddleware` no la procese) y aplica `csrf_protect` a la vista
  interna solo si CT-06 o el respaldo de CT-07 lo exigen. Solo se usa en
  `POST /tickets/{id}/estado/` y `POST /perfil/`; el resto de POST conserva
  `CsrfViewMiddleware`. `/perfil/` es `csrf_exempt` a nivel de ruta para que el GET
  no se vea afectado y el POST pase por la política.
- **Justificación:** permite apagar CT-06 en ese par de endpoints sin debilitar login,
  logout, crear ticket ni comentarios. Con CT-07 activo y `Sec-Fetch-Site` ausente o no
  concluyente se aplica el respaldo CSRF.
- **Dónde:** `config/politica.py`; `tickets/views.py` (`cambiar_estado`, `perfil`).

### 13. `/csp-report/` exento de CSRF y de CT-07

- **Diferencia:** el receptor de informes no exige token, sesión ni Fetch Metadata.
- **Justificación:** el navegador envía los informes sin token ni sesión garantizada.
  Compensaciones: no escribe en la base de datos, limita tipo y tamaño (64 KB, 20
  informes) y no refleja el cuerpo.
- **Dónde:** `config/reportes.py`; `config/urls.py`; `config/sesion.py` (la ruta
  nunca redirige).

### 14. `Cache-Control: no-store` en todas las respuestas de Django

- **Diferencia:** todas las respuestas de Django llevan `Cache-Control: no-store`
  (y `X-Lab-Profile`).
- **Justificación:** decisión de implementación: no reutilizar nonces ni páginas
  autenticadas.
- **Dónde:** `config/lab.py` (`LabMiddleware`, primero en `MIDDLEWARE`).

### 15. `LAB_DB_PATH` con lista blanca

- **Diferencia:** la base solo puede ser `db.sqlite3` o
  `.local/bases/<nombre>.sqlite3` (nombre `[A-Za-z0-9_-]{1,40}`), sin rutas absolutas,
  `..` ni enlaces simbólicos. Es también la única base sobre la que opera
  `restaurar_laboratorio`.
- **Justificación:** evita que una variable de entorno dirija la restauración a una
  base arbitraria; permite la base separada de las pruebas de navegador.
- **Dónde:** `config/lab.py` (`ruta_base_datos`); `config/settings.py`
  (`LABORATORIO_SQLITE`); `tickets/laboratorio.py` (`base_autorizada`);
  `scripts/navegador.sh`.

### 16. Registro de eventos de seguridad en `logs/security.jsonl`

- **Diferencia:** una línea JSON por evento en `logs/security.jsonl` (ignorado por
  Git; 0600) y en la salida estándar; incluye la cabecera `X-Lab-Case` como `caso`.
- **Justificación:** decisión de implementación; datos sensibles (cookies, tokens,
  nonces, contraseñas, cuerpos) nunca se registran y los valores se sanean y truncan.
- **Dónde:** `config/seguridad.py`; `config/registro.py`; `config/settings.py`
  (`LOGGING`).

### 17. Perfil y cookie de sesión fijados por middleware

- **Diferencia:** el atributo `SameSite` (CT-08) se asigna en `LabMiddleware` al emitir
  la cookie, no solo con `SESSION_COOKIE_SAMESITE`; por eso, tras cambiar de perfil
  hay que reiniciar y volver a iniciar sesión.
- **Dónde:** `config/lab.py` (`samesite_para`, `LabMiddleware`).
