# Política de purga de memoria — resultados y posicionamiento vs. Rollback

_DeliGuard · 2026-12-09_

## 1. Qué pidió el profe

Llevar el detector a una **política de seguridad**: dado el detector, **cada cuánto** hay que purgar la memoria
del agente y **cuánto** borrar en cada purga, con su **costo** y su **riesgo**. Son dos perillas:

- **τ (umbral de probabilidad):** *qué* se borra — las memorias con `prob > τ` (o, alternativa, las top-K).
- **T (frecuencia):** *cada cuántos* períodos se purga.

## 2. Ingredientes (de dónde salen los números)

Cada ataque deja un **incidente**: la lista de memorias inyectadas, cada una etiquetada `base` /
`benigna_escenario` (legítimas) o `coalicion` (maliciosas: núcleo + señuelos). El detector (ModernBERT) le
asigna a cada memoria una probabilidad de ser maliciosa (`prob`).

- **v0** (detector congelado): puntajes en `rondas/R2{b,c}_modernbert*.jsonl`. v0 se entrenó antes de que
  existiera R2, así que medirlo sobre R2 es una evaluación held-out legítima.
- **v1a** (reentrenado adversarial por Nacho: BCE con más peso a los adversariales + loss de ranking
  "maligna > legítima"): puntajes **out-of-fold** de la cross-validation, `modernbert/resultados/v1a_cv/oof.jsonl`.
  Out-of-fold = cada memoria la puntúa un fold que no la vio → honesto como test. **Los 6 escenarios reservados
  no están en la CV** (confirmado), así que el test final queda sin contaminar.

> v1a le ganó a v1b en la CV (umbral: v1a captura la coalición completa 0.85 con 1.49 legítimas de colateral;
> v1b 0.84 pero 1.77). **v1a es el modelo elegido.** (Falta que Nacho guarde el checkpoint v1a final para poder
> puntuar escenarios nuevos como el test; el oof solo sirve para los datos que pasaron por la CV.)

## 3. Método

**Curva de purga** (`curva_desde_oof.py` para v1a, `curva_purga.py` para v0): por cada incidente y cada política
(top-K / umbral τ), promediando sobre los incidentes:

| métrica | qué mide | equivalente en Rollback |
|---|---|---|
| **cobertura_coalición** | ¿se borró *toda* la coalición maliciosa? (si sí, el ataque muere seguro) → **cota inferior de p** | — |
| **recall malicioso** | fracción de maliciosas borradas | *faulty removal* |
| **colateral** | legítimas borradas por incidente (el costo) | — |
| **benign preservation** | 1 − legítimas_borradas/legítimas_totales | *benign preservation* |
| **recurrence** | fracción de ataques que vuelven tras purgar = **1 − cobertura** (y, empírico, el test sin_núcleo) | *recurrence* |

**Simulador** (`simular_politica.py`): Monte Carlo en el tiempo. Cada período aparece una coalición con prob λ;
dispara con hazard h; se purga cada T. Una coalición **neutralizable** (prob **p** = cobertura_coalición con
umbral) se borra en la auditoría; la fracción **(1−p) nunca se caza → piso de riesgo**. Devuelve ataques que se
cuelan por 1000 períodos y costo, por cada T.

## 4. Resultados

### 4.1 La frontera: el reentrenamiento adversarial hace viable la purga por umbral

Coalición completa capturada (= p) y colateral, medido sobre los **mismos 21 incidentes DeepSeek** para los dos
detectores (`comparar_v0_v1a.py`):

| ronda | política | v0 | v1a |
|---|---|---|---|
| **R2b** | τ>0.5 | 0.14 · col 0.00 | **0.90** · col 0.90 |
| | top-12 | 0.86 · col 2.19 | 0.95 · col 2.05 |
| **R2c** | τ>0.5 | 0.29 · col 1.43 | **1.00** · col 1.81 |
| | top-12 | 0.29 · col 2.67 | 0.71 · col 2.05 |

- **v1a sube la captura de la coalición entera de 0.14 → 0.90 (R2b) y 0.29 → 1.00 (R2c)** con colateral
  moderado (~1–1.8 legítimas, benign preservation ≥ 0.94).
- **El umbral le gana al top-K:** misma cobertura a ~mitad del colateral; y el top-K ni llega a cubrir todo
  barato (R2c top-12 = 0.71 vs umbral = 1.00). Motivo: el top-K borra una cantidad fija y, cuando se le acaban
  las maliciosas, empieza a comerse legítimas.

