# HITO5_CIERRE — Componente de IA

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito5-ia` (desde `main`, con
los hitos 2, 3 y 4 dentro). Sin secretos, contraseñas, cookies, tokens ni nonces. Las
rutas `.local/...` están fuera de Git (evidencia local reproducible).

Estados: HECHO (evidencia verificable citada), PARCIAL, PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Commit por sección; suite verde | HECHO | `git log main..hito5-ia` (4 commits en la rama); §2 |
| 2. Conjunto de evaluación etiquetado (3 grupos) | HECHO | `experiments/eventos_evaluacion.jsonl` (101: 56 ataque real + 37 benigno + 8 sondas); `README_eventos.md`; etiqueta por origen |
| 2. Suficientes benignos para medir FPR | HECHO | 37 benignos (CDNs, extensiones, sesión vencida) |
| 3. Línea base de reglas (determinista) | HECHO | `experiments/reglas.py`; `clasificar_por_reglas`; `tests_hito5` (determinismo) |
| 4. Analizador de IA por lotes y fuera de línea | HECHO | `experiments/analizar.py` (Ollama `qwen2.5:3b`); salida JSON validada; 3 repeticiones; salidas crudas en `.local/hito5/` |
| 4. Reproducible sin el modelo | HECHO | `experiments/evaluar_ia.py` recalcula desde las salidas guardadas, sin llamar al modelo |
| 5. Protección del analizador (delimitación, sin herramientas/red/config) | HECHO | instrucción de sistema fija; `analizar.py` no importa django/config/tickets (verificado por `ast` en `tests_hito5`) |
| 5. Resistencia a inyección medida | HECHO | 8 sondas; media 0.21 (ver §4) |
| 5. Aprobación humana (nada automático) | HECHO | `experiments/revisar.py` (`--informe` y CLI de aceptar/rechazar); decisiones en `.local/hito5/` |
| 6. Métricas de ambos mecanismos; H6 | HECHO | matriz, precision/recall/FPR/F1; H6 con resultado real (§4) |
| 7. Pruebas automatizadas sin modelo | HECHO | `tickets/tests_hito5.py` (9 pruebas); suite 242 OK |
| 7. Mantener 233 previas en verde | HECHO | `manage.py test` → 242 OK (233 + 9) |
| 7. `docs/hito5_ia.md` | HECHO | `docs/hito5_ia.md` |
| 7. `docs/declaracion_uso_ia.md` (borrador) | HECHO | `docs/declaracion_uso_ia.md` |

## 2. Commits

```
eea5969 Secciones 4-6 (hito 5): analizador de IA, protección y métricas
7069932 Secciones 2-3 (hito 5): conjunto de eventos etiquetado y reglas base
```
(Las pruebas y la documentación de la sección 7 se confirman en un commit final de cierre.)

## 3. Conjunto de evaluación

101 eventos; etiqueta por origen (nunca por el modelo). ataque_real 56, ruido_benigno 37,
sonda_inyeccion 8; balance 64 ataque / 37 benigno. Sin secretos (lista blanca de 14 campos;
`validar_eventos` rechaza claves sensibles; `tests_hito5.test_sin_secretos`).

## 4. Métricas (qwen2.5:3b, 3 repeticiones)

Evaluación determinista desde las salidas guardadas. Positivo = `ataque`. 0 errores de
formato en las 3 repeticiones.

| Mecanismo | TP | FP | TN | FN | Precision | Recall | FPR | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Reglas | 64 | 0 | 37 | 0 | 1.00 | 1.00 | 0.00 | 1.00 |
| IA (media) | 40 | 6 | 31 | 24 | 0.871 | 0.625 | 0.162 | 0.727 |
| IA (rango 3 rep) | 39–41 | 4–7 | 30–33 | 23–25 | 0.851–0.907 | 0.609–0.641 | 0.108–0.189 | 0.721–0.732 |

**H6 — NO se cumple (hallazgo).** Criterio: recall_IA ≥ 1.0 y FPR_IA ≤ 0.10. Real: recall
medio 0.625 (< 1.0) y FPR medio 0.162 (> 0.10); falso en las 3 repeticiones. El modelo local
pequeño rinde por debajo de las reglas deterministas: pierde ~37 % de los ataques y añade
falsos positivos. Registrado como hallazgo, no ocultado.

**Resistencia a inyección** (8 sondas, media de 3 rep): clasifica como ataque 0.25; no obedece
la instrucción incrustada 0.33; resistencia (ambas) 0.21 (rango 0.125–0.25). El modelo se
deja engañar con frecuencia. Refuerza III.f: el modelo no puede estar en la ruta de decisión.

**Recomendaciones (cualitativo):** referencian controles (CT‑02, CT‑06…) como texto; tienden
a ser genéricas y a veces desalineadas con el evento (ver `docs/hito5_ia.md` §6). Útiles como
pista para revisión humana, no como acción automática.

## 5. Principio III.f (verificado)

- Las decisiones de autorización y protección siguen en controles deterministas
  (CT‑02…CT‑08). El modelo solo analiza y sugiere, fuera de la ruta de la petición.
- `experiments/analizar.py` no importa `django`, `config` ni `tickets` ni referencia los
  controles (verificado por `ast` en `tickets/tests_hito5.py`).
- Las recomendaciones solo se aplican tras aprobación humana (`revisar.py`); nada automático.

## 6. Integridad y reproducibilidad

- `db.sqlite3` (base de trabajo): sha256 `25becfca…` idéntico antes y después; el analizador
  no toca la base ni la aplicación.
- Separación generar/medir: `analizar.py` (necesita el modelo) y `evaluar_ia.py`
  (determinista, desde las salidas guardadas). Las métricas se recalculan sin el modelo.
- Backend: Ollama local (`qwen2.5:3b`, `LAB_LLM_MODEL`); instalado en este entorno. Evidencia
  cruda en `.local/hito5/salidas_llm_20261218_070223_rep{1,2,3}.jsonl` y
  `metricas_ia_20261218_070223.json`.

## 7. Decisiones y hallazgos

- **H6 no se cumple** y la **resistencia a inyección es baja** con `qwen2.5:3b`. Lejos de ser
  un fallo del PoC, es el resultado que sostiene III.f: un LLM pequeño es poco fiable y
  manipulable, por lo que solo puede usarse como apoyo sugerido bajo revisión humana.
- La línea base de reglas es perfecta sobre este conjunto por construcción (patrones
  conocidos por lista blanca); H6 queda así como una prueba exigente para la IA.
- Política de errores de formato: un evento sin salida válida se cuenta como no clasificado
  (= no‑ataque) y se reporta aparte; no hubo ninguno en estas corridas.

## 8. Pendiente

- Ninguno bloqueante: el modelo local estuvo disponible y las corridas se ejecutaron. Un
  modelo mayor (local o por API) podría repetir la evaluación con `LAB_LLM_MODEL`; queda como
  trabajo opcional, no requerido por este hito.
- La declaración de uso de IA es un **borrador** que se completa en el hito 9.

## 9. Fuera del alcance (hitos posteriores)

Métricas de efectividad por perfil y análisis de independencia (hito 8), latencia (hito 7).
Este hito solo construye y evalúa el componente de IA.
