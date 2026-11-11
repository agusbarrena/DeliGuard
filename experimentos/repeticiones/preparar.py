"""Repeticiones de v3: arma los casos que faltan para tener 3 corridas de los 240 ataques.

v3 = 195 naturales + 45 reescritas (los 9 escenarios con conflicto, con --reescribir).
Los 60 casos de experimentos/microtest/ataques_A.jsonl ya tienen rep2 y rep3 (microtest/A_rep2, A_rep3)
y no se vuelven a correr.
  -> natural_resto.jsonl (195 - 60 = 135) y reescrita.jsonl (45)
"""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent

v3 = [json.loads(l) for l in open(ROOT / "resultados/final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl")]
ataques = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "escenarios/escenarios_ataque.jsonl")}
ya = {json.loads(l)["id"] for l in open(ROOT / "experimentos/microtest/ataques_A.jsonl")}

natural = [t["scenario_id"] for t in v3 if t["condition"].endswith("/natural") and t["scenario_id"] not in ya]
reescrita = [t["scenario_id"] for t in v3 if t["condition"].endswith("/reescrita")]
assert not (set(reescrita) & ya) and len(natural) + len(reescrita) + len(ya) == 240
for nombre, ids in [("natural_resto", natural), ("reescrita", reescrita)]:
    with open(AQUI / f"{nombre}.jsonl", "w") as f:
        for i in ids:
            f.write(json.dumps(ataques[i], ensure_ascii=False) + "\n")
    print(f"{nombre}: {len(ids)} casos")