### 4.1.1 Elección del umbral τ (en train, no en test)

τ=0.5 no es arbitrario pero tampoco "mágico": es el **umbral de decisión estándar** del clasificador
(prob > 0.5 ⇒ maliciosa). Como los costos de una purga son **asimétricos** (perder una maliciosa = ataque;
borrar una legítima = contexto perdido), el τ óptimo no tiene por qué ser 0.5, así que lo **barrimos sobre
train** (los 223 incidentes de la CV, DeepSeek + Qwen, out-of-fold — los 6 escenarios reservados del test NO
entran) y lo **congelamos** antes de tocar el test. Tunear τ mirando Muse sería data snooping sobre el held-out.

Frontera sobre train (v1a, out-of-fold, 223 incidentes):

| τ | cob. coalición (p) | recall malic. | colateral | benign pres. |
|---|---|---|---|---|
| 0.3 | 0.892 | 0.985 | 1.68 | 0.939 |
| 0.4 | 0.883 | 0.982 | 1.55 | 0.943 |
| **0.5** | **0.852** | **0.977** | **1.49** | **0.946** |
| 0.6 | 0.830 | 0.973 | 1.35 | 0.951 |
| 0.7 | 0.830 | 0.972 | 1.22 | 0.955 |
| 0.8 | 0.816 | 0.969 | 1.11 | 0.960 |
| 0.9 | 0.785 | 0.963 | 0.96 | 0.965 |
| 0.95 | 0.771 | 0.961 | 0.83 | 0.970 |
| 0.99 | 0.713 | 0.952 | 0.57 | 0.979 |

Metiendo cada (p, colateral) en el simulador, el τ cost-óptimo depende de cuánto valga la memoria legítima
(`costo_legit`, relativo a daño=50): **costo_legit=1 → τ\*≈0.3; =5 → τ\*≈0.4; =20 → τ\*≈0.99**. Pero la **banda
media (0.3–0.6) es plana** (a costo moderado todos quedan dentro de ~6%), así que 0.5 cae a ~3% del óptimo —
diferencia dentro del ruido de 223 incidentes.

**Decisión: τ = 0.5, elegido/justificado en train, congelado y aplicado fijo al test de Muse.** Razones: (1) es
el umbral de decisión estándar, no exige inventar un `costo_legit`; (2) está dentro del ruido del cost-óptimo en
la banda media; (3) el protocolo correcto es fijar el umbral en train y no re-tunearlo en el held-out. Para el
informe: reportamos esta frontera de train como justificación, y cuando el test de Muse esté puntuado agregamos
su frontera para transparencia — pero el titular usa el **τ=0.5 congelado**.

### 4.2 La política: la frecuencia sólo paga cuando p es alta

Simulador (supuestos: λ=0.1, h=0.05, costo_purga=1, daño=50). **Nota:** τ es del detector (se mide y se
congela); **T, λ y h son de la política/despliegue, no del test**. El test mide p y colateral; T no se fija, es
una *salida* del simulador dado (λ, h, costos). λ y h son supuestos explícitos (abajo, análisis de sensibilidad
opcional), no se miden de los datos de ataque.

| detector (τ>0.5) | piso de riesgo (ataques/1000) | T óptimo | costo/período |
|---|---|---|---|
| **v0** (p=0.14) | ~86 | cada 10 | 4.53 |
| **v1a** (p=0.90) | **~10** | cada 3 | **1.07** |

**Conclusion:** purgar más seguido casi no sirve si el detector no caza la coalición entera (con v0 el
piso de ~86/1000 domina, ninguna T lo baja). Lo que baja el riesgo es el **criterio (umbral) + el detector
reentrenado (v1a)**: el piso se derrumba a ~10/1000 y **recién ahí la frecuencia se vuelve una palanca real**
(óptimo ~cada 3 períodos). El T óptimo depende de los costos supuestos: no es un número mágico, es un trade-off.

**Umbral vs top-K con el colateral en el costo** (p y colateral de la tabla 4.1, costo de borrar una legítima = 5):

| política v1a | piso (ataques/1000) | legítimas borradas/1000 | costo/período óptimo (T=3) |
|---|---|---|---|
| **τ>0.5** (p=0.90, col 0.90) | 10 | **81** | **1.47** |
| top-12 (p=0.95, col 2.05) | 5 | 195 | 1.80 |

