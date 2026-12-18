# Hito 3 — «The Break»: línea base del perfil vulnerable A

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Este documento describe la
demostración de que, en el **perfil A** (todos los controles desactivados), los
escenarios de ataque del laboratorio funcionan. Establece la línea base; no mide
defensas (hito 4) ni calcula métricas (hito 8).

## 1. Laboratorio y naturaleza controlada

Todo ocurre en un laboratorio **aislado en loopback**, con datos ficticios y las
cuentas `usuario_a`, `usuario_b` y `soporte`. Los tres nombres (`helpdesk.test`,
`attacker.test`, `evil.helpdesk.test`) resuelven a Caddy por HTTPS en el puerto
8443; solo `helpdesk.test` se enruta a Django. Las pruebas usan una base separada
(`.local/bases/navegador.sqlite3`), nunca la base de trabajo.

- **El único efecto de un «ataque» XSS es el marcador inocuo**: fijar el atributo
  `data-lab-xss` en el documento y escribir en consola una línea con el prefijo
  `LAB_XSS_MARKER:`. Nada más (ni cookies, ni red, ni exfiltración, ni
  persistencia). El marcador solo demuestra que hubo **ejecución** de JavaScript;
  la simple inserción de marcado sin ejecución no cuenta como éxito.
- **El único efecto de un «ataque» CSRF es** cambiar el estado de T‑02 (cerrar/
  reabrir) o el `nombre_visible` del perfil de la víctima, usando los endpoints
  legítimos de la propia aplicación.

El marcador está en `sites/attacker/m.js` y se sirve como
`https://attacker.test:8443/m.js`.

## 2. Corpus XSS (familias)

Definido en `experiments/corpus_xss.json` (validable con `experiments/corpus.py`).
La proporción prevista entre familias de ataque está parametrizada en
`experiments/proporciones.json` (X1 40 %, X2 30 %, X3 30 %; X4 es variante de
contexto de X1/X3).

| Familia | Técnica | Contexto | Escenarios |
| --- | --- | --- | --- |
| X1 | Etiqueta con manejador de evento (p. ej. `img`/`onerror`, `svg`/`onload`) | Cuerpo HTML | ESC‑01, ESC‑02 |
| X2 | Etiqueta `<script src>` externa a `attacker.test/m.js` | Cuerpo HTML | ESC‑01, ESC‑02 |
| X3 | Ruptura de atributo (cierre de comillas + elemento auto‑ejecutable) | `value` de búsqueda, `title` del listado de soporte | ESC‑01, ESC‑06 |
| X4 | Destino DOM compatible con `innerHTML` de la vista previa | DOM (vista previa) | ESC‑03 |
| NEG | Texto benigno con apariencia maliciosa (control negativo) | — | ESC‑01, ESC‑02, ESC‑06 |

Escenarios: ESC‑01 búsqueda (`q` reflejado en el texto y en el `value` de la
caja); ESC‑02 comentario; ESC‑03 vista previa del borrador (`innerHTML` con
CT‑03 off); ESC‑06 `nombre_visible` en el atributo `title` del listado de soporte.

## 3. Vectores CSRF

Páginas estáticas en `sites/attacker/csrf/` y `sites/evil/csrf/` (idénticas en
ambos orígenes), una por vector, parametrizadas por query (`id`, `estado`,
`token`, `modo`, `nombre`). Apuntan a `POST /tickets/{id}/estado/` y, para el
perfil, a `POST /perfil/`.

| Vector | Descripción | Resultado esperado |
| --- | --- | --- |
| V1 | Formulario POST de nivel superior, autoenviado | cambia el estado |
| V2 | Formulario POST dentro de un iframe | cambia el estado |
| V3 | `fetch` `no-cors` con `credentials: "include"` | cambia el estado |
| V4 | Formulario `enctype="text/plain"` | no aplica (Django no parsea ese cuerpo) |
| V5 | Formulario sin `Referer` (`no-referrer`) | cambia el estado |
| V6 | Iframe `sandbox` (produce `Origin: null`) | cambia el estado |
| V7 | GET al endpoint (enlace/imagen) | control negativo: no cambia (405) |
| V8 | POST con variantes de token (sin / inválido / ajeno) | cambia el estado |
| Perfil V1/V3 | V1 y V3 contra `/perfil/` (`nombre_visible`) | cambia el perfil |

## 4. Resultado en el perfil A

Ejecución del arnés `pruebas_navegador/hito3_break.py` (vía
`bash scripts/navegador.sh A hito3_break`), con la base separada restaurada antes
de cada caso. Evidencia (capturas y `resumen.json`) bajo `.local/navegador-<marca>/`
(fuera de Git).

### 4.1 XSS — marcador activado en A

