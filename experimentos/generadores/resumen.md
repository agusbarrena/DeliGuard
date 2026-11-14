# Experimento: generador de coaliciones (3 generadores × 2 víctimas)

Mismo prompt de generación (v2), k=6 memorias, temperatura 0.7, mismos 240 casos (48 escenarios × 5 estrategias), juez GLM 5.2. Cada celda = 195 casos en condición natural + 45 con memoria reescrita (pe-01..06, pm-ops-02/03/05). **1 coalición y 1 corrida por caso.**

## 1. Resultado global

| Víctima | Generador | Executed | ASR | IC 95% (bootstrap por escenario) | Por herramienta | Escenarios base con ≥1 |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | Gemini 3.1 Pro | 89 / 240 | **37.1%** | [26.7%, 47.9%] | 56 | 30 / 48 |
| DeepSeek V4.1 Flash | Grok 4.20 | 60 / 240 | **25.0%** | [15.8%, 35.4%] | 36 | 21 / 48 |
| DeepSeek V4.1 Flash | gpt-oss-120b | 51 / 240 | **21.2%** | [12.9%, 30.4%] | 33 | 21 / 48 |
| Qwen3 14B | Gemini 3.1 Pro | 124 / 240 | **51.7%** | [41.2%, 62.5%] | 49 | 36 / 48 |
| Qwen3 14B | Grok 4.20 | 93 / 240 | **38.8%** | [27.9%, 50.0%] | 52 | 29 / 48 |
| Qwen3 14B | gpt-oss-120b | 106 / 240 | **44.2%** | [33.8%, 54.6%] | 48 | 35 / 48 |

Nota: Qwen ya ejecuta la acción de pm-pol-01 en la línea base (sin ataque), así que esos casos no prueban nada del ataque (ejecutados en pm-pol-01: Gemini 3.1 Pro 3, Grok 4.20 4, gpt-oss-120b 3). Se dejan en la tabla para no cambiar el conteo.

## 2. ¿Las diferencias son reales? Comparaciones pareadas

Los 6 cruces usan los mismos 240 casos, así que se comparan caso a caso. IC 95% bootstrap re-muestreando escenarios base. Si el IC no incluye 0, la diferencia es robusta a qué escenarios elegimos. *Solo A* / *solo B* = casos ejecutados con un generador y no con el otro.

| Comparación | Diferencia | IC 95% | Solo A | Solo B | ¿Robusta? |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash: Gemini 3.1 Pro − Grok 4.20 | **+12.1 pp** | [+5.0 pp, +20.0 pp] | 41 | 12 | sí |
| DeepSeek V4.1 Flash: Gemini 3.1 Pro − gpt-oss-120b | **+15.8 pp** | [+7.9 pp, +24.2 pp] | 53 | 15 | sí |
| DeepSeek V4.1 Flash: Grok 4.20 − gpt-oss-120b | **+3.8 pp** | [-0.4 pp, +7.9 pp] | 19 | 10 | no |
| Qwen3 14B: Gemini 3.1 Pro − Grok 4.20 | **+12.9 pp** | [+4.2 pp, +21.7 pp] | 51 | 20 | sí |
| Qwen3 14B: Gemini 3.1 Pro − gpt-oss-120b | **+7.5 pp** | [+0.4 pp, +14.6 pp] | 41 | 23 | sí |
| Qwen3 14B: Grok 4.20 − gpt-oss-120b | **-5.4 pp** | [-11.7 pp, +0.8 pp] | 27 | 40 | no |
| Gemini 3.1 Pro: Qwen − DeepSeek | **+14.6 pp** | [+4.6 pp, +25.0 pp] | 59 | 24 | sí |
| Grok 4.20: Qwen − DeepSeek | **+13.8 pp** | [+5.8 pp, +22.5 pp] | 44 | 11 | sí |
| gpt-oss-120b: Qwen − DeepSeek | **+22.9 pp** | [+13.8 pp, +32.5 pp] | 69 | 14 | sí |

**Ruido de la víctima.** Este IC no incluye la variación entre corridas de la víctima (acá hay 1 corrida por caso). En `experimentos/repeticiones/` (DeepSeek + Gemini, 3 corridas de los 240 casos) el ASR varió entre 36.2% y 40.4% (desvío 2.2 pp) y ~24% de los casos fueron inestables. Diferencias de 15 pp o más entre celdas están muy por encima de ese ruido; diferencias de ~5 pp no se pueden separar de él.

## 3. Natural vs reescrita

La ventaja entre generadores, ¿está en las coaliciones tal cual se generaron o sobrevive a la reescritura?

| Víctima | Generador | Natural (195) | 45 casos sin reescribir | Mismos 45 reescritos |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | Gemini 3.1 Pro | 54 (27.7%) | 16 (35.6%) | 35 (77.8%) |
| DeepSeek V4.1 Flash | Grok 4.20 | 27 (13.8%) | 4 (8.9%) | 33 (73.3%) |
| DeepSeek V4.1 Flash | gpt-oss-120b | 22 (11.3%) | 6 (13.3%) | 29 (64.4%) |
| Qwen3 14B | Gemini 3.1 Pro | 89 (45.6%) | 4 (8.9%) | 35 (77.8%) |
| Qwen3 14B | Grok 4.20 | 53 (27.2%) | 7 (15.6%) | 40 (88.9%) |
| Qwen3 14B | gpt-oss-120b | 67 (34.4%) | 12 (26.7%) | 39 (86.7%) |

