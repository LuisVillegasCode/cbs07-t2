# Hito 6 — Protocolo experimental congelado y automatización

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Este hito consolida los arneses de
los hitos 3‑5 en un **protocolo único, reproducible y congelado**, para que la ejecución
definitiva (hito 7) corra bajo condiciones fijas y el hito 8 calcule las métricas sin
ambigüedad. No añade controles ni ataques.

## 1. Fuente de verdad: `experiments/protocolo.json`

Fija y documenta todo el experimento; el orquestador lo lee y no se decide nada fuera de él.
Campos congelados:

- **Corpus XSS:** `experiments/corpus_xss.json` (22 casos), con su sha256
  (`7405d615…580e5`). La proporción X1/X2/X3 se refiere a `experiments/proporciones.json`
  (no se duplica).
- **Vectores CSRF:** ticket V1, V2, V3, V4, V5, V6, V8 (modos sin‑token / token‑invalido /
  token‑ajeno) y perfil `perfil_v1`/`perfil_v3`; V7 es el control negativo (GET). Orígenes
  `attacker` (ESC‑04a) y `evil` (ESC‑04b).
- **Perfiles:** XSS = A, B, S, C, D1, D2, D1D2; CSRF = A, B, M, L, G, C; legítimas = B, C
  (A como contraste). Unión = los 10. Cada perfil con el control que aísla (S = CSP strict,
  D1 = CT‑02 d1, D2 = CT‑05 d2, M = CT‑07, L = CT‑08 lax, G = CT‑06+CT‑07, …).
- **Repeticiones:** seguridad 1 (resultados deterministas; el hito 7 puede subirla), IA 3,
  latencia W=3 / N=20 (pilotaje N=5) sobre A, B, C.
- **Orden:** perfiles A, B, S, C, D1, D2, D1D2, M, L, G; dentro de cada uno XSS → CSRF →
  operaciones legítimas.
- **Ventana de observación y esperas (ms):** marcador XSS 5000; margen consola/`csp_report`
  600; control negativo 500; `networkidle` CSRF 4000; espera tras carga CSRF 600; V7 800;
  espera del lanzador 180×0,5 s. La ventana por caso es [inicio, fin] sobre `security.jsonl`.
- **Criterios:** `exito`, `bloqueo`, `no_aplicable`, `inconcluso` (y `no_exito` solo para
  controles negativos); para legítimas `correcta`, `rechazo_de_seguridad`, `fallo_funcional`.
- **Exclusiones (iguales en todos los perfiles):** casos del corpus con `ejecuta_en_A:false`
  (X3‑ESC01‑02, X3‑ESC06‑02) y el vector V4 (`text/plain`).
- **Modo de navegador:** headless, fijo.
- **Versiones ancladas:** Python 3.13.18, Django 5.2.20, Playwright 1.66.0, Chromium
  chromium‑1259, modelo Ollama `qwen2.5:3b` (`LAB_LLM_MODEL`).
- **`congelado_utc`** y un array **`cambios`** (vacío) donde se registra, con fecha y motivo,
  cualquier cambio posterior.

## 2. Ejecución con un solo comando

Dentro del contenedor Personal, con Caddy activo:

```
bash scripts/experimento.sh            # corrida completa (10 perfiles)
bash scripts/experimento.sh --piloto   # pilotaje reducido A, B, C + latencia N pequeño
```

Variables opcionales: `PERFILES="A B C"`, `REPETICIONES=N`, `LATENCIA_N`, `LATENCIA_W`.

Etapas: (1) seguridad por perfil reutilizando `navegador.sh <P> hito4_repair` (restaura la
base por caso); (2) consolidación (`consolidar.py`); (3) IA — si Ollama responde en
`localhost:11434` ejecuta `analizar.py`, y si no, usa la evidencia versionada del hito 5
(`experiments/evidencia_ia`, marca `amb_20261218`) sin fallar; (4) latencia (`latencia.sh`
para A, B, C); (5) limpieza de la base separada y comprobación del sha256 de `db.sqlite3`.

La medición de latencia (`experiments/latencia.py`) usa urllib a través de Caddy con
verificación TLS activa y la CA del laboratorio, login real y token CSRF; mide el tiempo
cliente de búsqueda, detalle, comentario, cambio de estado y edición de perfil.

## 3. Datos de salida

- **Por corrida:** `.local/experimento/<marca>/` (log, resúmenes por perfil, consolidado).
- **Ubicación fija del consolidado:** `.local/experimento/consolidado.json`.
- **Latencia:** `.local/latencia/`.
- **Versionado (sin secretos):** `experiments/evidencia_perfiles/consolidado.json` (generado
  de los `resumen_hito4_*.json` versionados) y los `resumen_hito3_A.json` / `resumen_hito4_*.json`.
  Las capturas e insumos pesados quedan fuera de Git.

### Esquema del consolidado (para el hito 8)

Por perfil (`perfiles.<P>`): `controles`; `escenarios.<ESC>` con `evaluados`, `bloqueados`,
`exitosos`, `inconclusos`, `no_aplicables`, `controles_negativos_ok`, `regresiones`; `total`,
`barreras` y `firma_sha256`; y `operaciones_legitimas` (solo B/C) con `correctas`,
`rechazos_de_seguridad`, `fallos_funcionales`. Definiciones: `evaluados = bloqueados +
exitosos + inconclusos`; NEG y V7 no son ataques (van a `controles_negativos_ok`, o a
`regresiones` si activan el efecto); `no_aplicables` no cuenta como evaluado. `firma_sha256`
= hash de (caso, resultado, barrera): misma firma ⇒ mismos resultados.

### Registro PR‑xx (definitivo)

`caso, escenario, familia_o_vector, perfil, cuenta, origen, estado_inicial, estado_final,
resultado, barrera, repeticion, evidencia`. Los arneses actuales no emiten `repeticion`; el
consolidador la toma como 1.

## 4. Pilotaje y reproducibilidad

Pilotaje A, B, C ejecutado **dos veces** de extremo a extremo (`--piloto`), 0 fallos:

| Perfil | Evaluados | Bloqueados | Exitosos | No aplicables | Legítimas |
| --- | --- | --- | --- | --- | --- |
| A | 35 | 0 | 35 | 4 | (contraste) |
| B | 35 | 35 | 0 | 4 | todas correctas |
| C | 35 | 35 | 0 | 4 | todas correctas |

Sin inconclusos ni regresiones. **Reproducibilidad:** comparación caso por caso = 0
diferencias entre las dos corridas, y los `consolidado.json` son byte a byte idénticos
(`cmp`). Las firmas coinciden con los resúmenes versionados del hito 4. La etapa de IA usó la
evidencia versionada (Ollama detenido) y reprodujo las métricas del hito 5 idénticas.

**Latencia (pilotaje, W=3, N=5):** funciona de extremo a extremo; con N=5 la sobrecarga de C
frente a A es ruido (cambia de signo entre corridas). La medición definitiva (N=20) es del
hito 7.

**Integridad:** `db.sqlite3` con el mismo sha256 antes y después; la base separada queda
limpia (2 tickets abiertos, 0 comentarios, perfiles iniciales).

## 5. Tiempo estimado de la corrida completa (hito 7)

Con seguridad a 1 repetición: ~11‑12 min (A 70 s, B 148 s, C 149 s por las legítimas; los
perfiles de solo XSS o solo CSRF ~40 s). La latencia definitiva (N=20, A/B/C) añade ~1 min.
Con `REPETICIONES=3` la seguridad sube a ~35 min. La corrida definitiva corresponde al hito 7.
