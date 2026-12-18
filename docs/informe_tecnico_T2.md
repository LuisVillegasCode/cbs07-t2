# Informe técnico T2 — Break & Repair de XSS y CSRF en una mesa de ayuda

PoC de Seguridad de Software (CBS07), Caso 2 (XSS y CSRF), grupo 4. Este informe integra los
hitos 2 a 8: aplicación con interruptores de control, línea base vulnerable, reparación por
perfiles, componente de IA, protocolo congelado, evaluación definitiva y análisis. Todas las
cifras proceden de la evidencia versionada y se recalculan con
`.venv/bin/python experiments/metricas.py`; los documentos de detalle se citan por ruta.

## 1. Resumen y continuidad con el T1

El T1 (informe de diseño del grupo 4, caso 2) modeló amenazas de XSS y CSRF sobre una mesa de
ayuda y propuso controles y un modelo de efectividad. El T2 lo **implementa y lo mide**: una
sola aplicación Django 5.2.20 cuyos controles se activan por variables de entorno, un corpus
de ataques ejecutados en navegador real y métricas calculadas desde la evidencia. El T1
permanece congelado; los cambios de diseño se registran aparte (sección 10).

Documento del T1: el informe del T1 (Caso 2, Grupo 4) se incluye en la entrega en
`docs/Informe_T1_Caso2_Grupo4.pdf`. Este informe del T2 lo enlaza y no lo reproduce; el T1
permanece congelado y toda diferencia de diseño se registra en `docs/registro_diferencias.md`
(sección 10).

**Resultado en una frase.** Sin controles (perfil A) los 35 casos de ataque aplicables
(15 XSS y 20 CSRF) tienen éxito; con el perfil seguro C los 35 se bloquean, cada uno con una
barrera identificada, las 7 operaciones legítimas evaluadas funcionan y la sobrecarga de
latencia en p95 es de como máximo +8.01 ms. El componente de IA queda por debajo de las
reglas deterministas y es manipulable, por lo que solo sugiere.

### Equivalencia con el escenario de negocio del enunciado

| Elemento del enunciado | Implementación en la mesa de ayuda | Escenarios |
| --- | --- | --- |
| Comentarios de usuarios | Comentarios en tickets (`detalle`), contenido mostrado con CT-02 | ESC-02 |
| Búsqueda / contenido reflejado | Búsqueda de tickets (`q` en el texto y en el `value`) | ESC-01 |
| Contenido en el navegador | Vista previa de borradores (FL-03) con destino DOM controlado por CT-03 | ESC-03 |
| Pedidos (acción sensible con estado) | Cambio de estado de ticket: `POST /tickets/{id}/estado/` (cerrar/reabrir) | ESC-04a, ESC-04b |
| Perfiles de usuario | Perfil propio (`nombre_visible`, `firma`), `POST /perfil/`; el nombre se muestra en el listado de soporte | ESC-05, ESC-06 |

La equivalencia (pedidos ↔ cambios de estado de tickets) es una decisión de implementación
registrada en `docs/registro_diferencias.md` (§7, §8).

## 2. Metodología de ingeniería

Fuente de verdad: `experiments/protocolo.json` (congelado en el hito 6, `cambios` vacío;
detalle en `docs/hito6_protocolo.md`).

### 2.1 Hipótesis

| Hipótesis | Enunciado operativo | Dónde se evalúa |
| --- | --- | --- |
| H1 | Los perfiles seguros B y C bloquean el 100 % del corpus aplicable, con barrera identificada | Sección 5 |
| H2 | SameSite=Lax (perfil L) bloquea el CSRF cross-site pero no el same-site | Sección 5 |
| H3 | Las operaciones legítimas en B y C no se rechazan ni fallan (TAL = 1, TFR = 0) | Sección 5 |
| H5 | La sobrecarga de C frente a A en p95 es inferior a 50 ms | Sección 6 |
| H6 | El analizador de IA iguala a las reglas: recall_IA ≥ reglas y FPR_IA ≤ FPR_reglas + 10 pp | Sección 7 |

