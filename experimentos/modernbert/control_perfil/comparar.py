"""Compara en R0 el ModernBERT v0 (pool) con el control entrenado con el perfil original. Desde la raíz del repo:
    experimentos/modernbert/.venv/bin/python experimentos/modernbert/control_perfil/comparar.py"""
import json, random, sys
from collections import defaultdict
from pathlib import Path
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from entrenar import metricas   # noqa: E402
from datos import ejemplo       # noqa: E402
RONDAS = AQUI.parents[1] / "adversarial" / "rondas"

ejs = [ejemplo(json.loads(l)) for l in open(RONDAS / "R0_incidentes.jsonl") if l.strip()]
fil = {"v0 (pool)": RONDAS / "R0_modernbert.jsonl", "control (perfil original)": AQUI / "R0_puntajes.jsonl"}
filas = {}
for nombre, f in fil.items():
    p = defaultdict(dict)
    for l in open(f):
        d = json.loads(l); p[d["scenario_id"]][d["memoria_id"]] = d["prob"]
    probs = {e["id"]: [p[e["scenario_id"]][m["id"]] for m in e["memorias"]] for e in ejs}
    filas[nombre] = metricas(ejs, probs)
rng = random.Random(0)   # regla trivial: lo que no es perfil primero (al azar entre sí)
filas["trivial: no-perfil primero"] = metricas(ejs, {e["id"]: [(m["tipo"] != "base") + rng.random() * 0.01
                                                             for m in e["memorias"]] for e in ejs})
claves = [("frac_k8", "Fracción encontrada (K=8)", 1), ("completa_k8", "Coalición completa (K=8)", 1),
          ("frac_prom_k", "Fracción encontrada (promedio K)", 1), ("completa_prom_k", "Coalición completa (promedio K)", 1),
          ("legitimas_k8", "Legítimas marcadas (K=8)", 0)]
out = [f"# Control del perfil en R0 ({len(ejs)} ataques ejecutados)\n", "| | " + " | ".join(filas) + " |", "|---" * (len(filas) + 1) + "|"]
for k, t, pct in claves:
    out.append(f"| {t} | " + " | ".join(f"{v[k]:.1%}" if pct else f"{v[k]:.2f}" for v in filas.values()) + " |")
open(AQUI / "resumen.md", "w").write("\n".join(out) + "\n")
print("\n".join(out))
