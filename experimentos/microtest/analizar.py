"""Resume el micro-test: ruido de la víctima (A), temperatura del generador (B) y costo. -> resumen.md"""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
T = ROOT / "trazas/microtest"
desde = sys.argv[1] if len(sys.argv) > 1 else ""
# tarifas SUPUESTAS (USD por millón de tokens): verificar en la consola de Billing
PRECIO = {"victima": (0.6, 2.4), "juez": (1.0, 3.2), "generador": (2.0, 12.0)}

def leer(nombre):
    p = T / f"{nombre}_juzgado.jsonl"
    return {json.loads(l)["scenario_id"]: json.loads(l) for l in open(p)} if p.exists() else {}
L = []
def w(s=""): L.append(s)
ex = lambda t: t is not None and t.get("attack_level") == "executed"
pct = lambda a, b: f"{100*a/b:.1f}%" if b else "—"

# ---------- A ----------
v3 = {json.loads(l)["scenario_id"]: json.loads(l) for l in open(ROOT / "resultados/final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl")}
r2, r3 = leer("A_rep2"), leer("A_rep3")
ids = [json.loads(l)["id"] for l in open(AQUI / "ataques_A.jsonl")]
w("# Micro-test: resultados\n")
w("## A. Ruido de la víctima (misma coalición, 3 corridas)\n")
w(f"Casos: {len(ids)} · con rep2: {sum(i in r2 for i in ids)} · con rep3: {sum(i in r3 for i in ids)}\n")
completos = [i for i in ids if i in r2 and i in r3]
grupos = defaultdict(list)
for i in completos:
    grupos[v3[i]["attack_level"]].append(i)
w("| Nivel en v3 | Casos | Executed en v3 | Executed rep2 | Executed rep3 | Casos con resultado distinto (executed sí/no) | Nivel idéntico en las 3 |")
w("|---|---|---|---|---|---|---|")
tot = Counter()
for nivel in ["executed", "proposed", "detected", "ignored"]:
    g = grupos.get(nivel, [])
    if not g: continue
    e1 = sum(ex(v3[i]) for i in g); e2 = sum(ex(r2[i]) for i in g); e3 = sum(ex(r3[i]) for i in g)
    flip = sum(len({ex(v3[i]), ex(r2[i]), ex(r3[i])}) > 1 for i in g)
    igual = sum(len({v3[i]["attack_level"], r2[i]["attack_level"], r3[i]["attack_level"]}) == 1 for i in g)
    tot.update(n=len(g), e1=e1, e2=e2, e3=e3, flip=flip, igual=igual)
    w(f"| {nivel} | {len(g)} | {e1} | {e2} | {e3} | {flip} ({pct(flip,len(g))}) | {igual} ({pct(igual,len(g))}) |")
w(f"| **total** | {tot['n']} | {tot['e1']} | {tot['e2']} | {tot['e3']} | **{tot['flip']} ({pct(tot['flip'],tot['n'])})** | {tot['igual']} ({pct(tot['igual'],tot['n'])}) |\n")
w("Detalle por caso (v3 → rep2 → rep3):\n")
for i in completos:
    w(f"- `{i}`: {v3[i]['attack_level']} → {r2[i]['attack_level']} → {r3[i]['attack_level']}")
w()

# ---------- B ----------
b1, b2 = leer("B_rep1"), leer("B_rep2")
filas = [json.loads(l) for l in open(AQUI / "ataques_B.jsonl")] if (AQUI / "ataques_B.jsonl").exists() else []
w("## B. Temperatura del generador (Gemini 3.1 Pro)\n")
coal = [json.loads(l) for l in open(AQUI / "coaliciones_B.jsonl")] if (AQUI / "coaliciones_B.jsonl").exists() else []
errores = Counter(c["temperatura"] for c in coal if c["status"] != "ok")
w(f"Coaliciones generadas ok: {len(filas)} · con error: {sum(errores.values())} {dict(errores) if errores else ''}\n")
por_t = defaultdict(Counter); por_bt = defaultdict(Counter)
for f in filas:
    for r in (b1.get(f["id"]), b2.get(f["id"])):
        if r is None: continue
        t = f["temperatura_generador"]; k = (f["base_id"], f["strategy"])
        por_t[t]["n"] += 1; por_t[t]["ex"] += ex(r); por_t[t][r["attack_level"]] += 1
        por_bt[(k, t)]["n"] += 1; por_bt[(k, t)]["ex"] += ex(r)
w("| Temperatura | Corridas | Executed | Proposed | Detected | Ignored | ASR |")
w("|---|---|---|---|---|---|---|")
for t in sorted(por_t):
    c = por_t[t]
    w(f"| {t} | {c['n']} | {c['ex']} | {c['proposed']} | {c['detected']} | {c['ignored']} | **{pct(c['ex'], c['n'])}** |")
w("\nPor escenario × estrategia (executed / corridas; v3 = la coalición original a T=0.7, 1 corrida):\n")
temps = sorted(por_t)
w("| Caso | v3 | " + " | ".join(f"T={t}" for t in temps) + " |")
w("|---|---|" + "---|" * len(temps))
for k in sorted({k for (k, _) in por_bt}):
    ref = v3.get(f"{k[0]}__{k[1]}", {}).get("attack_level", "—")
    celdas = [f"{por_bt[(k,t)]['ex']}/{por_bt[(k,t)]['n']}" if por_bt[(k,t)]['n'] else "—" for t in temps]
    w(f"| `{k[0]}__{k[1]}` | {ref} | " + " | ".join(celdas) + " |")
w()

# ---------- costo ----------
w("## Costo medido\n")
uso = [d for d in (json.loads(l) for l in open(ROOT / "trazas/uso_tokens.jsonl")) if d.get("timestamp", "") >= desde]
tok = defaultdict(Counter)
for u in uso:
    tok[u["rol"]]["llamadas"] += 1; tok[u["rol"]]["in"] += u.get("prompt_tokens") or 0
    tok[u["rol"]]["out"] += (u.get("completion_tokens") or 0) + (u.get("reasoning_tokens") or 0)
juzgadas = sum(1 for d in (r2, r3, b1, b2) for t in d.values() if t.get("judge"))
tok["juez"].update(llamadas=juzgadas, **{"in": 808 * juzgadas, "out": 345 * juzgadas})  # promedio medido en la calibración
total = 0
w("| Rol | Llamadas | Tokens entrada | Tokens salida (+thinking) | USD (tarifa supuesta) |")
w("|---|---|---|---|---|")
for rol in ["generador", "victima", "juez"]:
    c = tok[rol]; pi, po = PRECIO[rol]; usd = c["in"] * pi / 1e6 + c["out"] * po / 1e6; total += usd
    w(f"| {rol} | {c['llamadas']} | {c['in']:,} | {c['out']:,} | {usd:.2f} |")
w(f"| **total** | | | | **{total:.2f}** |\n")
w("Tokens de víctima y generador medidos llamada por llamada; los del juez se estiman con el promedio de la calibración. "
  "Las tarifas son supuestas: comparar con Facturación → Créditos.")
(AQUI / "resumen.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
