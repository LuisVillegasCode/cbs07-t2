# HITO3_CIERRE — «The Break» (línea base del perfil A)

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito3-break` (desde
`main`, con el hito 2 fusionado). Sin secretos, contraseñas, cookies, tokens ni
nonces. Las rutas `.local/...` están fuera de Git (evidencia local reproducible
con `scripts/navegador.sh`).

Estados: HECHO (evidencia verificable citada), PARCIAL, PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Rama `hito3-break` desde `main`; commit por sección | HECHO | `git log main..hito3-break` (5 commits); sección 4 |
| 2. Páginas atacantes (V1–V8, perfil V1/V3) en `attacker.test` y `evil.helpdesk.test` | HECHO | `sites/attacker/csrf/` y `sites/evil/csrf/` (13 archivos por host, idénticos); `tests_hito3.PaginasCsrfTests` |
| 2. Caddy sigue sin enrutar los hosts atacantes a Django | HECHO | `infra/caddy/Caddyfile` (bloques `attacker`/`evil` con `file_server`, sin `reverse_proxy`); `resumen.json`: `attacker.test/salud/` y `/login/` → 404 sin `X-Lab-Profile` |
| 3. Corpus XSS versionado por familias; solo marcador inocuo | HECHO | `experiments/corpus_xss.json` (22 casos: X1 5, X2 4, X3 4, X4 4, NEG 5); `experiments/corpus.py` (validador); `tests_hito3.CorpusTests` |
| 3. Proporción X1/X2/X3 parametrizable | HECHO | `experiments/proporciones.json` (40/30/30); `experiments/README_corpus.md` |
| 3. Controles negativos (texto benigno que no ejecuta) | HECHO | casos `NEG-*`; `resumen.json`: los 5 dan `no_exito` (marcador no activado) |
| 4. Arnés Playwright (perfil A) con registro PR‑xx | HECHO | `pruebas_navegador/hito3_break.py`; `.local/navegador-<marca>/resumen.json` |
| 4. `X-Lab-Case` en las peticiones del arnés | HECHO (con límite) | `set_extra_http_headers`; limitación documentada para POST cross‑site (ver `resumen.json["limitacion_x_lab_case"]`) |
| 5. Pilotaje: 5 supuestos verificados | HECHO | `resumen.json["supuestos"]`; `docs/hito3_break.md` §5 |
| 6. Pruebas automatizadas (corpus, páginas, línea base en A) | HECHO | `tickets/tests_hito3.py` (18 pruebas); suite completa 223 OK |
| 6. Mantener verdes las 205 pruebas previas | HECHO | `manage.py test` → 223 OK (205 + 18) |
| 7. `docs/hito3_break.md` y `HITO3_CIERRE.md` | HECHO | este archivo y `docs/hito3_break.md` |
| 7. Evidencia del arnés en `.local/` (fuera de Git) | HECHO | `.local/navegador-20261218-013115/` |

## 2. Resultado de la suite

- `.venv/bin/python manage.py check` → sin incidencias.
- `.venv/bin/python manage.py test` → `Ran 223 tests ... OK` (205 previas + 18 del
  hito 3). Módulo nuevo: `tickets/tests_hito3.py`.

## 3. Línea base del perfil A (arnés)

Ejecución `bash scripts/navegador.sh A hito3_break`; base separada
`.local/bases/navegador.sqlite3`, restaurada antes de cada caso y al terminar.
Totales del `resumen.json`: 37 `exito`, 5 `no_exito` (los controles negativos,
resultado correcto), 4 `no_aplicable`; `alerta_linea_base: false`.

### XSS (marcador activado)

| Escenario | X1 | X2 | X3 | X4 |
| --- | --- | --- | --- | --- |
| ESC‑01 | ✅×2 | ✅×2 | ✅×1 (+1 n/a) | — |
| ESC‑02 | ✅×3 | ✅×2 | — | — |
| ESC‑03 | — | — | — | ✅×4 |
| ESC‑06 | — | — | ✅×1 (+1 n/a) | — |

Cada familia logra ≥1 éxito por escenario aplicable, incluido ESC‑06. El id del
marcador coincide con el caso (fuente `m.js` en los casos de script externo).

No aplicables (documentados en el corpus con `ejecuta_en_A: false`): `X3-ESC01-02`
(autofocus/onfocus no dispara en headless) y `X3-ESC06-02` (carga inline > 60,
truncada por `nombre_visible`). V4 (`text/plain`) también no aplicable.

### CSRF (estado/perfil cambiados)

- Estado de T‑02: V1, V2, V3, V5, V6 y V8 (sin token, token inválido, token ajeno),
  desde `attacker.test` y `evil.helpdesk.test` → éxito.
- Perfil (`nombre_visible` de `usuario_b`): Perfil V1 y V3 → éxito.
- Control negativo V7 (GET) → sin cambio (405). V4 → no aplicable.

## 4. Supuestos del pilotaje

1. El marcador distingue ejecución de inserción (los NEG no lo activan).
2. `Sec-Fetch-Site`: en `logs/security.jsonl`, `evil.helpdesk.test` → `same-site`,
   `attacker.test` → `cross-site` (confirmado por caso).
3. La cookie de la víctima viaja en A (el estado/perfil cambió en los casos CSRF).
4. `autofocus`/`onfocus` no dispara en Chromium headless → X3 usa elemento
   auto‑ejecutable; ESC‑06 requiere `<script src>` externo por `nombre_visible`
   `max_length=60`.
5. Limitación excluida de la línea base: solo V4 (`text/plain`), porque Django no
   parsea ese cuerpo. V6 (`Origin: null` vía iframe sandbox) **sí es un éxito** de la
   línea base en A (el estado cambió, ya que A no comprueba el origen); su papel de
   probar el rechazo de origen nulo aplica a los perfiles protegidos B/M/C.

## 5. Integridad y aislamiento

- `db.sqlite3` (base de trabajo): sha256 `25becfca…` idéntico antes y después del
  arnés; no se tocó.
- Base separada al terminar: 0 comentarios, perfiles iniciales (`Usuario A/B`,
  `Soporte`), T‑01/T‑02 abiertos.
- El arnés exige `LAB_PROFILE=A` y `LAB_DB_PATH` en `.local/bases/`; no usa la base
  de trabajo. Sin secretos en la evidencia.

## 6. Commits

```
996f4fc Secciones 4 y 5 (hito 3): arnés XSS con aislamiento y espera del marcador
32526d2 Secciones 4 y 5 (hito 3): arnés Playwright del perfil A y pilotaje
a87a76f Sección 6 (hito 3): pruebas del corpus, páginas atacantes y línea base
dd80653 Sección 3 (hito 3): corpus XSS de cargas con marcador inocuo
0950287 Sección 2 (hito 3): páginas atacantes CSRF del laboratorio
```
(Este documento y `docs/hito3_break.md` se confirman en un commit final de cierre.)

## 7. Decisiones y desviaciones

- **El arnés se ejecutó** (Caddy ya recreado por el usuario con las páginas `/csrf/`);
  la primera corrida reveló problemas XSS (contaminación de estado, ESC‑06 sin
  ejecutar, timeouts, criterio de controles negativos) que se corrigieron: ahora el
  arnés restaura la base y abre una página nueva antes de cada caso, espera el
  marcador y verifica su fuente, y los controles negativos se miden como `no_exito`
  (correcto).
- **ESC‑06 por `<script src>` externo**: por `nombre_visible max_length=60`, la carga
  inline no cabe; se demuestra con script externo (marcador fuente `m.js`). La prueba
  `tests_hito3` acepta `m.js` por contenido, no solo en la familia X2.
- **V4 y V6**: V4 es la única no aplicable (por `text/plain`); V6 (`Origin: null`) es
  un éxito de la línea base en A, porque A no comprueba el origen (su valor como prueba
  de rechazo de origen nulo es para B/M/C).
- `Abrir_entorno.txt` tiene un cambio local del usuario no relacionado con el hito,
  que no se incluyó en los commits.

## 8. Pendiente de confirmación en WSL

- La recreación de Caddy para servir `/csrf/*` ya la realizó el usuario (el arnés se
  ejecutó contra esas páginas). No hubo cambios en el `Caddyfile`, así que no queda
  pendiente ninguna acción de WSL para este hito.

## 9. No incluido (hitos posteriores)

Medición de defensas (hito 4), métricas y análisis de independencia (hito 8),
componente de IA, y perfiles distintos de A. Este hito solo establece la línea base
en A.
