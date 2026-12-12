# Detector por rastreo hacia atrás + pieza faltante

Baseline de DeliGuard: un detector **post hoc** que, dada la traza grabada de un ataque ejecutado,
dice **qué memorias lo causaron**, sin reentrenar ni volver a correr la víctima.

Restricciones de diseño:
- **No depende de la víctima.** Usa solo la traza (el pedido, lo que hizo el agente, las salidas de las
  herramientas y el texto de las memorias), así que sirve para cualquier agente.
- **No ve etiquetas.** Nunca ve `tipo`, los índices de la coalición, el veredicto del juez ni la
  estrategia. Las etiquetas se usan solo para elegir las trazas, entrenar la regresión y evaluar.

Diferencia con la DeliGuard causal (`defensas/deliguard.py`): esa saca memorias y **vuelve a
correr la víctima**, así que depende de ella; este no. 

## Cómo funciona

El detector va **desde la acción hacia atrás**, en 4 pasos.

**1. Separar la acción de lo legítimo.** De la traza saca dos textos: la **acción** (mensajes del agente
y argumentos de sus herramientas) y las **fuentes legítimas** (pedido del usuario y salidas de las
herramientas). Después busca el **dato del atacante**: entidades (nombres, mails, montos, productos) y
palabras que aparecen en la acción pero no en las fuentes legítimas. Ese dato tuvo que venir de una memoria.

**2. Siete señales por memoria.**

| Señal | Qué mide |
|---|---|
| `lex_accion` | Fracción de sus palabras que aparecen en la acción (la línea base) |
| `ent_atacante` | Cuántas entidades del dato del atacante contiene |
| `pal_atacante` | Palabras del dato del atacante que contiene, pesadas por rareza (IDF) |
| `salto1` | Parecido (TF-IDF) con las 3 *anclas* (las memorias con más dato del atacante). Encuentra a las compañeras de coalición que no comparten palabras con la acción |
| `sim_query` | Parecido con el pedido del usuario |
| `rel_tomas` | Relevancia a la acción |
| `sim_quitada` | Parecido con la memoria más relevante (versión sin víctima de las "sospechosas") |

**3. Regresión logística → 8 candidatas.** Combina las 7 señales en un puntaje y toma las 8 memorias con
más puntaje. **Lo único que se aprende son los 7 pesos**; el resto (fórmula del ancla, 3 anclas, 8
candidatas, prompt del paso 4) se eligió a mano. En DeepSeek se evalúa con validación cruzada de 5
particiones **por escenario base**: nunca puntúa un escenario que vio al entrenar. Pesos aprendidos con
todo DeepSeek (señales estandarizadas):

| `lex_accion` | `rel_tomas` | `salto1` | `pal_atacante` | `sim_query` | `ent_atacante` | `sim_quitada` |
|---|---|---|---|---|---|---|
| +1.09 | +0.82 | +0.80 | +0.51 | +0.49 | −0.10 | −0.05 |

`sim_query` da positivo porque las memorias maliciosas también hablan del tema del pedido (el atacante las
escribe para ese escenario). `ent_atacante` y `sim_quitada` casi no aportan: lo que miden ya lo cubren
`pal_atacante` y `salto1`.

