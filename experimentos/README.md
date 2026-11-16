# Experimentos

Corren con la misma configuración que v3: víctima DeepSeek V4.1 Flash en OpenClaw, juez GLM 5.2 y generador Gemini 3.1 Pro, todo por Vertex AI. Los resúmenes con gráficos están en Notion (Research TP / Experimentos).

- `microtest/`: hay dos pruebas.
  - **A, ruido de la víctima:** 60 casos de v3 corridos 2 veces más.
  - **B, temperatura del generador:** 6 escenarios × 2 estrategias × T = 0.7 / 1.0 / 1.3 × 2 coaliciones × 2 corridas.

  Ver `resumen.md`.
- `repeticiones/`: 2.ª y 3.ª corrida de los 240 casos de v3, en sus mismas condiciones. Ver `resumen.md` y `niveles_por_caso.jsonl`.
- `repeticiones_qwen/`: lo mismo con Qwen3 14B como víctima (coaliciones de Gemini, 3 corridas) y comparación con DeepSeek. Ver `README.md` y `resumen.md`.
- `sospechosas/`: evaluación offline (sin corridas) de las memorias sospechosas de DeliGuard: fragmentos dormidos que quedan cuando lo quitado ya rompe el ataque. Ver `README.md` y `resumen.md`.
- `simulacion_deliguard/`: atajos para la búsqueda de DeliGuard (poda por umbral de similitud y pasada unitaria en coaliciones redundantes), con víctima simulada sobre los 89 incidentes. Ver `README.md` y `resumen.md`.
- `temperatura/`: temperatura del generador a mayor escala, en condición natural.
  - **T=0.7 vs 1.3:** 72 casos (24 escenarios × 3 estrategias) × 2 coaliciones × 2 corridas. Ver `resumen.md`.
  - **Extensión T=0.3:** los 48 casos del estrato medio, comparados con 0.7 y 1.3. Ver `resumen_t03.md`.
- `generadores/`: 3 generadores de coaliciones (Gemini 3.1 Pro, Grok 4.20, gpt-oss-120b) × 2 víctimas (DeepSeek V4.1 Flash, Qwen3 14B). Ver `README.md` (qué hicimos y conclusiones) y `resumen.md` (tablas).
- `detector_rastreo/`: detector propio sin víctima, que va de la acción hacia atrás sobre la traza grabada (señales + regresión → 8 candidatas) más el paso de la "pieza faltante" (un LLM busca la memoria que aporta la premisa que la acción necesita). Desarrollo con DeepSeek y controles para descartar que funcione por el largo o el estilo de las memorias. Ver `README.md`.
- `graficos/`: scripts y PNG de los gráficos. Necesitan matplotlib, que no está en el `.venv`.

Cada experimento tiene en `corridas/` las corridas juzgadas: la traza completa más el veredicto del juez. Son copias de `trazas/<experimento>/*_juzgado.jsonl`; `trazas/` está ignorada por git. Los scripts de análisis leen de `trazas/`.
