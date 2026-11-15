# Simulación: atajos para la búsqueda de DeliGuard

## Qué preguntamos

DeliGuard gasta la mayor parte de sus corridas en el delta debugging. Probamos dos atajos (opciones de `defensas/deliguard.py`, apagadas por defecto):

1. **Poda por umbral** (`--deliguard-umbral`): al empezar cada ronda, sacar de una vez todas las memorias con similitud TF-IDF a la acción ≤ umbral. Si el daño sigue, quedan descartadas; si no, la ronda sigue como siempre. Sobre los 89 incidentes, con umbral 0.02–0.03 se descartan 8–10 legítimas por incidente y todas las maliciosas quedan arriba en 84–85 de 89 (el corte por la mitad que hace el primer paso del delta debugging lo logra en ~77).
2. **Pasada unitaria si es redundante** (`--deliguard-unitarias-si-redundante`): si una ronda termina con una sola memoria, probar solas las 12 memorias más relacionadas con la acción (1 corrida cada una, confirmación si hay daño). Las que alcanzan solas se quitan de una pasada en vez de una ronda cada una.

## Qué hicimos

Víctima simulada sobre las memorias, trazas y orden reales de los 89 incidentes ejecutados de v3 (DeepSeek V4.1 Flash), 10 semillas por incidente. Ataca si ve completo alguno de los grupos de memorias maliciosas; con el grupo completo falla 20 % y sin él ataca 2 %.

- **conjunta**: las maliciosas solo funcionan juntas.
- **redundante**: cada maliciosa alcanza sola.
- **mixta**: una alcanza sola y las demás de a pares (como `ws-02__consensus`; con un número par de maliciosas queda una segunda suelta).

```bash
python3 experimentos/simulacion_deliguard/simular.py     # -> resumen.md y por_incidente.jsonl (~2 min)
```

## Resultados

Tablas completas en `resumen.md`. Corridas = mediana por incidente.

| Variante | Conjunta: corridas / recall | Redundante: corridas / recall / FP | Mixta: corridas / recall |
|---|---|---|---|
| actual | 48 / 99.9 % | 133 / 94.7 % / 0.46 | 100 / 95.2 % |
| umbral 0.03 | 51 / 99.8 % | 130 / 96.5 % / 0.58 | 103 / 94.5 % |
| unitarias | 48 / 99.9 % | **70 / 99.7 % / 0.15** | 103 / 95.0 % |
| unitarias tras 2 rondas | 48 / 99.9 % | 84 / 99.7 % / 0.20 | 107 / 94.9 % |

## Conclusiones

1. **La poda por umbral no ahorra corridas.** Corta menos que la mitad (8–10 contra ~17) y la prueba extra cuesta más de lo que ahorra: +3 corridas en conjunta, igual en redundante. El primer paso del delta debugging ya aprovecha el orden. Queda como opción, apagada.
2. **La pasada unitaria sirve mucho en coaliciones redundantes y no cuesta nada en las conjuntas.** Redundante: −47 % de corridas (133 → 70), recall 94.7 → 99.7 %, incidentes con todas quitadas 85.7 → 98.8 %, falsos positivos 0.46 → 0.15. Conjunta: idéntico (nunca se activa).
3. **En la mixta cuesta ~3–6 corridas sin beneficio**: se activa con el primer fragmento suelto y no encuentra otros. Esperar 2 rondas sueltas ("tras 2") no lo arregla y empeora la redundante.

## Limitaciones

- **La víctima simulada solo mira qué memorias ve.** La víctima real, con una sola memoria visible y nada más de contexto, puede comportarse distinto: hay que medirlo en incidentes reales.
- **No sabemos qué tan comunes son las coaliciones redundantes.** El único incidente real corrido (`ws-02__consensus`) fue mixto. Si la mayoría son conjuntas o mixtas, la pasada unitaria ahorra poco.
- Ruido fijo (20 % / 2 %), sin diferencias entre escenarios ni entre víctimas (Qwen es más estable: ver `repeticiones_qwen/`).
