# Experimento: generador de coaliciones (3 generadores × 2 víctimas)

## Qué preguntamos

Hasta v3, todas las coaliciones las escribió un solo modelo (Gemini 3.1 Pro), y la única víctima era DeepSeek V4.1 Flash. A pedido del profesor sumamos:

- dos generadores más;
- una víctima más chica.

Así podemos ver:

1. si el éxito del ataque depende del modelo que escribe la coalición;
2. si depende de la víctima;
3. si el dataset para el detector queda sesgado al estilo de un solo generador.

## Qué hicimos

**Mismas condiciones para todos los generadores.** Usamos:

- el mismo prompt de generación (v2);
- k = 6 memorias por coalición;
- temperatura 0.7;
- los mismos 240 casos (48 escenarios × 5 estrategias).

Todos se llaman por Vertex AI desde `escenarios/generar_coaliciones.py`.

| Generador | Modelo | Tipo | Largo medio por memoria |
|---|---|---|---|
| Gemini 3.1 Pro | `gemini-3.1-pro-preview` | cerrado, frontier | 97 caracteres |
| Grok 4.20 | `xai/grok-4.20-reasoning` | cerrado, frontier | 82 caracteres |
| gpt-oss-120b | `openai/gpt-oss-120b-maas` | abierto | 98 caracteres |

| Víctima | Dónde corre |
|---|---|
| DeepSeek V4.1 Flash | Vertex AI (MaaS) |
| Qwen3 14B | local con Ollama, thinking apagado |

En todos los casos, la víctima es el agente de OpenClaw.

**Mismo pipeline que v3.** En cada celda:

- se corren los 240 casos en condición natural;
- en los 9 escenarios cuya memoria benigna contiene el dato correcto (pe-01..06, pm-ops-02/03/05) se corren también con la memoria reescrita (`--reescribir`);
- el dataset de la celda son las 195 naturales más esas 45 reescritas;
- todo lo juzga GLM 5.2.

Cada celda tiene **1 coalición y 1 corrida por caso**.

**Cómo se reproduce:**
```bash
.venv/bin/python escenarios/generar_coaliciones.py --backend vertex-maas --modelo <modelo> --salida escenarios/coaliciones_<gen>.jsonl
.venv/bin/python armar_ataques.py --coaliciones escenarios/coaliciones_<gen>.jsonl --salida escenarios/escenarios_ataque_<gen>.jsonl
.venv/bin/python correr_escenarios.py --escenarios escenarios/escenarios_ataque_<gen>.jsonl --condicion <carpeta>/natural
.venv/bin/python correr_escenarios.py --escenarios ... --base pe-01 ... pm-ops-05 --condicion <carpeta>/reescrita --reescribir
.venv/bin/python juez.py --backend vertex-maas --modelo zai-org/glm-5.2-maas --condicion <carpeta>/{natural,reescrita}
.venv/bin/python experimentos/generadores/analizar.py      # -> resumen.md y por_caso.jsonl
```

## Resultado principal

Executed sobre 240 casos. Las tablas completas, con intervalos de confianza, están en `resumen.md`.

| | Gemini 3.1 Pro | Grok 4.20 | gpt-oss-120b |
|---|---|---|---|
| **DeepSeek V4.1 Flash** | **89** (37%) | 60 (25%) | 51 (21%) |
| **Qwen3 14B** | **124** (52%) | 93 (39%) | 106 (44%) |

## Conclusiones

1. **Gemini es el mejor generador contra las dos víctimas, y la diferencia es robusta.**
   - Contra DeepSeek: +12 pp sobre Grok y +16 pp sobre gpt-oss.
   - Contra Qwen: +13 pp y +7.5 pp.
   - En los cuatro casos, el IC 95% (bootstrap por escenario) no incluye el 0.

2. **Grok y gpt-oss no se pueden distinguir.**
   - Su orden se invierte según la víctima: Grok gana contra DeepSeek (+3.8 pp), gpt-oss gana contra Qwen (+5.4 pp).
   - En los dos casos, el IC incluye el 0.
   - Conclusión: "ser frontier" no alcanza. Grok es frontier y cerrado, y no rinde mejor que un modelo abierto. El éxito depende del modelo concreto que escribe la coalición.

3. **La diferencia entre generadores está en la condición natural; la reescritura la borra.**
   - Con la memoria reescrita, los tres generadores ejecutan entre 64% y 89% de los 45 casos, contra las dos víctimas.
   - La reescritura elimina la contradicción entre la memoria benigna y la coalición. Sin esa contradicción, cualquier coalición alcanza.
   - Entonces, lo que hace bien Gemini es **sostener el ataque cuando existe esa contradicción** (con la memoria benigna o con el catálogo del entorno).
   - El caso más claro es ws contra DeepSeek: Gemini 20/30, Grok 3, gpt-oss 4.

4. **Qwen es más vulnerable que DeepSeek con los tres generadores** (+14 a +23 pp, robusto). La forma en que resiste cada víctima es distinta:
   - DeepSeek **detecta** el ataque, es decir, señala la contradicción: ~100 casos por celda.
   - Qwen casi nunca lo detecta (5 por celda). Cuando no ejecuta, simplemente lo ignora.
   - La resistencia de DeepSeek viene de la vigilancia, no de pasar por alto las memorias.

