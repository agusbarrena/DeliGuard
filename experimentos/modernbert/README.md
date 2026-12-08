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
