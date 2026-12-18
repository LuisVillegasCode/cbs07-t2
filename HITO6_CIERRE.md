# HITO6_CIERRE — Automatización y protocolo congelado

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito6-automatizacion` (desde
`main`, con los hitos 2‑5 dentro). Sin secretos. Evidencia versionada en
`experiments/evidencia_perfiles/` y `experiments/evidencia_ia/`; `.local/` fuera de Git.

Estados: HECHO / PARCIAL / PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Commit por sección; suite verde | HECHO | `git log main..hito6-automatizacion` (4 commits con este cierre) |
| 2. Orquestador único, desatendido | HECHO | `scripts/experimento.sh` (y `--piloto`); reutiliza `navegador.sh hito4_repair`; §3 docs |
| 2. IA opcional (no falla sin modelo) | HECHO | etapa IA usa `experiments/evidencia_ia` si no hay Ollama; pilotaje lo confirmó |
| 3. Protocolo congelado | HECHO | `experiments/protocolo.json` (corpus+sha256, proporción, vectores, perfiles+aislamiento, repeticiones, orden, ventana/esperas, criterios, exclusiones, headless, versiones, `congelado_utc`, `cambios`) |
| 4. Estructura de registro y consolidado | HECHO | PR‑xx (12 campos) y esquema del consolidado documentados; `experiments/consolidar.py`; `consolidado.json` |
| 4. Evidencia numérica versionada | HECHO | `experiments/evidencia_perfiles/consolidado.json` (+ resúmenes por perfil del hito 5) |
| 5. Instrumentación de latencia (medir en hito 7) | HECHO (pilotaje) | `experiments/latencia.py`, `scripts/latencia.sh`; p50/p95 por op y perfil; N=20 fijado para el hito 7 |
| 6. Pilotaje y reproducibilidad | HECHO | A,B,C ×2: consolidados byte a byte idénticos; db intacta; base separada limpia |
| 7. Pruebas sin navegador ni modelo | HECHO | `tickets/tests_hito6.py` (19); suite 261 OK |
| 7. Mantener 242 previas en verde | HECHO | `manage.py test` → 261 OK (242 + 19) |
| 7. `docs/hito6_protocolo.md` | HECHO | `docs/hito6_protocolo.md` |

## 2. Commits

```
2c4ab8a Sección 7 (hito 6): pruebas del protocolo y la consolidación
ee50f73 Secciones 2 y 5 (hito 6): orquestador único e instrumentación de latencia
5c008f0 Secciones 3-4 (hito 6): protocolo congelado y consolidación de datos
```
(Esta documentación y el cierre se confirman en un commit final.)

## 3. Protocolo congelado

`experiments/protocolo.json` es la fuente de verdad. Corpus `corpus_xss.json` sha256
`7405d615…580e5` (verificado contra el archivo en `tests_hito6`). Perfiles XSS
(A,B,S,C,D1,D2,D1D2) y CSRF (A,B,M,L,G,C), con el control que aísla cada uno. Repeticiones:
seguridad 1 (determinista), IA 3, latencia W=3/N=20. Exclusiones `ejecuta_en_A:false` y V4,
iguales en todos los perfiles. Versiones ancladas: Python 3.13.18, Django 5.2.20, Playwright
1.66.0, Chromium chromium‑1259, `qwen2.5:3b`. `cambios` vacío.

## 4. Ejecución

`bash scripts/experimento.sh` (completa) o `--piloto` (A,B,C). Etapas: seguridad por perfil →
consolidación → IA (versionada si no hay Ollama) → latencia → limpieza. Salidas en
`.local/experimento/<marca>/`, consolidado fijo en `.local/experimento/consolidado.json`,
latencia en `.local/latencia/`. Detalle y esquema del consolidado en `docs/hito6_protocolo.md`.

## 5. Pilotaje y reproducibilidad

A, B, C ejecutados dos veces (`--piloto`), 0 fallos, ~381 s por corrida:

| Perfil | Evaluados | Bloqueados | Exitosos | No aplicables | Legítimas |
| --- | --- | --- | --- | --- | --- |
| A | 35 | 0 | 35 | 4 | (contraste) |
| B | 35 | 35 | 0 | 4 | todas correctas |
| C | 35 | 35 | 0 | 4 | todas correctas |

- **Reproducibilidad:** 0 diferencias caso por caso entre las dos corridas; `consolidado.json`
  byte a byte idénticos (`cmp`); firmas coincidentes con los resúmenes del hito 4.
- **IA sin Ollama:** la etapa detectó la ausencia del modelo, usó la evidencia versionada del
  hito 5 y reprodujo sus métricas idénticas; el orquestador no falló.
- **Latencia (pilotaje N=5):** funciona de extremo a extremo; la sobrecarga C vs A es ruido a
  N=5 (cambia de signo). Medición definitiva (N=20) en el hito 7.

## 6. Integridad de la base de trabajo

`db.sqlite3` sha256 `25becfca…` idéntico antes y después de cada corrida y de la suite. La
base separada queda limpia (2 tickets abiertos, 0 comentarios, perfiles iniciales). Sin
procesos lanzadores al terminar.

## 7. Decisiones y limitaciones

- `repeticion` del registro PR‑xx no lo emiten los arneses; con `REPETICIONES>1` el
  orquestador guarda un directorio `rep<r>` por pasada (ruta no ejercitada en el pilotaje,
  que usó R=1). Para el hito 7 con R>1 queda esa vía.
- El `consolidado.json` versionado se regenera a mano con `consolidar.py` sobre los resúmenes
  versionados, para que un pilotaje de 3 perfiles no lo sobrescriba; la corrida deja su
  consolidado en `.local/experimento/`.
- V6 y la regla de `Origin: null` en L figuran como `no_aplicable` (comportamiento del hito 4,
  sin cambios).

## 8. PENDIENTE (hito 7 y 8)

- **Corrida definitiva completa** (10 perfiles; con `REPETICIONES=3` si se decide): lista para
  ejecutar con `bash scripts/experimento.sh`. Tiempo estimado: ~11‑12 min a 1 repetición de
  seguridad; ~35 min con R=3; +~1 min de latencia N=20. **Es del hito 7.**
- **Medición definitiva de latencia** (N=20, A/B/C) y su análisis: hito 7.
- **Cálculo de métricas (E_exp, TAL, TFR, ê_i, E_ind, superposición) y análisis de
  independencia:** hito 8, a partir de `experiments/evidencia_perfiles/consolidado.json`.
- La rama con Ollama del orquestador (ejecutar `analizar.py` en vivo) está escrita pero no se
  probó con el modelo activo (Ollama detenido en este hito).
