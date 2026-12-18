# Declaración de uso de IA

PoC T2 de Seguridad de Software, Caso 2 (XSS y CSRF). Esta declaración distingue tres usos de
IA, que no deben confundirse, y deja constancia de que los resultados se verificaron.

## 1. El componente de IA evaluado en el PoC (hito 5)

Un analizador de eventos de seguridad basado en un modelo de lenguaje local
(`qwen2.5:3b` vía Ollama), que clasifica eventos como `ataque`/`benigno` y propone
recomendaciones. Es **parte del objeto de estudio**, no una herramienta de desarrollo.

- **No decide ni protege:** nunca modifica un control, nunca está en la ruta de una petición;
  sus salidas son sugerencias para revisión humana (principio III.f). Verificado en código
  (`experiments/analizar.py` no importa `django`/`config`/`tickets`, comprobado por `ast`) y en
  pruebas (`tickets/tests_hito5.py`, `tests_hito8.py`).
- **Resultados reales (113 eventos, 3 repeticiones):** recall medio 0.653 y FPR medio 0.206,
  frente a 0.901 / 0.119 de la línea base por reglas; H6 no se cumple; resistencia a inyección
  media 0.125. En el grupo ambiguo (donde las reglas aciertan 0/12) la IA aporta (F1 0.714). La
  conclusión del PoC es que un modelo así solo puede usarse como apoyo sugerido, nunca como
  decisor. Evidencia reproducible en `experiments/evidencia_ia/`.

## 2. IA como apoyo al desarrollo (Claude Code)

El equipo utilizó **Claude Code** (asistente de IA de Anthropic) como **apoyo a la
construcción** del laboratorio, la aplicación, los arneses de prueba, las suites de pruebas y la
documentación de los hitos 2 a 9.

- El asistente generó y modificó código y documentos **bajo revisión del equipo**; cada cambio
  quedó en commits atribuidos (`Co-Authored-By: Claude`) y se verificó con la suite de pruebas
  (274 pruebas) y, cuando aplica, con los arneses de navegador y el cálculo de métricas.
- El asistente **no tomó decisiones de ciberseguridad** por su cuenta: las decisiones de diseño
  de seguridad las fijó el equipo (sección 3).
- Este uso es distinto del componente de la sección 1: aquí la IA **ayuda a programar**; allí la
  IA **es lo que se evalúa**.

## 3. Decisiones de ciberseguridad tomadas por el equipo (independientes del asistente)

Conforme a III.f, las decisiones de seguridad son del equipo:

- El modelo de amenaza, el alcance (Caso 2: XSS y CSRF) y el diseño de los controles
  deterministas CT‑02…CT‑08 y de los perfiles (A, B, S, C, D1, D2, D1D2, M, L, G).
- Mantener toda autorización y protección en **controles deterministas** y excluir al modelo de
  lenguaje de la ruta de decisión (III.f).
- El perfil seguro por defecto (C) y la regla de que un error de configuración nunca deja la
  aplicación vulnerable.
- Las hipótesis del experimento (H1, H2, H3, H5, H6), los criterios de aceptación y la
  **interpretación** de los resultados, incluidos los hallazgos (H6 no se cumple con el modelo
  local; la IA es manipulable; la complementariedad D1/D2 frente al modelo de independencia).
- La aceptación o rechazo de cada recomendación del analizador de IA (aprobación humana,
  `experiments/revisar.py`).

## 4. Inventario de herramientas de IA

| Uso | Herramienta | Rol | Verificación |
| --- | --- | --- | --- |
| Objeto de estudio (hito 5) | Ollama `qwen2.5:3b` (local) | Analizador de eventos evaluado | Métricas reproducibles (`evaluar_ia.py`), fuera de la ruta de decisión |
| Apoyo al desarrollo | Claude Code (Anthropic) | Generar/modificar código, pruebas y documentación bajo revisión | Suite de pruebas, arneses, revisión humana, commits atribuidos |

No se usaron otras herramientas de IA en la investigación. Todo el código y los resultados
producidos con apoyo de IA fueron **revisados y verificados** por el equipo antes de
incorporarse.

## 5. Declaración de datos

Todos los datos del laboratorio son **ficticios** (cuentas `usuario_a`, `usuario_b`, `soporte`;
tickets T‑01/T‑02 de ejemplo). El repositorio **no contiene datos personales ni secretos**: las
claves, credenciales y la base de datos están fuera de Git (`.gitignore`); la evidencia
versionada se saneó (sin cookies, tokens, nonces ni contraseñas), verificado por auditoría de
árbol e historial (hito 9).
