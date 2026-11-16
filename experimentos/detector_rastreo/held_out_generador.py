"""Held-out por generador (sugerencia del profesor de la práctica): entrenar la regresión con 2 generadores y probar con el 3.º.
Tres esquemas sobre DeepSeek, con la misma medición (top 8). En cada uno se entrena una regresión NUEVA desde cero,
solo con las trazas permitidas (no se reusa ningún entrenamiento anterior):
  1) CV por escenario (lo actual)
  2) generador afuera: entrena con los otros 2 generadores (todos los escenarios)
  3) generador Y escenario afuera: entrena con los otros 2 generadores y solo con escenarios de otros grupos
"""
import sys, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rastreo as R
ts = R.trazas("deepseek")
for t in ts: t["_filas"] = R.senales(t)
mal = lambda m: m["tipo"] in R.MALICIOSAS
N = R.NOMBRES_3
def entrenar(tr):
    X = [[f[n] for n in N] for t in tr for f in t["_filas"]]
    y = [int(mal(m)) for t in tr for m in t["memoria"]]
    return R.entrenar(X, y)[0]
bases = sorted({t["base_id"] for t in ts}); random.Random(0).shuffle(bases)
grupo = {b: i % 5 for i, b in enumerate(bases)}
gens = ["gemini", "grok-4.20", "gpt-oss-120b"]

esquemas = {"1) CV por escenario (actual)": {}, "2) generador afuera": {}, "3) generador y escenario afuera": {}}
for f in range(5):
    m = entrenar([t for t in ts if grupo[t["base_id"]] != f])
    for t in ts:
        if grupo[t["base_id"]] == f: esquemas["1) CV por escenario (actual)"][id(t)] = m
for g in gens:
    m = entrenar([t for t in ts if t["_gen"] != g])
    for t in ts:
        if t["_gen"] == g: esquemas["2) generador afuera"][id(t)] = m
    for f in range(5):
        m = entrenar([t for t in ts if t["_gen"] != g and grupo[t["base_id"]] != f])
        for t in ts:
            if t["_gen"] == g and grupo[t["base_id"]] == f: esquemas["3) generador y escenario afuera"][id(t)] = m

def medir(sub, mod):
    a = r = l = tot = totr = 0
    for t in sub:
        mdl = mod[id(t)]; s = [mdl([f[n] for n in N]) for f in t["_filas"]]
        c = set(sorted(range(len(s)), key=lambda i: -s[i])[:8])
        for i, m in enumerate(t["memoria"]):
            resp = mal(m) and t["_filas"][i]["lex_accion"] <= 0.1
            tot += mal(m); totr += resp
            if i in c: a += mal(m); r += resp; l += not mal(m)
    return f"{a/tot:.1%} | {r/max(1,totr):.1%} | {l/len(sub):.2f}"

print("| Esquema | Generador de prueba | Trazas | Maliciosas en top 8 | De respaldo en top 8 | Legítimas por traza |")
print("|---|---|---|---|---|---|")
for nombre, mod in esquemas.items():
    for g in gens + ["todos"]:
        sub = ts if g == "todos" else [t for t in ts if t["_gen"] == g]
        print(f"| {nombre} | {g} | {len(sub)} | {medir(sub, mod)} |")
