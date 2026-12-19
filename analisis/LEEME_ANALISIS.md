# Recálculo del informe T2

Este complemento reproduce el análisis de evidencias existentes. No inicia Django, Docker,
Caddy, Playwright u Ollama ni ejecuta ataques nuevos. Desde la raíz del proyecto:

```bash
python3 analisis/recalcular.py
```

Solo requiere biblioteca estándar de Python 3. Guarda `analisis/resultados_reanalisis.json`.
Las herramientas originales se cargan como funciones, sin invocar sus CLI. La carpeta
`evidencia_original/` no se modifica. Para regenerar gráficos con Matplotlib/NumPy:

```bash
python3 analisis/regenerar_figuras.py
```

## Índice

| Ubicación | Contenido |
|---|---|
| `evidencia_original/seguridad/` | Resúmenes por caso y perfil, línea base y consolidado. |
| `evidencia_original/ia/` | Tres repeticiones de 113 eventos, métricas y registros de corrida. |
| `evidencia_original/latencia/` | Archivos A/B/C con 300 muestras, resumen y copia versionada. |
| `evidencia_original/corpus_xss.json` | 17 ataques y 5 controles negativos; 15 ataques ejecutables en A. |
| `evidencia_original/eventos_evaluacion.jsonl` | 113 eventos normalizados, etiquetas y grupos. |
| `evidencia_original/protocolo.json` | Protocolo original, exclusiones y versiones. |
| `evidencia_original/plantillas_*.json` | Sondas y grupo ambiguo construido. |
| `evidencia_original/metricas_previo.json` | Métricas anteriores para contraste. |
| `herramientas_originales/` | Consolidación y evaluación de IA originales usadas en recálculo. |
| `prompt_y_parametros.json` | Prompt extraído estáticamente y parámetros del analizador. |
| `resultados_reanalisis.json` | Resultados derivados y SHA-256 de todas las fuentes originales. |

## Transformación explícita

La única reclasificación es CSRF-V6-evil/L: la fuente mantiene no_aplicable y el reanálisis
lo conserva como inconcluso para atribución de barrera. El estado observado sigue abierto.
No es una nueva ejecución ni un undécimo bloqueo confirmado.

L: 20 casos; 10 bloqueos atribuidos por el arnés, 9 éxitos, 1 inconcluso.
ASR=0,450; E_exp=0,500; R=0,550. R mide reducción de éxito, no bloqueos confirmados.
E_exp se calcula como bloqueos/N, sin utilizar 1-ASR cuando existen inconclusos.

El script original experiments/metricas.py reproduce la clasificación original de L
(19 casos y E_exp=0,526). Este complemento reproduce el informe corregido sin sobrescribir
registros ni alterar controles. Las notas antiguas de pilotaje en latencia se conservan:
son literales heredados del generador. N=20, pilotaje=false y las muestras identifican
la medición utilizada, cuyos percentiles por rango más cercano coinciden con el resumen.

Los recuentos 6/6 de controles con señal y 10/10 de firmas no equivalen a Cdis/Ccon del T1.
La atribución de SameSite es inferida. La resistencia de IA usa reglas léxicas por sonda
y no garantiza recomendaciones seguras; los cinco errores de formato son FN.

## Edición final y recomendaciones

El punto de entrada vigente es `../README.md`, edición `T2-G4-C2-20261218-r2`.
El código completo recibido está conservado sin cambios en `../codigo_base_8a4d87c/`.
No se generó un commit ni se sincronizó GitHub. Para reproducir la extracción de
cinco recomendaciones existentes y sus juicios documentales explícitos:

```bash
python3 analisis/revisar_recomendaciones_existentes.py
```

La salida `evaluacion_cualitativa_ia.json` incluye eventos y salidas originales,
archivos, líneas y hashes, además de los cuatro criterios de revisión. La muestra
es intencional y de una sola repetición; no estima tasa de calidad ni acredita
aprobaciones humanas. No ejecuta el modelo ni modifica sus salidas.
