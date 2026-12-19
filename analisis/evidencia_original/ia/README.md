# Evidencia numérica del hito 5 (sin secretos)

Salidas crudas del modelo y métricas de la corrida `amb_20261218`
(qwen2.5:3b, 3 repeticiones, conjunto ampliado de 113 eventos). Permite
reproducir las tablas del hito 5 en un clon limpio **sin Ollama**:

```
.venv/bin/python experiments/evaluar_ia.py --marca amb_20261218 --dir experiments/evidencia_ia
```

Contenido:
- `salidas_llm_amb_20261218_rep{1,2,3}.jsonl` — salidas crudas y parseadas por lote.
- `metricas_reglas.json` — línea base de reglas (total y grupo ambiguo).
- `metricas_ia_amb_20261218.json` — métricas de IA (total, media/rango, grupo ambiguo, H6, resistencia a inyección).
- `log_corrida_*.txt`, `log_eval_*.txt` — registros de la corrida y la evaluación.

No contiene secretos (lista blanca de campos; ver experiments/README_eventos.md).
Las capturas e insumos pesados quedan fuera de Git.
