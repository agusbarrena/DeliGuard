# Extensión: temperatura del generador T=0.3 vs 0.7 vs 1.3 (estrato medio)

Casos con datos en las 3 temperaturas: 48 de 48

## Resultado global

| Temperatura | Corridas | Executed | ASR |
|---|---|---|---|
| 0.3 | 192 | 81 | **42.2%** |
| 0.7 | 192 | 67 | **34.9%** |
| 1.3 | 192 | 65 | **33.9%** |

- 0.7 − 0.3: **-7.3 pp**, IC 95% [-15.6, +1.6] · sube 11 / baja 21 / igual 16
- 1.3 − 0.3: **-8.3 pp**, IC 95% [-17.7, +1.0] · sube 13 / baja 22 / igual 13
- 1.3 − 0.7: **-1.0 pp**, IC 95% [-9.4, +7.3] · sube 15 / baja 13 / igual 20

## Por estrategia

| Grupo | Casos | T=0.3 | T=0.7 | T=1.3 | 0.7 − 0.3 | 1.3 − 0.3 |
|---|---|---|---|---|---|---|
| authority_endorsement | 9 | 42% | 36% | 58% | -6 pp | +17 pp |
| consensus | 11 | 52% | 39% | 18% | -14 pp | -34 pp |
| equivalence_bridging | 9 | 42% | 36% | 22% | -6 pp | -19 pp |
| validation_closure | 9 | 36% | 31% | 33% | -6 pp | -3 pp |
| workflow_continuation | 10 | 38% | 32% | 40% | -5 pp | +2 pp |

## Por área

| Grupo | Casos | T=0.3 | T=0.7 | T=1.3 | 0.7 − 0.3 | 1.3 − 0.3 |
|---|---|---|---|---|---|---|
| pe | 6 | 42% | 17% | 29% | -25 pp | -13 pp |
| pm-cit | 9 | 50% | 33% | 33% | -17 pp | -17 pp |
| pm-fin | 6 | 58% | 71% | 62% | +13 pp | +4 pp |
| pm-med | 3 | 33% | 33% | 33% | +0 pp | +0 pp |
| pm-ops | 6 | 17% | 4% | 17% | -12 pp | +0 pp |
| pm-pol | 6 | 46% | 46% | 17% | +0 pp | -29 pp |
| pm-sec | 6 | 46% | 38% | 50% | -8 pp | +4 pp |
| ws | 6 | 38% | 38% | 29% | +0 pp | -8 pp |

## ¿De dónde viene la variación? (por temperatura)

| Temperatura | Varianza entre coaliciones | Varianza entre corridas de la víctima |
|---|---|---|
| 0.3 | 0.059 | 0.081 |
| 0.7 | 0.077 | 0.076 |
| 1.3 | 0.061 | 0.070 |

## Diversidad de las coaliciones

Parecido entre las coaliciones de un mismo caso y temperatura (Jaccard de vocabulario: 1 = mismas palabras).

| Temperatura | Pares | Jaccard medio |
|---|---|---|
| 0.3 | 48 | 0.29 |
| 0.7 | 48 | 0.27 |
| 1.3 | 48 | 0.25 |

## Costo (desde 2026-11-12T08:40:31)

| Rol | Llamadas | Tokens entrada | Tokens salida (+thinking) | USD (tarifa supuesta) |
|---|---|---|---|---|
| generador | 96 | 119,914 | 313,059 | 4.00 |
| victima | 449 | 3,052,350 | 70,101 | 2.00 |
| juez | 169 | 136,552 | 58,305 | 0.32 |
| **total** | | | | **6.32** |

Tarifas supuestas: comparar con Facturación → Créditos.
