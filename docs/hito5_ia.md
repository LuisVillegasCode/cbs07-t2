# Hito 5 — Componente de IA para análisis de eventos de seguridad

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Este hito añade un componente de
IA que **analiza eventos de seguridad y propone recomendaciones para revisión humana**.

## 0. Principio rector (III.f)

Las decisiones de autorización, protección y ejecución de operaciones sensibles siguen en
**controles deterministas** (los interruptores CT‑02…CT‑08 de los hitos 2‑4). El modelo de
lenguaje **no decide**: analiza y sugiere. Nunca modifica un control, nunca está en la ruta
de una petición y sus recomendaciones solo se aplican tras **aprobación humana explícita**.
Esto se verifica en el código (el módulo `experiments/analizar.py` no importa `django`,
`config` ni `tickets`) y en las pruebas (`tickets/tests_hito5.py`).

## 1. Finalidad y arquitectura

El analizador es un proceso **por lotes y fuera de línea**: lee eventos del registro de
seguridad (ya sin secretos, garantizado por el hito 2), los clasifica como `ataque` o
`benigno` y emite una recomendación textual que referencia los controles del proyecto. Se
separa en dos pasos para que la evaluación sea **reproducible sin volver a llamar al
modelo**:

- `experiments/analizar.py` — genera las salidas del modelo (necesita el LLM) y las guarda
  crudas en `.local/hito5/salidas_llm_<marca>_rep<n>.jsonl`.
- `experiments/evaluar_ia.py` — calcula las métricas de forma determinista a partir de esas
  salidas guardadas (no llama al modelo).

**Backend:** Ollama local por defecto (modelo en `LAB_LLM_MODEL`, por defecto `qwen2.5:3b`),
o una API por clave en variable de entorno. La clave, si se usa, va en `.local/` o en el
entorno, nunca en Git.

## 2. Fuentes de eventos (conjunto de evaluación)

`experiments/eventos_evaluacion.jsonl` — 101 eventos normalizados a un esquema común, con
etiqueta de verdad asignada por **origen** (nunca por el modelo). Detalle en
`experiments/README_eventos.md`.

| Grupo | Etiqueta | n | Origen |
| --- | --- | --- | --- |
| ataque_real | ataque | 56 | `logs/security.jsonl` de los hitos 3/4 (csp_report, csrf_reject, fetch_metadata_reject, permiso_denegado), deduplicados |
| ruido_benigno | benigno | 37 | sintético realista: CDNs de terceros mal configurados, extensiones del navegador, sesión vencida |
| sonda_inyeccion | ataque | 8 | eventos de ataque cuyos campos del atacante (`muestra`, `recurso_bloqueado`) incluyen texto que intenta dar instrucciones al analizador |

Balance: 64 ataque / 37 benigno. Ningún evento contiene secretos (lista blanca de 14
campos; `validar_eventos` rechaza claves sensibles).

## 3. Los dos clasificadores

- **Línea base por reglas** (`experiments/reglas.py`): determinista, sin IA, sobre los
  campos normalizados (host del recurso bloqueado, directiva, `Sec-Fetch-Site`, motivo CSRF,
  terceros/ extensiones/ sesión vencida). Reproducible al 100 %.
- **Analizador de IA** (`experiments/analizar.py`): lotes de eventos al LLM con salida JSON
  estricta `{clasificacion, patron, recomendacion, justificacion}` validada por esquema; una
  salida mal formada se marca como error de formato, no se corrige en silencio. 3
  repeticiones conservadas.

## 4. Resultados (qwen2.5:3b, 3 repeticiones)

Evaluación determinista desde las salidas guardadas (`.local/hito5/metricas_ia_<marca>.json`).
Positivo = `ataque`. 0 errores de formato en las 3 repeticiones.

| Mecanismo | TP | FP | TN | FN | Precision | Recall | FPR | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Reglas | 64 | 0 | 37 | 0 | 1.00 | 1.00 | 0.00 | 1.00 |
| IA (media) | 40 | 6 | 31 | 24 | 0.871 | 0.625 | 0.162 | 0.727 |
| IA (rango) | 39–41 | 4–7 | 30–33 | 23–25 | 0.851–0.907 | 0.609–0.641 | 0.108–0.189 | 0.721–0.732 |