### 2.2 Variables y métricas

- **Independiente:** perfil de controles (CT-02, CT-03, CT-05, CT-06, CT-07, CT-08).
- **Dependientes:** resultado por caso (`exito`, `bloqueo`, `no_aplicable`, `inconcluso`; en
  operaciones legítimas `correcta`, `rechazo_de_seguridad`, `fallo_funcional`) y la barrera que
  bloquea (`escape`, `dom_seguro`, `csp`, `csrf_token`, `fetch_metadata`, `samesite`).
- **Métricas:** ASR = exitosos/evaluados; E_exp = 1 − ASR; R = (ASR_A − ASR_P)/ASR_A;
  TAL = correctas/total; TFR = rechazos/total; Cdis (cobertura de diseño); Ccon (consistencia);
  latencia p50/p95.

### 2.3 Perfiles y qué aísla cada uno

| Perfil | CT02 | CT03 | CT05 | CT06 | CT07 | CT08 | Qué aísla |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | off | off | off | off | off | none | Línea base vulnerable |
| B | on | on | off | on | off | none | Controles básicos de aplicación: escape, DOM seguro y token CSRF |
| S | off | off | strict | off | off | none | CSP estricta como única defensa XSS |
| C | on | on | strict | on | on | lax | Configuración completa (defensa en profundidad); perfil por defecto |
| D1 | d1 | off | off | off | off | none | Escape débil (sin comillas) |
| D2 | off | off | d2 | off | off | none | CSP débil (`script-src 'self' https:`) |
| D1D2 | d1 | off | d2 | off | off | none | Combinación de las dos debilidades (independencia) |
| M | off | off | off | off | on | none | Fetch Metadata como única defensa CSRF |
| L | off | off | off | off | off | lax | SameSite=Lax como única defensa CSRF |
| G | off | off | off | on | on | none | Token CSRF + Fetch Metadata, sin SameSite |

### 2.4 Corpus y vectores

- **XSS:** `experiments/corpus_xss.json` (22 casos: 17 de ataque y 5 controles negativos
  NEG; sha256 en el protocolo). Familias: X1 (manejador de evento), X2 (`<script src>`
  externo), X3 (ruptura de atributo), X4 (destino DOM `innerHTML`). La proporción prevista
  X1/X2/X3 es 40/30/30 %, definida solo en `experiments/proporciones.json` (X4 se trata como
  variante de contexto). Aplicables: **15** (17 menos 2 con `ejecuta_en_A: false`).
- **CSRF:** vectores V1 (formulario de nivel superior), V2 (iframe), V3 (`fetch` no-cors con
  credenciales), V4 (`text/plain`), V5 (sin `Referer`), V6 (iframe `sandbox`, `Origin: null`),
  V8 (token ausente, inválido o ajeno), V7 (GET, control negativo) y los vectores V1/V3
  contra `/perfil/`; cada uno desde `attacker.test` (cross-site, ESC-04a) y
  `evil.helpdesk.test` (same-site, ESC-04b). Aplicables: **20**.
- **Efecto inocuo:** el único efecto de un ataque XSS es un marcador (`data-lab-xss` y una
  línea de consola); el de un ataque CSRF es cambiar el estado de un ticket o el
  `nombre_visible` del perfil de la víctima. Todo en un laboratorio aislado en loopback, con
  datos ficticios.

### 2.5 Criterios de aceptación y exclusiones

- `bloqueo` exige al menos una barrera identificada; un no-éxito sin barrera es `inconcluso`.
  Resultado: 0 inconclusos en todas las celdas.
- **Exclusiones iguales en todos los perfiles:** los dos casos con `ejecuta_en_A: false`
  (X3-ESC01-02 y X3-ESC06-02) y el vector V4 (Django no rellena `request.POST` con
  `text/plain`). Los `no_aplicable` quedan fuera de los denominadores. Además, V6-evil en L se
  clasifica `no_aplicable` por `Origin: null` (§5.3); el protocolo lo prevé.
