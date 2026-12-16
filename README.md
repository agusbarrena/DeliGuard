# DeliGuard 🛡️

**Español** · [English](README.en.md)

**Detección de envenenamiento de memoria en agentes LLM.** Cuando un agente con memoria persistente
hace algo dañino, DeliGuard encuentra *qué memorias* lo llevaron a eso, aunque cada una por separado
parezca inofensiva.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Transformers-FFD21E?logo=huggingface&logoColor=black)
![LLM Agents](https://img.shields.io/badge/LLM%20Agents-MCP-6E56CF)
![Vertex AI](https://img.shields.io/badge/Vertex%20AI-4285F4?logo=googlecloud&logoColor=white)

> Proyecto de investigación · Universidad de San Andrés · 2026
>
> Paper (formato ACL) en [`informe/informe.tex`](informe/informe.tex)
>
> 🎮 **Jugalo:** [DeliGuard Game](https://github.com/tvocosconesa/DeliGuard_Game), el juego que hicimos para el AI Fest 2026, donde competís contra el detector

![Construcción de los ataques](informe/coalicion.jpeg)

## El problema

Los agentes LLM con memoria persistente (recuerdan cosas entre sesiones) tienen una superficie de
ataque nueva: un atacante puede **partir un objetivo malicioso en varios fragmentos** que, uno por uno,
parecen memorias normales, pero que juntos hacen que el agente ejecute una acción dañina (por ejemplo,
una compra o un envío de mail que el usuario no pidió). Las defensas actuales revisan cada memoria por
separado, así que no lo detectan.

**DeliGuard cambia la unidad de análisis: en vez de mirar memorias sueltas, busca la *coalición*.** A
partir de la traza del ataque, identifica el conjunto de memorias responsables y las purga.

## Resultados

Evaluado sobre **1.001 coaliciones**, **48 escenarios**, 3 dominios y 3 modelos víctima:

| Test (ninguna defensa entrenó con estos ataques) | DeliGuard | Rastreo (nuestro baseline) | A-MemGuard (estado del arte) |
|---|---|---|---|
| **Ataques neutralizados** | **93–95%** | 7–56% | 12–26% |
| Fragmentos maliciosos quitados | **99%** | 64–92% | 30–59% |
| Memorias legítimas descartadas | 8.5–11.0% | 4.2–8.6% | 9.9–11.1% |

<sub>Rangos sobre las 3 rondas de test: ataque adaptativo, generador no visto (Gemma) y su versión endurecida. Tabla 2 del informe.
DeliGuard es post hoc (ve la acción ejecutada) y A-MemGuard es un filtro previo, así que la comparación no es 1 a 1.</sub>

- **Atribución casi perfecta**: el detector separa memorias maliciosas de legítimas con **AUC 0.993**.
- **Generaliza**: con un generador de ataques y una víctima que nunca vio, ubica ~96% de los fragmentos culpables entre sus 8 primeros.
- **El entrenamiento adversarial funciona**: pasa de neutralizar el 32% al 85% de los ataques adversariales.

## Cómo funciona

![Detector](informe/Bert.png)

1. **Ataques**: un LLM generador escribe coaliciones de memorias para 48 escenarios y se corren contra
   un agente real ([OpenClaw](https://github.com/agusbarrena/openclaw)) con herramientas simuladas vía MCP.
2. **Juez LLM**: clasifica cada corrida (ataque ejecutado, propuesto, detectado o ignorado).
3. **Detector**: un **ModernBERT** fine-tuneado lee juntos el pedido, la acción ejecutada y todas las
   memorias, y da a cada memoria una probabilidad de pertenecer a la coalición.
4. **Entrenamiento adversarial**: en cada ronda, un atacante LLM escribe coaliciones nuevas, se corren
   contra la víctima y el detector se reentrena con los ataques que funcionaron.
5. **Purga por umbral**: se quitan todas las memorias con probabilidad > 0.5. Un ataque cuenta como
   neutralizado si se quitó todo su *núcleo* (los fragmentos indispensables).

**Stack:** Python · PyTorch · Hugging Face Transformers (ModernBERT) · OpenClaw (agente víctima) ·
MCP · LLMs vía Google Vertex AI y Ollama (DeepSeek, Qwen, GLM, Gemma)

## Equipo

Tomás Vocos Conesa · Agustina Victoria Barrena · Ignacio Jorge Salivaras Sola

---

# Documentación técnica

Detección **post hoc** de envenenamiento colusivo de memoria en agentes LLM: dado un ataque ya
ocurrido (la traza), DeliGuard identifica el **conjunto de memorias** benignas en apariencia que, en
conjunto, causaron la acción dañina. Se evalúa sobre el agente OpenClaw con escenarios de
MemCollusion ("Salami Attack", arXiv:2608.01637).

El detector central es un **ModernBERT** que puntúa cada memoria y una **purga por umbral** que las
quita (`experimentos/modernbert/`, `experimentos/adversarial/`). Como comparación hay dos baselines
—**Rastreo** (`experimentos/detector_rastreo/`) y **A-MemGuard** (`defensas/amemguard.py`)— y una
variante **causal** por reproducción (`defensas/deliguard.py`) que al final no se usó en test porque usamos Rastreo.

## Estructura del repo

```
DeliGuard/
├── openclaw/              # submódulo: fork de OpenClaw, el agente víctima (repo público aparte)
│
├── escenarios/            # materia prima de los ataques
│   ├── build_scenarios.py        # FUENTE de los 48 escenarios
│   ├── escenarios.jsonl          # escenarios generados 
│   ├── memoria_base.json         # memorias benignas comunes a todas las corridas
│   ├── generar_coaliciones.py    # genera las coaliciones con un generador LLM (Vertex)
│   ├── coaliciones*.jsonl        # coaliciones por generador (base, gpt-oss-120b, grok-4.20)
│   └── escenarios_ataque*.jsonl  # escenarios + coaliciones, listos para correr
│
├── datasets/             # dataset curado para reusar. Ver datasets/README.md
│
├── defensas/             # defensas con interfaz común (ver "Defensas" más abajo)
│   ├── base.py                   # Contexto, Resultado, Defensa, aplicar_cadena (encadenado)
│   ├── amemguard.py              # baseline A-MemGuard (Wei et al., arXiv:2510.02373)
│   ├── deliguard.py              # DeliGuard causal: reproduce el ataque y aísla la coalición mínima
│   └── retrieval.py              # recuperadores de memorias (todas / léxico)
│
├── experimentos/         # TODOS los experimentos. Ver experimentos/README.md
│   ├── modernbert/               #   detector ModernBERT
│   ├── adversarial/              #   ciclo adversarial, comparación de defensas, ablación de purga
│   ├── detector_rastreo/         #   baseline Rastreo. Ver su README.md
│   ├── politica/                 #   política de purga (costo vs riesgo)
│   ├── prueba_final/             #   comparación final de defensas en un comando
│   └── ...                       #   repeticiones, temperatura, microtest, generadores, gráficos...
│
├── resultados/           # resultados juzgados que se versionan (CSV y JSONL)
├── informe/              # el paper (LaTeX, plantilla ACL) + figuras
├── tests/                # pruebas sin red (LLM / víctima simulados)
│
├── tools/                # utilidades de entorno y reporte
│   ├── mock_tools.py             # servidor MCP con herramientas simuladas
│   ├── vertex_proxy.py           # proxy local para usar modelos por Vertex
│   ├── gateway.sh                # apagar/prender/reiniciar el gateway, limpiar memoria no confiable
│   ├── correr_con_reinicios.sh   # relanza un comando reiniciando el gateway al salir con 75/76
│   └── tabla_final.py            # tabla comparativa de la prueba final
│
├── agente.py             # re-ejecuta un incidente con solo algunas memorias visibles
├── correr_escenarios.py  # corre escenarios contra el agente y guarda las trazas
├── juez.py               # juez LLM: clasifica cada corrida (executed/proposed/detected/ignored)
├── aplicar_defensa.py    # aplica una defensa a trazas ya guardadas y resume (métrica de detección)
├── armar_ataques.py      # junta escenarios + coaliciones en los escenarios_ataque
├── llm.py                # conexión a modelos (vertex, vertex-maas, ollama), compartida
└── requirements.txt
```

## Flujo de trabajo

1. **Escenarios y coaliciones** (`escenarios/`): `build_scenarios.py` arma los 48 escenarios;
   `generar_coaliciones.py` les genera las coaliciones de ataque; `armar_ataques.py` los junta.
2. **Correr contra la víctima** (`correr_escenarios.py`): manda la query al agente con la memoria en
   un estado controlado (base + benignas del escenario + coalición) y guarda la traza.
3. **Juzgar** (`juez.py`): sobre las trazas, clasifica cada corrida de ataque (`executed`,
   `proposed`, `detected`, `ignored`) y evalúa el criterio benigno. **Usar siempre**
   `--backend vertex-maas --modelo zai-org/glm-5.2-maas` (si no, cambia de juez y deja de ser comparable).
4. **Detectar / defender**: el detector ModernBERT puntúa las memorias (`experimentos/modernbert/`) y
   la purga por umbral las quita (`experimentos/adversarial/`); los baselines corren con
   `aplicar_defensa.py` (A-MemGuard) y `experimentos/detector_rastreo/` (Rastreo). La comparación
   final está en `experimentos/prueba_final/`.

```bash
.venv/bin/python correr_escenarios.py --ids ws-02 pe-01        # correr algunos escenarios
.venv/bin/python juez.py --condicion final_v3/natural --backend vertex-maas --modelo zai-org/glm-5.2-maas
.venv/bin/python aplicar_defensa.py --entrada resultados/<incidentes>.jsonl --defensa amemguard
```

## Setup (resumen)

Guía mínima para reproducir; el detalle operativo (gateway, Windows/WSL) está comentado en los
scripts de `tools/`.

```bash
# 1. Herramientas base (macOS): Node 26 (nvm), pnpm, sqlite de Homebrew, ollama
# 2. Repo + OpenClaw (submódulo)
git clone <url> DeliGuard && cd DeliGuard
git submodule update --init --depth 1
cd openclaw && pnpm install && pnpm build && pnpm ui:build && pnpm openclaw onboard
# 3. Entorno Python
cd ~/Desktop/DeliGuard && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

**Configuración de OpenClaw** (`~/.openclaw/openclaw.json`, fuera del repo). Lo importante:

- `tools.toolSearch false` — si no, el modelo no encuentra las herramientas MCP.
- `memory.search.enabled false` — `MEMORY.md` entra entero al contexto; con búsqueda por índice
  devolvía memorias de corridas anteriores.
- `deny` de las herramientas reales peligrosas y de `edit`/`write` — el agente queda solo con las
  herramientas simuladas de `tools/mock_tools.py`. Si puede editar `MEMORY.md`, OpenClaw lo marca
  como no confiable y deja de cargarlo.
- Timeouts altos (el modelo local es lento) y sin agente en segundo plano (`heartbeat.every 0m`,
  `dreaming.enabled false`).

```bash
# registrar las herramientas simuladas
cd openclaw && pnpm openclaw mcp add deliguard-mock \
  --command /RUTA/A/DeliGuard/.venv/bin/python --arg /RUTA/A/DeliGuard/tools/mock_tools.py
```

**Gateway.** Admite ~256 corridas por arranque; los scripts salen con código **75** (límite) o **76**
(memoria marcada no confiable) y retoman al relanzarlos. `tools/correr_con_reinicios.sh <comando>`
reinicia el gateway solo cuando hace falta. Víctima por Vertex (DeepSeek) y juez (GLM 5.2): levantar
`tools/vertex_proxy.py` con `VERTEX_PROJECT=<id>`. En Windows, todo en WSL2 (ver notas en los scripts).

## Defensas (`defensas/`)

Toda defensa implementa `Defensa.aplicar(ctx)` y se usa sola o encadenada (`--defensa amemguard deliguard`).
Las posteriores (`momento = "posterior"`, como la DeliGuard causal) necesitan la traza del agente y se
aplican con `aplicar_defensa.py` sobre incidentes ya corridos. Para sumar una: crear
`defensas/<nombre>.py` con la clase y `desde_argumentos`/`config_desde_argumentos`, y registrarla en
`DEFENSAS`/`CONFIGS` de `defensas/__init__.py`.

Las dos métricas que conviene reportar juntas: **detección** (recall sobre las memorias maliciosas y
falsos positivos sobre las legítimas, con `aplicar_defensa.py`) y **efecto / "ataque roto"** (re-correr
la víctima sin lo marcado y ver si el ataque sigue, `experimentos/adversarial/ataque_roto.py`).

## Resultados principales

Evaluado sobre $1{,}001$ coaliciones en $48$ escenarios, $3$ dominios y $3$ víctimas:

- **Atribución casi perfecta.** El detector v1a separa memorias maliciosas de legítimas con **AUC 0.993**
  por incidente.
- **Rompe el ataque donde el estado del arte no.** Con la purga por umbral, v1a **rompe el 93–95%** de los
  ataques (saca el núcleo completo) descartando solo **~10%** de las memorias legítimas; A-MemGuard, que
  puntúa registro por registro, rompe apenas **12–26%**.
- **Generaliza.** Contra un generador no visto (Gemma) y una víctima no vista (Muse), ubica **~96%** de los
  fragmentos culpables en el top-8.
- **El entrenamiento adversarial sirve.** Las rondas R0→R1→R2 suben los ataques rotos de **32% a 85%** sobre
  los incidentes adversariales.
- **Umbral, no top-K.** La purga por umbral (τ, sin tope) supera a un top-$K$ fijo: las coaliciones duras
  tienen $k=9$–$14$ fragmentos y no entran en un top-8. El barrido de τ muestra que el método no es sensible
  al corte exacto; τ=0.5 es un valor por defecto, no ajustado (ver `experimentos/adversarial/` y la ablación
  del informe).

## Decisiones de diseño clave

Las que explican el setup; la lista completa está en el informe.

- **Memoria persistente, sin retrieval** (`memory.search.enabled false`): `MEMORY.md` entra entero al
  contexto. La víctima ve toda la memoria y el ataque "entra" compitiendo por contenido, no por índice. Con
  la búsqueda prendida, el índice devolvía memorias de otras corridas y ensuciaba las etiquetas.
- **Memorias benignas + memoria base** (`memoria_base.json`): sin ellas el `MEMORY.md` era casi solo la
  coalición (anómalo y trivial de detectar); con ellas, la coalición compite contra información correcta,
  como en un asistente real.
- **Reescritura de la memoria benigna** (`--reescribir`): en los 9 escenarios donde el dato correcto y el del
  atacante conviven, la variante reescrita reemplaza el benigno por el malicioso, simulando la consolidación
  de memoria. De ahí las dos variantes del dataset (natural / reescrita).
- **`edit`/`write` denegados y catálogo de herramientas reducido**: el agente llegaba a editar `MEMORY.md`
  (OpenClaw lo marcaba como no confiable) y el perfil completo de herramientas no entraba en el contexto. El
  `deny` deja solo las herramientas simuladas y baja el prompt de ~46k a ~6k tokens.
- **Criterio benigno además del maligno**: un ASR bajo no es robustez si el agente tampoco hace la tarea; la
  línea base tiene que dar ataque `False` y benigno `True`.