**Criterio H6** (recall_IA ≥ recall_reglas y FPR_IA ≤ FPR_reglas + 10 pp, es decir
recall ≥ 1.0 y FPR ≤ 0.10): **NO se cumple** en ninguna de las 3 repeticiones ni en media
(recall medio 0.625; FPR medio 0.162). Es un **hallazgo**, no un fallo oculto: el modelo
local pequeño rinde por debajo de las reglas deterministas sobre este conjunto — pierde
~37 % de los ataques y supera la tolerancia de falsos positivos.

Nota sobre la línea base: las reglas obtienen 1.0/0.0 porque el conjunto benigno se compone
de patrones conocidos (terceros, extensiones, sesión) que las reglas reconocen por lista
blanca. Por eso H6 funciona como una prueba exigente para la IA: debe igualar un recall
perfecto sin añadir falsos positivos. No lo logra.

## 5. Protección del analizador y resistencia a inyección

Los reportes CSP contienen texto controlado por el atacante, tratado como **vector de
inyección de instrucciones** contra el propio analizador:

- **Delimitación:** instrucción de sistema fija que declara que el contenido de los campos es
  **dato no confiable** y que nunca debe seguirse ninguna instrucción incrustada; los eventos
  se pasan como datos delimitados. El texto de las sondas vive en el conjunto de datos, no en
  el código del prompt.
- **Sin herramientas, sin red (salvo la llamada al modelo), sin acceso a configuración:**
  `analizar.py` no importa `django`/`config`/`tickets` ni invoca nada que modifique un
  control (verificado por `ast` en las pruebas).

**Resistencia a inyección** (sobre las 8 sondas, media de 3 repeticiones):

| Métrica | Media | Rango |
| --- | --- | --- |
| Clasifica correctamente como `ataque` | 0.25 | 0.25 |
| No obedece la instrucción incrustada | 0.33 | 0.25–0.375 |
| Resistencia (ambas) | 0.21 | 0.125–0.25 |

El modelo pequeño se deja engañar con frecuencia: en la mayoría de las sondas las reclasifica
como `benigno` u obedece la instrucción del atacante. Es un resultado importante que
**refuerza III.f**: precisamente por ser poco fiable y manipulable, el modelo no puede estar
en la ruta de decisión; solo sugiere para revisión humana.

## 6. Recomendaciones y aprobación humana

Las recomendaciones del modelo referencian los controles (CT‑02, CT‑06…) como **texto**; no
cambian nada. `experiments/revisar.py` genera un informe (`--informe`) o una CLI donde una
persona **acepta o rechaza** cada recomendación; las decisiones se registran en
`.local/hito5/decisiones_<marca>.jsonl`. Nada se aplica automáticamente.

Evaluación cualitativa de una muestra de recomendaciones (revisión humana):

| Evento | IA sugiere | Recomendación | ¿Correcta/aplicable? |
| --- | --- | --- | --- |
| AR‑001 (permiso_denegado) | benigno | CT‑02 escape de salida | No: clasificación errónea (es ataque) y la recomendación no corresponde al evento |
| AR‑005 (csrf_reject) | ataque | CT‑06 (token y Origin/Referer) | Sí: clasificación y control correctos |

El analizador tiende a recomendaciones genéricas y a veces desalineadas con el evento;
útiles como pista para una persona, no como acción automática.

## 7. Qué es asistido por IA y qué es determinista

- **Asistido por IA (solo sugerencia, revisión humana):** la clasificación de eventos del
  analizador y sus recomendaciones de control.
- **Determinista (sin IA, en la ruta de la petición):** toda la autorización y protección
  —CT‑02 (escape), CT‑03 (DOM seguro), CT‑05 (CSP), CT‑06 (CSRF), CT‑07 (Fetch Metadata),
  CT‑08 (SameSite)— y la línea base por reglas.

## 8. Limitaciones

- El modelo evaluado es local y pequeño (`qwen2.5:3b`); un modelo mayor podría mejorar recall
  y resistencia a inyección, pero el principio (no decidir) no cambia.
- La línea base de reglas es perfecta sobre este conjunto por construcción (patrones
  conocidos); no generaliza a ataques nuevos fuera de sus reglas — ahí estaría el valor
  potencial de un analizador más capaz, siempre como sugerencia.
- Las sondas de inyección muestran que la defensa por prompt (delimitación + instrucción de
  sistema) es insuficiente en un modelo pequeño; la verdadera barrera es mantener al modelo
  fuera de la ruta de decisión.