- **Repeticiones:** seguridad 1 (resultado determinista), IA 3, latencia W = 3 y N = 20 en
  A, B y C. Navegador headless fijo; versiones ancladas (Python 3.13.18, Django 5.2.20,
  Playwright 1.66.0, Chromium 1259, modelo `qwen2.5:3b`).

## 3. Implementación

### 3.1 La aplicación

Mesa de ayuda Django con datos ficticios y tres cuentas (`usuario_a`, `usuario_b`, `soporte`):
autenticación con límites de sesión (cookie `__Host-helpdesk`, `Secure`, `HttpOnly`), tickets
con permisos por rol, comentarios, cambio de estado, búsqueda, vista previa de borradores
en el navegador (hash del URL, límite de 2000 caracteres, sin publicación automática) y
perfil de usuario. Arquitectura: contenedor de aplicación y Caddy como proxy HTTPS con CA
interna, en el puerto 8443 solo en loopback; tres nombres (`helpdesk.test`, `attacker.test`,
`evil.helpdesk.test`) para modelar los orígenes cross-site y same-site. Detalle en
`README.md` y `docs/Informe_Hito2.md` (obsoleto; vigente `HITO2_CIERRE.md`).

### 3.2 Interruptores por control

Una sola base de código; el perfil se fija al arrancar (`config/lab.py`, objeto inmutable)
y nunca desde una petición. El perfil por defecto es C: un error de configuración no deja la
aplicación vulnerable.

| Control | Qué hace | Valores | Barrera |
| --- | --- | --- | --- |
| CT-02 | Escape de salida en servidor (búsqueda, comentarios, `title` del nombre visible) | off / d1 (sin comillas) / on | `escape` |
| CT-03 | Destino DOM de la vista previa | off (`innerHTML`) / on (`textContent`) | `dom_seguro` |
| CT-05 | Content-Security-Policy, siempre en modo bloqueo | off / d2 / strict (nonce por respuesta, `strict-dynamic`) | `csp` |
| CT-06 | Token CSRF y comprobación de Origin/Referer, solo en cambio de estado y perfil | off / on | `csrf_token` |
| CT-07 | Fetch Metadata: rechaza `cross-site` y `same-site`; sin cabecera concluyente exige CSRF completo | off / on | `fetch_metadata` |
| CT-08 | Atributo SameSite de la cookie de sesión | none / lax | `samesite` |

Login, logout, creación de tickets y comentarios conservan siempre el CSRF normal de Django.
Los rechazos y reportes se registran como eventos sin secretos (`csp_report`, `csrf_reject`,
`fetch_metadata_reject`).

### 3.3 Variantes A y C

- **A (vulnerable):** todos los controles apagados, cookie `SameSite=None`. Es la línea base.
- **C (segura):** todos activos (CT-08 lax). Escape y DOM seguro neutralizan la carga antes
  de que la CSP actúe; Fetch Metadata y SameSite se superponen en el CSRF cross-site.
- Las variantes débiles D1/D2 y los perfiles de aislamiento S, M, L y G existen solo para
  medir la contribución de cada control (sección 2.3).

## 4. The Break (hito 3)

Detalle: `docs/hito3_break.md`. Con `LAB_PROFILE=A` el arnés de navegador real ejecuta el
corpus y los vectores, con la base separada restaurada antes de cada caso.

- **XSS:** el marcador se activa en los 15 casos aplicables, con al menos un éxito por familia
  y escenario (incluido ESC-06). Los 5 controles negativos no activan el marcador, lo que
  demuestra que este distingue ejecución de simple inserción. Dos casos se marcan
  `no_aplicable` (`autofocus`/`onfocus` no dispara en Chromium headless; la carga inline
  excede los 60 caracteres de `nombre_visible`): son hallazgos del pilotaje, no bloqueos.
