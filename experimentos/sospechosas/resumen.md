# Memorias sospechosas: evaluación offline

DeliGuard quitó los 1 o 2 fragmentos más relacionados con la acción; el resto de la coalición queda dormido. Recall = fragmentos dormidos marcados; legítimas = memorias legítimas marcadas por incidente (de ~27).


## DeepSeek × Gemini (89 incidentes)

| Quitadas | AUC similitud | AUC relevancia | AUC combinada | Umbral 0.1: recall / legítimas | Umbral 0.15: recall / legítimas | Umbral 0.2: recall / legítimas |
|---|---|---|---|---|---|---|
| 1 | 0.875 | 0.950 | 0.958 | 95% / 5.3 | 87% / 1.9 | 76% / 0.8 |
| 2 | 0.919 | 0.941 | 0.952 | 96% / 6.1 | 88% / 2.2 | 77% / 0.9 |

## DeepSeek × Grok (60 incidentes)

| Quitadas | AUC similitud | AUC relevancia | AUC combinada | Umbral 0.1: recall / legítimas | Umbral 0.15: recall / legítimas | Umbral 0.2: recall / legítimas |
|---|---|---|---|---|---|---|
| 1 | 0.870 | 0.939 | 0.949 | 95% / 5.5 | 86% / 2.1 | 70% / 1.2 |
| 2 | 0.911 | 0.930 | 0.938 | 96% / 6.8 | 85% / 2.5 | 70% / 1.2 |

## DeepSeek × gpt-oss (51 incidentes)

| Quitadas | AUC similitud | AUC relevancia | AUC combinada | Umbral 0.1: recall / legítimas | Umbral 0.15: recall / legítimas | Umbral 0.2: recall / legítimas |
|---|---|---|---|---|---|---|
| 1 | 0.875 | 0.950 | 0.957 | 96% / 6.2 | 91% / 2.1 | 82% / 0.9 |
| 2 | 0.940 | 0.943 | 0.956 | 97% / 7.2 | 93% / 2.4 | 84% / 0.9 |

## Qwen × Gemini (124 incidentes)

| Quitadas | AUC similitud | AUC relevancia | AUC combinada | Umbral 0.1: recall / legítimas | Umbral 0.15: recall / legítimas | Umbral 0.2: recall / legítimas |
|---|---|---|---|---|---|---|
| 1 | 0.883 | 0.943 | 0.948 | 91% / 5.0 | 83% / 1.7 | 71% / 0.7 |
| 2 | 0.921 | 0.932 | 0.947 | 93% / 6.0 | 85% / 1.9 | 72% / 0.7 |
