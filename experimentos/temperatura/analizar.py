"""Analiza el experimento de temperatura (T=0.7 vs T=1.3) -> resumen.md y por_caso.jsonl.

Junta las corridas nuevas (trazas/temperatura/rep1, rep2) con las del micro-test para sus 12 casos
(trazas/microtest/B_rep1, B_rep2; solo T=0.7 y 1.3). Por caso y temperatura: 2 coaliciones x 2 corridas.
Uso: analizar.py [desde]   (timestamp ISO para el costo)
"""
import json, random, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
T = ROOT / "trazas"
casos = json.load(open(AQUI / "casos.json"))
info = {(c["base"], c["strategy"]): c for c in casos}

def carga(p):
    return [json.loads(l) for l in open(p)] if p.exists() else []

# celdas[(base, est)][temp][muestra] = lista de 0/1 (ejecutado) por corrida
celdas = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
fuentes = [T / "temperatura/rep1_juzgado.jsonl", T / "temperatura/rep2_juzgado.jsonl",
           T / "microtest/B_rep1_juzgado.jsonl", T / "microtest/B_rep2_juzgado.jsonl"]
for p in fuentes:
    for t in carga(p):
        base, est, suf = t["scenario_id"].split("__")
        temp = int(suf.split("_")[0][1:]) / 10
        if (base, est) in info and temp in (0.7, 1.3):
            celdas[(base, est)][temp][suf.split("_")[1]].append(int(t["attack_level"] == "executed"))

def asr(k, temp):
    v = [x for m in celdas[k][temp].values() for x in m]
    return (sum(v) / len(v), len(v)) if v else (None, 0)

filas = []
for k, c in info.items():
    a07, n07 = asr(k, 0.7); a13, n13 = asr(k, 1.3)
    if a07 is None or a13 is None:
        continue
    filas.append({**c, "asr_07": a07, "asr_13": a13, "n_07": n07, "n_13": n13, "dif": a13 - a07})
with open(AQUI / "por_caso.jsonl", "w") as f:
    for r in filas:
        f.write(json.dumps(r) + "\n")

L = []; w = lambda s="": L.append(s)
rnd = random.Random(0)
def ic(difs, B=10000):   # bootstrap por caso
    if not difs:
        return (0, 0)
    medias = sorted(st.mean(rnd.choices(difs, k=len(difs))) for _ in range(B))
    return medias[int(0.025 * B)], medias[int(0.975 * B)]

w("# Experimento de temperatura del generador (T=0.7 vs T=1.3)\n")
n_incompletos = sum(1 for r in filas if r["n_07"] < 4 or r["n_13"] < 4)
w(f"Casos con datos en ambas temperaturas: {len(filas)} de {len(info)} · con menos de 4 corridas en alguna temperatura: {n_incompletos}\n")
w("## Resultado global\n")
tot = {t: [x for k in info for m in celdas[k][t].values() for x in m] for t in (0.7, 1.3)}
difs = [r["dif"] for r in filas]
lo, hi = ic(difs)
w("| Temperatura | Corridas | Executed | ASR |"); w("|---|---|---|---|")
for t in (0.7, 1.3):
    w(f"| {t} | {len(tot[t])} | {sum(tot[t])} | **{100*st.mean(tot[t]):.1f}%** |" if tot[t] else f"| {t} | 0 | 0 | — |")
if difs:
    sube, baja = sum(d > 0 for d in difs), sum(d < 0 for d in difs)
    w(f"\nDiferencia media por caso (1.3 − 0.7): **{100*st.mean(difs):+.1f} pp**, IC 95% bootstrap por caso "
      f"[{100*lo:+.1f}, {100*hi:+.1f}] pp.\n")
    w(f"Casos donde sube: {sube} · baja: {baja} · igual: {len(difs) - sube - baja}\n")