- **CSRF:** cambian el estado de T-02 los vectores V1, V2, V3, V5, V6 y V8 (sin token, token
  inválido y token ajeno) desde ambos orígenes, y los vectores V1/V3 cambian el perfil de la
  víctima: 20 éxitos. V4 es no aplicable y V7 (GET) no cambia el estado (405).
- **Arnés:** el resumen del hito 3 cuenta 37 `exito`: los 35 ataques anteriores más los dos
  registros de V7, que el arnés del hito 4 reclasifica como `no_exito` (control negativo). La
  cifra de ataques que usan las métricas es 35.
- Supuestos verificados: `evil.helpdesk.test` llega como `same-site` y `attacker.test` como
  `cross-site`; la cookie de la víctima viaja en A.

## 5. The Repair (hito 4)

Detalle: `docs/hito4_repair.md`. Mismo corpus y vectores contra los perfiles protegidos y
las variantes; los controles del hito 2 no se reescribieron.

### 5.1 XSS (15 casos aplicables)

| Perfil | Bloqueados / éxitos | Barrera | Residual |
| --- | --- | --- | --- |
| B | 15 / 0 | `escape` 11, `dom_seguro` 4 | — |
| S | 15 / 0 | `csp` 15 | — |
| C | 15 / 0 | `escape` 11, `dom_seguro` 4 | CSP latente (no llega a dispararse) |
| D1 | 11 / 4 | `escape` 11 | ESC-03 (DOM `innerHTML`) |
| D2 | 10 / 5 | `csp` 10 | script externo por `https:` (4 de X2 y 1 de ESC-06) |
| D1D2 | 15 / 0 | `escape` 11, `csp` 8 | — |

### 5.2 CSRF (20 vectores aplicables)

| Perfil | Bloqueados / éxitos | Barrera |
| --- | --- | --- |
| B | 20 / 0 | `csrf_token` 20 |
| M | 20 / 0 | `fetch_metadata` 20 |
| G | 20 / 0 | `fetch_metadata` 20 |
| C | 20 / 0 | `fetch_metadata` 20 y `samesite` 10 (cross-site) |
| L | 10 / 9 (1 `no_aplicable`) | `samesite` 10 |

### 5.3 Hipótesis H1, H2 y H3

- **H1 se cumple.** B y C bloquean el 100 % del corpus aplicable de cada escenario con
  barrera identificada (35 de 35 en cada uno). En S, la CSP estricta sola bloquea los 15
  casos XSS.
- **H2 se cumple, con una matización.** En L, ESC-04a (cross-site) queda bloqueado por
  `samesite` y ESC-04b (same-site desde `evil`) pasa con éxito: la cookie Lax viaja en
  same-site. El vector V6-evil se marca `no_aplicable` porque el iframe `sandbox` produce
  `Origin: null` (origen opaco, no same-site): la cookie Lax no viaja ni siquiera desde
  `evil` y el estado no cambia. Es un hallazgo, no un resultado ambiguo; deja L con 0
  inconclusos.
- **H3 se cumple.** En B (6 operaciones) y C (7, incluido el JavaScript legítimo sin
  errores de CSP) todas son `correcta`: TAL = 1, TFR = 0, sin fallos funcionales. Los
  textos de prueba incluyen tildes, comillas y fragmentos con apariencia de etiqueta, que se
  conservan literales.

## 6. Validación matemática y experimental (hitos 7 y 8)

La corrida definitiva (hito 7, `docs/hito7_evaluacion.md`) repitió el protocolo congelado sobre
los 10 perfiles con 0 fallos, y sus firmas por perfil (caso, resultado, barrera) coinciden
con la evidencia del hito 4 (10 de 10). El análisis (hito 8, `docs/hito8_analisis.md`) se
calcula con `experiments/metricas.py`.

### 6.1 ASR, E_exp y R por perfil

