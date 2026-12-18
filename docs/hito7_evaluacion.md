# Hito 7 — Evaluación definitiva y latencia

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Corrida definitiva del protocolo
congelado (`experiments/protocolo.json`) sobre los 10 perfiles, con la medición de latencia.
No se calculan métricas finales aquí (eso es el hito 8); este hito produce los **datos crudos
definitivos** y la latencia.

Corrida: `bash scripts/experimento.sh` (marca `20261218-140224`), seguridad a 1 repetición
(determinista), IA desde la evidencia versionada del hito 5 (Ollama detenido), latencia N=20
en A/B/C. 0 fallos, ~918 s. `db.sqlite3` con el mismo sha256 antes y después; base separada
limpia al terminar; sin lanzadores activos.

## 1. Resultados de seguridad por perfil (definitivos)

Casos de ataque aplicables: XSS 15, CSRF 20 (A/B/C ejecutan ambos = 35). Exclusiones iguales
en todos los perfiles: `ejecuta_en_A:false` (2) y V4. `evaluados = bloqueados + exitosos +
inconclusos`.

| Perfil | Evaluados | Bloqueados | Exitosos | Inconclusos | No aplicables | Barreras | Legítimas (B/C) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 35 | 0 | 35 | 0 | 4 | — | (contraste) |
| B | 35 | 35 | 0 | 0 | 4 | escape 11, dom_seguro 4, csrf_token 20 | 6 correctas |
| S | 15 | 15 | 0 | 0 | 2 | csp 15 | — |
| C | 35 | 35 | 0 | 0 | 4 | escape 11, dom_seguro 4, fetch_metadata 20, samesite 10 | 7 correctas |
| D1 | 15 | 11 | 4 | 0 | 2 | escape 11 (éxito: ESC‑03 DOM ×4) | — |
| D2 | 15 | 10 | 5 | 0 | 2 | csp 10 (éxito: script externo ×5) | — |
| D1D2 | 15 | 15 | 0 | 0 | 2 | escape 11, csp 8 | — |
| M | 20 | 20 | 0 | 0 | 2 | fetch_metadata 20 | — |
| L | 19 | 10 | 9 | 0 | 3 | samesite 10 (ESC‑04b same‑site tiene éxito) | — |
| G | 20 | 20 | 0 | 0 | 2 | fetch_metadata 20 | — |

Sin inconclusos ni regresiones en ningún perfil. Operaciones legítimas en B y C: todas
`correcta` (0 rechazos, 0 fallos funcionales).

## 2. Coincidencia con el protocolo congelado y con el hito 4

La corrida definitiva se contrastó **caso por caso** con la evidencia versionada del hito 4
(`experiments/evidencia_perfiles/`) mediante la firma por perfil (hash de caso, resultado,
barrera): **las 10 firmas coinciden** (0 diferencias). La seguridad es determinista y se
reprodujo exactamente bajo el protocolo congelado.

| Perfil | A | B | S | C | D1 | D2 | D1D2 | M | L | G |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Firma coincide | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## 3. Latencia (H5)

N=20 por operación y perfil, calentamiento W=3, medido en el cliente a través de Caddy
(`https://helpdesk.test:8443`, TLS verificado). p50 / p95 en ms:

| Operación | A (p50/p95) | B (p50/p95) | C (p50/p95) | C vs A (p95) |
| --- | --- | --- | --- | --- |
| búsqueda | 13.6 / 15.6 | 12.8 / 13.8 | 19.8 / 20.7 | +5.09 ms (+32.7 %) |
| detalle | 15.2 / 16.0 | 15.1 / 16.3 | 20.4 / 24.0 | +8.01 ms (+50.0 %) |
| comentario | 60.5 / 71.4 | 60.2 / 67.8 | 67.5 / 76.0 | +4.60 ms (+6.5 %) |
| cambio de estado | 60.5 / 67.5 | 59.9 / 64.1 | 60.0 / 64.1 | −3.44 ms (−5.1 %) |
| editar perfil | 60.0 / 64.2 | 60.0 / 64.4 | 60.0 / 64.0 | −0.20 ms (−0.3 %) |

**Criterio H5 — se cumple.** La sobrecarga de C frente a A en p95 es **< 50 ms en todas las
operaciones** (máximo +8.01 ms), sin errores por efecto de los controles. Los porcentajes
grandes corresponden a las operaciones más baratas (p. ej. detalle +50 % son solo +8 ms sobre
~16 ms) y **dos operaciones dan sobrecarga negativa** (cambio de estado y editar perfil): el
ruido de medición domina sobre la diferencia, es decir, **la sobrecarga de los controles es
despreciable** frente a la variación de medición. La CSP estricta, el escape, la verificación
CSRF/Fetch Metadata y SameSite no imponen un coste perceptible en p95.

## 4. Datos definitivos para el hito 8

- **Fuente de seguridad:** `experiments/evidencia_perfiles/consolidado.json` (por perfil y
  escenario: evaluados, bloqueados, exitosos, inconclusos, no_aplicables, barreras, y
  operaciones legítimas en B/C). Regenerado con `consolidar.py`; idéntico a la evidencia del
  hito 4 (la corrida definitiva lo confirma).
- **Latencia:** `experiments/evidencia_perfiles/latencia.json` (p50/p95 por operación y
  perfil, y la sobrecarga C vs A en p95).
- **IA (hito 5):** `experiments/evidencia_ia/` (ya versionado).

Las capturas e insumos pesados quedan fuera de Git (en `.local/`).
