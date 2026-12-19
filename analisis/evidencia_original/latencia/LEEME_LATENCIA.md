# LEEME_LATENCIA — Archivos originales de latencia del informe T2

Archivos originales de latencia que respaldan los resultados del informe T2 (CBS07, Grupo 4,
Caso 2). **No** se ejecutó `latencia.py`/`latencia.sh`, ni la aplicación, el navegador o el
modelo; los percentiles se **recalcularon por lectura** sobre los archivos existentes, sin
sobrescribirlos.

## Corrida identificada

La medición definitiva es la corrida con marca **`20261218-141742`** (generada el
2026-12-18 ~14:17 UTC), que coincide con el `generado_utc` del resumen versionado
`experiments/evidencia_perfiles/latencia.json` (14:17:42). Los archivos por perfil
(`…-141724/141732/141741`) son de esa misma corrida y son más grandes (N=20) que los pilotos
previos (09:0x–09:2x, N=5), que **no** son los del informe.

## Archivos incluidos (nombres y contenido originales)

| Archivo en el ZIP | Origen | Perfil | Fecha registrada (`generado_utc`) | W | N | pilotaje | vía | cuenta |
|---|---|---|---|---|---|---|---|---|
| `originales/latencia_A_20261218-141724.json` | `.local/latencia/` | A | 2026-12-18T14:17:24Z | 3 | 20 | false | Caddy, TLS activa | soporte |
| `originales/latencia_B_20261218-141732.json` | `.local/latencia/` | B | 2026-12-18T14:17:32Z | 3 | 20 | false | Caddy, TLS activa | soporte |
| `originales/latencia_C_20261218-141741.json` | `.local/latencia/` | C | 2026-12-18T14:17:41Z | 3 | 20 | false | Caddy, TLS activa | soporte |
| `originales/resumen_20261218-141742.json` | `.local/latencia/` | A,B,C | 2026-12-18T14:17:42Z | 3 | 20 | — | — | — |
| `latencia_resumen_versionado.json` | `experiments/evidencia_perfiles/latencia.json` | A,B,C | 2026-12-18T14:17:42Z | 3 | 20 | — | — | — |

`latencia_resumen_versionado.json` es **byte a byte idéntico** a `originales/resumen_20261218-141742.json`
(es la copia versionada en el repo). Cada archivo por perfil contiene las muestras individuales
en `operaciones.<op>.muestras_ms` (20 por operación).

## Número de muestras por operación

Las 5 operaciones (`busqueda`, `detalle`, `comentario`, `cambio_estado`, `editar_perfil`) tienen
**20 muestras válidas** (`n_validas = len(muestras_ms) = 20`) en los tres perfiles. Calentamiento
W=3 (no registrado). Estado HTTP esperado: 200 en búsqueda/detalle, 302 en comentario/
cambio_estado/editar_perfil (POST sin seguir la redirección).

## Correspondencia con el resumen (recalculada por lectura)

Método: **percentil por rango más cercano**; con N=20, `p95 = ceil(0.95·20) = 19`.º valor de las
muestras ordenadas. Recalculado desde `muestras_ms`, coincide **exactamente** con los p95
publicados:

| Operación | p95 A (calc = publicado) | p95 C (calc = publicado) |
|---|---|---|
| búsqueda | 15.568 | 20.657 |
| detalle | 16.031 | 24.042 |
| comentario | 71.363 | 75.967 |
| cambio_estado | 67.507 | 64.062 |
| editar_perfil | 64.161 | 63.958 |

(Perfil **B** pertenece a la misma corrida 14:17; sus p95 son 13.779 / 16.25 / 67.75 / 64.1 /
64.36, no aparecen en la tabla A/C del informe pero quedan incluidos como muestras de la misma
evaluación.) **Sin diferencias** entre lo recalculado y lo publicado.

## Nota de «pilotaje» en el resumen (punto 4)

El resumen (y su copia versionada) declara `tipo: "medicion"`, `W=3`, `N=20`, y cada archivo por
perfil tiene `pilotaje: false` (la corrida usó la configuración `latencia` de `protocolo.json`, no
`latencia_piloto`). Sin embargo el campo `nota` dice *«Pilotaje del hito 6 (N pequeño): NO es la
medición definitiva (hito 7)»*.

Con la evidencia disponible, esa nota es un **texto fijo heredado**, no un dato de la corrida: en
`experiments/latencia.py` el campo `nota` está **escrito como literal constante**
(línea ~217) en el constructor del resumen, con independencia del modo de ejecución, mientras que
el campo `tipo` **sí** se calcula (`"medicion"` salvo que todos los perfiles sean pilotaje). Por
tanto:

- Los **datos** (N=20, `pilotaje:false`, `tipo:"medicion"`, marca 14:17:42 = la del resumen
  versionado) corresponden a la **medición definitiva** del hito 7.
- La **cadena `nota`** es incorrecta/desactualizada (quedó de la fase de pilotaje del hito 6) y
  contradice al resto del archivo.

No se corrige aquí (por indicación). La corrección mínima posterior sería ajustar esa `nota` para
que refleje `tipo`/`pilotaje` (o eliminarla), sin tocar las muestras ni los percentiles.

## No encontrado / no aplicable

- No se buscó ni incluyó ninguna corrida reconstruida a partir de percentiles; todas las cifras
  salen de `muestras_ms` reales.
- Los pilotos N=5 (`…-0907xx/0914xx/0921xx`) existen en `.local/latencia/` pero **no** son los del
  informe; se omiten a propósito.