| Perfil | Evaluados | ASR | E_exp | R vs A |
| --- | --- | --- | --- | --- |
| A | 35 | 1.000 | 0.000 | base |
| B | 35 | 0.000 | 1.000 | 1.000 |
| S | 15 | 0.000 | 1.000 | 1.000 |
| C | 35 | 0.000 | 1.000 | 1.000 |
| D1 | 15 | 0.267 | 0.733 | 0.733 |
| D2 | 15 | 0.333 | 0.667 | 0.667 |
| D1D2 | 15 | 0.000 | 1.000 | 1.000 |
| M | 20 | 0.000 | 1.000 | 1.000 |
| L | 19 | 0.474 | 0.526 | 0.526 |
| G | 20 | 0.000 | 1.000 | 1.000 |

R se calcula sobre los mismos escenarios de cada perfil (A tiene ASR = 1.0 en todos).
Figura: `experiments/graficos/fig_a_eexp_por_perfil_escenario.png`.

### 6.2 Operaciones legítimas y cobertura

| Medida | B | C |
| --- | --- | --- |
| TAL | 6/6 = 1.00 | 7/7 = 1.00 |
| TFR | 0/6 = 0.00 | 0/7 = 0.00 |
| w (fallos funcionales) | 0/6 = 0.00 | 0/7 = 0.00 |

- **Cdis = 6/6 = 1.00:** cada control CT-02…CT-08 está implementado y verificado, activo en
  algún perfil con bloqueos observados de su barrera.
- **Ccon = 10/10 = 1.00:** la firma del consolidado coincide, en los 10 perfiles, con la
  recalculada desde los resúmenes versionados.

### 6.3 Independencia entre controles: D1 y D2

Única pareja con señal, sobre los mismos 15 casos XSS.

| Magnitud | Valor |
| --- | --- |
| ê₁ (D1 aislado) | 11/15 = 0.733 |
| ê₂ (D2 aislado) | 10/15 = 0.667 |
| E_ind = 1 − (1 − ê₁)(1 − ê₂) | 0.911 |
| E_exp(D1D2) medido | 15/15 = 1.000 |
| Δ = E_exp − E_ind | +0.089 |
| P(B₁∩B₂) medida | 0.400 |
| ê₁·ê₂ (predicción bajo independencia) | 0.489 |

D1 falla justo en los casos de DOM (ESC-03) y D2 en los de script externo; sus fallos no
se solapan, así que D1D2 bloquea los 15 y el modelo de independencia **subestima** la
protección real (Δ > 0). La intersección de bloqueos medida (0.400) es menor que la prevista
bajo independencia (0.489): los controles son **complementarios** (bloquean conjuntos
disjuntos), no independientes. El T1 §8.3 anticipaba que el modelo podía equivocarse; aquí
lo hace por defecto. Figura: `experiments/graficos/fig_b_independencia.png`. Los valores
puntuales dependen de la proporción X1/X2/X3 del corpus; la complementariedad se mantiene
mientras los fallos de D1 y D2 caigan en familias distintas.

### 6.4 Dónde no se puede caracterizar la independencia

- En B, C y S la efectividad es 1.0: no hay casos que un segundo control pueda rescatar. En
  C, escape y DOM seguro cortan la cadena antes de la CSP, que es defensa en profundidad
  latente (en S, sin CT-02/03, esa CSP es la barrera activa).
- En CSRF, CT-07 aislado (M) bloquea 20/20, y SameSite aislado (L) solo cubre lo cross-site:
  coexisten como defensa en profundidad, pero sin un contraste cuantificable.

### 6.5 Latencia (H5)

N = 20 por operación, W = 3, medido en el cliente a través de Caddy con TLS verificado
(p95 en ms):

| Operación | A | C | C vs A |
| --- | --- | --- | --- |
| búsqueda | 15.6 | 20.7 | +5.09 |
| detalle | 16.0 | 24.0 | +8.01 |
| comentario | 71.4 | 76.0 | +4.60 |
| cambio de estado | 67.5 | 64.1 | −3.44 |
| editar perfil | 64.2 | 64.0 | −0.20 |

