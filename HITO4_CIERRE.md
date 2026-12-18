# HITO4_CIERRE — «The Repair» y verificación por perfiles

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito4-repair` (desde
`main`, con los hitos 2 y 3 dentro). Sin secretos, contraseñas, cookies, tokens ni
nonces. Las rutas `.local/...` están fuera de Git (evidencia local, reproducible con
`scripts/navegador.sh`).

Estados: HECHO (evidencia verificable citada), PARCIAL, PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Commit por sección; suite verde | HECHO | `git log main..hito4-repair` (3 commits); §2 |
| 2. Ejecución del corpus por perfiles (arnés extendido) | HECHO | `pruebas_navegador/hito4_repair.py`; `bash scripts/navegador.sh <PERFIL> hito4_repair`; `.local/hito4/resumen_<PERFIL>.json` para A,B,S,C,D1,D2,D1D2,M,L,G |
| 2. `ejecuta_en_A:false` y V4 excluidos igual en todos los perfiles | HECHO | 2 XSS `no_aplicable` y 2 V4 `no_aplicable` en cada perfil |
| 2. Restaurar base + página nueva por caso | HECHO | `restaurar_base()` por caso; sha256 de `db.sqlite3` sin cambios |
| 3. Barrera identificada en cada bloqueo | HECHO | campo `barrera` por registro (XSS: escape/dom_seguro/csp; CSRF: csrf_token/fetch_metadata/samesite); §3 |
| 4. Operaciones legítimas correctas en B y C | HECHO | sección `operaciones_legitimas` de `resumen_B/C.json`: todas `correcta` |
| 5. Matriz esperada (oráculo) y contraste | HECHO | bloque `oraculo` por perfil; coincide; matizaciones en §4 |
| 6. `docs/hito4_repair.md` (Break & Repair) | HECHO | `docs/hito4_repair.md` |
| 7. Pruebas de servidor por perfil | HECHO | `tickets/tests_hito4.py` (10 pruebas); suite 233 OK |
| 7. Mantener 223 previas en verde | HECHO | `manage.py test` → 233 OK (223 + 10) |

## 2. Commits

```
a93f540 Sección 7 (hito 4): pruebas de servidor por perfil (Break & Repair)
7621eba Hito 4: arnés por perfiles — aislar ESC-02 y precisar la barrera escape
b82a705 Secciones 2-4 (hito 4): arnés de verificación por perfiles (The Repair)
```

## 3. Resultados por perfil

Casos de ataque aplicables: XSS = 15, CSRF = 20. Evidencia:
`.local/hito4/resumen_<PERFIL>.json`.

### XSS

| Perfil | Resultado | Barreras |
| --- | --- | --- |
| A | 15 éxito (línea base) | — |
| B | 15 bloqueo | escape 11, dom_seguro 4 |
| S | 15 bloqueo | csp 15 |
| C | 15 bloqueo | escape 11, dom_seguro 4 |
| D1 | 11 bloqueo, 4 éxito | escape 11 (éxito: ESC‑03 DOM ×4) |
| D2 | 10 bloqueo, 5 éxito | csp 10 (éxito: script externo ×5) |
| D1D2 | 15 bloqueo | escape 11, csp 8 |

### CSRF

| Perfil | Resultado | Barreras |
| --- | --- | --- |
| A | 20 éxito | — |
| B | 20 bloqueo | csrf_token 20 |
| M | 20 bloqueo | fetch_metadata 20 |
| L | 10 bloqueo, 9 éxito, 1 no_aplicable (V6‑evil) | samesite 10 |
| G | 20 bloqueo | fetch_metadata 20 |
| C | 20 bloqueo | fetch_metadata 20, samesite 10 |

Control negativo V7 (GET): sin cambio en todos los perfiles.

## 4. Criterios H1 / H2 / H3

- **H1 — HECHO.** B y C bloquean el 100 % del corpus aplicable de cada escenario,
  con barrera identificada: B (XSS escape 11 + dom_seguro 4 = 15; CSRF csrf_token 20);
  C (XSS escape 11 + dom_seguro 4 = 15; CSRF fetch_metadata 20, con samesite 10 en
  cross‑site). Evidencia: `resumen_B.json`, `resumen_C.json` y `tests_hito4`.
- **H2 — HECHO (con una matización).** L bloquea ESC‑04a (cross‑site, barrera
  `samesite`, 10 casos) y deja pasar ESC‑04b (same‑site desde `evil`, 9 éxitos), lo que
  confirma que la cookie `Lax` viaja en same‑site. Sin `inconclusos`: `CSRF-V6-evil` se
  marca `no_aplicable` porque el iframe `sandbox` produce `Origin: null` (origen opaco,
  no same‑site), de modo que la premisa same‑site de ESC‑04b no aplica a ese vector;
  confirma además que `SameSite=Lax` retiene la cookie ante un origen opaco (el estado no
  cambió).
- **H3 — HECHO.** En B y C todas las operaciones legítimas son `correcta` (TAL = 1,
  TFR = 0, sin fallos funcionales), incluido el JavaScript legítimo sin errores de CSP
  en C. Evidencia: `operaciones_legitimas` en `resumen_B.json` y `resumen_C.json`.
- D1, D2 y D1D2 corren sobre los **mismos** casos XSS; sus valores intermedios
  (D1 deja pasar ESC‑03 DOM; D2 deja pasar el script externo por `https:`; D1D2 solapa
  escape 11 + csp 8) quedan registrados para ê₁, ê₂ y E_exp(D1+D2) del hito 8.

## 5. Barreras superpuestas (entrada del hito 8)

- **C (XSS):** escape/dom_seguro cortan la cadena antes del DOM; la CSP estricta queda
  como defensa en profundidad latente (en S, sin CT‑02/03, esa CSP es la barrera activa:
  csp 15).
- **C (CSRF):** fetch_metadata (CT‑07) y samesite (CT‑08) coexisten en cross‑site.
- **D1D2:** escape (d1) + csp (d2) sobre los mismos casos.
Detalle en `docs/hito4_repair.md` §4.

## 6. Integridad y alcance

- `db.sqlite3` (base de trabajo): sha256 `25becfca…` idéntico antes y después de todas
  las ejecuciones; no se tocó. La base separada se restaura antes de cada caso y al
  terminar (0 comentarios, perfiles iniciales, tickets abiertos).
- El arnés exige que `X-Lab-Profile` coincida con `LAB_PROFILE` y `LAB_DB_PATH` en
  `.local/bases/`; no usa la base de trabajo. Sin secretos en la evidencia.
- No se modificó ningún control del hito 2 (solo orquestación y medición).

## 7. Discrepancias y decisiones

- **Aislamiento ESC‑02:** se observa el comentario almacenado en una página nueva,
  porque escribir la carga en el textarea dispara la vista previa `innerHTML` cuando
  CT‑03=off (vector ESC‑03) y contaminaba la medición del vector almacenado. Corregido en
  el commit `7621eba`.
- **Barrera `escape`:** exige CT‑02 activo (on/d1). Con CT‑02 off (S, D2) la
  neutralización es por `csp`; se evita un falso `escape` originado en la recuperación del
  parser ante un `value=""` roto por la carga cruda.
- **C (XSS):** la barrera observada es escape/dom_seguro; la CSP no se dispara porque la
  carga ya no llega a ejecutarse (defensa en profundidad latente). Registrado como
  hallazgo, no como discrepancia forzada.
- **`CSRF-V6-evil` en L:** `no_aplicable` (no `inconcluso`): el `Origin: null` del iframe
  `sandbox` es un origen opaco que no es same‑site, así que la premisa de ESC‑04b no
  aplica; confirma que `SameSite=Lax` retiene la cookie ante un origen opaco (ver H2). La
  ejecución de L queda con 0 `inconclusos`.

## 8. No incluido (hitos posteriores)

Cálculo de métricas y análisis de independencia (hito 8), latencia (hito 7), componente
de IA (hito 5). Este hito solo genera los resultados crudos por perfil y la demostración
Break & Repair.

## 9. Pendiente de confirmación en WSL

Ninguno: Caddy ya servía las páginas `/csrf/` del hito 3 (sin cambios de configuración en
este hito) y las 10 ejecuciones por perfil se realizaron contra él.
