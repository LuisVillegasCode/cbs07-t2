# Hito 4 — «The Repair» y verificación por perfiles

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Este hito ejecuta el mismo
corpus y los mismos vectores del hito 3 contra los perfiles protegidos (B, C) y
las variantes (S, D1, D2, D1D2, M, L, G), demostrando que los ataques quedan
**bloqueados con una barrera identificada** mientras las operaciones legítimas se
conservan. No se reescribe ningún control del hito 2.

Todo en el laboratorio aislado en loopback, con el marcador inocuo y los endpoints
legítimos. El arnés (`pruebas_navegador/hito4_repair.py`) se ejecuta por perfil con
`bash scripts/navegador.sh <PERFIL> hito4_repair`, sobre la base separada restaurada
antes de cada caso. Evidencia por perfil en `.local/hito4/resumen_<PERFIL>.json`
(fuera de Git). La base de trabajo (`db.sqlite3`) no se toca: su sha256 es idéntico
antes y después (`25becfca…`).

Casos excluidos de forma consistente en **todos** los perfiles: los del corpus con
`ejecuta_en_A: false` (variantes que no ejecutan sin interacción o que exceden
`nombre_visible` máx. 60) y V4 (`enctype="text/plain"`, que Django no parsea). Así la
comparación entre perfiles es justa.

## 1. Break & Repair (escenarios representativos)

| Escenario | A (Break) | B / C (Repair) | Barrera |
| --- | --- | --- | --- |
| ESC‑06 (XSS en `title` del listado de soporte) | Marcador activado (JS ejecutado) | Bloqueado | `escape` (CT‑02) en B y C |
| ESC‑03 (XSS en la vista previa del borrador) | Marcador activado vía `innerHTML` | Bloqueado | `dom_seguro` (CT‑03 usa `textContent`) |
| ESC‑04b (CSRF desde `evil.helpdesk.test`, same‑site) | Estado de T‑02 cambiado | Bloqueado | `csrf_token` (B) / `fetch_metadata` (C) |
| ESC‑01 (XSS en la búsqueda) | Marcador activado | Bloqueado | `escape` (CT‑02) |

En **S** el mismo corpus XSS se bloquea por `csp` (CSP estricta), sin depender del
escape. En **C**, el `escape`/`dom_seguro` actúa primero y la CSP queda como capa de
defensa en profundidad (ver §4).

## 2. Resultados por perfil

Casos de ataque aplicables por familia: XSS = 15 (17 de ataque − 2 `ejecuta_en_A:false`);
CSRF = 20 (vectores de ticket y perfil; V4 excluido, V7 es control negativo). «bloqueo»
siempre con barrera identificada.

### 2.1 XSS

| Perfil | Resultado | Barreras | Éxitos residuales |
| --- | --- | --- | --- |
| A | 15 éxito | — | todos (línea base) |
| B | 15 bloqueo | `escape` 11, `dom_seguro` 4 | — |
| S | 15 bloqueo | `csp` 15 | — |
| C | 15 bloqueo | `escape` 11, `dom_seguro` 4 | — |
| D1 (escape sin comillas) | 11 bloqueo, 4 éxito | `escape` 11 | ESC‑03 (X4, ×4): la vista previa `innerHTML` sigue siendo vulnerable (CT‑03 off) |
| D2 (CSP `script-src 'self' https:`) | 10 bloqueo, 5 éxito | `csp` 10 | script externo: X2 (×4) y ESC‑06 por `<script src>` (×1) — la CSP débil permite `https:` |
| D1D2 | 15 bloqueo | `escape` 11, `csp` 8 | — |

### 2.2 CSRF

| Perfil | Resultado | Barreras | Notas |
| --- | --- | --- | --- |
| A | 20 éxito | — | línea base |
| B | 20 bloqueo | `csrf_token` 20 | token ausente/ inválido/ ajeno rechazado |
| M (Fetch Metadata) | 20 bloqueo | `fetch_metadata` 20 | cross‑site y same‑site rechazados |
| L (SameSite=Lax) | 10 bloqueo, 9 éxito, 1 no_aplicable (V6‑evil) | `samesite` 10 | **H2**: ESC‑04a (cross‑site) bloqueado; ESC‑04b (same‑site, `evil`) tiene éxito |
| G | 20 bloqueo | `fetch_metadata` 20 | — |
| C | 20 bloqueo | `fetch_metadata` 20, `samesite` 10 | barreras superpuestas en cross‑site |

