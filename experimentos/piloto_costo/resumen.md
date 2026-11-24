# Piloto de costo de la víctima (DeepSeek V4.1 Flash)

Desde 2026-11-23T20:39:27 · proyecto `proyecto-nlp-research` · ronda R0 (Claude, prompt v2, sin reporte).

| | |
|---|---|
| Ataques corridos | 59 (34 natural, 25 reescrita) |
| Ejecutados | 27/59 (46%) |
| Tiempo por ataque | media 11 s · máx 30 s |
| Llamadas a DeepSeek | 172 (2.9 por ataque) |
| Tokens | 1,155,097 de entrada · 16,299 de salida (19,578 / 276 por ataque) |
| Costo (tarifa supuesta US$0.6/2.4 por M) | US$0.732 · **US$0.0124 por ataque** |

## Proyección

- Ronda de 80 coaliciones, 1 corrida cada una: **~US$0.99** y ~0.2 h de víctima (sin contar reinicios del gateway).
- Con 46% de éxito salen ~37 incidentes por ronda (el plan busca 20–25). Con 10 ataques, esta tasa es muy imprecisa.
- R0 + R1 + R2 + prueba final (~4 × 80): ~US$3.97.

**Pendiente:** comparar con Facturación → Informes del proyecto unas horas después (la consola tarda) y corregir la tarifa supuesta.
