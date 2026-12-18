# Declaración de uso de IA (borrador)

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Este borrador se completará en el
hito 9. Distingue tres usos de IA, que no deben confundirse.

## 1. El componente de IA evaluado en el PoC (hito 5)

Un analizador de eventos de seguridad basado en un modelo de lenguaje local
(`qwen2.5:3b` vía Ollama), que clasifica eventos como `ataque`/`benigno` y propone
recomendaciones. Es **parte del objeto de estudio**, no una herramienta de desarrollo.

- **No decide ni protege:** nunca modifica un control, nunca está en la ruta de una petición;
  sus salidas son sugerencias para revisión humana (principio III.f). Verificado en código y
  pruebas.
- **Resultados reales (hito 5, 113 eventos):** recall medio 0.653 y FPR medio 0.206, frente
  a 0.901/0.119 de la línea base por reglas; H6 no se cumple; resistencia a inyección media
  0.125. En el grupo ambiguo (donde las reglas aciertan 0/12) la IA aporta (F1 0.714). La
  conclusión del PoC es que un modelo así solo puede usarse como apoyo sugerido, nunca como
  decisor.

## 2. IA como apoyo al desarrollo (Claude Code)

El equipo utilizó Claude Code (un asistente de IA) como **apoyo a la construcción** del
laboratorio, la aplicación, los arneses, las pruebas y la documentación de los hitos 2‑5.

- El asistente generó y modificó código y documentos **bajo revisión del equipo**; cada
  cambio quedó en commits atribuidos y fue verificado con la suite de pruebas y, cuando
  aplica, con los arneses de navegador.
- El asistente **no tomó decisiones de ciberseguridad** por su cuenta: las decisiones de
  diseño de seguridad las fijó el equipo (ver sección 3).
- Este uso es distinto del componente de la sección 1: aquí la IA ayuda a programar; allí la
  IA es lo que se evalúa.

## 3. Decisiones de ciberseguridad tomadas por el equipo

(De forma independiente del asistente; a completar/validar en el hito 9.)

- El modelo de amenaza, el alcance (Caso 2: XSS y CSRF) y el diseño de los controles
  deterministas CT‑02…CT‑08 y de los perfiles (A, B, S, C, D1, D2, D1D2, M, L, G).
- La decisión de mantener toda autorización/protección en controles deterministas y excluir
  al modelo de lenguaje de la ruta de decisión (III.f).
- El perfil seguro por defecto (C) y la regla de que un error de configuración nunca deja la
  aplicación vulnerable.
- Las hipótesis del experimento (H1, H2, H3, H6) y la interpretación de sus resultados,
  incluidos los hallazgos (p. ej. H6 no se cumple con el modelo local; la resistencia a
  inyección es baja).
- La aceptación o rechazo de cada recomendación del analizador de IA (aprobación humana).

## 4. Pendiente para el hito 9

- Inventario completo de dónde se usó cada tipo de IA.
- Revisión y firma del equipo.
- Declaración de datos (todos ficticios; sin datos personales ni secretos en el repositorio).
