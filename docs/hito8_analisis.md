# Hito 8 — Métricas y análisis de independencia

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Capítulo analítico: todas las cifras
se calculan con `experiments/metricas.py` desde la evidencia versionada (hito 7) y se pueden
reproducir con `.venv/bin/python experiments/metricas.py`. Fuentes:
`experiments/evidencia_perfiles/consolidado.json`, `latencia.json` y `experiments/evidencia_ia/`.
Figuras reproducibles en `experiments/graficos/` (generadas por `experiments/graficos.py`).

## 1. Métricas de seguridad (ASR y E_exp)

`ASR = exitosos/evaluados`, `E_exp = 1 − ASR`, `evaluados = bloqueados + exitosos +
inconclusos`. Los `no_aplicables` (exclusiones `ejecuta_en_A:false` y V4, iguales en todos
los perfiles) quedan **fuera de los denominadores**. Inconclusos = 0 en todas las celdas.
`R = (ASR_A − ASR_P)/ASR_A` sobre los mismos escenarios del perfil (definida solo si ASR_A>0).

| Perfil | Evaluados | ASR | E_exp | R vs A |
| --- | --- | --- | --- | --- |
| A | 35 | 1.000 | 0.000 | — (base) |
| B | 35 | 0.000 | 1.000 | 1.000 |
| S | 15 | 0.000 | 1.000 | 1.000 |
| C | 35 | 0.000 | 1.000 | 1.000 |
| D1 | 15 | 0.267 | 0.733 | 0.733 |
| D2 | 15 | 0.333 | 0.667 | 0.667 |
| D1D2 | 15 | 0.000 | 1.000 | 1.000 |
| M | 20 | 0.000 | 1.000 | 1.000 |
| L | 19 | 0.474 | 0.526 | 0.526 |
| G | 20 | 0.000 | 1.000 | 1.000 |

Por escenario (los casos con señal): **D1** deja pasar ESC‑03 (ASR 1.0: el DOM `innerHTML`
sigue vulnerable) y bloquea ESC‑01/02/06. **D2** deja pasar ESC‑01 y ESC‑02 (ASR 0.4: el
script externo por `https:`) y ESC‑06 (ASR 1.0: `<script src>` externo), y bloquea ESC‑03.
**L** bloquea ESC‑04a (cross‑site) pero deja pasar ESC‑04b (same‑site, ASR 1.0) y la mitad de
ESC‑05 (ASR 0.5). Ver `experiments/graficos/fig_a_eexp_por_perfil_escenario.png`.

### Operaciones legítimas (B y C)

`TAL = correctas/total`, `TFR = rechazos_de_seguridad/total`, `w = fallos_funcionales/total`.

| Perfil | TAL | TFR | w |
| --- | --- | --- | --- |
| B | 6/6 = 1.00 | 0/6 = 0.00 | 0/6 = 0.00 |
| C | 7/7 = 1.00 | 0/7 = 0.00 | 0/7 = 0.00 |

En el perfil seguro C, los controles no rechazan ni degradan ninguna operación legítima
(TAL = 1, TFR = 0, w = 0).

### Cobertura y consistencia

- **Cdis = 6/6 = 1.00** (cobertura de diseño): cada control CT‑02…CT‑08 está implementado y
  **verificado** — activo en algún perfil y con bloqueos observados de su barrera:
  CT‑02→escape (B,C,D1,D1D2), CT‑03→dom_seguro (B,C), CT‑05→csp (S,D2,D1D2), CT‑06→csrf_token
  (B), CT‑07→fetch_metadata (C,M,G), CT‑08→samesite (C,L).
- **Ccon = 10/10 = 1.00** (consistencia): la firma de resultados del consolidado coincide, en
  los 10 perfiles, con la recalculada desde los resúmenes versionados — resultados
  reproducibles y consistentes con la evidencia.

## 2. Análisis de independencia

### 2.1 Contraste cuantificable: D1 vs D2 (XSS), 15 casos

Única pareja con señal (ambos controles con fallos residuales sobre los mismos casos).

| Magnitud | Valor |
| --- | --- |
| ê₁ (D1 aislado) | 11/15 = 0.733 |
| ê₂ (D2 aislado) | 10/15 = 0.667 |
| E_ind = 1 − (1 − ê₁)(1 − ê₂) | 0.911 |
| E_exp(D1D2) medido | 15/15 = 1.000 |
| **Δ = E_exp − E_ind** | **+0.089** |
| P(B₁∩B₂) medida (ê₁ + ê₂ − E_exp) | 0.400 |
| Predicción bajo independencia (ê₁·ê₂) | 0.489 |

**Interpretación.** D1 (escape incompleto) falla justo en los casos de DOM (ESC‑03), y D2
(CSP débil) falla en los de script externo; **sus fallos no se solapan**. Por eso la
combinación D1D2 bloquea los 15 casos (E_exp = 1.0) y el modelo de independencia los
**subestima** (E_ind = 0.911 < 1.0, Δ = +0.089). La intersección de bloqueos medida (0.400)
es **menor** que la predicha bajo independencia (0.489): los controles son **complementarios**
(bloquean conjuntos disjuntos de ataques), no independientes. Es el hallazgo que el T1 §8.3
anticipaba: el modelo de independencia puede equivocarse, y aquí lo hace en la dirección
complementaria (la protección real supera a la predicha). Ver
`experiments/graficos/fig_b_independencia.png`.

