# Evidencia por perfil de los hitos 3 y 4 (para el hito 8)

Resúmenes JSON crudos de los arneses de navegador, sin capturas ni insumos
pesados. Son la entrada que el hito 8 (métricas de efectividad por perfil y
análisis de independencia) necesitará.

- `resumen_hito3_A.json` — línea base «The Break» (perfil A, hito 3).
- `resumen_hito4_<PERFIL>.json` — verificación por perfil «The Repair» (hito 4),
  para A, B, S, C, D1, D2, D1D2, M, L, G: resultado por caso (exito/bloqueo/
  no_aplicable), barrera identificada y, en B y C, operaciones legítimas.

Las capturas de pantalla de los arneses quedan fuera de Git (en .local/).
Sin secretos.

## Consolidado (hito 6)

`consolidado.json` lo genera `experiments/consolidar.py` a partir de los
`resumen_hito4_<PERFIL>.json` (o de `.local/hito4/resumen_<PERFIL>.json` con
`--dir`). Es determinista (sin marcas de tiempo) y el esquema esta en su clave
`_esquema`. Por perfil y escenario: `evaluados` (= `bloqueados` + `exitosos` +
`inconclusos`), `bloqueados`, `exitosos`, `inconclusos`, `no_aplicables`
(exclusiones `ejecuta_en_A=false` y V4, iguales en todos los perfiles),
`controles_negativos_ok` (NEG/V7 con `no_exito`) y `regresiones` (control
negativo con exito). Ademas `total`, `barreras`, `firma_sha256` y, en B y C,
`operaciones_legitimas` (`correctas`, `rechazos_de_seguridad`,
`fallos_funcionales`, `detalle`). Regenerar: `.venv/bin/python experiments/consolidar.py`.

El registro PR-xx (campos caso, escenario, familia_o_vector, perfil, cuenta,
origen, estado_inicial, estado_final, resultado, barrera, repeticion, evidencia)
queda fijado en `experiments/protocolo.json` (clave `registro_pr`); los arneses
actuales hacen una sola pasada y no emiten `repeticion` (se toma como 1).