Control negativo V7 (GET): no cambia el estado en ningún perfil.

**H2 (perfil L):** la cookie `__Host-helpdesk` con `SameSite=Lax` se retiene en las
peticiones cross‑site desde `attacker.test` (ESC‑04a → bloqueo `samesite`: la petición
llega anónima, sin eventos de rechazo CSRF), pero sí viaja desde el subdominio
same‑site `evil.helpdesk.test` (ESC‑04b → éxito: el estado/perfil cambió, lo que prueba
que la cookie acompañó la petición). No es un fallo del experimento: es la propiedad de
`SameSite=Lax` que el hito 8 recoge como H2.

El caso **`CSRF-V6-evil`** en L se marca **`no_aplicable`** (la ejecución de L queda con
0 `inconclusos`): V6 usa un iframe `sandbox` que produce `Origin: null`, un origen opaco
que no es same‑site, así que la premisa de ESC‑04b (same‑site envía la cookie) no aplica a
ese vector. La cookie `Lax` no viaja ni siquiera desde `evil` y el estado no cambia (sin
eventos de rechazo), lo que además **confirma que `SameSite=Lax` retiene la cookie ante un
origen opaco**. Es un hallazgo (el `sandbox` neutraliza la ventaja same‑site), no un
bloqueo de control ni un resultado ambiguo.

## 3. Operaciones legítimas en B y C

Ejecutadas por los flujos legítimos de `helpdesk.test` con texto benigno de apariencia
de marcado (tildes, comillas, `<`, `>`, un fragmento con pinta de etiqueta, sin
manejadores). Todas `correcta` (ninguna `rechazo_de_seguridad` ni `fallo_funcional`):

| Operación | B | C |
| --- | --- | --- |
| Búsqueda (texto conservado literal) | correcta | correcta |
| Comentario (guardado y mostrado como texto) | correcta | correcta |
| Vista previa (literal, sin publicar) | correcta | correcta |
| Cerrar ticket propio | correcta | correcta |
| Reabrir como soporte | correcta | correcta |
| Editar perfil propio | correcta | correcta |
| JavaScript legítimo sin errores de CSP | — | correcta |

Esto sostiene **H3**: en B y C, TAL = 1 y TFR = 0 (sin fallos funcionales).

## 4. Barreras superpuestas (entrada para el hito 8)

Donde más de un control bloquea el mismo caso, el análisis de independencia del hito 8
lo necesita. Observaciones de esta ejecución:

- **C, XSS:** CT‑02 (`escape`) y CT‑03 (`dom_seguro`) neutralizan la carga **antes** de
  que llegue al DOM; la CSP estricta (CT‑05) nunca llega a dispararse porque no hay nada
  que ejecutar. Es una superposición de tipo «la primera barrera corta la cadena»: la
  CSP es defensa en profundidad latente, no una segunda barrera observada. En **S**
  (sin CT‑02/03) esa misma CSP sí es la barrera activa (15 `csp`).
- **C, CSRF:** en las peticiones cross‑site coexisten `fetch_metadata` (CT‑07, 403 con
  evento) y `samesite` (CT‑08, cookie retenida). Son dos barreras independientes sobre el
  mismo caso.
- **D1D2, XSS:** `escape` (CT‑02=d1) y `csp` (CT‑05=d2) se solapan (11 + 8 sobre 15
  casos); es la combinación que permite estimar E_exp(D1+D2) frente a D1D2 real.
- **D1, D2:** aislados, dan los valores intermedios: D1 deja pasar ESC‑03 (DOM), D2 deja
  pasar el script externo por `https:`.

## 5. Contraste con el oráculo

El resultado real coincide con la matriz esperada del encargo en todos los perfiles. La
única matización registrada como hallazgo (no como discrepancia forzada) es que en C la
barrera XSS observada es `escape`/`dom_seguro` y la CSP queda latente (§4), y el caso
`CSRF-V6-evil` en L, marcado `no_aplicable` por el `Origin: null` del `sandbox` (§2.2).
