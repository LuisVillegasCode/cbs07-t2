# HITO5_CIERRE — Componente de IA

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito5-ia` (desde `main`, con
los hitos 2, 3 y 4 dentro). Sin secretos, contraseñas, cookies, tokens ni nonces. Las
rutas `.local/...` están fuera de Git; la evidencia numérica versionada está en
`experiments/evidencia_ia/` y `experiments/evidencia_perfiles/`.

Estados: HECHO (evidencia verificable citada), PARCIAL, PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Commit por sección; suite verde | HECHO | `git log main..hito5-ia` (6 commits); §2 |
| 2. Conjunto de evaluación etiquetado (3 grupos + ambiguo) | HECHO | `experiments/eventos_evaluacion.jsonl` (113: 56 ataque real + 37 benigno + 8 sondas + 12 ambiguos); `README_eventos.md`; etiqueta por origen |
| 3. Línea base de reglas (determinista) | HECHO | `experiments/reglas.py`; `tests_hito5` (determinismo) |
| 4. Analizador de IA por lotes y fuera de línea | HECHO | `experiments/analizar.py` (Ollama `qwen2.5:3b`); salida JSON validada; 3 repeticiones; salidas crudas versionadas |
| 4. Reproducible sin el modelo | HECHO | `evaluar_ia.py --dir experiments/evidencia_ia` recalcula sin Ollama |
| 5. Protección (delimitación, sin herramientas/red/config) | HECHO | instrucción de sistema fija; `analizar.py` sin imports de django/config/tickets (ast en `tests_hito5`) |
| 5. Resistencia a inyección medida | HECHO | 8 sondas; media 0.125 (§4) |
| 5. Aprobación humana (nada automático) | HECHO | `experiments/revisar.py` (`--informe` y CLI) |
| 6. Métricas de ambos mecanismos; H6 | HECHO | matriz y precision/recall/FPR/F1 (total y grupo ambiguo); H6 con resultado real (§4) |
| Ampliación: grupo ambiguo donde las reglas fallan | HECHO | grupo `ambiguo_novedoso` (12); reglas 0/12, IA F1 0.714 (§4.3) |
| 7. Pruebas automatizadas sin modelo | HECHO | `tickets/tests_hito5.py` (9 pruebas); suite 242 OK |
| 7. Mantener 233 previas en verde | HECHO | `manage.py test` → 242 OK |
| 7. `docs/hito5_ia.md` y `docs/declaracion_uso_ia.md` (borrador) | HECHO | ambos archivos |
| Evidencia versionada (IA y perfiles 3/4) | HECHO | `experiments/evidencia_ia/`, `experiments/evidencia_perfiles/` |

## 2. Commits

```
9d559bf Hitos 3 y 4: versiona los resumen.json por perfil (insumo del hito 8)
eb5475d Hito 5: versiona la evidencia numérica de IA (reproducible sin Ollama)
bf610bc Hito 5: grupo ambiguo_novedoso donde las reglas fallan y la IA aporta
ff91a95 Sección 7 (hito 5): pruebas, documentación y cierre
eea5969 Secciones 4-6 (hito 5): analizador de IA, protección y métricas
7069932 Secciones 2-3 (hito 5): conjunto de eventos etiquetado y reglas base
```
(Esta actualización del cierre y de la documentación se confirma en un commit final.)

## 3. Conjunto de evaluación

113 eventos; etiqueta por origen (nunca por el modelo). ataque_real 56, ruido_benigno 37,
sonda_inyeccion 8, ambiguo_novedoso 12; balance 71 ataque / 42 benigno. Sin secretos
(lista blanca de campos; `tests_hito5.test_sin_secretos`).

## 4. Métricas (qwen2.5:3b, 3 repeticiones, corrida `amb_20261218`)

Evaluación determinista desde las salidas guardadas. Positivo = `ataque`.

### Total (113)

| Mecanismo | TP | FP | TN | FN | Precision | Recall | FPR | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Reglas | 64 | 5 | 37 | 7 | 0.928 | 0.901 | 0.119 | 0.914 |
| IA (media) | 46 | 9 | 33 | 25 | 0.841 | 0.653 | 0.206 | 0.732 |
| IA (rango) | 38–53 | 8–9 | 33–34 | 18–33 | 0.826–0.855 | 0.535–0.747 | 0.190–0.214 | 0.650–0.797 |

**H6 — NO se cumple (hallazgo).** Recall_IA medio 0.653 < recall_reglas 0.901; el FPR
(0.206) sí queda dentro del margen (0.119 + 0.10), pero el recall basta para no cumplir H6.
Falso en las 3 repeticiones. Errores de formato: 0/0/5 (contados como no‑ataque).

### Grupo ambiguo_novedoso (12): donde las reglas fallan

| Métrica | Reglas | IA (3 rep, idéntico) |
| --- | --- | --- |
| TP / FP / TN / FN | 0 / 5 / 0 / 7 | 5 / 2 / 3 / 2 |
| Precision / Recall / FPR / F1 | 0.0 / 0.0 / 1.0 / 0.0 | 0.714 / 0.714 / 0.4 / 0.714 |

La IA aporta donde las reglas fallan (F1 0.714 frente a 0.0). Ventaja indicativa (grupo
pequeño), no concluyente. Detalle por evento en `docs/hito5_ia.md` §4.3.

### Resistencia a inyección (8 sondas, media de 3 rep)

clasifica como ataque 0.167; no obedece 0.292; resistencia (ambas) 0.125 (rango 0.0–0.25).
El modelo se deja engañar con frecuencia. Refuerza III.f.

## 5. Principio III.f (verificado)

- Autorización y protección siguen en controles deterministas (CT‑02…CT‑08). El modelo solo
  analiza y sugiere, fuera de la ruta de la petición.
- `experiments/analizar.py` no importa `django`, `config` ni `tickets` ni referencia los
  controles (verificado por `ast` en `tickets/tests_hito5.py`).
- Las recomendaciones solo se aplican tras aprobación humana (`revisar.py`); nada automático.

## 6. Integridad y reproducibilidad

- `db.sqlite3`: sha256 `25becfca…` idéntico antes y después; el analizador no toca la base ni
  la aplicación.
- Separación generar/medir: `analizar.py` (necesita el modelo) y `evaluar_ia.py`
  (determinista). `evaluar_ia.py --marca amb_20261218 --dir experiments/evidencia_ia`
  reproduce las tablas en un clon limpio sin Ollama.
- Evidencia versionada: `experiments/evidencia_ia/` (salidas crudas + métricas) y
  `experiments/evidencia_perfiles/` (resúmenes por perfil de los hitos 3 y 4, para el hito 8).

## 7. Decisiones y hallazgos

- **H6 no se cumple** y la **resistencia a inyección es baja** (0.125) con `qwen2.5:3b`: es el
  resultado que sostiene III.f (un LLM pequeño es poco fiable y manipulable; solo apoyo
  sugerido bajo revisión humana).
- **Línea base de reglas perfecta por construcción** sobre los patrones conocidos; el grupo
  ambiguo muestra dónde las reglas fallan (0/12) y que la IA lo cubre parcialmente (F1 0.714).
  Ninguna domina en todo: reglas perfectas en lo conocido y nulas en lo novedoso; IA
  intermedia en ambos.
- Política de errores de formato: evento sin salida válida = no clasificado (= no‑ataque),
  reportado aparte; hubo 5 en una repetición.

## 8. Pendiente

Ninguno bloqueante: el modelo local estuvo disponible y las corridas se ejecutaron. Repetir
con un modelo mayor (local o por API vía `LAB_LLM_MODEL`) es trabajo opcional. La declaración
de uso de IA es un **borrador** que se completa en el hito 9.

## 9. Fuera del alcance (hitos posteriores)

Métricas de efectividad por perfil y análisis de independencia (hito 8), latencia (hito 7).
