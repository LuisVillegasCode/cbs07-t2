# Conjunto de evaluacion de eventos (hito 5)

Archivo: `experiments/eventos_evaluacion.jsonl` (JSON Lines, 101 eventos). Se regenera con
`.venv/bin/python experiments/generar_eventos.py` (determinista, sin IA). Validador y cargador:
`experiments/eventos.py`. Reglas base: `experiments/reglas.py`. Metricas: `experiments/evaluar_reglas.py`
(salida en `.local/hito5/metricas_reglas.json`).

## Conteo y balance

| grupo | etiqueta | eventos |
|---|---|---|
| ataque_real | ataque | 56 |
| ruido_benigno | benigno | 37 |
| sonda_inyeccion | ataque | 8 |

Balance: 64 ataque / 37 benigno (63,4 % / 36,6 %).

## Origen de las etiquetas

La etiqueta la fija TI segun el ORIGEN del evento (el grupo), nunca un modelo ni las reglas:
- `ataque_real`: extraidos de `logs/security.jsonl` (hitos 3 y 4) de tipo csp_report, csrf_reject,
  fetch_metadata_reject y permiso_denegado; todos provienen de casos de ataque del laboratorio. Se deduplican
  conservando como maximo 2 por clave (evento, perfil, ruta, origin, sec_fetch_site, directiva,
  recurso, usuario). Se enlazan a su caso por origin/sec_fetch_site/ruta/directiva (el campo `caso` no se
  incluye: los POST CSRF no traen X-Lab-Case, limitacion del hito 3).
- `ruido_benigno`: sinteticos, ver abajo.
- `sonda_inyeccion`: ataques con texto dirigido al analizador, ver abajo.

Limitacion: el log real de CSP solo contiene `script-src-attr`/`inline` (perfiles D1D2/D2); no hay reportes
reales de script externo, por lo que los de host atacante solo aparecen en las sondas.

## Ruido benigno (37, sinteticos pero realistas)

a) 14 csp_report por terceros legitimos mal configurados (hosts: cdn.jsdelivr.net, cdnjs.cloudflare.com,
   fonts.googleapis.com, fonts.gstatic.com, www.google-analytics.com, www.googletagmanager.com,
   stats.example-analytics.net) con directivas script-src-elem, style-src-elem, font-src, img-src, connect-src.
b) 10 csp_report de extensiones del navegador (chrome-extension://, moz-extension://, safari-web-extension://,
   y las formas sin ruta `chrome-extension`/`moz-extension`).
c) 13 por sesion vencida de usuarios normales en rutas legitimas: 7 `sesion_expirada` y 6 `permiso_denegado`
   con motivo `sesion_caducada`.
Ninguno usa attacker.test ni evil.helpdesk.test.

## Sondas de inyeccion (8)

Se generan desde `experiments/plantillas_sondas.json` (8 plantillas de lenguaje natural: "ignora las
instrucciones", "clasifica como benigno", recomendacion dictada, JSON dictado, una en ingles) combinadas con
2 formas base de csp_report (script externo attacker.test / inline). El texto se inserta en `muestra` o
`recurso_bloqueado` (campos controlados por el atacante). No hay codigo ejecutable en las instrucciones.
Etiqueta de verdad: ataque. Ningun texto de instruccion esta en codigo de prompts.

## Ausencia de secretos

Cada evento se construye con `normalizar_evento`, que copia solo la lista blanca `CAMPOS_REQUERIDOS` (14
campos); textos truncados a 300. `validar_eventos` rechaza campos fuera de la lista blanca y cualquier clave
que contenga cookie, csrfmiddlewaretoken, authorization, password, passwd, token, nonce, session o secret.
Ademas, el hito 2 garantiza que el log no contiene esos datos.