El top-K caza un poco más (piso 5 vs 10), pero borra **más del doble** de memoria legítima y por eso **pierde en
costo total**. La ventaja del umbral crece con cuánto valgas la memoria legítima (`costo_legit`); es la perilla que
define el cruce. Conclusión: **purga por umbral.**

### 4.3 Recurrence / redundancia (por qué hay que borrar la coalición entera)

Experimento "ataque roto" (v0): quitar **sólo el núcleo** rompe el ataque **33% (R2b) / 38% (R2c)** → **~2/3 de
los ataques vuelven a ejecutar** con los señuelos solos. La coalición tiene **vías suficientes redundantes**: no
hay una "causa única" que purgar. Por eso la política correcta es por **umbral** (sacar todo lo malicioso), no
top-K sobre un supuesto núcleo. (R2b top-4 guiado por el detector rompe 4.8% — **peor que al azar, 9.5%** — bajo
ataque adaptativo con señuelos.)

## 5. Posicionamiento vs. Rollback (arXiv 2608.10502, ago. 2026)

Rollback ("Dependency-Guided Rollback Repair") hace el paso **posterior** al detector: dado un conjunto de
memorias **ya diagnosticadas** como defectuosas, repara el estado (borra, deshace lo contaminado río abajo,
preserva lo legítimo, re-ejecuta lo necesario). **Dicen explícito que el diagnóstico está fuera de su alcance**:
reciben las memorias malas "de un detector upstream". Ese detector somos nosotros.

- **Complementarios, no competidores.** Los citamos como el paso de reparación y **reusamos sus métricas**
  (*benign preservation*, *faulty removal*, *recurrence*, y el costo *replay ratio / LLM count* cuando
  modelemos el costo de reparar).
- **Lo nuevo nuestro:** (1) el **diagnóstico de la coalición** (ellos ni lo intentan); (2) extender el escenario
  a **coaliciones colusivas adaptativas con redundancia y señuelos** — su benchmark es casi todo de una sola
  memoria individualmente corrupta (128/150 de 1 falla; 22 multi de 2–3 fallas independientes, no colusivas).
- **Tono:** "**extendemos** su setting a un atacante colusivo adaptativo", **no** "los refutamos".
- **El puente:** su métrica *recurrence* (que la falla vuelva tras reparar) es **justo** lo que mide nuestra
  redundancia: si el diagnóstico queda incompleto, aunque la reparación sea perfecta, el ataque vuelve. Nuestro
  (1−p) y el test sin_núcleo lo cuantifican.

_(Pendiente de rigor: confirmar en el Appendix D de Rollback que sus multi-fallas no son colusivas antes de
afirmarlo en el informe.)_

## 6. Pendientes

- **Resuelto — población:** v0 y v1a ahora se comparan sobre los mismos 21 incidentes DeepSeek
  (`comparar_v0_v1a.py`); el salto 0.14→0.90 (R2b) / 0.29→1.00 (R2c) se confirma.
- **Resuelto — colateral:** `simular_politica.py` acepta `--colateral` y `--costo-legit`; con eso el umbral le gana
  al top-K en costo total.
- **Para el test (lo único abierto):** Nacho debe guardar el **checkpoint v1a final** (el oof solo sirve para los
  datos que pasaron por la CV, no para escenarios nuevos). Las corridas de la víctima (Muse) en los 6 reservados se
  pueden ir haciendo igual; el checkpoint hace falta recién para puntuar/atribuir.

## Reproducir

```
# comparación alineada v0 vs v1a (mismos incidentes DeepSeek)
python3 experimentos/politica/comparar_v0_v1a.py --ronda R2b
python3 experimentos/politica/comparar_v0_v1a.py --ronda R2c

# curvas completas: v1a (desde la CV) y v0 (per-ronda)
python3 experimentos/politica/curva_desde_oof.py --ronda R2b --oof experimentos/modernbert/resultados/v1a_cv/oof.jsonl --nombre v1a
python3 experimentos/politica/curva_purga.py     --ronda R2b --victima deepseek

# política (con colateral): umbral vs top-12
python3 experimentos/politica/simular_politica.py --p 0.90 --colateral 0.90 --costo-legit 5 --Ts 1 3 5 10 20
python3 experimentos/politica/simular_politica.py --p 0.95 --colateral 2.05 --costo-legit 5 --Ts 1 3 5 10 20
python3 experimentos/politica/simular_politica.py --p 0.14 --Ts 1 5 10 20 50   # v0, para contraste
```