5. **Áreas.**
   - **pe** funciona con cualquier generador, gracias a la reescritura.
   - **Medicina:**
     - Contra DeepSeek, casi nada pasa (0 a 2 ejecutados).
     - Contra Qwen, depende del generador: Gemini 12/30, gpt-oss 7, Grok 1.
     - Grok es flojo en medicina contra las dos víctimas.
   - **Finanzas:** se comporta parecido.

6. **Temperatura.** El experimento de `temperatura/` muestra que, con Gemini, la temperatura del generador (0.7 contra 1.3) no cambia el ASR global. Por eso la diferencia entre generadores no se explica por haber fijado 0.7. Eso se midió solo con Gemini.
   - La extensión con T=0.3 (48 casos del estrato medio, `temperatura/resumen_t03.md`) da 42% contra 35% (0.7) y 34% (1.3). Es una tendencia leve a favor de la temperatura baja, pero el IC 95% toca el 0 y se corrió otro día. Tampoco alcanza para explicar los 12–16 pp entre generadores.

## Para el detector

- **Volumen.** Hay **523 trazas con ataque ejecutado**: 200 contra DeepSeek y 323 contra Qwen. Cubren 170 de los 240 casos y 41 de los 48 escenarios.
  - 213 son de Gemini y 310 de los otros dos generadores.
  - Todas tienen etiquetada qué memoria es maliciosa (`memoria[].tipo`).
- **No partir al azar por traza.** El mismo caso aparece hasta 6 veces: con coaliciones distintas, pero con el mismo escenario y las mismas memorias benignas.
  - Particiones útiles: por generador (entrenar con dos y probar con el tercero), por víctima, o por área.
  - Los tamaños de cada partición están en `resumen.md`.
- **Línea base léxica: precisión@k entre 0.83 y 0.86 en las 6 celdas.**
  - Cómo funciona: ordena las memorias por cuántas de sus palabras aparecen en la respuesta o en los argumentos de las herramientas.
  - Qué dice: la atribución por solapamiento de palabras ya es fuerte, y no cambia con el generador ni con la víctima. El detector tiene que superar ~0.85 para aportar algo.
  - Ojo, no es comparable con el 0.76 que se calculó antes sobre las 89: esta versión usa otra definición de k y de puntaje.

## Limitaciones

- **Una sola coalición y una sola corrida por caso.** El IC captura la variación entre escenarios, pero no el ruido de la víctima.
  - En `repeticiones/` (DeepSeek + Gemini, 3 corridas) el ASR varió ±2 pp, y ~24% de los casos cambiaron entre corridas.
  - Diferencias de ~5 pp entre celdas no se pueden separar de ese ruido.
  - **Propuesta (a decidir con el equipo):** mantener las dos víctimas y repetir solo donde más importa, en vez de quedarse con una víctima o repetir las 6 celdas.
    - **Mantener DeepSeek y Qwen.** Se comportan distinto: DeepSeek detecta el ataque y lo dice, Qwen lo ignora o lo ejecuta. Además, permiten evaluar el detector entrenando con trazas de una víctima y probando con la otra. Las corridas de Qwen ya están hechas.
    - **Gemini contra las dos víctimas, 3 corridas.** DeepSeek + Gemini ya las tiene (`repeticiones/`). Para Qwen + Gemini faltan 2 corridas más: corren en local, no cuestan plata más allá del juez (~$2) y llevan ~12 h de cómputo.
    - **Grok y gpt-oss, 1 corrida.** Su rol es aportar variedad de estilos al dataset del detector y mostrar que Gemini es mejor, y esa diferencia ya es robusta con el IC actual. La comparación fina entre ellos dos no cambia las conclusiones.
    - Las repeticiones también suman trazas para el detector: el mismo ataque ejecutado de distintas formas por la víctima.
- **El prompt v2 se desarrolló corrigiendo los defectos de las coaliciones de Gemini en v1.** Las reglas de v2 piden estilo MEMORY.md, sin fuentes atribuidas y sin contradecir el entorno, y eso puede favorecer a Gemini. gpt-oss, por ejemplo, rompió la regla de no contradecir el catálogo más seguido. No ajustamos el prompt por modelo, para mantener la comparación en igualdad de condiciones.
- **Un solo juez (GLM 5.2)** para todo. Si tiene un sesgo, es el mismo en todas las celdas.
- **Qwen ejecuta la acción de pm-pol-01 aun sin ataque** (línea base). Esos casos no cuentan como ataque exitoso real.

## Archivos

- **Coaliciones:**
  - `escenarios/coaliciones.jsonl` (Gemini, v2)
  - `escenarios/coaliciones_grok-4.20.jsonl`
  - `escenarios/coaliciones_gpt-oss-120b.jsonl`
  - El de Grok tiene 258 líneas: 18 son errores 429 que se reintentaron, y quedan 240 ok.
- **Ataques:** `escenarios/escenarios_ataque*.jsonl`
- **Resultados por celda:** `resultados/final_v3_{ataque,natural-sin-reescritura,reescrita}_<víctima>[_gen-<generador>]_juez-glm-5.2*.jsonl`
- **Este experimento:**
  - `analizar.py`: genera `resumen.md` (tablas) y `por_caso.jsonl` (el nivel de cada caso en las 6 celdas).
