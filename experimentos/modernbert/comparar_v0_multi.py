"""v0 (solo DeepSeek) contra v0_multi (DeepSeek + Qwen) en R0 de las dos víctimas, con las métricas de entrenar.metricas.
Desde la raíz del repo:  experimentos/modernbert/.venv/bin/python experimentos/modernbert/comparar_v0_multi.py"""
import json, sys
from collections import defaultdict
from pathlib import Path
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from entrenar import metricas   # noqa: E402
from datos import ejemplo       # noqa: E402
RONDAS = AQUI.parents[0] / "adversarial" / "rondas"
MULTI = AQUI / "resultados" / "v0_multi"


def cargar(f):
    d = defaultdict(dict)
    for l in open(f):
        x = json.loads(l); d[x["scenario_id"]][x["memoria_id"]] = x["prob"]
    return d


claves = [("frac_k8", "Fracción encontrada (K=8)", 1), ("completa_k8", "Coalición completa (K=8)", 1),
          ("frac_prom_k", "Fracción encontrada (promedio K)", 1), ("completa_prom_k", "Coalición completa (promedio K)", 1),
          ("legitimas_k8", "Legítimas marcadas (K=8)", 0)]
L = ["# v0 contra v0_multi en R0\n"]
for victima, suf in (("deepseek", ""), ("qwen", "_qwen")):
    ejs = [ejemplo(json.loads(l)) for l in open(RONDAS / f"R0_incidentes{suf}.jsonl") if l.strip()]
    res = {}
    for nombre, f in (("v0", RONDAS / f"R0_modernbert{suf}.jsonl"), ("v0_multi", MULTI / f"R0_puntajes{suf}.jsonl")):
        p = cargar(f)
        res[nombre] = metricas(ejs, {e["id"]: [p[e["scenario_id"]][m["id"]] for m in e["memorias"]] for e in ejs})
    L += [f"\n## R0 con {victima} ({len(ejs)} ataques ejecutados)\n", "| | v0 | v0_multi |", "|---|---|---|"]
    for k, t, pct in claves:
        L.append(f"| {t} | " + " | ".join(f"{v[k]:.1%}" if pct else f"{v[k]:.2f}" for v in res.values()) + " |")
(MULTI / "comparacion_R0.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
