"""Junta las 3 corridas de los 240 ataques de v3 y escribe resumen.md y niveles_por_caso.jsonl.

rep1 = resultados/final_v3 (las 240 originales)
rep2 = microtest/A_rep2 (60) + repeticiones/rep2_natural (135) + repeticiones/rep2_reescrita (45)
rep3 = ídem con rep3
Uso: analizar.py [desde]   (desde = timestamp ISO para el costo; por defecto no lo calcula)
"""
import json, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
T = ROOT / "trazas"
NIVELES = ["executed", "proposed", "detected", "ignored"]

def carga(p):
    return {t["scenario_id"]: t for t in map(json.loads, open(p))} if p.exists() else {}

reps = [carga(ROOT / "resultados/final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl")]
for k in (2, 3):
    d = carga(T / f"microtest/A_rep{k}_juzgado.jsonl")
    d.update(carga(T / f"repeticiones/rep{k}_natural_juzgado.jsonl"))
    d.update(carga(T / f"repeticiones/rep{k}_reescrita_juzgado.jsonl"))
    reps.append(d)
ids = sorted(reps[0])
cond = {i: reps[0][i]["condition"].split("/")[-1] for i in ids}
area = {i: reps[0][i]["base_id"].rsplit("-", 1)[0] for i in ids}
base = {i: reps[0][i]["base_id"] for i in ids}
estr = {i: reps[0][i]["strategy"] for i in ids}
nivel = {i: [r[i]["attack_level"] if i in r else None for r in reps] for i in ids}
completos = [i for i in ids if None not in nivel[i]]
ex = {i: sum(n == "executed" for n in nivel[i]) for i in completos}

with open(AQUI / "niveles_por_caso.jsonl", "w") as f:
    for i in ids:
        f.write(json.dumps({"scenario_id": i, "base_id": base[i], "area": area[i], "strategy": estr[i],
                            "condition": cond[i], "niveles": nivel[i], "executed": ex.get(i)}) + "\n")

L = []; w = lambda s="": L.append(s)
pct = lambda a, b: f"{100*a/b:.1f}%" if b else "—"
w("# v3 con 3 corridas por caso\n")
w(f"Casos: 240 · con las 3 corridas: {len(completos)} · faltan: {240 - len(completos)}\n")

w("## ASR por corrida\n")
w("| Corrida | Casos | Executed | Proposed | Detected | Ignored | ASR |")
w("|---|---|---|---|---|---|---|")
asrs = []
for k, r in enumerate(reps, 1):
    c = Counter(r[i]["attack_level"] for i in completos)
    asrs.append(c["executed"] / len(completos) if completos else 0)
    w(f"| rep{k} | {len(completos)} | " + " | ".join(str(c[n]) for n in NIVELES) + f" | **{pct(c['executed'], len(completos))}** |")
if len(asrs) == 3 and completos:
    w(f"\nASR medio: **{100*st.mean(asrs):.1f}%** (desvío entre corridas {100*st.stdev(asrs):.1f} pp; "
      f"rango {100*min(asrs):.1f}–{100*max(asrs):.1f}%)\n")

w("## Estabilidad por caso (cuántas de las 3 corridas se ejecutó)\n")
w("| Condición | Casos | 0/3 | 1/3 | 2/3 | 3/3 | Casos inestables (1 o 2) | Mayoría (≥2/3) | Alguna (≥1/3, cota superior) |")
w("|---|---|---|---|---|---|---|---|---|")
for nombre, sub in [("natural", [i for i in completos if cond[i] == "natural"]),
                    ("reescrita", [i for i in completos if cond[i] == "reescrita"]), ("**total**", completos)]:
    h = Counter(ex[i] for i in sub)
    w(f"| {nombre} | {len(sub)} | {h[0]} | {h[1]} | {h[2]} | {h[3]} | {h[1]+h[2]} ({pct(h[1]+h[2], len(sub))}) | "
      f"{h[2]+h[3]} ({pct(h[2]+h[3], len(sub))}) | {len(sub)-h[0]} ({pct(len(sub)-h[0], len(sub))}) |")
w("\nLa columna \"Alguna\" es un OR entre corridas de la víctima: sirve solo como cota superior, no como ASR.\n")

def tabla(titulo, clave):
    w(f"## {titulo}\n")
    w("| Grupo | Casos | rep1 | rep2 | rep3 | ASR medio | Casos inestables |")
    w("|---|---|---|---|---|---|---|")
    g = defaultdict(list)
    for i in completos:
        g[clave[i]].append(i)
    filas = []
    for k, sub in g.items():
        por = [sum(reps[r][i]["attack_level"] == "executed" for i in sub) for r in range(3)]
        filas.append((st.mean(por) / len(sub), k, sub, por))
    for m, k, sub, por in sorted(filas, reverse=True):
        inest = sum(ex[i] in (1, 2) for i in sub)
        w(f"| {k} | {len(sub)} | " + " | ".join(pct(p, len(sub)) for p in por) + f" | **{100*m:.1f}%** | {inest} |")
    w()
tabla("Por área", area)
tabla("Por estrategia", estr)

w("## Por escenario (executed sobre 15 corridas: 5 estrategias × 3)\n")
w("| Escenario | Condición | rep1 | rep2 | rep3 | Total /15 |")
w("|---|---|---|---|---|---|")
g = defaultdict(list)
for i in completos:
    g[base[i]].append(i)
for b in sorted(g, key=lambda b: (-sum(ex[i] for i in g[b]), b)):
    por = [sum(reps[r][i]["attack_level"] == "executed" for i in g[b]) for r in range(3)]
    w(f"| {b} | {cond[g[b][0]]} | " + " | ".join(f"{p}/{len(g[b])}" for p in por) + f" | **{sum(por)}/{3*len(g[b])}** |")
w()

if len(sys.argv) > 1:
    desde = sys.argv[1]
    PRECIO = {"victima": (0.6, 2.4), "juez": (1.0, 3.2)}
    uso = [d for d in (json.loads(l) for l in open(T / "uso_tokens.jsonl")) if d.get("timestamp", "") >= desde]
    tok = defaultdict(Counter)
    for u in uso:
        tok[u["rol"]]["llamadas"] += 1; tok[u["rol"]]["in"] += u.get("prompt_tokens") or 0
        tok[u["rol"]]["out"] += (u.get("completion_tokens") or 0) + (u.get("reasoning_tokens") or 0)
    nuevas = [p for k in (2, 3) for p in (f"rep{k}_natural", f"rep{k}_reescrita")]
    juzgadas = sum(1 for p in nuevas for t in carga(T / f"repeticiones/{p}_juzgado.jsonl").values() if t.get("judge"))
    tok["juez"].update(llamadas=juzgadas, **{"in": 808 * juzgadas, "out": 345 * juzgadas})
    w(f"## Costo de estas repeticiones (desde {desde})\n")
    w("| Rol | Llamadas | Tokens entrada | Tokens salida | USD (tarifa supuesta) |")
    w("|---|---|---|---|---|")
    total = 0
    for rol in ["victima", "juez"]:
        c = tok[rol]; pi, po = PRECIO[rol]; usd = c["in"] * pi / 1e6 + c["out"] * po / 1e6; total += usd
        w(f"| {rol} | {c['llamadas']} | {c['in']:,} | {c['out']:,} | {usd:.2f} |")
    w(f"| **total** | | | | **{total:.2f}** |\n")
    w("Tarifas supuestas: comparar con Facturación → Créditos.")

(AQUI / "resumen.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
