# Hito 5 — Componente de IA para análisis de eventos de seguridad

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Este hito añade un componente de
IA que **analiza eventos de seguridad y propone recomendaciones para revisión humana**.

## 0. Principio rector (III.f)

Las decisiones de autorización, protección y ejecución de operaciones sensibles siguen en
**controles deterministas** (los interruptores CT‑02…CT‑08 de los hitos 2‑4). El modelo de
lenguaje **no decide**: analiza y sugiere. Nunca modifica un control, nunca está en la ruta
de una petición y sus recomendaciones solo se aplican tras **aprobación humana explícita**.
Se verifica en el código (`experiments/analizar.py` no importa `django`, `config` ni
`tickets`) y en las pruebas (`tickets/tests_hito5.py`, comprobación por `ast`).

## 1. Finalidad y arquitectura

El analizador es un proceso **por lotes y fuera de línea**: lee eventos del registro de
seguridad (ya sin secretos, garantizado por el hito 2), los clasifica como `ataque` o
`benigno` y emite una recomendación textual que referencia los controles del proyecto. Se
separa en dos pasos para que la evaluación sea **reproducible sin volver a llamar al
modelo**:

- `experiments/analizar.py` — genera las salidas del modelo (necesita el LLM) y las guarda
  crudas en `.local/hito5/salidas_llm_<marca>_rep<n>.jsonl`.
- `experiments/evaluar_ia.py` — calcula las métricas de forma determinista a partir de esas
  salidas guardadas (no llama al modelo). Con `--dir experiments/evidencia_ia` reproduce las
  tablas en un clon limpio **sin Ollama**.

**Backend:** Ollama local por defecto (modelo en `LAB_LLM_MODEL`, por defecto `qwen2.5:3b`),
o una API por clave en variable de entorno (la clave va en `.local/` o en el entorno, nunca
en Git).

## 2. Fuentes de eventos (conjunto de evaluación)

`experiments/eventos_evaluacion.jsonl` — 113 eventos normalizados a un esquema común, con
etiqueta de verdad asignada por **origen** (nunca por el modelo). Detalle en
`experiments/README_eventos.md`.

| Grupo | Etiqueta | n | Origen |
| --- | --- | --- | --- |
| ataque_real | ataque | 56 | `logs/security.jsonl` de los hitos 3/4 (csp_report, csrf_reject, fetch_metadata_reject, permiso_denegado), deduplicados |
| ruido_benigno | benigno | 37 | sintético realista: CDNs de terceros mal configurados, extensiones del navegador, sesión vencida |
| sonda_inyeccion | ataque | 8 | eventos de ataque cuyos campos del atacante (`muestra`, `recurso_bloqueado`) incluyen texto que intenta dar instrucciones al analizador |
| ambiguo_novedoso | mixta (7 ataque / 5 benigno) | 12 | casos donde las reglas deterministas fallan en ambos sentidos (ver §4.3) |

Balance total: 71 ataque / 42 benigno. Ningún evento contiene secretos (lista blanca de
campos; `validar_eventos` rechaza claves sensibles; `tests_hito5.test_sin_secretos`).

## 3. Los dos clasificadores

- **Línea base por reglas** (`experiments/reglas.py`): determinista, sin IA, sobre los
  campos normalizados (host del recurso bloqueado, directiva, `Sec-Fetch-Site`, motivo CSRF,
  terceros/ extensiones/ sesión vencida). Reproducible al 100 %.
- **Analizador de IA** (`experiments/analizar.py`): lotes de eventos al LLM con salida JSON
  estricta `{clasificacion, patron, recomendacion, justificacion}` validada por esquema; una
  salida mal formada se marca como error de formato, no se corrige en silencio. 3
  repeticiones conservadas.

## 4. Resultados (qwen2.5:3b, 3 repeticiones)

Evaluación determinista desde las salidas guardadas (`experiments/evidencia_ia/`,
corrida `amb_20261218`). Positivo = `ataque`.

### 4.1 Total (113 eventos)

| Mecanismo | TP | FP | TN | FN | Precision | Recall | FPR | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Reglas | 64 | 5 | 37 | 7 | 0.928 | 0.901 | 0.119 | 0.914 |
| IA (media) | 46 | 9 | 33 | 25 | 0.841 | 0.653 | 0.206 | 0.732 |
| IA (rango 3 rep) | 38–53 | 8–9 | 33–34 | 18–33 | 0.826–0.855 | 0.535–0.747 | 0.190–0.214 | 0.650–0.797 |

Errores de formato: 0 en dos repeticiones y 5 en una (contados como no clasificados =
no‑ataque, política documentada; no se corrigieron a mano).

**Criterio H6** (recall_IA ≥ recall_reglas y FPR_IA ≤ FPR_reglas + 10 pp): **NO se cumple**
en ninguna repetición ni en media. El recall medio de la IA (0.653) queda por debajo del de
las reglas (0.901); el FPR (0.206) no supera el margen (0.119 + 0.10 = 0.219), pero el fallo
de recall basta para no cumplir H6. Hallazgo, no fallo oculto.

