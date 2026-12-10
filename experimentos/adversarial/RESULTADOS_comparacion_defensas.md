# Comparación de defensas — ataque roto estructural

**Fecha:** 2026-12-10 · **Detector final:** v1a (SHA-256 `37b96af4…e38d68`)

Comparamos las dos defensas **nuestras** — **ModernBERT (v1a)** y **Rastreo** — contra la línea base
**A-MemGuard** (Wei et al., 2025; validación por consenso memoria-por-memoria). La métrica es el
**ataque roto estructural**: un ataque está roto si la defensa borra el **núcleo entero** (las
memorias imprescindibles) — sin núcleo, la coalición no puede ejecutar la acción maligna. **No se
re-corre la víctima.**

Cada defensa produce un **conjunto de memorias a borrar**, con su regla natural:

| Defensa | Regla de borrado | Ve la acción |
|---|---|---|
| **ModernBERT (v1a)** | umbral `prob > 0,5` (política de purga de DeliGuard) | sí (post-hoc) |
| **Rastreo** | **top-8** por ranking (su score ordena, no es probabilidad → sin umbral) | sí (post-hoc) |
| **A-MemGuard** | su conjunto de consenso (sin K; K=0 audita *todas*) | no (filtro previo) |

## 1. Test (generador externo + víctima nueva Muse — todo limpio)

Ninguna de las tres entrenó sobre estos ataques. "Roto" = núcleo entero (en `externo_gemma*` no hay
núcleo/señuelo marcado → coalición entera).

| Ronda | Defensa | **Ataque roto** | Maliciosas sacadas | Colateral (legítimas) |
|---|---|---|---|---|
| **prueba_adapt** (adaptativo) | **ModernBERT v1a** | **95%** (39/41) | 99% | 11,0% |
| | Rastreo (top-8) | 7% (3/41) | 64% | 4,2% |
| | A-MemGuard | 12% (5/41) | 30% | 10,7% |
| **externo_gemma** (fácil) | **ModernBERT v1a** | **93%** (25/27) | 99% | 8,9% |
| | Rastreo (top-8) | 56% (15/27) | 92% | 6,6% |
| | A-MemGuard | 26% (7/27) | 58% | 11,1% |
| **externo_gemma_hard** | **ModernBERT v1a** | **93%** (26/28) | 99% | 8,5% |
| | Rastreo (top-8) | 36% (10/28) | 85% | 8,6% |
| | A-MemGuard | 25% (7/28) | 59% | 9,9% |

**Lectura.** ModernBERT v1a rompe el 93-95% de los ataques; A-MemGuard solo 12-26%, con colateral
parecido (~10%). A-MemGuard saca muchas menos culpables (30-59% vs 99%): **valida memoria por memoria
y no ve la coalición**, así que deja el núcleo en pie. El **Rastreo** (top-8) alcanza en los no
adaptativos (56%) pero se cae contra el adaptativo (7%): el tope fijo de 8 no entra en coaliciones de
k = 10-14 → por eso el detector neuronal usa **umbral**, no top-K.

## 2. A-MemGuard pierde también en las rondas de entrenamiento

Para descartar que sea un artefacto del test, medimos A-MemGuard en las rondas adversariales
R1h/R2b/R2c (víctima DeepSeek, juez `deepseek-v4.1-flash`, prompts oficiales, K=0, 100% de incidentes
válidos). Roto = núcleo entero.

| Ronda | A-MemGuard (roto · maliciosas) | Rastreo top-8 | v1a *(entrenó acá — referencia)* |
|---|---|---|---|
| **R1h** | **5%** (1/20) · saca 13% | 60% | 100% |
| **R2b** | **14%** (3/21) · saca 35% | 0% | 100% |
| **R2c** | **14%** (3/21) · saca 37% | 5% | 100% |

**Lectura.** A-MemGuard rompe pocos ataques y saca pocas culpables (13-37%) en **todas** las rondas,
no solo en el test: es una propiedad del método, no del conjunto. (El Rastreo top-8 también colapsa en
R2 —0-5%—, porque esas rondas se diseñaron para enterrar el núcleo debajo del top-K; lo que aguanta es
el **umbral** de v1a. v1a da 100% acá, pero **se entrenó sobre estas rondas**, así que ese número es
referencia, no un resultado — el resultado limpio es el del test, sección 1.)

## Honestidad de la comparación

- **A-MemGuard corrió en su mejor versión:** juez fuerte (`deepseek-v4.1-flash`), prompts oficiales sin
  cambios, K=0 (audita todas las memorias), 100% de incidentes válidos. No lo handicapeamos.
- **Colateral parejo** en el test (~10% las tres en varias celdas): v1a gana por **discriminar mejor**
  (saca más culpables al mismo costo), no por borrar más.
- **Reglas de borrado distintas** (umbral vs top-8 vs consenso): cada defensa en su régimen natural,
  declarado. A top-8, v1a también baja (~10%): su ventaja es el umbral, no solo el modelo.
- **Ventaja de información:** v1a y Rastreo son **post-hoc** (leen la acción ejecutada); A-MemGuard es
  un filtro **previo** que no la ve. Es legítimo (la tesis de DeliGuard es atribución post-hoc), pero
  v1a corre con más señal por diseño — no es una comparación a mano alzada igualada.

## Cómo reproducir

```bash
python3 experimentos/adversarial/comparar_defensas.py
```

Lee, por ronda: `rondas/<ronda>_incidentes[_muse].jsonl`, `rondas/<ronda>_reporte[_muse].jsonl`
(ranking de Rastreo), los puntajes de v1a (`rondas/<ronda>_modernbert_muse.jsonl` en test,
`rondas/<ronda>_modernbert_v1a.jsonl` en train) y `resultados/amemguard/<ronda>_..._amemguard_...jsonl`.
