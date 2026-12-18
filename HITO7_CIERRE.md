# HITO7_CIERRE — Evaluación definitiva y latencia

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito7-evaluacion` (desde `main`,
con los hitos 2‑6 dentro). Sin secretos. Evidencia definitiva versionada en
`experiments/evidencia_perfiles/`; `.local/` fuera de Git.

Estados: HECHO / PARCIAL / PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Protocolo congelado sin modificar | HECHO | `experiments/protocolo.json` sin cambios; `cambios` vacío |
| 2. Seguridad 1 repetición; IA versionada; latencia N=20 | HECHO | corrida `20261218-140224`; latencia N=20 (A/B/C) |
| 3. Caddy disponible antes de empezar | HECHO | comprobado (sirve estáticos; Django lo arranca el arnés por perfil) |
| 4. Corrida definitiva de seguridad (10 perfiles) | HECHO | `bash scripts/experimento.sh`; 0 fallos; §3 docs |
| 4. Contraste caso por caso con el hito 4 | HECHO | 10 firmas por perfil coinciden (0 diferencias) |
| 5. Latencia definitiva (H5) | HECHO | `latencia.json`; H5 se cumple (§3) |
| 6. Consolidado definitivo versionado + latencia | HECHO | `experiments/evidencia_perfiles/consolidado.json` (idéntico, confirmado) y `latencia.json` |
| 7. Integridad de la base de trabajo | HECHO | sha256 `25becfca…` igual antes/después; base separada limpia; sin lanzadores |
| 8. `docs/hito7_evaluacion.md` | HECHO | `docs/hito7_evaluacion.md` |
| 8. Pruebas (evidencia definitiva) | HECHO | `tickets/tests_hito7.py` (5); suite 266 OK |
| 8. Mantener 261 previas en verde | HECHO | `manage.py test` → 266 OK (261 + 5) |

## 2. Commits

```
21311bc Sección 8 (hito 7): pruebas de la evidencia definitiva
4c118d0 Sección 6 (hito 7): evidencia definitiva (latencia N=20 y consolidado)
```
(Esta documentación y el cierre se confirman en un commit final.)

## 3. Conteos definitivos de seguridad

Casos aplicables: XSS 15, CSRF 20 (A/B/C = 35). Fuente:
`experiments/evidencia_perfiles/consolidado.json`.

| Perfil | Evaluados | Bloqueados | Exitosos | Inconclusos | No aplicables |
| --- | --- | --- | --- | --- | --- |
| A | 35 | 0 | 35 | 0 | 4 |
| B | 35 | 35 | 0 | 0 | 4 |
| S | 15 | 15 | 0 | 0 | 2 |
| C | 35 | 35 | 0 | 0 | 4 |
| D1 | 15 | 11 | 4 | 0 | 2 |
| D2 | 15 | 10 | 5 | 0 | 2 |
| D1D2 | 15 | 15 | 0 | 0 | 2 |
| M | 20 | 20 | 0 | 0 | 2 |
| L | 19 | 10 | 9 | 0 | 3 |
| G | 20 | 20 | 0 | 0 | 2 |

Sin inconclusos ni regresiones. Operaciones legítimas en B y C: todas `correcta` (0 rechazos,
0 fallos funcionales). Barreras por perfil en `docs/hito7_evaluacion.md` §1.

## 4. Coincidencia con la evidencia versionada (hito 4)

Las 10 firmas por perfil (hash de caso, resultado, barrera) coinciden caso por caso con
`experiments/evidencia_perfiles/`: **0 diferencias**. La seguridad es determinista y se
reprodujo exactamente bajo el protocolo congelado.

## 5. H5 (latencia)

C vs A en p95: búsqueda +5.09 ms; detalle +8.01 ms; comentario +4.60 ms; cambio de estado
−3.44 ms; editar perfil −0.20 ms. **H5 se cumple:** sobrecarga < 50 ms en todas las
operaciones, sin errores por los controles. Dos operaciones dan sobrecarga negativa y las
positivas son de pocos ms: **el ruido de medición domina**, la sobrecarga de los controles es
despreciable. Evidencia: `experiments/evidencia_perfiles/latencia.json` (N=20, W=3).

## 6. Integridad

`db.sqlite3` sha256 `25becfcadabc7fe8cc3dd7dadbf49d9049dc479a3952af8a93b23bdc865fe6cd`
idéntico antes y después de la corrida y de la suite. Base separada limpia (2 tickets
abiertos, 0 comentarios, perfiles iniciales). Sin procesos lanzadores al terminar. IA: la
etapa usó la evidencia versionada del hito 5 (Ollama detenido) y no falló.

## 7. PENDIENTE (hito 8)

- **Cálculo de métricas** (E_exp, TAL, TFR, ê_i, E_ind, superposición) y **análisis de
  independencia**, a partir de `experiments/evidencia_perfiles/consolidado.json` y
  `latencia.json`. Es el hito 8.
- La rama con Ollama en vivo del orquestador queda sin ejercitar (por decisión de este hito:
  usar la evidencia versionada del hito 5).
