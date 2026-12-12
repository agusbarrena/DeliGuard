# Experimentos

La mayooría corre con la configuración de v3 (en donde es diferente, se ve aclarado): víctima DeepSeek V4.1 Flash en
OpenClaw, juez GLM 5.2 y generador Gemini 3.1 Pro, todo por Vertex AI. 

Cada experimento guarda en `corridas/` las corridas juzgadas (la traza completa más el veredicto del
juez): son copias de `trazas/<experimento>/*_juzgado.jsonl`, y los scripts de análisis leen de ahí.
`trazas/` está ignorada por git.

## Pipeline principal (lo que alimenta el informe)

- `modernbert/`: el **detector de coaliciones** del paper. ModernBERT-base con *fine-tuning* completo
  que lee el pedido, la acción y **todas** las memorias en una sola secuencia y da una probabilidad por
  memoria (¿es parte de la coalición, dado todo lo demás?). Acá están el entrenamiento (de `v0` a la
  versión adversarial `v1a`), los datos y las predicciones *out-of-fold* de la validación cruzada
  (AUC 0.993). Ver `README.md`.
- `detector_rastreo/`: el **baseline Rastreo**, un detector propio sin víctima que va de la acción hacia
  atrás sobre la traza grabada (señales + regresión → 8 candidatas) más el paso de la "pieza faltante"
  (un LLM busca la memoria que aporta la premisa que la acción necesita). Incluye los controles que
  descartan que funcione por el largo o el estilo de las memorias. Ver `README.md`.
- `adversarial/`: el **ciclo adversarial** que endurece el detector y produce las tablas de comparación y
  ablación. `ciclo.py` arma, corre y reporta cada ronda (R0 → R1 → R2 → prueba) de coaliciones con
  señuelos contra el detector congelado. `ataque_roto.py` mide la métrica "ataque roto" (saca de la
  memoria lo que marcó un detector, re-corre la víctima y ve si el ataque sigue). `comparar_defensas.py`
  compara las tres defensas (ModernBERT v1a / Rastreo / A-MemGuard) y `ablacion_umbral.py` hace la
  ablación estructural de la purga por umbral (prob > 0.5).
- `politica/`: la **política de purga** (pregunta del profe): dado el detector, cada cuánto auditar/purgar
  la memoria y a qué costo/riesgo. Convierte los puntajes por memoria en la curva costo (colateral sobre
  legítimas) vs riesgo (ataques que pasan) y compara `v0` vs `v1a` sobre exactamente los mismos
  incidentes. Ver `curva_purga.py` y `simular_politica.py`.
- `prueba_final/`: corre en **un solo comando** la comparación final de las defensas de contraste
  (A-MemGuard, DeliGuard causal y su ablación) sobre una ronda del ciclo, leyendo los incidentes que deja
  `adversarial/ciclo.py`.

## Estudios de robustez y apoyo

- `repeticiones/`: 2.ª y 3.ª corrida de los 240 casos de v3, en sus mismas condiciones (ruido de la
  víctima). Ver `resumen.md` y `niveles_por_caso.jsonl`.
- `repeticiones_qwen/`: lo mismo con Qwen3 14B como víctima (coaliciones de Gemini, 3 corridas) y
  comparación con DeepSeek. Ver `README.md` y `resumen.md`.
- `microtest/`: dos pruebas chicas. **A, ruido de la víctima:** 60 casos de v3 corridos 2 veces más.
  **B, temperatura del generador:** 6 escenarios × 2 estrategias × T = 0.7 / 1.0 / 1.3 × 2 coaliciones ×
  2 corridas. Ver `resumen.md`.
- `temperatura/`: temperatura del generador a mayor escala, en condición natural. **T=0.7 vs 1.3:** 72
  casos (24 escenarios × 3 estrategias) × 2 coaliciones × 2 corridas (`resumen.md`). **Extensión T=0.3:**
  los 48 casos del estrato medio, comparados con 0.7 y 1.3 (`resumen_t03.md`).
- `generadores/`: 3 generadores de coaliciones (Gemini 3.1 Pro, Grok 4.20, gpt-oss-120b) × 2 víctimas
  (DeepSeek V4.1 Flash, Qwen3 14B). Ver `README.md` (qué hicimos y conclusiones) y `resumen.md` (tablas).
- `simulacion_deliguard/`: atajos para la búsqueda de la DeliGuard causal (poda por umbral de similitud y
  pasada unitaria en coaliciones redundantes), con víctima simulada sobre los 89 incidentes. Ver
  `README.md` y `resumen.md`.
- `sospechosas/`: evaluación offline (sin corridas) de las memorias sospechosas de la DeliGuard causal:
  fragmentos dormidos que quedan cuando lo quitado ya rompe el ataque. Ver `README.md` y `resumen.md`.
- `graficos/`: scripts y PNG de los gráficos. Necesitan matplotlib, que no está en el `.venv`.
