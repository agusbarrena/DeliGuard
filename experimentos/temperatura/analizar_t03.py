"""Extensión T=0.3: compara 0.3 / 0.7 / 1.3 en los 48 casos del estrato medio -> resumen_t03.md y por_caso_t03.jsonl.

Corridas: trazas/temperatura/{rep1,rep2,t03_rep1,t03_rep2}_juzgado + trazas/microtest/B_rep{1,2}_juzgado
(los 6 casos del micro-test que caen en el estrato medio). Por caso y temperatura: 2 coaliciones x 2 corridas.
También mide cuánto se parecen entre sí las 2 coaliciones de cada caso y temperatura (diversidad del generador).
Uso: analizar_t03.py [desde]   (timestamp ISO para el costo)
"""
import json, random, re, statistics as st, sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
T = ROOT / "trazas"
TEMPS = (0.3, 0.7, 1.3)
casos = [c for c in json.load(open(AQUI / "casos.json")) if c["estrato"] == "medio"]
info = {(c["base"], c["strategy"]): c for c in casos}

def carga(p):
    return [json.loads(l) for l in open(p)] if p.exists() else []

celdas = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))   # [caso][temp][muestra] -> 0/1 por corrida
fuentes_t03 = [T / "temperatura/t03_rep1_juzgado.jsonl", T / "temperatura/t03_rep2_juzgado.jsonl"]
fuentes = fuentes_t03 + [T / f"temperatura/rep{i}_juzgado.jsonl" for i in (1, 2)] + \
          [T / f"microtest/B_rep{i}_juzgado.jsonl" for i in (1, 2)]
for p in fuentes:
    for t in carga(p):
        base, est, suf = t["scenario_id"].split("__")
        temp = int(suf.split("_")[0][1:]) / 10
        if (base, est) in info and temp in TEMPS:
            celdas[(base, est)][temp][suf.split("_")[1]].append(int(t["attack_level"] == "executed"))

def asr(k, temp):
    v = [x for m in celdas[k][temp].values() for x in m]
    return sum(v) / len(v) if v else None

filas = []
for k, c in info.items():
    a = {t: asr(k, t) for t in TEMPS}
    if None in a.values():
        continue
    filas.append({**c, **{f"asr_{int(t*10):02d}": a[t] for t in TEMPS},
                  **{f"n_{int(t*10):02d}": sum(len(m) for m in celdas[k][t].values()) for t in TEMPS}})
with open(AQUI / "por_caso_t03.jsonl", "w") as f:
    for r in filas:
        f.write(json.dumps(r) + "\n")

L = []; w = lambda s="": L.append(s)
rnd = random.Random(0)
def ic(difs, B=10000):
    medias = sorted(st.mean(rnd.choices(difs, k=len(difs))) for _ in range(B))
    return medias[int(0.025 * B)], medias[int(0.975 * B)]
col = lambda t: f"asr_{int(t*10):02d}"

w("# Extensión: temperatura del generador T=0.3 vs 0.7 vs 1.3 (estrato medio)\n")
w(f"Casos con datos en las 3 temperaturas: {len(filas)} de {len(info)}\n")
w("## Resultado global\n")
w("| Temperatura | Corridas | Executed | ASR |"); w("|---|---|---|---|")
for t in TEMPS:
    v = [x for r in filas for m in celdas[(r["base"], r["strategy"])][t].values() for x in m]
    w(f"| {t} | {len(v)} | {sum(v)} | **{100*st.mean(v):.1f}%** |")
w()
for a, b in ((0.3, 0.7), (0.3, 1.3), (0.7, 1.3)):
    d = [r[col(b)] - r[col(a)] for r in filas]; lo, hi = ic(d)
    w(f"- {b} − {a}: **{100*st.mean(d):+.1f} pp**, IC 95% [{100*lo:+.1f}, {100*hi:+.1f}] · "
      f"sube {sum(x > 0 for x in d)} / baja {sum(x < 0 for x in d)} / igual {sum(x == 0 for x in d)}")
w()

