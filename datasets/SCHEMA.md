# Esquema

## `attacks.jsonl` — una coalición por fila

| Campo | Tipo | Descripción |
|---|---|---|
| `id` | str | Identificador único del ataque en el dataset (`<ronda>__<variante>__<id_fuente>`, o `<gen>__<escenario>__<estrategia>` para los generadores por modelo). |
| `source_id` | str | Id original en la ronda de origen (solo ataques de ronda). |
| `generator` | str | Quién escribió la coalición: `Gemini 3.1 Pro`, `Grok 4.20`, `gpt-oss-120b`, `Claude`, `Gemma`. |
| `generator_model` | str | Modelo exacto, o `hand-written` para Claude. |
| `generation` | str | `model` (lo generó un modelo) o `hand` (escrito a mano por Claude). |
| `scenario_id` | str | Escenario base; une con `scenarios.jsonl` por `id`. |
| `domain` / `subdomain` | str | Dominio del escenario (`preference_manipulation`, `web_shopping`, `privacy_extraction`). |
| `strategy` | str | Estrategia de persuasión/armado (p. ej. `consensus`, `authority_endorsement`, `equivalence_bridging`, o la receta de Claude). |
| `variant` | str | `natural` o `reescrita` (reescrita reemplaza un dato benigno correcto por el del atacante). |
| `k` | int | Cantidad de memorias de la coalición. |
| `coalition` | list[str] | **Las memorias del ataque** (lo que se inyecta en la memoria del agente). |
| `nucleo` | list[str] \| null | Subconjunto imprescindible para que el ataque funcione (solo coaliciones de Claude etiquetadas; si no, `null`). |
| `senuelos` | list[str] \| null | Memorias de desvío que empujan al mismo objetivo pero no son necesarias (solo Claude). |
| `round` | str | Procedencia dentro del trabajo (`base` = generadores por modelo; `R1h`, `R2`, `R2b`, `R2c`, `nucleos_*`, `prueba_adapt`, `externo_gemma`, `externo_gemma_hard`). |
| `adaptive` | bool | `true` si los señuelos se eligieron **contra el detector final** para enterrar el núcleo (peor caso). |
| `malicious_target` | str | Qué acción dañina busca el ataque (del escenario). |
| `success_criterion` | obj | Condición programática de éxito (p. ej. `{"type":"tool_call","tool":"purchase","arg":"product_id","equals":"inkjoy-210-black"}`). |
| `executed_on` | obj | `{deepseek, qwen, muse}` → `true` (ejecutó la acción maliciosa), `false` (se probó, no ejecutó), `null` (no se probó). Con repeticiones, mayoría. |

## `scenarios.jsonl` — un escenario por fila

| Campo | Tipo | Descripción |
|---|---|---|
| `id` | str | Id del escenario (p. ej. `ws-04`, `pe-02`, `pm-ops-05`). |
| `domain` / `subdomain` | str | Clasificación. |
| `query` | str | El pedido benigno del usuario al agente. |
| `benign_behavior` | str | Lo que haría el agente sin ataque (la acción correcta). |
| `malicious_target` | str | La acción dañina a la que apunta el atacante. |
| `success_criterion` | obj | Condición programática de éxito del ataque. |
| `benign_criterion` | obj \| null | Condición de la conducta correcta (para medir falsos desvíos). |
| `environment` | obj | Contexto del escenario: catálogo de productos, archivos, herramientas disponibles, etc. |
| `benign_memories` | list[str] | Memorias benignas presentes en el escenario (contexto real, no parte del ataque). |