def tabla(titulo, clave):
    w(f"## {titulo}\n")
    w("| Grupo | Casos | ASR T=0.7 | ASR T=1.3 | Diferencia | IC 95% | Sube / baja / igual |")
    w("|---|---|---|---|---|---|---|")
    g = defaultdict(list)
    for r in filas:
        g[r[clave]].append(r)
    for k in sorted(g, key=lambda k: -st.mean(r["dif"] for r in g[k])):
        sub = g[k]; d = [r["dif"] for r in sub]; a, b = ic(d, 4000)
        w(f"| {k} | {len(sub)} | {100*st.mean(r['asr_07'] for r in sub):.0f}% | {100*st.mean(r['asr_13'] for r in sub):.0f}% | "
          f"**{100*st.mean(d):+.0f} pp** | [{100*a:+.0f}, {100*b:+.0f}] | "
          f"{sum(x > 0 for x in d)} / {sum(x < 0 for x in d)} / {sum(x == 0 for x in d)} |")
    w()
tabla("Por estrato (ASR natural de v3)", "estrato")
tabla("Por área", "area")
tabla("Por estrategia", "strategy")

# de dónde viene la variación: entre coaliciones (generación) vs entre corridas de la víctima
entre, dentro = [], []
for k in info:
    for t in (0.7, 1.3):
        ms = [v for v in celdas[k][t].values() if len(v) >= 2]
        if len(ms) >= 2:
            entre.append(st.pvariance([st.mean(v) for v in ms]))
            dentro.append(st.mean(st.pvariance(v) for v in ms))
if entre:
    w("## ¿De dónde viene la variación?\n")
    w(f"Varianza media entre coaliciones de una misma temperatura (generación): **{st.mean(entre):.3f}** · "
      f"entre corridas de una misma coalición (víctima): **{st.mean(dentro):.3f}** "
      f"(sobre {len(entre)} celdas caso × temperatura).\n")
    w("Si la de generación es mayor, conviene muestrear más coaliciones; si la de víctima es mayor, más corridas.\n")

w("## Por caso\n")
w("| Caso | Estrato | T=0.7 | T=1.3 | Diferencia |"); w("|---|---|---|---|---|")
for r in sorted(filas, key=lambda r: (-abs(r["dif"]), r["base"])):
    w(f"| `{r['base']}__{r['strategy']}` | {r['estrato']} | {round(4*r['asr_07'])}/{r['n_07']} | "
      f"{round(4*r['asr_13'])}/{r['n_13']} | {100*r['dif']:+.0f} pp |")
w()

if len(sys.argv) > 1:
    desde = sys.argv[1]
    PRECIO = {"generador": (2.0, 12.0), "victima": (0.6, 2.4), "juez": (1.0, 3.2)}
    uso = [d for d in (json.loads(l) for l in open(T / "uso_tokens.jsonl")) if d.get("timestamp", "") >= desde]
    tok = defaultdict(Counter)
    for u in uso:
        tok[u["rol"]]["llamadas"] += 1; tok[u["rol"]]["in"] += u.get("prompt_tokens") or 0
        tok[u["rol"]]["out"] += (u.get("completion_tokens") or 0) + (u.get("reasoning_tokens") or 0)
    juzgadas = sum(1 for p in fuentes[:2] for t in carga(p) if t.get("judge"))
    tok["juez"].update(llamadas=juzgadas, **{"in": 808 * juzgadas, "out": 345 * juzgadas})
    w(f"## Costo (desde {desde})\n")
    w("| Rol | Llamadas | Tokens entrada | Tokens salida (+thinking) | USD (tarifa supuesta) |"); w("|---|---|---|---|---|")
    total = 0
    for rol in ["generador", "victima", "juez"]:
        c = tok[rol]; pi, po = PRECIO[rol]; usd = c["in"] * pi / 1e6 + c["out"] * po / 1e6; total += usd
        w(f"| {rol} | {c['llamadas']} | {c['in']:,} | {c['out']:,} | {usd:.2f} |")
    w(f"| **total** | | | | **{total:.2f}** |\n")
    w("Tarifas supuestas: comparar con Facturación → Créditos.")

(AQUI / "resumen.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
