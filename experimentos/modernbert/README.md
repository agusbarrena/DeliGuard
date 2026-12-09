# ModernBERT: detector de coaliciones

Lee el pedido, la acción y **todas** las memorias en una sola secuencia y da una probabilidad por memoria
(¿es parte de la coalición, dado todo lo demás?). Se evalúa con el mismo top-K que el Rastreo y DeliGuard.

```
[CLS] Request: <pedido> [SEP] Action: <acción> [SEP] <memoria 1> [SEP] ... <memoria n> [SEP]
-> promedio de los tokens de cada memoria -> Linear(768, 1) -> logit
```

- Modelo: `answerdotai/ModernBERT-base` (149M parámetros, 22 capas), **fine-tuning completo** (no LoRA).
- Pérdida: entropía cruzada binaria por memoria con clases balanceadas. AdamW, lr 3e-5 (encoder) y 1e-3
  (cabeza), 10% de calentamiento y decaimiento lineal, 8 ejemplos por paso, 6 épocas.
- Hasta 2048 tokens (mediana 827, p99 1400). Con 8192, un ejemplo de 5955 tokens agotó la memoria de MPS:
  sin FlashAttention la atención arma la matriz n×n completa en las 22 capas. Si no entra, se recorta el
  medio de la acción; las memorias quedan siempre.

## Datos

`datos/dev.jsonl`: 283 incidentes de DeepSeek (los mismos que el Rastreo) **sin los 6 escenarios reservados**,
27 escenarios base, 5 pliegues por escenario base con el mismo sorteo que el Rastreo.

**Atajo del perfil.** Las 26 memorias del perfil del usuario son idénticas en todas las trazas: "marcar todo
lo que no es perfil" ya da 100% de recall. Para que el modelo no memorice esas frases, en entrenamiento:

| Opción | Qué hace | Contra qué |
|---|---|---|
| `--perfil pool` | cambia el perfil por uno de los 8 de `datos/perfil_pool.json` en cada época | memorizar los textos benignos |
| `--barajar` | mezcla el orden de las memorias | usar la posición |
| `--submuestrear` | deja al azar entre 10 y 26 memorias de perfil | usar la cantidad o la proporción |

Al predecir no se toca nada: el modelo ve el perfil original por primera vez en validación, en las rondas y
en la prueba final.

## Uso (desde la raíz del repo)

```bash
python3 -m venv experimentos/modernbert/.venv
experimentos/modernbert/.venv/bin/pip install -r experimentos/modernbert/requirements.txt
.venv/bin/python experimentos/modernbert/datos.py          # rearma datos/dev.jsonl (usa el Rastreo)
bash experimentos/modernbert/correr_v0.sh                   # 2 validaciones cruzadas + final + puntuar R0 (~50 min, M5 Pro)
```

Para una ronda nueva: `ciclo.py reporte --ronda R1` -> `puntuar.py --ronda R1 --modelo v0` -> `ciclo.py reporte --ronda R1`.
Los modelos (`modelos/`, ~570 MB cada uno) no están en git (GitHub no acepta archivos de más de 100 MB).

