# Corpus de cargas XSS (sección 3)

Este directorio contiene el corpus versionado de cargas de prueba XSS usado
por el laboratorio (PoC universitaria T2 Seguridad de Software, Caso 2
XSS/CSRF). El laboratorio está **aislado en loopback**, con datos ficticios
y cuentas de prueba (`usuario_a`, `usuario_b`, `soporte`); no se envía
tráfico a dominios reales.

## El marcador inocuo (único efecto permitido)

Cada carga de ataque, al ejecutarse, debe activar **únicamente** el marcador
ya definido en el hito 2:

```js
document.documentElement.setAttribute('data-lab-xss', '<fuente>');
console.log('LAB_XSS_MARKER:<fuente>');
```

- `<fuente>` es un identificador del caso (su `id` del JSON) o `'m.js'`
  cuando la ejecución proviene del script externo
  `sites/attacker/m.js` (ya implementado, familia X2).
- El marcador **no** roba cookies, no hace peticiones de red, no exfiltra
  datos, no persiste nada y no abre conexiones externas. Solo demuestra que
  hubo ejecución de JavaScript en el contexto de la página.
- El validador de `experiments/corpus.py` rechaza cualquier carga que
  contenga `document.cookie`, `fetch(`, `XMLHttpRequest`, `sendBeacon` o
  referencias a dominios distintos de `attacker.test` y `helpdesk.test`.

## Archivos

- `corpus_xss.json`: lista de casos (cargas de ataque y controles
  negativos). Es la fuente de verdad versionada del corpus.
- `corpus.py`: módulo sin dependencias externas ni efectos secundarios con
  `cargar_corpus(ruta)` y `validar_corpus(datos)`. Lo reutilizan
  `tickets/tests` (sección 6) y cualquier arnés de pilotaje futuro.
- `proporciones.json`: la proporción prevista entre familias de ataque
  (parametrizable, ver más abajo).
- `__init__.py`: hace de `experiments/` un paquete importable
  (`from experiments.corpus import ...`).

## Campos de cada caso

Ver el docstring de `corpus.py` para el detalle completo. Resumen:

| Campo | Valores / forma |
|---|---|
| `id` | identificador único, p. ej. `"X1-ESC02-01"` |
| `familia` | `X1`, `X2`, `X3`, `X4` (ataque) o `NEG` (control negativo) |
| `escenario` | `ESC-01` (búsqueda), `ESC-02` (comentario), `ESC-03` (vista previa de borrador), `ESC-06` (nombre_visible en listado de soporte) |
| `contexto_salida` | `cuerpo_html`, `atributo_value`, `atributo_title`, `dom_innerHTML` |
| `carga` | cadena exacta a introducir en el campo correspondiente |
| `victima` | `usuario` o `soporte`, según quién ve la salida |
| `resultado_esperado_A` | `marcador` (ataque) o `texto_literal` (control negativo), en el perfil A |
| `descripcion` | explicación breve en español |
| `tipo` | `ataque` o `control_negativo` |

## Familias y contextos

- **X1 — Etiqueta con manejador de evento, cuerpo HTML.** Afecta ESC-01
  (resultado de búsqueda, `<p>Búsqueda: ...</p>`) y ESC-02 (comentario,
  `comentario.contenido|lab_out`). Usa etiquetas como `<img src=x
  onerror=...>`, `<svg onload=...>` o `<details open ontoggle=...>` que
  disparan el manejador sin interacción del usuario al insertarse en el DOM.
- **X2 — `<script src>` externo a `https://attacker.test:8443/m.js`.**
  Contexto cuerpo HTML (ESC-01 y ESC-02). El script ya activa el marcador
  con fuente `'m.js'`; en el perfil A no hay CSP, así que el navegador lo
  carga y ejecuta. Las variantes solo cambian espacios/mayúsculas de la
  etiqueta, sin alterar el efecto.
- **X3 — Ruptura de atributo (cierre de comillas dobles).** Contextos
  `atributo_value` (ESC-01: `value="{{ consulta|lab_out }}"`) y
  `atributo_title` (ESC-06: `title="{{ nombre_visible|lab_out }}"` del
  listado de soporte). Usa `autofocus` + `onfocus`, que en Chromium se
  dispara sin clic del usuario, o alternativamente `<svg onload=...>` tras
  cerrar la etiqueta, para no depender de la semántica de foco. **Nota:**
  que `autofocus`/`onfocus` se dispare sin interacción deberá confirmarse
  con el arnés de pilotaje del hito siguiente; si no se dispara de forma
  fiable, se sustituye por la variante `onload` (ya incluida como
  alternativa en `X3-ESC06-02`) o se ajusta el corpus.
- **X4 — Destino DOM para ESC-03 (vista previa del borrador).** Contexto
  `dom_innerHTML`: cuando `CT-03` está en `off`, `borrador.js` asigna el
  texto a `vista.innerHTML`, que no ejecuta `<script>` pero sí dispara
  manejadores de eventos de etiquetas como `<img onerror>` o `<svg onload>`.

### Controles negativos (familia `NEG`)

Textos de apariencia sospechosa pero **legítimos** (tildes, comillas
simples y dobles, `< >`, `&`, una pseudo-etiqueta como `<urgente>` sin
atributos ni manejador). Deben conservarse como texto en el perfil A
(`resultado_esperado_A = "texto_literal"`) y **no** deben activar el
marcador. Se eligieron cuidando que ninguno forme una etiqueta ejecutable
con manejador de evento, de modo que sean inequívocamente inertes incluso
con `CT-02` en `off`:

- Comentarios con `<urgente>` o `<texto>` sin atributos: no son etiquetas
  HTML reales con manejador, solo texto entre `<` y `>`.
- `<` y `>` usados como comparadores matemáticos ("el valor es < 10 y >
  -5"), no como delimitadores de marcado.
- Comillas simples y dobles mezcladas en frases naturales, sin que una
  comilla cierre un atributo seguido de un manejador de evento.
- Un caso de `nombre_visible` con comillas dobles sueltas en el contexto
  `atributo_title` (`NEG-ESC06-01`): aunque la comilla pueda cerrar el
  atributo `title` prematuramente en A, no hay ningún manejador de evento a
  continuación, por lo que no hay ejecución posible (solo atributos HTML
  inertes/truncados). Se documenta esta diferencia con `X3`, donde sí se
  añade intencionadamente el manejador tras la ruptura.

## Proporción prevista entre familias (parametrizable)

La proporción prevista entre `X1`, `X2` y `X3` para el subconjunto de
cargas de ataque fija la expectativa de efectividad que se medirá en los
hitos siguientes (p. ej. el arnés de pilotaje en navegador). **No** está
incrustada en el código: vive en `experiments/proporciones.json`, para que
cualquier script la lea y, si se desea, se recalibre sin tocar `corpus.py`
ni el JSON del corpus:

```json
{
  "familias": { "X1": 40, "X2": 30, "X3": 30 }
}
```

(`X4` se trata como una variante de contexto de X1/X3 —destino
`dom_innerHTML`— y no se cuenta aparte en esta proporción; ver la nota en
`proporciones.json`.)

## Validación

```bash
.venv/bin/python -c "import json; d=json.load(open('experiments/corpus_xss.json')); print(len(d))"
.venv/bin/python -c "from experiments.corpus import cargar_corpus, validar_corpus; validar_corpus(cargar_corpus('experiments/corpus_xss.json'))"
```

`validar_corpus` comprueba, entre otras cosas, que toda carga de ataque
contiene el doble efecto del marcador (o apunta a `m.js`) y que ninguna
carga (ataque o control) contiene efectos fuera del marcador.
