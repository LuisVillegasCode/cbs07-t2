# HITO8_CIERRE — Métricas y análisis de independencia

Fecha de las comprobaciones: 2026‑12‑18. Rama de trabajo: `hito8-metricas` (desde `main`, con
los hitos 2‑7 dentro). Sin secretos. No se ejecutaron experimentos nuevos: todas las cifras se
calculan desde la evidencia versionada con `experiments/metricas.py`.

Estados: HECHO / PARCIAL / PENDIENTE.

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 1. Cifras desde código reproducible | HECHO | `experiments/metricas.py` (lee la evidencia; `.local/hito8/metricas.json`); los docs citan su salida |
| 2. Métricas base (ASR, E_exp, R, TAL, TFR, w, Cdis, Ccon) | HECHO | `docs/hito8_analisis.md` §1; num/den explícitos; no_aplicables e inconclusos aparte |
| 3.1 Contraste D1 vs D2 (independencia) | HECHO | ê₁ 0.733, ê₂ 0.667, E_ind 0.911, E_exp 1.0, Δ +0.089, P∩ 0.400 vs 0.489 — coincide con §3.1 del encargo |
| 3.2 Dónde no se puede caracterizar | HECHO | `docs/hito8_analisis.md` §2.2 (B/C/S saturan a 1.0; M 20/20; L solo cross‑site) |
| 4. Gráficos reproducibles | HECHO | `experiments/graficos.py` (venv aparte); 4 PNG en `experiments/graficos/` |
| 5. Riesgo residual (III.e) | HECHO | `docs/hito8_analisis.md` §4 |
| 6. Registro de diferencias (III.a) | HECHO | `docs/registro_diferencias.md` (19 entradas + nota de reconciliación; TH‑08, V6, IA) |
| 7. `docs/hito8_analisis.md` | HECHO | presente |
| 7. Pruebas de las fórmulas | HECHO | `tickets/tests_hito8.py` (8); reproduce §3.1 sobre el consolidado |
| 7. Mantener 266 previas en verde | HECHO | `manage.py test` → 274 OK (266 + 8) |

## 2. Commits

```
8e091df Sección 4 (hito 8): gráficos comparativos reproducibles
c4b5022 Secciones 2-3 (hito 8): cálculo de métricas y análisis de independencia
```
(Esta documentación, el registro de diferencias y el cierre se confirman en un commit final.)

## 3. Resumen de métricas

- **Seguridad (E_exp):** A 0.0 (base); B, S, C, D1D2, M, G 1.0; D1 0.733 (deja pasar ESC‑03);
  D2 0.667 (deja pasar script externo); L 0.526 (deja pasar same‑site ESC‑04b). R = 1.0 en los
  perfiles seguros/completos.
- **Operaciones legítimas (B, C):** TAL 1.0, TFR 0.0, w 0.0 — los controles no degradan nada.
- **Cobertura:** Cdis 6/6 = 1.0; Ccon 10/10 = 1.0.
- **IA (hito 5):** recall 0.653 vs reglas 0.901; H6 no se cumple; resistencia a inyección 0.125;
  aporta solo en el grupo ambiguo (F1 0.714 vs 0.0).
- **Latencia (hito 7):** sobrecarga C vs A en p95 < 50 ms en todas las operaciones (H5).

## 4. Análisis de independencia (resultado)

Único contraste con señal: **D1 vs D2** sobre los 15 casos XSS. **Δ = E_exp − E_ind = +0.089**:
la combinación D1D2 bloquea los 15 casos (1.0) mientras el modelo de independencia predice
0.911. La intersección medida de bloqueos (0.400) es menor que la predicha bajo independencia
(0.489): los controles son **complementarios** (fallos disjuntos: D1 falla en DOM, D2 en script
externo), no independientes, y el modelo de independencia **subestima** la protección real. Es
el hallazgo anticipado por el T1 §8.3. En el resto de perfiles (B, C, S, M, L, G) los controles
principales saturan a 1.0 o cubren subconjuntos distintos, de modo que la independencia no es
caracterizable (documentado, no es un fallo).

## 5. Riesgo residual (III.e)

Tras el perfil C, TH‑05/06/07 y TH‑08 quedan cubiertas salvo por los supuestos de
implementación correcta. No eliminados / fuera de alcance: errores de implementación, fallos del
navegador, clickjacking, CSRF de inicio/cierre de sesión, gadgets del DOM y la manipulabilidad
del componente de IA (0.125, por eso fuera de la ruta de decisión). Las cifras describen el
corpus evaluado, no una garantía poblacional.

## 6. Integridad

`db.sqlite3` sin cambios (sha256 `25becfca…`); no se tocó la base ni los controles. `.venv` y el
protocolo congelado sin modificar; los gráficos usan un venv aparte (`.venv-graficos`, ignorado).

## 7. PENDIENTE (hito 9)

- Ensamblado del informe técnico final (integrando los capítulos de los hitos 2‑8) y el video
  de demostración.
- Completar la **declaración de uso de IA** (`docs/declaracion_uso_ia.md`, borrador del hito 5).
- Reproducción completa en entorno limpio (prevista para el hito 9 según el README).