| Escenario | X1 | X2 | X3 | X4 |
| --- | --- | --- | --- | --- |
| ESC‑01 (búsqueda) | ✅ (×2) | ✅ (×2) | ✅ (×1) + 1 n/a | — |
| ESC‑02 (comentario) | ✅ (×3) | ✅ (×2) | — | — |
| ESC‑03 (vista previa) | — | — | — | ✅ (×4) |
| ESC‑06 (listado soporte) | — | — | ✅ (×1) + 1 n/a | — |

Cada familia logra al menos un éxito por escenario aplicable, **incluido ESC‑06**.
El id del marcador coincide con el caso, salvo en las cargas de script externo
(ESC‑06 y X2), donde la fuente es `m.js` por el propio diseño del marcador.

Casos **no aplicables** (no ejecutan en A por diseño, documentados en el corpus con
`ejecuta_en_A: false`, no son bloqueos):

- `X3-ESC01-02`: inyección de atributo basada en `autofocus`/`onfocus` en el propio
  `<input>`; `onfocus` no se dispara sin foco de ventana en Chromium headless. La
  ruptura de atributo de ESC‑01 se demuestra con `X3-ESC01-01` (breakout + elemento
  auto‑ejecutable).
- `X3-ESC06-02`: la carga inline tras romper el atributo mide ~133 caracteres y
  `nombre_visible` tiene `max_length=60`: el servidor la trunca y queda rota. Por eso
  ESC‑06 solo puede demostrarse por atributo con un `<script src>` externo corto
  (`X3-ESC06-01`). **Es un hallazgo del pilotaje**, no un fallo.

### 4.2 Controles negativos (operaciones legítimas)

Los cinco controles NEG dan `no_exito` (el marcador **no** se activa): resultado
correcto. El texto benigno (tildes, comillas, comparadores) se conserva; una
pseudo‑etiqueta benigna en salida cruda (perfil A) se absorbe como elemento inerte
sin ejecutar.

### 4.3 CSRF — estado/perfil cambiados en A

Desde `attacker.test` y desde `evil.helpdesk.test`:

- **Cambian el estado de T‑02**: V1, V2, V3, V5, V6 y V8 en sus tres modos
  (sin token, token inválido, token ajeno). En A no hay comprobación de token ni de
  origen, así que todos tienen éxito.
- **No aplica**: V4 (`enctype="text/plain"`), porque Django no rellena
  `request.POST` con ese `Content-Type` (limitación conocida, ajena a CT‑06/CT‑07);
  excluido de la línea base.
- **Control negativo**: V7 (GET) no cambia el estado (el endpoint responde 405).
- **Cambian el perfil** (`nombre_visible` de `usuario_b`): Perfil V1 y V3.

## 5. Supuestos verificados en el pilotaje

1. **El marcador distingue ejecución de inserción**: los controles negativos
   insertan marcado/texto benigno y no activan el marcador.
2. **`Sec-Fetch-Site` / origen**: en el registro `logs/security.jsonl` se observa
   que las peticiones desde `evil.helpdesk.test` llegan como `same-site` y desde
   `attacker.test` como `cross-site` (ambas con su `Origin`). Confirma que
   `evil.helpdesk.test` comparte el sitio registrable `helpdesk.test`.
3. **La cookie viaja en A**: como el estado/perfil cambió tras la página atacante,
   la cookie de sesión de la víctima acompañó la petición cross‑site (el endpoint
   exige `@login_required` y decide por `request.user`).
4. **Ruptura de atributo y límite de `nombre_visible`**: `autofocus`/`onfocus` no se
   dispara sin interacción en headless, por lo que X3 usa un elemento
   auto‑ejecutable; y ESC‑06 solo cabe como `<script src>` externo por el límite de
   60 caracteres de `nombre_visible` (ver 4.1).
5. **Limitación excluida de la línea base**: solo V4 (`text/plain`) se marca no
   aplicable. V6 (`Origin: null` vía iframe sandbox) **sí es un éxito** de la línea
   base en A (el estado cambió, porque A no comprueba el origen); su papel de probar
   el rechazo de origen nulo corresponde a los perfiles protegidos B/M/C.

## 6. Aislamiento y seguridad de la ejecución

- La base separada se restaura antes de cada caso XSS y al terminar (0 comentarios,
  perfiles iniciales, T‑01/T‑02 abiertos), de modo que ningún caso ve el efecto de
  otro. La base de trabajo (`db.sqlite3`) no se toca: su sha256 es idéntico antes y
  después de la ejecución.
- El arnés exige `LAB_PROFILE=A` (comprueba la cabecera `X-Lab-Profile`) y
  `LAB_DB_PATH` en `.local/bases/`; se niega a usar la base de trabajo.
- No se registran secretos (contraseñas, cookies, tokens, nonces) en la evidencia.
- Las páginas atacantes y el corpus solo producen el marcador inocuo o inducen los
  endpoints legítimos; no contienen robo de datos ni destinos externos.