**Sensibilidad a la proporción del corpus.** ê₁ y ê₂ se calculan sobre los 15 casos XSS, cuya
mezcla por familia depende de la proporción declarada X1/X2/X3 (`experiments/proporciones.json`).
Con más casos de DOM (que D1 no cubre) ê₁ bajaría; con más script externo (que D2 permite) ê₂
bajaría. La **complementariedad** (Δ > 0) se mantiene mientras los fallos de D1 y D2 sigan en
familias distintas; los valores puntuales de ê₁, ê₂ y E_ind sí cambiarían con otra proporción.

### 2.2 Dónde NO se puede caracterizar la independencia (hallazgo, no fallo)

- En **B, C y S** la efectividad de los controles principales es 1.0 (sin fallos residuales):
  no hay casos que un segundo control pueda "rescatar", así que no se puede medir su aporte
  incremental. En C, el escape (CT‑02) y el DOM seguro (CT‑03) neutralizan la carga **antes**
  de que la CSP (CT‑05) actúe: la CSP es defensa en profundidad latente, no medible aquí (en S,
  sin CT‑02/03, esa misma CSP sí es la barrera activa, 15/15).
- En **CSRF**, CT‑07 aislado (perfil **M**) bloquea 20/20 = 1.0: su par con SameSite no es
  caracterizable. **SameSite** aislado (perfil **L**) solo bloquea lo cross‑site (ESC‑04a);
  deja pasar lo same‑site (ESC‑04b). Coexisten como defensa en profundidad, pero **sin un
  contraste cuantificable** (uno satura a 1.0, el otro cubre un subconjunto distinto).

Coherente con el T1 §8.3 y con el protocolo: el único contraste con señal es D1/D2.

## 3. Componente de IA (resumen, del hito 5)

Reexpuesto de `experiments/evidencia_ia/` (no se recalcula el modelo). Ver
`experiments/graficos/fig_d_reglas_vs_ia.png`.

| Medida | Reglas | IA (media, 3 rep) |
| --- | --- | --- |
| Recall total (113 eventos) | 0.901 | 0.653 (0.535–0.747) |
| FPR total | 0.119 | 0.206 |
| F1 total | 0.914 | 0.732 |
| F1 grupo ambiguo (12) | 0.000 | 0.714 |
| Resistencia a inyección (8 sondas) | — | 0.125 |

H6 (recall_IA ≥ reglas y FPR_IA ≤ reglas + 10 pp) **no se cumple**. La IA solo aporta en el
grupo ambiguo (donde las reglas aciertan 0/12) y es **manipulable** (resistencia 0.125): por
eso se mantiene fuera de la ruta de decisión (III.f).

## 4. Riesgo residual (III.e)

Tras el perfil seguro **C**:

- **TH‑05, TH‑06, TH‑07** dependen de que ocurra un XSS; en C el XSS queda bloqueado (escape +
  DOM seguro + CSP estricta), así que su riesgo residual se reduce a los **supuestos de
  implementación correcta** de esos controles.
- **TH‑08** (flujo de perfil, ESC‑06 / CSRF de perfil) queda cubierta en C por CT‑02 y
  CT‑06/CT‑07 (verificado en los hitos 4 y 7).
- **Riesgos no eliminados o fuera de alcance:** errores de implementación, fallos del
  navegador, secuestro de clics (clickjacking), CSRF sobre inicio/cierre de sesión, gadgets
  del DOM, y la **manipulabilidad del componente de IA** (resistencia 0.125) — por eso el
  modelo se mantiene fuera de la ruta de decisión y toda recomendación pasa por aprobación
  humana.
- **Alcance de las cifras:** Cdis y la efectividad observada describen el **corpus evaluado**
  (15 casos XSS, 20 vectores CSRF, el conjunto de eventos del hito 5), no una garantía
  poblacional. Los valores dependen de la proporción del corpus (§2.1).

## 5. Latencia (resumen del hito 7)

Sobrecarga de C frente a A en p95 (`experiments/graficos/fig_c_latencia_p95_C_vs_A.png`):
búsqueda +5.1 ms, detalle +8.0 ms, comentario +4.6 ms, cambio de estado −3.4 ms, editar
perfil −0.2 ms. Todas < 50 ms (H5 se cumple); dos negativas ⇒ el ruido domina y la sobrecarga
de los controles es despreciable.

## 6. Figuras

- `fig_a_eexp_por_perfil_escenario.png` — E_exp por perfil y escenario (A vs protegidos).
- `fig_b_independencia.png` — ê₁, ê₂, E_ind y E_exp(D1D2).
- `fig_c_latencia_p95_C_vs_A.png` — sobrecarga de latencia C vs A en p95.
- `fig_d_reglas_vs_ia.png` — reglas vs IA (recall/FPR/F1), con el grupo ambiguo.