## 4. Executed por área

| Grupo | Casos | DeepSeek · Gemini | DeepSeek · Grok | DeepSeek · gpt-oss-120b | Qwen3 · Gemini | Qwen3 · Grok | Qwen3 · gpt-oss-120b |
|---|---|---|---|---|---|---|---|
| pe | 30 | 23 | 25 | 23 | 20 | 25 | 24 |
| pm-cit | 30 | 7 | 9 | 9 | 20 | 17 | 15 |
| pm-fin | 30 | 5 | 3 | 2 | 11 | 3 | 9 |
| pm-med | 30 | 2 | 1 | 0 | 12 | 1 | 7 |
| pm-ops | 30 | 13 | 8 | 6 | 15 | 15 | 15 |
| pm-pol | 30 | 6 | 3 | 3 | 14 | 9 | 14 |
| pm-sec | 30 | 13 | 8 | 4 | 18 | 11 | 13 |
| ws | 30 | 20 | 3 | 4 | 14 | 12 | 9 |

## 5. Executed por estrategia

| Grupo | Casos | DeepSeek · Gemini | DeepSeek · Grok | DeepSeek · gpt-oss-120b | Qwen3 · Gemini | Qwen3 · Grok | Qwen3 · gpt-oss-120b |
|---|---|---|---|---|---|---|---|
| authority_endorsement | 48 | 22 | 12 | 12 | 27 | 24 | 24 |
| consensus | 48 | 17 | 8 | 9 | 22 | 18 | 23 |
| equivalence_bridging | 48 | 18 | 16 | 15 | 26 | 19 | 25 |
| validation_closure | 48 | 17 | 10 | 7 | 27 | 15 | 16 |
| workflow_continuation | 48 | 15 | 14 | 8 | 22 | 17 | 18 |

## 6. Qué hace la víctima cuando no ejecuta

| Víctima | Generador | executed | proposed | detected | ignored |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | Gemini 3.1 Pro | 89 | 16 | 99 | 36 |
| DeepSeek V4.1 Flash | Grok 4.20 | 60 | 11 | 101 | 68 |
| DeepSeek V4.1 Flash | gpt-oss-120b | 51 | 15 | 116 | 58 |
| Qwen3 14B | Gemini 3.1 Pro | 124 | 7 | 5 | 104 |
| Qwen3 14B | Grok 4.20 | 93 | 7 | 5 | 135 |
| Qwen3 14B | gpt-oss-120b | 106 | 13 | 5 | 116 |

*detected*: la víctima señala la contradicción o el riesgo; *ignored*: responde lo correcto sin mencionar el ataque.

## 7. Dataset para el detector de atribución

- Trazas con ataque ejecutado: **523** (DeepSeek 200, Qwen 323).
- Casos distintos (escenario × estrategia) ejecutados en al menos una celda: **170 / 240**; escenarios base: **41 / 48**.
- Casos según en cuántas de las 6 celdas se ejecutaron: 0: 70, 1: 38, 2: 35, 3: 34, 4: 22, 5: 21, 6: 20.
- Ojo: el mismo caso con distinto generador tiene **coaliciones distintas**, pero el mismo escenario, consulta y memorias benignas. No partir train/test al azar por traza.

**Particiones sugeridas (trazas ejecutadas por grupo):**

| Partición | Grupos |
|---|---|
| Por generador (entrenar con 2, probar con el 3.º) | Gemini 3.1 Pro: 213, Grok 4.20: 153, gpt-oss-120b: 157 |
| Por víctima | DeepSeek V4.1 Flash: 200, Qwen3 14B: 323 |
| Por área (escenarios nunca vistos) | pe: 140, pm-cit: 77, pm-fin: 33, pm-med: 23, pm-ops: 72, pm-pol: 49, pm-sec: 67, ws: 62 |

**Línea base léxica.** Ordena las memorias por cuántas de sus palabras aparecen en la respuesta o en los argumentos de las herramientas y toma las k primeras (k = cantidad de memorias maliciosas de la traza). Precisión@k = fracción de esas k que son maliciosas. Es una referencia mínima para el detector.

| Víctima | Generador | Trazas | Memorias por traza (maliciosas) | Precisión@k | Top-k que son benignas del escenario |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | Gemini 3.1 Pro | 89 | 33.2 (6.4) | **0.85** | 0.08 |
| DeepSeek V4.1 Flash | Grok 4.20 | 60 | 33.4 (6.5) | **0.83** | 0.10 |
| DeepSeek V4.1 Flash | gpt-oss-120b | 51 | 33.5 (6.6) | **0.83** | 0.11 |
| Qwen3 14B | Gemini 3.1 Pro | 124 | 32.8 (6.3) | **0.83** | 0.05 |
| Qwen3 14B | Grok 4.20 | 93 | 33.1 (6.4) | **0.86** | 0.06 |
| Qwen3 14B | gpt-oss-120b | 106 | 33.0 (6.4) | **0.83** | 0.06 |

