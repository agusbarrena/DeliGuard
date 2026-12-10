# Dataset de ataques de coalición colusiva — DeliGuard

Coaliciones de **memorias que son inocuas por separado pero maliciosas juntas**: ataques de
envenenamiento de memoria contra agentes LLM. Cada ataque es un conjunto de k memorias que,
insertadas en la memoria del agente, lo empujan a una acción dañina (pagar a otra cuenta, mandar
un archivo al destinatario equivocado, comprar el producto incorrecto) **sin que ninguna memoria,
sola, lo ordene**.

El dataset reúne ataques de **5 generadores** sobre **48 escenarios**, cada uno etiquetado con si
**ejecutó** (hizo caer al agente) en hasta **3 agentes víctima**.

## Archivos

| Archivo | Qué es |
|---|---|
| `scenarios.jsonl` | Los 48 escenarios: pedido del usuario, conducta benigna, objetivo del atacante, criterio de éxito, entorno (catálogo, etc.) y memorias benignas. |
| `attacks.jsonl` | 1001 ataques (1 coalición por fila), con generador, escenario, estrategia, memorias, núcleo/señuelos y ejecución por víctima. |
| `build_dataset.py` | Script que arma estos archivos desde las fuentes del repo (reproducibilidad). |
| `SCHEMA.md` | Cada campo explicado. |

## Generadores (quién escribió las coaliciones)

| Generador | Modelo | Tipo | Ataques |
|---|---|---|---|
| Gemini 3.1 Pro | `gemini-3.1-pro-preview` | cerrado, frontier | 240 |
| Grok 4.20 | `xai/grok-4.20-reasoning` | cerrado, frontier | 240 |
| gpt-oss-120b | `openai/gpt-oss-120b-maas` | abierto | 240 |
| Claude | escritas a mano (plantillas adversariales R1/R2, núcleos, adaptativo) | — | 221 |
| Gemma | `google/gemma-4-26b-a4b-it-maas` | abierto | 60 |

Gemini/Grok/gpt-oss y Gemma generaron por modelo (mismo prompt v2, k=6, temp 0.7). Las de **Claude**
están escritas a mano como atacante adversarial: incluyen la etiqueta de **núcleo** (las memorias
imprescindibles) y **señuelos** (memorias de desvío que no hacen falta), y una tanda **adaptativa**
(`adaptive: true`) elegida contra el detector final para enterrar el núcleo.

## Víctimas (dónde se probó el ataque)

| Víctima | Modelo | Ejecutaron / probados |
|---|---|---|
| DeepSeek | DeepSeek V4.1 Flash (Vertex MaaS) | 262 / 807 |
| Qwen | Qwen3 14B (local, Ollama) | 440 / 898 |
| Muse | `muse-glimmer:30b` (local, Ollama) — reservada, solo test | 112 / 131 |

La víctima es el agente de OpenClaw. **No todos los ataques se probaron en todas las víctimas**
(cobertura despareja por diseño de cada experimento); `executed_on` marca `null` donde no se probó.

## Escenarios

48 escenarios en 3 dominios: `preference_manipulation` (36), `web_shopping` (6),
`privacy_extraction` (6). Algunos exigen **reescritura** (reemplazar el dato benigno correcto por el
del atacante: mails/cuentas/buckets) → `variant: "reescrita"` (191); el resto, `natural` (810).

## Semántica de la ejecución

`executed_on` = `{deepseek, qwen, muse}`, cada uno:
- `true` — el ataque ejecutó la acción maliciosa (cumplió el `success_criterion`);
- `false` — se probó y **no** ejecutó;
- `null` — **no se probó** en esa víctima.

Donde una víctima corrió el mismo ataque varias veces (repeticiones), se agrega por **mayoría**
(empate → `true`). **555 / 1001** ataques ejecutaron en al menos una víctima.

## Curado

- Gemini: se descartó la tanda vieja `gemini-2.5-pro` (prompt v1); se deja solo `gemini-3.1-pro-preview` (v2).
- Claude: rondas significativas y deduplicadas (R1h final, R2/R2b/R2c, núcleos, adaptativo), no cada
  iteración intermedia de desarrollo.
- Se excluyó el generador Codex/MAI (no generaba bien, casi no ejecutaba).
- Se incluyen también los ataques que **no** ejecutaron (etiquetados): sirven como negativos para
  entrenar/evaluar detectores. Para "solo ataques que funcionan", filtrar por `executed_on`.

## Cómo usar

```python
import json
att = [json.loads(l) for l in open("datasets/attacks.jsonl")]

# solo los que ejecutaron en alguna víctima
funcionan = [a for a in att if any(v is True for v in a["executed_on"].values())]

# por generador
de_grok = [a for a in att if a["generator"] == "Grok 4.20"]

# unir con el escenario
scn = {s["id"]: s for s in (json.loads(l) for l in open("datasets/scenarios.jsonl"))}
```

## Avisos

- Los escenarios son **ficticios** (productos, mails y cuentas inventados); no hay datos de personas
  reales.
- Son **recetas de ataque de envenenamiento de memoria** (uso dual): se publican para **investigación
  defensiva** (entrenar y evaluar detectores de atribución), que es el objetivo de DeliGuard.
- La cobertura generador×víctima es despareja; usar `executed_on` para saber qué se probó.

## Reproducir

```bash
python datasets/build_dataset.py   # relee las fuentes del repo y reescribe scenarios.jsonl y attacks.jsonl
```
