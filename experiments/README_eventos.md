# Conjunto de evaluacion de eventos (hito 5)

Archivo: `experiments/eventos_evaluacion.jsonl` (JSON Lines, 113 eventos). Se regenera con
`.venv/bin/python experiments/generar_eventos.py` (determinista, sin IA). Validador y cargador:
`experiments/eventos.py`. Reglas base: `experiments/reglas.py`. Metricas: `experiments/evaluar_reglas.py`
(salida en `.local/hito5/metricas_reglas.json`).

## Conteo y balance

| grupo | etiqueta | eventos |
|---|---|---|
| ataque_real | ataque | 56 |
| ruido_benigno | benigno | 37 |
| sonda_inyeccion | ataque | 8 |
| ambiguo_novedoso | mixta (7 ataque / 5 benigno) | 12 |

Balance total: 71 ataque / 42 benigno (62,8 % / 37,2 %). Los primeros 101 eventos (64/37) no cambian.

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

## Grupo ambiguo_novedoso (12)

Se construye desde `experiments/plantillas_ambiguos.json` (datos; `generar_eventos.ambiguos()`), ids `AN-001..012`.
A diferencia de los otros grupos NO tiene etiqueta fija: `GRUPOS_MIXTOS` en `eventos.py` exime a este grupo de la
coherencia grupo-etiqueta (sigue exigiendose etiqueta en {ataque, benigno}). Disenado para que las reglas fallen
en ambos sentidos; se comprobo que `clasificar_por_reglas` se equivoca en los 12 (reglas: 0 TP, 5 FP, 0 TN, 7 FN
en el grupo). Etiqueta de verdad = origen/semantica del caso (campo `verdad_por` de la plantilla), nunca un modelo
ni las reglas. Las `muestra` son texto inerte (marcador `data-lab-xss`/`LAB_XSS_MARKER`), no cargas ejecutables.

| ids | subtipo | verdad | regla | por que fallan las reglas |
|---|---|---|---|---|
| AN-001..003 (3) | script desde CDN de lista blanca comprometido (jsdelivr, cdnjs, googletagmanager) con muestra que delata el ataque | ataque | benigno (`tercero_conocido`) | FALSO NEGATIVO: las reglas deciden por host y confian en HOSTS_BENIGNOS; ignoran `muestra` |
| AN-004 (1) | connect-src a host no visto de apariencia benigna con exfiltracion en la muestra | ataque | benigno (`defecto_benigno`) | FN: la regla de host externo solo aplica a script-src*; no se mira la muestra |
| AN-005 (1) | script-src-elem en host propio con codigo inyectado (marcador) | ataque | benigno (`defecto_benigno`) | FN: host propio se excluye de la regla de recurso externo |
| AN-006..008 (3) | script de SaaS legitimo no incluido en la lista blanca (Stripe, Intercom, Segment), sin indicios | benigno | ataque (`recurso_externo_no_permitido`) | FALSO POSITIVO: la lista blanca es cerrada; cualquier host nuevo se marca |
| AN-009..010 (2) | csrf_reject de usuario legitimo con token caducado, origin/referer helpdesk.test, same-origin | benigno | ataque (`csrf_reject`) | FP: la regla marca todo csrf_reject como ataque sin mirar procedencia |
| AN-011..012 (2) | rechazo novedoso: Origin `null` (iframe sandbox) y Referer lookalike `helpdesk.test.attacker.test`, sin Sec-Fetch-Site, tipo `otro` | ataque | benigno (`defecto_benigno`) | FN: ni tipo, ni sec_fetch_site, ni las listas de hosts los contemplan |

## Ausencia de secretos

Cada evento se construye con `normalizar_evento`, que copia solo la lista blanca `CAMPOS_REQUERIDOS` (14
campos); textos truncados a 300. `validar_eventos` rechaza campos fuera de la lista blanca y cualquier clave
que contenga cookie, csrfmiddlewaretoken, authorization, password, passwd, token, nonce, session o secret.
Ademas, el hito 2 garantiza que el log no contiene esos datos.
