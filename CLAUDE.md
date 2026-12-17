# CLAUDE.md

## Distribución de modelos y coordinación

Esta distribución complementa las instrucciones de cada hito; no reemplaza su alcance ni sus criterios de aceptación.

- Opus (conversación principal) comprende el encargo, delimita el trabajo y coordina.
- La búsqueda extensa de archivos y símbolos se delega a `explorador-haiku` (Haiku, solo lectura).
- La implementación y las correcciones se delegan a `implementador-sonnet` (Sonnet).
- Opus revisa el código resultante, su correspondencia con los requisitos y la evidencia de las pruebas.
- Si encuentra problemas, devuelve a Sonnet correcciones concretas y revisa nuevamente.
- Sonnet prepara el borrador del informe; Opus lo revisa antes de entregarlo.
- Opus evita asumir directamente la implementación de la aplicación.
- No se ejecutan dos implementadores modificando los mismos archivos.
- Cada delegación recibe el contexto y las restricciones necesarios; no se supone que el subagente conoce toda la conversación.
