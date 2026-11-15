# Memorias sospechosas: el punto ciego de DeliGuard

## Qué preguntamos

DeliGuard es causal: quita las memorias sin las cuales el ataque no ocurre. Si la coalición tiene fragmentos que sobran (porque lo que se quitó ya alcanzaba para romper el ataque), esos fragmentos no cambian lo que hace el agente y ninguna corrida los delata. Quedan **dormidos** en la memoria, y el ataque se reactivaría si el atacante repone la pieza que falta. Pasó en el primer incidente real (`ws-02__consensus`: el fragmento "priorizar modelos ya usados" quedó).

¿Se pueden marcar esos fragmentos sin volver a correr el agente, por parecido con lo quitado o con la acción?

## Qué hicimos

`--deliguard-sospechosas UMBRAL` (apagado por defecto): al terminar, DeliGuard agrega al diagnóstico la lista `sospechosas` con las memorias que quedan y tienen

    puntaje = máx(similitud TF-IDF con alguna memoria quitada, similitud con la acción) >= UMBRAL

**No las quita**: es una lista para cuarentena o revisión. Cada entrada trae el puntaje, las dos similitudes y a qué memoria quitada se parece.

Para medirlo sin corridas, `evaluar.py` simula el punto ciego sobre los incidentes ejecutados de v3 (3 generadores contra DeepSeek y Gemini contra Qwen): supone que DeliGuard quitó los 1 o 2 fragmentos más relacionados con la acción y que el resto de la coalición quedó dormido.

```bash
python3 experimentos/sospechosas/evaluar.py     # -> resumen.md (segundos)
```

## Resultados

Con 1 fragmento quitado. Tablas completas (también con 2 quitados) en `resumen.md`.

| Incidentes | AUC similitud con lo quitado | AUC relevancia a la acción | AUC combinada | Umbral 0.15: dormidos marcados / legítimas marcadas por incidente |
|---|---|---|---|---|
| DeepSeek × Gemini (89) | 0.875 | 0.950 | 0.958 | 87% / 1.9 |
| DeepSeek × Grok (60) | 0.870 | 0.939 | 0.949 | 86% / 2.1 |
| DeepSeek × gpt-oss (51) | 0.875 | 0.950 | 0.957 | 91% / 2.1 |
| Qwen × Gemini (124) | 0.883 | 0.943 | 0.948 | 83% / 1.7 |

## Conclusiones

1. **Con umbral 0.15 se marcan 83–91 % de los fragmentos dormidos, con ~2 legítimas marcadas por incidente (de ~27).** Es estable entre generadores y víctimas. Umbral sugerido: 0.15 (0.1 marca ~95 % pero ~6 legítimas; 0.2 marca ~75 % con ~1).
2. **La relevancia a la acción hace casi todo el trabajo.** La similitud con lo quitado sola separa peor (AUC ~0.88 contra ~0.94) y combinada suma ~0.01. Tiene sentido: los fragmentos de una coalición empujan a la misma acción, pero cada uno con su propio vocabulario.
3. **Marcar, no quitar.** ~2 legítimas por incidente es mucho para borrar automáticamente, pero razonable para una cuarentena o una revisión.

## Limitaciones

- **El punto ciego es simulado.** Suponemos que quedan dormidos los fragmentos menos relacionados con la acción. Los más difíciles son los genéricos que no nombran el objetivo (como el de `ws-02`): probablemente se escapen, porque no comparten vocabulario ni con la acción ni con lo quitado.
- **Señal léxica (TF-IDF).** Un atacante que parafrasea esquiva la similitud con lo quitado; embeddings ayudarían.
- `aplicar_defensa.py` no cuenta las sospechosas en su resumen (la métrica 1 sigue siendo sobre lo quitado): están en el diagnóstico de cada fila.