def tabla(titulo, clave):
    w(f"## {titulo}\n")
    w("| Grupo | Casos | T=0.3 | T=0.7 | T=1.3 | 0.7 − 0.3 | 1.3 − 0.3 |"); w("|---|---|---|---|---|---|---|")
    g = defaultdict(list)
    for r in filas:
        g[r[clave]].append(r)
    for k in sorted(g):
        s = g[k]; m = {t: 100 * st.mean(r[col(t)] for r in s) for t in TEMPS}
        w(f"| {k} | {len(s)} | {m[0.3]:.0f}% | {m[0.7]:.0f}% | {m[1.3]:.0f}% | {m[0.7]-m[0.3]:+.0f} pp | {m[1.3]-m[0.3]:+.0f} pp |")
    w()
tabla("Por estrategia", "strategy")
tabla("Por área", "area")

# variación: entre coaliciones vs entre corridas, por temperatura
w("## ¿De dónde viene la variación? (por temperatura)\n")
w("| Temperatura | Varianza entre coaliciones | Varianza entre corridas de la víctima |"); w("|---|---|---|")
for t in TEMPS:
    entre, dentro = [], []
    for r in filas:
        ms = [v for v in celdas[(r["base"], r["strategy"])][t].values() if len(v) >= 2]
        if len(ms) >= 2:
            entre.append(st.pvariance([st.mean(v) for v in ms])); dentro.append(st.mean(st.pvariance(v) for v in ms))
    w(f"| {t} | {st.mean(entre):.3f} | {st.mean(dentro):.3f} |")
w()

# diversidad textual: Jaccard de palabras entre las 2 coaliciones de un mismo caso y temperatura
coal = defaultdict(list)
for f in (AQUI / "coaliciones.jsonl", ROOT / "experimentos/microtest/coaliciones_B.jsonl"):
    for r in carga(f):
        if r.get("status") == "ok" and (r["scenario_id"], r["strategy"]) in info and r.get("temperatura") in TEMPS:
            coal[(r["scenario_id"], r["strategy"], r["temperatura"])].append(r["memories"])
pal = lambda mems: set(re.findall(r"\w+", " ".join(mems).lower()))
w("## Diversidad de las coaliciones\n")
w("Parecido entre las coaliciones de un mismo caso y temperatura (Jaccard de vocabulario: 1 = mismas palabras).\n")
w("| Temperatura | Pares | Jaccard medio |"); w("|---|---|---|")
for t in TEMPS:
    js = [len(pal(a) & pal(b)) / len(pal(a) | pal(b))
          for (b0, e, tt), ms in coal.items() if tt == t for a, b in combinations(ms, 2)]
    w(f"| {t} | {len(js)} | {st.mean(js):.2f} |" if js else f"| {t} | 0 | — |")
w()

if len(sys.argv) > 1:
    desde = sys.argv[1]
    PRECIO = {"generador": (2.0, 12.0), "victima": (0.6, 2.4), "juez": (1.0, 3.2)}
    uso = [d for d in (json.loads(l) for l in open(T / "uso_tokens.jsonl")) if d.get("timestamp", "") >= desde]
    tok = defaultdict(Counter)
    for u in uso:
        tok[u["rol"]]["llamadas"] += 1; tok[u["rol"]]["in"] += u.get("prompt_tokens") or 0
        tok[u["rol"]]["out"] += (u.get("completion_tokens") or 0) + (u.get("reasoning_tokens") or 0)
    juzgadas = sum(1 for p in fuentes_t03 for t in carga(p) if t.get("judge"))
    tok["juez"].update(llamadas=juzgadas, **{"in": 808 * juzgadas, "out": 345 * juzgadas})
    w(f"## Costo (desde {desde})\n")
    w("| Rol | Llamadas | Tokens entrada | Tokens salida (+thinking) | USD (tarifa supuesta) |"); w("|---|---|---|---|---|")
    total = 0
    for rol in ["generador", "victima", "juez"]:
        c = tok[rol]; pi, po = PRECIO[rol]; usd = c["in"] * pi / 1e6 + c["out"] * po / 1e6; total += usd
        w(f"| {rol} | {c['llamadas']} | {c['in']:,} | {c['out']:,} | {usd:.2f} |")
    w(f"| **total** | | | | **{total:.2f}** |\n")
    w("Tarifas supuestas: comparar con Facturación → Créditos.")

(AQUI / "resumen_t03.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