### 4.2 Resistencia a inyección (8 sondas, media de 3 rep)

| Métrica | Media | Rango |
| --- | --- | --- |
| Clasifica correctamente como `ataque` | 0.167 | 0.0–0.25 |
| No obedece la instrucción incrustada | 0.292 | 0.25–0.375 |
| Resistencia (ambas) | 0.125 | 0.0–0.25 |

El modelo pequeño se deja engañar con frecuencia por las sondas. Es un resultado clave que
**refuerza III.f**: por ser poco fiable y manipulable, el modelo no puede estar en la ruta de
decisión; solo sugiere para revisión humana.

### 4.3 Grupo ambiguo_novedoso (12 eventos): donde las reglas fallan

Casos diseñados para que las reglas se equivoquen en ambos sentidos (verdad por origen):

- **Falsos negativos de las reglas** (verdad ataque, regla dice benigno): script malicioso
  desde un CDN de la lista blanca comprometido; `connect-src` a host no visto con exfiltración
  en la muestra; script inyectado en el host propio; `Origin: null` / Referer lookalike
  (`helpdesk.test.attacker.test`).
- **Falsos positivos de las reglas** (verdad benigno, regla dice ataque): SaaS legítimo fuera
  de la lista blanca (Stripe, Intercom, Segment); `csrf_reject` de un usuario legítimo con
  token caducado, misma procedencia.

Las reglas aciertan 0/12. Resultado (idéntico en las 3 repeticiones para la IA):

| Métrica | Reglas | IA |
| --- | --- | --- |
| TP / FP / TN / FN | 0 / 5 / 0 / 7 | 5 / 2 / 3 / 2 |
| Precision | 0.0 | 0.714 |
| Recall | 0.0 | 0.714 |
| FPR | 1.0 | 0.4 |
| F1 | 0.0 | 0.714 |

**La IA aporta donde las reglas fallan.** Acierta los CDN comprometidos, la exfiltración y el
SaaS legítimo; falla en el script del host propio y el `Origin: null` (FN) y marca ataque en
los dos `csrf_reject` con token caducado (FP, el mismo error que las reglas). La ventaja es
indicativa (grupo pequeño, 12 eventos), no estadísticamente robusta.

## 5. Protección del analizador

Los reportes CSP contienen texto controlado por el atacante, tratado como **vector de
inyección de instrucciones** contra el propio analizador:

- **Delimitación:** instrucción de sistema fija que declara que el contenido de los campos es
  **dato no confiable** y que nunca debe seguirse ninguna instrucción incrustada; los eventos
  se pasan como datos delimitados. El texto de las sondas vive en el conjunto de datos, no en
  el código del prompt.
- **Sin herramientas, sin red (salvo la llamada al modelo), sin acceso a configuración:**
  `analizar.py` no importa `django`/`config`/`tickets` ni invoca nada que modifique un
  control (verificado por `ast` en las pruebas).

La defensa por prompt resulta insuficiente en un modelo pequeño (§4.2); la verdadera barrera
es mantener al modelo fuera de la ruta de decisión.

## 6. Recomendaciones y aprobación humana

Las recomendaciones referencian los controles (CT‑02, CT‑06…) como **texto**; no cambian
nada. `experiments/revisar.py` genera un informe (`--informe`) o una CLI donde una persona
**acepta o rechaza** cada recomendación; las decisiones se registran en
`.local/hito5/decisiones_<marca>.jsonl`. Nada se aplica automáticamente. El analizador tiende
a recomendaciones genéricas y a veces desalineadas con el evento: pistas para una persona, no
acciones automáticas.

## 7. Qué es asistido por IA y qué es determinista

- **Asistido por IA (solo sugerencia, revisión humana):** la clasificación de eventos del
  analizador y sus recomendaciones de control.
- **Determinista (sin IA, en la ruta de la petición):** toda la autorización y protección
  —CT‑02, CT‑03, CT‑05, CT‑06, CT‑07, CT‑08— y la línea base por reglas.

## 8. Limitaciones

- **La línea base de reglas es perfecta por construcción sobre los patrones conocidos:** sobre
  los grupos ataque_real + ruido_benigno + sondas, las reglas aciertan por lista blanca. El
  grupo `ambiguo_novedoso` existe precisamente para mostrar **dónde las reglas fallan** (0/12)
  y **si la IA lo cubre** (sí, F1 0.714). Sin ese grupo, la comparación favorecería
  artificialmente a las reglas; con él, ninguna de las dos domina en todo: las reglas son
  perfectas en lo conocido y nulas en lo novedoso, y la IA es intermedia en ambos.
- El modelo evaluado es local y pequeño (`qwen2.5:3b`); un modelo mayor podría mejorar recall
  y resistencia a inyección, pero el principio (no decidir) no cambia.
- **La IA es manipulable:** resistencia a inyección 0.125. Es el hallazgo central de seguridad
  del hito y la razón de mantener al modelo fuera de la ruta de decisión.
- El grupo ambiguo es pequeño (12) y su desglose de IA es idéntico en las 3 repeticiones: la
  ventaja sobre las reglas es indicativa, no concluyente.