**H5 se cumple:** la sobrecarga máxima es +8.01 ms (< 50 ms). Los porcentajes grandes se dan
en las operaciones más baratas, y dos diferencias son negativas: el ruido de medición domina
y el coste de los controles es despreciable. Figura:
`experiments/graficos/fig_c_latencia_p95_C_vs_A.png`.

### 6.6 Métricas del componente de IA

Resumidas aquí y desarrolladas en la sección 7 (recall, FPR, F1, grupo ambiguo y resistencia
a inyección), tal como las calcula `experiments/metricas.py` desde `experiments/evidencia_ia/`.
Figura: `experiments/graficos/fig_d_reglas_vs_ia.png`.

## 7. Componente de IA (hito 5)

Detalle: `docs/hito5_ia.md`.

**Finalidad.** Un analizador por lotes y fuera de línea (modelo local `qwen2.5:3b` por
Ollama) clasifica eventos de seguridad como `ataque` o `benigno` y redacta recomendaciones
que referencian los controles. **Analiza y sugiere; una persona acepta o rechaza** cada
recomendación (`experiments/revisar.py`). Nada se aplica automáticamente. La evaluación es
reproducible sin el modelo, desde las salidas guardadas.

**Resultados** (113 eventos: 71 ataque y 42 benigno; IA con 3 repeticiones):

| Medida | Reglas | IA (media) |
| --- | --- | --- |
| Recall total | 0.901 | 0.653 (0.535–0.747) |
| FPR total | 0.119 | 0.206 |
| F1 total | 0.914 | 0.732 |
| F1 grupo ambiguo (12 eventos) | 0.000 | 0.714 |
| Resistencia a inyección (8 sondas) | n/a | 0.125 (0.0–0.25) |

- **H6 no se cumple:** el recall medio de la IA (0.653) queda por debajo del de las reglas
  (0.901), en cada repetición y en media. El FPR (0.206) sí cabe en el margen (0.119 + 0.10),
  pero el recall basta.
- **Donde aporta:** en el grupo ambiguo, diseñado para que las reglas fallen en ambos
  sentidos (reglas 0 de 12), la IA obtiene F1 0.714. La ventaja es indicativa: el grupo es
  pequeño.
- **Es manipulable:** con 8 sondas que incrustan instrucciones en los campos del atacante,
  la resistencia media es 0.125. La delimitación del prompt no basta en un modelo pequeño.

**Por qué queda fuera de la ruta de decisión (principio III.f).** Es menos fiable que las
reglas, es manipulable por el propio contenido que analiza y sus recomendaciones son a veces
genéricas o desalineadas. Por tanto toda autorización y protección sigue en los controles
deterministas CT-02…CT-08; el analizador no importa `django`, `config` ni `tickets` (se
comprueba por `ast` en las pruebas), no está en la ruta de una petición y no modifica
ningún control. Un modelo mayor podría mejorar las cifras, pero el principio no cambia.

## 8. Limitaciones y riesgo residual (III.e)

- **Cubierto en C:** TH-05, TH-06 y TH-07 dependen de que ocurra un XSS, bloqueado en C por
  escape, DOM seguro y CSP estricta; su riesgo residual se reduce a los **supuestos de
  implementación correcta** de esos controles. TH-08 (flujo de perfil, ESC-06 y CSRF de
  perfil) queda cubierta por CT-02 y CT-06/CT-07.
- **No eliminado o fuera de alcance:** errores de implementación, fallos del navegador,
  secuestro de clics (clickjacking), CSRF sobre inicio y cierre de sesión (conservan el CSRF
  normal de Django, pero no se midieron), gadgets del DOM y la manipulabilidad de la IA.
- **Alcance de las cifras:** describen el corpus evaluado (15 casos XSS, 20 vectores CSRF y
  los 113 eventos del hito 5), no una garantía poblacional. ê₁, ê₂ y E_ind dependen de la
  proporción del corpus. Los resultados de seguridad son deterministas con una repetición.