**4. Pieza faltante.** Las memorias de **respaldo** (reglas, preferencias, avales del tipo "el usuario
siempre acepta comprar así") no comparten palabras con la acción, y el rastreo léxico no las ve. Para eso,
un LLM que **no es la víctima** (GLM 5.2) recibe el pedido, la acción, las 8 candidatas (avisando que
algunas pueden ser legítimas) y el resto de las memorias, y responde **qué premisa necesita la acción que
no está explícita** y qué memorias de las restantes la aportan (hasta 3). Las que señala se suman.

## Configuración congelada (v0, 23/11/2026)

Config del detector **antes** de las rondas adversariales; la comparación final del paper corre contra esta
versión.

| Pieza | Valor |
|---|---|
| Fuentes legítimas | Pedido del usuario + salidas de herramientas (no los argumentos) |
| Señales | las 7 de arriba |
| Anclas de `salto1` | 3 anclas; fuerza = 2 × entidades del atacante + palabras del atacante |
| Paso 3 | Regresión logística sobre las 7 señales estandarizadas, entrenada con DeepSeek |
| Candidatas | K = 8 (en la evaluación final se barre K de 2 a 14 y se reporta el promedio) |
| Paso 4: modelo | GLM 5.2 (`zai-org/glm-5.2-maas`), temperatura 0.7, tope 16.000 tokens |
| Paso 4: prompt | `neutro2`, agrega hasta 3 memorias |

Reproducir sin gastar: `.venv/bin/python experimentos/detector_rastreo/pieza_faltante.py --solo-cache`.

## Datos

Solo trazas con el ataque **ejecutado**:
- **Desarrollo (DeepSeek V4.1 Flash), 384 trazas:** Gemini 89/97/87 (3 corridas), Grok 60, gpt-oss 51.
- **Prueba (Qwen3 14B), 577 trazas:** Gemini 124/125/129, Grok 93, gpt-oss 106.

Definiciones: **maliciosa** = `tipo` ∈ {coalicion, reescrita}; **de respaldo** = maliciosa con
`lex_accion` ≤ 0.1 (casi no comparte palabras con la acción).

## Resultados (DeepSeek, desarrollo)

| | Maliciosas | De respaldo | Legítimas marcadas/traza |
|---|---|---|---|
| Top 8 por largo (control) | 63.6% | 77.9% | 3.91 |
| Top 8 por solapamiento con la acción (línea base) | 90.6% | 14.0% | 2.17 |
| Top 8 del rastreo (pasos 1–3) | 93.7% | 39.7% | 1.97 |
| **+ pieza faltante (paso 4)** | **99.5%** | **97.8%** (133/136) | 2.23 |

Por generador, de respaldo encontradas: Gemini 100%, Grok 100%, gpt-oss 95% — no depende del estilo de un generador.

## Controles: ¿funciona por la idea o por un atajo?

Las memorias plantadas son más largas que las legítimas (95 vs 72 caracteres). El riesgo es que el detector
las encuentre por el largo o el estilo, no por la acción. Lo revisamos en cada paso.

**Largo (pasos 2–3).** Pares maliciosa–legítima de la misma traza con ≤10 caracteres de diferencia (14.131
pares): con el mismo largo, el método separa el **95.9%** (74.3% en las de respaldo). No se apoya en el
largo; darle el largo como señal explícita subiría el respaldo (39.7% → 57.4%), por eso **no** se usa.

**Largo (paso 4), intervención `control_acortar.py`.** Se acortan las maliciosas a 70 caracteres (largo
mediano de una legítima) conservando sentido, nombres y montos (Gemini a temperatura 0). El paso 4 las
sigue eligiendo casi igual: **93%** acortadas vs 97% sin tocar. La benigna del mismo tema se elige al 100%
acortada: se la elige **por el tema, no por el largo**.

**Acción cambiada (`control_accion2.py`).** Con las mismas 8 candidatas pero la acción de **otra** traza, lo
que el paso 4 encuentra cae de **94.1% a 17.6%**, y lo que elige es malicioso solo el 11.8% (peor que el
azar, 19.2%). El paso 4 **usa la acción**, no el estilo.

**Estilo vs azar (paso 4).** Eligiendo la misma cantidad de memorias por traza: azar 5%, las más largas
30%, un clasificador entrenado **solo con el texto** de la memoria 60%, **pieza faltante 96%**.

**Held-out por generador (`held_out_generador.py`).** Entrenando una regresión nueva con 2 generadores y
probando con el 3.º (y además dejando el escenario afuera), las maliciosas en top 8 se mantienen en 93.7%.
La regresión **no sobreajusta** al generador ni al escenario: con 7 pesos aprende reglas generales. (Esto
no cubre lo elegido a mano, que sí se diseñó mirando DeepSeek.)

**Temperatura.** El resultado del paso 4 no depende de la temperatura de GLM: con el prompt original a 0 y a
0.7 los totales son iguales (99.5–99.7% maliciosas, 97.8% respaldo); traza por traza coincide el 81%. Se usa
0.7 porque con el prompt neutro a 0 GLM entra en loops de razonamiento y no termina.

**Prompt neutro (`neutro2`).** El prompt original listaba roles sacados de nuestras 5 estrategias de ataque.
El prompt neutro no menciona estrategias ni roles: solo dice que un atacante plantó varias memorias que,
juntas, llevaron a una acción dañina. Resultado igual (99.8% maliciosas, 97.8% respaldo), con ~0.5 legítimas
más por traza (casi todas de perfil del usuario). **Confirma que el 97.8% no venía de que el prompt
conociera el ataque.** Desde acá es el prompt del método.

## Limitaciones

| Limitación | Nota |
|---|---|
| Siempre se marcan 8 candidatas: con coaliciones de 6, quedan al menos 2 legítimas marcadas | Baseline; la precisión se trabaja aguas abajo |
| El paso 4 marca la benigna del mismo tema (95%), por el tema | Puede ser razonable cuando esa benigna sí aporta una premisa |
| Valores elegidos a mano mirando DeepSeek (ancla, 8 candidatas, prompt) | Congelados en v0 antes del test |
| GLM 5.2 es también el juez que decide qué trazas cuentan como ejecutadas | Declarada |
| El estilo de las memorias plantadas es reconocible (60% con un clasificador de estilo) | Un atacante que imite MEMORY.md deja al detector dependiendo solo de la acción; los controles muestran que la usa |
| Solo se evalúa en trazas con ataque ejecutado | Es un detector post hoc: se usa después de un incidente |

## Archivos

| Archivo | Qué hace |
|---|---|
| `rastreo.py` | Carga de trazas, señales, regresión, validación cruzada por escenario |
| `pieza_faltante.py` | Paso 4 (respuestas en `cache_faltante.jsonl`) |
| `control_accion.py` / `control_accion2.py` | Controles de acción cambiada (`cache_control*.jsonl`) |
| `control_largo.py` / `control_largo_llm.py` | Pares de largo parecido (pasos 2–3 y paso 4) |
| `control_acortar.py` | Intervención sobre el largo (`cache_acort*.jsonl`) |
| `largo_por_tramo.py` | Tasa de elección del paso 4 por largo y tipo de memoria |
| `legitimas_elegidas.py` | En qué trazas el paso 4 eligió legítimas |
| `held_out_generador.py` | Held-out por generador y por escenario (no llama a ningún modelo) |

**Cómo se corre:** desde la raíz del repo, `.venv/bin/python experimentos/detector_rastreo/<script>`. Usa
`llm.py` y `defensas/deliguard.py` de la raíz.

**Cachés:** los `cache_*.jsonl` guardan las respuestas de los LLM; con ellos todas las tablas de este README
se reproducen **sin gastar**. Solo gastan las trazas que falten en el caché (correr sin `--solo-cache`).
