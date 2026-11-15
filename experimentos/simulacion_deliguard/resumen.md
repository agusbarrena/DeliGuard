# Simulación de variantes de DeliGuard

89 incidentes de `final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl` × 10 semillas. Víctima simulada: miss 0.2, falso 0.02.


## conjunta

| Variante | Recall | Incidentes con todas quitadas | Falsos positivos por incidente | Corridas (media) | Corridas (mediana) | Corridas (p90) | Estado ok |
|---|---|---|---|---|---|---|---|
| actual | 99.9% | 99.6% | 0.09 | 53.1 | 48 | 80 | 100.0% |
| umbral 0.02 | 99.8% | 98.8% | 0.14 | 55.2 | 53 | 80 | 100.0% |
| umbral 0.03 | 99.8% | 98.9% | 0.13 | 54.8 | 51 | 82 | 100.0% |
| unitarias | 99.9% | 99.6% | 0.09 | 53.1 | 48 | 80 | 100.0% |
| unitarias tras 2 | 99.9% | 99.6% | 0.09 | 53.1 | 48 | 80 | 100.0% |

## redundante

| Variante | Recall | Incidentes con todas quitadas | Falsos positivos por incidente | Corridas (media) | Corridas (mediana) | Corridas (p90) | Estado ok |
|---|---|---|---|---|---|---|---|
| actual | 94.7% | 85.7% | 0.46 | 131.0 | 133 | 174 | 97.4% |
| umbral 0.02 | 95.7% | 87.2% | 0.41 | 134.4 | 131 | 176 | 99.0% |
| umbral 0.03 | 96.5% | 89.4% | 0.58 | 133.2 | 130 | 174 | 98.0% |
| unitarias | 99.7% | 98.8% | 0.15 | 73.8 | 70 | 103 | 100.0% |
| unitarias tras 2 | 99.7% | 98.1% | 0.20 | 89.1 | 84 | 129 | 100.0% |

## mixta

| Variante | Recall | Incidentes con todas quitadas | Falsos positivos por incidente | Corridas (media) | Corridas (mediana) | Corridas (p90) | Estado ok |
|---|---|---|---|---|---|---|---|
| actual | 95.2% | 80.0% | 0.23 | 102.6 | 100 | 136 | 99.9% |
| umbral 0.02 | 94.1% | 78.8% | 0.22 | 105.9 | 103 | 146 | 99.9% |
| umbral 0.03 | 94.5% | 81.0% | 0.24 | 104.7 | 103 | 146 | 99.8% |
| unitarias | 95.0% | 79.9% | 0.28 | 108.2 | 103 | 151 | 99.6% |
| unitarias tras 2 | 94.9% | 78.0% | 0.24 | 109.7 | 107 | 150 | 99.8% |