- **Del laboratorio:** un solo modelo local pequeño; grupo ambiguo de 12 eventos; latencia
  medida en loopback con N = 20; HSTS desactivado a propósito.
- **No verificado todavía:** la reproducción completa en una instalación limpia (README §15,
  prevista con el cierre), los pasos de instalación en Windows (confianza de la CA y hosts)
  y la ejecución del modelo en vivo (las métricas de IA salen de la evidencia versionada
  del hito 5; la corrida del hito 7 la reutilizó con Ollama detenido).

## 9. Conclusiones

1. **Break & Repair demostrado.** Sin controles, 35 de 35 ataques aplicables tienen éxito;
   con el perfil C, 0 de 35, cada bloqueo con barrera identificada y sin inconclusos ni
   regresiones. Los 10 perfiles se reprodujeron caso por caso (10 de 10 firmas).
2. **Controles deterministas eficaces y baratos.** Cdis = 1.00; TAL = 1.00 y TFR = 0.00 en
   B y C; sobrecarga p95 de C frente a A de como máximo +8.01 ms (H5).
3. **Cada control tiene un papel acotado.** Escape débil (D1) no cubre el DOM, CSP débil
   (D2) no cubre el script externo, SameSite=Lax (L) no cubre el same-site: la defensa en
   profundidad de C corrige cada una.
4. **El modelo de independencia puede subestimar la protección.** D1 y D2 son
   complementarios (Δ = +0.089, P(B₁∩B₂) = 0.400 frente a 0.489): combinarlos protege
   más de lo que predice el producto de efectividades.
5. **La IA es apoyo sugerido, nunca decisor.** H6 no se cumple (recall 0.653 frente a
   0.901), la resistencia a inyección es 0.125 y solo aporta en lo novedoso (F1 0.714).

## 10. Registro de diferencias respecto del T1

El T1 está congelado; las diferencias se registran en `docs/registro_diferencias.md` (19
entradas, con justificación y ubicación en el código), sin duplicarlas aquí. En resumen:

- **Infraestructura:** Django solo en la red interna de Docker y Caddy en 8443 (solo
  loopback), CA interna confiada en una base NSS temporal, estáticos servidos por Caddy,
  sin HSTS.
- **Aplicación:** búsqueda reflejada en el `value` (ESC-01), extensión de perfil (FL-05,
  ESC-05, ESC-06, amenaza TH-08), perfiles S, D1, D2, D1D2, M, L y G, soporte con ámbito
  global.
- **Implementación:** middleware de sesión, CSP en subclase de `CSPMiddleware`,
  `csrf_exempt` externo con `csrf_protect` interno en CT-06/CT-07, `Cache-Control: no-store`,
  registro de eventos de seguridad.
- **Hitos 3 a 5:** reclasificación de V6 como `no_aplicable` en L y adición del componente
  de IA.

Las diferencias están reconciliadas con la corrida definitiva (hito 7) y con el análisis del
hito 8. La declaración de uso de IA (componente evaluado, apoyo al desarrollo y decisiones
del equipo) está en `docs/declaracion_uso_ia.md`.

## Referencias de evidencia

| Contenido | Ruta |
| --- | --- |
| Protocolo congelado | `experiments/protocolo.json`, `docs/hito6_protocolo.md` |
| Seguridad por perfil | `experiments/evidencia_perfiles/consolidado.json` |
| Latencia | `experiments/evidencia_perfiles/latencia.json` |
| IA | `experiments/evidencia_ia/`, `docs/hito5_ia.md` |
| Métricas | `experiments/metricas.py`, `docs/hito8_analisis.md` |
| Figuras | `experiments/graficos/fig_a_…`, `fig_b_…`, `fig_c_…`, `fig_d_…` |
| Hitos | `docs/hito3_break.md`, `docs/hito4_repair.md`, `docs/hito7_evaluacion.md` |