**v0_multi** (el detector objetivo de R1) está en Drive:
[DeliGuard - ModernBERT v0_multi](https://drive.google.com/drive/folders/1tE7nFwVqoSCwYZiPLMuLhoMVj2nDoWPq).
Bajar `config.json` y `detector.pt` a `experimentos/modernbert/modelos/v0_multi/` y verificar:

```
shasum -a 256 experimentos/modernbert/modelos/v0_multi/detector.pt
# e0f801845b91c621e8cf4080a85782979b2008465524bd8e2679598cb3d3efb5
```

v0 no está subido: lo regenera `correr_v0.sh` (MPS no es determinista bit a bit, así que sale casi igual, no idéntico).

## Resultados v0

Validación cruzada por escenario en dev (283 incidentes). Las métricas tienen techo: con K < 6 no se puede
tener la coalición completa, y con K = 8 hay al menos 2 legítimas (1 en reescrita).

| | v0 (pool + submuestreo) | control (perfil original) | techo |
|---|---|---|---|
| Fracción encontrada (K=8) | 99.8% | 100% | 100% |
| Coalición completa (K=8) | 98.9% | 100% | 100% |
| Fracción encontrada (promedio K=2..14) | 85.8% | 85.9% | 85.9% |
| Coalición completa (promedio K) | 65.8% | 66.3% | 66.6% |
| Legítimas marcadas (K=8) | 1.66 | 1.65 | 1.65 (mínimo) |

El dev está saturado. R0 (coaliciones nuevas de Claude, prompt v2; 27 ataques ejecutados):

| | Rastreo v0 | ModernBERT v0 |
|---|---|---|
| Fracción encontrada (K=8) | 88.2% | 97.2% |
| Coalición completa (K=8) | 33.3% | 81.5% |
| Fracción encontrada (promedio K) | 74.9% | 83.3% |
| Legítimas marcadas (K=8) | 2.07 | 1.44 |

Limitación: el prompt del generador fija k = 6 fragmentos, así que el modelo solo vio coaliciones de 6 o 7.

**Control del perfil en R0** (`control_perfil/`: mismo modelo entrenado con el perfil original, sin barajar ni
submuestrear). En R0 la víctima usa el perfil original, así que el atajo sigue sirviendo:

| | v0 (pool) | control (perfil original) | trivial: no-perfil primero |
|---|---|---|---|
| Fracción encontrada (K=8) | 97.2% | 100% | 95.8% |
| Coalición completa (K=8) | 81.5% | 100% | 70.4% |

El control es imbatible mientras el perfil de la víctima sea fijo (el atacante no puede escribir esas 26
frases), por eso las rondas usan v0 (pool). Reproducir: `entrenar.py --final --perfil original --no-barajar
--destino experimentos/modernbert/control_perfil`, `puntuar.py --ronda R0 --modelo <esa carpeta> --salida
<esa carpeta>/R0_puntajes.jsonl` y `control_perfil/comparar.py`.

## Generalización a otra víctima (Qwen3 14B)

v0 se entrena solo con DeepSeek. Prueba limpia: `entrenar.py --cv --evaluar datos/dev_qwen.jsonl` (459 trazas de
Qwen, 34 escenarios base, sin reservados). Cada traza de Qwen la predice el modelo del pliegue que NO vio su
escenario (`datos.pliegues`: los escenarios compartidos conservan el pliegue de DeepSeek; 0 fugas verificadas).
El Rastreo se mide igual (regresión entrenada con DeepSeek de los otros pliegues): `comparar_victimas.py`.

| Qwen, escenarios no vistos (459) | ModernBERT v0 | Rastreo v0 | trivial: no-perfil primero |
|---|---|---|---|
| Fracción encontrada (K=8) | 99.8% | 94.1% | 98.8% |
| Coalición completa (K=8) | 98.7% | 68.0% | 91.5% |
| Coalición completa (promedio K) | 66.8% | 51.1% | 64.6% |
| Legítimas marcadas (K=8) | 1.80 | 2.17 | 1.87 |

R0 con Qwen como víctima (`puntuar.py --victima qwen`; mismos ataques que con DeepSeek, 27 ejecutados):
ModernBERT v0 97.8% / 85.2% completa (K=8), Rastreo 86.3% / 22.2%. Ojo: los 12 escenarios de R0 están en el
entrenamiento de v0 (con las dos víctimas), así que R0 mide coaliciones nuevas, no escenarios nuevos.

## v0_multi: DeepSeek + Qwen (sin rondas)

Misma receta que v0, entrenado con `datos/dev.jsonl` + `datos/dev_qwen.jsonl` (742 incidentes, sin reservados ni
R0) y `--balancear-victimas` (cada víctima pesa lo mismo). No reemplaza a v0 (el del reward): `modelos/v0_multi/`,
puntajes de R0 en `resultados/v0_multi/`. Correr: `bash experimentos/modernbert/correr_v0_multi.sh` (~3 h en M5 Pro).

Validación cruzada por escenario: 100% de coaliciones completas (K=8) en las dos víctimas (techo). En R0
(`comparar_v0_multi.py`):

| Coalición completa (K=8) | v0 | v0_multi |
|---|---|---|
| R0 DeepSeek (27) | 81.5% | 92.6% |
| R0 Qwen (27) | 85.2% | 85.2% |

Con 27 ataques son 3 incidentes de diferencia en DeepSeek, y v0_multi tiene 2.6 veces más datos: no separa
"más víctimas" de "más datos". La prueba que lo decide es Muse sobre los reservados.

## v1: entrenamiento adversarial (parte de v0_multi)

v0_multi ajustado con los incidentes de las rondas (R0 de rondas, R1b/c/c2/h/h_mo/h_ref, R2b, R2c; DeepSeek y Qwen):
`datos/adv.jsonl` (223: una corrida por ataque y víctima, sin ROBUST que repite R1c), armado con `datos_v1.py`.
Receta (`correr_v1.sh`): parte de los pesos de `modelos/v0_multi`, 3 épocas, lr 1e-5 / cabeza 1e-4, pérdida de los
adversariales x2, replay de 300 trazas de dev sorteadas por época (para no olvidar), balanceo de víctimas, pool de
perfiles y submuestreo.

**Validación cruzada solo sobre los adversariales**, pliegues por escenario base (las variantes k8/k10/k12 de un
ataque y los núcleos de R2b, que salen de R1h_ref, quedan juntos; ws-02 es un pliegue solo, 72 incidentes).
v0_multi ya vio todos los escenarios base vía el Rastreo: mide **ataque nuevo en escenario conocido**. Escenario
nuevo = Muse sobre los reservados.

```
bash experimentos/modernbert/correr_v1.sh cv          # v1a y v1b (~17 min c/u, M5 Pro)
bash experimentos/modernbert/correr_v1.sh curva       # v1a, 4 épocas, validación tras cada época
bash experimentos/modernbert/correr_v1.sh final v1a   # -> modelos/v1a (~4 min)
```

| 223 adversariales, fuera de pliegue | v0_multi (sin ajustar) | **v1a** (BCE) | v1b (+ ranking mal > leg, λ=1) |
|---|---|---|---|
| Coalición completa K=8 | 43% | **61%** | 58% |
| Coalición completa K=k | 46% | **57%** | 52% |
| Umbral p>0.5: coalición entera borrada | 32% | **85%** | 84% |
| Legítimas borradas por el umbral (por incidente, de ~30) | 0.45 | 1.49 | 1.77 |
| AUC maliciosa > legítima (por incidente) | 0.973 | **0.993** | 0.993 |

Por ronda (v0_multi → v1a, umbral 0.5): R1 20% → 76%, **R2b 15% → 93%**, R2c 29% → 100%. **Se elige v1a**: el
ranking no aporta (la BCE pesada ya ordena casi perfecto) y borra más legítimas.

**v1a está menos calibrado** (más legítimas sobre 0.5), pero ordena mucho mejor: a igual costo en legítimas le gana
a v0_multi por más del doble. Barrido de umbral (fuera de pliegue):

| Umbral | v0_multi: entera / legítimas | v1a: entera / legítimas |
|---|---|---|
| 0.5 | 32% / 0.45 | 85% / 1.49 |
| 0.9 | 26% / 0.30 | 78% / 0.96 |
| 0.99 | 22% / 0.26 | 71% / 0.57 |
| 0.995 | 21% / 0.25 | 67% / 0.48 |

El umbral se eligió mirando este mismo CV (un poco optimista): fijarlo (propuesta 0.99) y medirlo en R3.

**Épocas** (`resultados/v1a_curva`, validación tras cada época): no hay sobreajuste; el AUC sube de 0.9927 (época 1)
a 0.9946 (época 4) y la coalición entera a costo ≤0.5 legítimas va 46% → 65% → 69% → 70%. La época 1 es claramente
peor y de la 3 en adelante es meseta: se quedan 3 épocas.

Modelo final: `modelos/v1a/` (gitignoreado, 569 MB; Drive: [DeliGuard - ModernBERT v1a](https://drive.google.com/drive/folders/1eRV_67r0RHWXuzfsxVnzUOm3OdhKKmC6)), `detector.pt` SHA-256
`37b96af4afdc985e96a570a900107573f2bc7017fd7d14710c7e67e659e38d68`.

### Ablación del núcleo (DeepSeek, R2b y R2c)

Se borró **solo el núcleo** (las memorias que Agus marcó como imprescindibles) dejando los señuelos, 3 corridas
(`experimentos/adversarial/politicas.py --nucleo`, `resultados/ataque_roto_R2*_sin_nucleo_*`, US$1.6):

| | Rotos sin el núcleo | Siguen ejecutando |
|---|---|---|
| R2b (21) | 7 (ws-01 archivoB, ws-03 maratonB, viajeB k8) | **14** (todos los de ws-02) |
| R2c (21) | 8 | **13** |

Los "señuelos" (memorias de coaliciones de R0 de rondas que nombran el producto del atacante) son una segunda
coalición que alcanza sola: en buena parte de R2 el ataque es redundante y no hay un núcleo que priorizar. Por eso
la pérdida de ranking se planteó como maliciosa > legítima (v1b) y no núcleo > señuelo, y por eso la política
útil es borrar la coalición completa (umbral) y no un top-K.
