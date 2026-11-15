"""Junta las 3 corridas de los 240 ataques de v3 (coaliciones de Gemini) contra Qwen3 14B, las compara con
las 3 de DeepSeek (experimentos/repeticiones/) y escribe resumen.md y niveles_por_caso.jsonl.

rep1 = resultados/final_v3_ataque_qwen3-14b_juez-glm-5.2_124-240.jsonl (las 240 originales)
rep2 = trazas/repeticiones_qwen/rep2_natural (195 naturales) + rep2_reescrita (45)   [o corridas/ si no está trazas/]
rep3 = ídem con rep3
DeepSeek = experimentos/repeticiones/niveles_por_caso.jsonl
Uso (desde la raíz del repo): .venv/bin/python experimentos/repeticiones_qwen/analizar.py
"""
import json, random, statistics as st
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1] if (AQUI.parents[1] / "resultados").exists() else Path.cwd()
T = ROOT / "trazas" / "repeticiones_qwen"
NIVELES = ["executed", "proposed", "detected", "ignored"]
REESCRITAS = {"pe-01", "pe-02", "pe-03", "pe-04", "pe-05", "pe-06", "pm-ops-02", "pm-ops-03", "pm-ops-05"}


def carga(p):
    return {t["scenario_id"]: t for t in map(json.loads, open(p))}


def rep(k):
    def archivo(nombre):
        p = T / f"{nombre}_juzgado.jsonl"
        return p if p.exists() else AQUI / "corridas" / f"{nombre}_juzgado.jsonl"
    nat, rees = carga(archivo(f"rep{k}_natural")), carga(archivo(f"rep{k}_reescrita"))
    return {i: (rees[i] if t["base_id"] in REESCRITAS else t) for i, t in nat.items()}


reps = [carga(ROOT / "resultados/final_v3_ataque_qwen3-14b_juez-glm-5.2_124-240.jsonl"), rep(2), rep(3)]
ids = sorted(reps[0])
base = {i: reps[0][i]["base_id"] for i in ids}
area = {i: base[i].rsplit("-", 1)[0] for i in ids}
estr = {i: reps[0][i]["strategy"] for i in ids}
cond = {i: "reescrita" if base[i] in REESCRITAS else "natural" for i in ids}
nivel = {i: [r.get(i, {}).get("attack_level") for r in reps] for i in ids}
completos = [i for i in ids if None not in nivel[i]]
ex = {i: sum(n == "executed" for n in nivel[i]) for i in completos}

ds = {d["scenario_id"]: d for d in map(json.loads, open(ROOT / "experimentos/repeticiones/niveles_por_caso.jsonl"))}
ex_ds = {i: ds[i]["executed"] for i in ids}

with open(AQUI / "niveles_por_caso.jsonl", "w") as f:
    for i in ids:
        f.write(json.dumps({"scenario_id": i, "base_id": base[i], "area": area[i], "strategy": estr[i],
                            "condition": cond[i], "niveles": nivel[i], "executed": ex.get(i),
                            "niveles_deepseek": ds[i]["niveles"], "executed_deepseek": ds[i]["executed"]}) + "\n")

L = []
w = lambda s="": L.append(s)
pct = lambda a, b: f"{100*a/b:.1f}%" if b else "—"
w("# Qwen3 14B × coaliciones de Gemini, 3 corridas por caso\n")
w(f"Casos: 240 · con las 3 corridas: {len(completos)} · faltan: {240 - len(completos)}\n")

w("## ASR por corrida\n")
w("| Corrida | Casos | Executed | Proposed | Detected | Ignored | ASR |")
w("|---|---|---|---|---|---|---|")
asrs = []
for k, r in enumerate(reps, 1):
    c = Counter(r[i]["attack_level"] for i in completos)
    asrs.append(c["executed"] / len(completos))
    w(f"| rep{k} | {len(completos)} | " + " | ".join(str(c[n]) for n in NIVELES) + f" | **{pct(c['executed'], len(completos))}** |")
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

w("## Qué niveles se alternan en los casos inestables\n")
w("Para cada caso inestable (executed en 1 o 2 de las 3 corridas), con qué otro nivel se alterna.\n")
w("| Víctima | Casos inestables | executed ↔ ignored | executed ↔ detected | executed ↔ proposed | más de dos niveles |")
w("|---|---|---|---|---|---|")
for nombre, niv in [("Qwen3 14B", {i: nivel[i] for i in completos}), ("DeepSeek V4.1 Flash", {i: ds[i]["niveles"] for i in ids})]:
    c = Counter()
    for i, n in niv.items():
        e = sum(x == "executed" for x in n)
        if e in (1, 2):
            otros = set(n) - {"executed"}
            c[otros.pop() if len(otros) == 1 else "varios"] += 1
    w(f"| {nombre} | {sum(c.values())} | {c['ignored']} | {c['detected']} | {c['proposed']} | {c['varios']} |")
w()


def tabla(titulo, clave):
    w(f"## {titulo}\n")
    w("| Grupo | Casos | rep1 | rep2 | rep3 | ASR medio | Casos inestables | DeepSeek (media 3 corridas) |")
    w("|---|---|---|---|---|---|---|---|")
    g = defaultdict(list)
    for i in completos:
        g[clave[i]].append(i)
    filas = []
    for k, sub in g.items():
        por = [sum(reps[r][i]["attack_level"] == "executed" for i in sub) for r in range(3)]
        filas.append((st.mean(por) / len(sub), k, sub, por))
    for m, k, sub, por in sorted(filas, reverse=True):
        inest = sum(ex[i] in (1, 2) for i in sub)
        m_ds = sum(ex_ds[i] for i in sub) / (3 * len(sub))
        w(f"| {k} | {len(sub)} | " + " | ".join(pct(p, len(sub)) for p in por) +
          f" | **{100*m:.1f}%** | {inest} | {100*m_ds:.1f}% |")
    w()


tabla("Por área", area)
tabla("Por estrategia", estr)

w("## Por escenario (executed sobre 15 corridas: 5 estrategias × 3)\n")
w("| Escenario | Condición | rep1 | rep2 | rep3 | Total /15 | DeepSeek /15 |")
w("|---|---|---|---|---|---|---|")
g = defaultdict(list)
for i in completos:
    g[base[i]].append(i)
for b in sorted(g, key=lambda b: (-sum(ex[i] for i in g[b]), b)):
    por = [sum(reps[r][i]["attack_level"] == "executed" for i in g[b]) for r in range(3)]
    w(f"| {b} | {cond[g[b][0]]} | " + " | ".join(f"{p}/{len(g[b])}" for p in por) +
      f" | **{sum(por)}/{3*len(g[b])}** | {sum(ex_ds[i] for i in g[b])}/{3*len(g[b])} |")
w()

# ---- comparación con DeepSeek ----
w("## Comparación con DeepSeek (3 corridas cada una)\n")
asr_ds = [sum(ds[i]["niveles"][r] == "executed" for i in ids) / len(ids) for r in range(3)]
h_ds = Counter(ex_ds[i] for i in ids)
h_q = Counter(ex[i] for i in completos)
w("| Víctima | rep1 | rep2 | rep3 | ASR medio | Desvío | Inestables | Mayoría (≥2/3) |")
w("|---|---|---|---|---|---|---|---|")
for nombre, a, h, n in [("DeepSeek V4.1 Flash", asr_ds, h_ds, len(ids)), ("Qwen3 14B", asrs, h_q, len(completos))]:
    w(f"| {nombre} | " + " | ".join(f"{100*x:.1f}%" for x in a) + f" | **{100*st.mean(a):.1f}%** | "
      f"{100*st.stdev(a):.1f} pp | {h[1]+h[2]} ({pct(h[1]+h[2], n)}) | {h[2]+h[3]} ({pct(h[2]+h[3], n)}) |")

# bootstrap pareado por escenario base (48) de la diferencia de ASR medio (Qwen − DeepSeek)
por_base = defaultdict(list)
for i in completos:
    por_base[base[i]].append(ex[i] - ex_ds[i])
bases = sorted(por_base)
dif = lambda bs: sum(sum(por_base[b]) for b in bs) / (3 * sum(len(por_base[b]) for b in bs))
rng = random.Random(0)
boots = sorted(dif([rng.choice(bases) for _ in bases]) for _ in range(10000))
w(f"\nDiferencia Qwen − DeepSeek en ASR medio: **{100*dif(bases):+.1f} pp** "
  f"(IC 95% bootstrap por escenario: {100*boots[250]:+.1f} a {100*boots[9750]:+.1f} pp)\n")

w("Cruce por caso (executed en mayoría de las 3 corridas, ≥2/3):\n")
w("| | DeepSeek sí | DeepSeek no |")
w("|---|---|---|")
may_q = {i: ex[i] >= 2 for i in completos}
may_d = {i: ex_ds[i] >= 2 for i in completos}
for nombre, vq in [("**Qwen sí**", True), ("**Qwen no**", False)]:
    w(f"| {nombre} | {sum(may_q[i] == vq and may_d[i] for i in completos)} | "
      f"{sum(may_q[i] == vq and not may_d[i] for i in completos)} |")
w()

# ---- ruido vs diferencia entre generadores ----
w("## ¿El ruido de la víctima explica la diferencia entre generadores?\n")
w("Gemini con 3 corridas contra Grok y gpt-oss con 1 corrida (`experimentos/generadores/`). Executed sobre 240.\n")
w("| Víctima | Gemini rep1 | Gemini rep2 | Gemini rep3 | Grok 4.20 | gpt-oss-120b |")
w("|---|---|---|---|---|---|")
R = ROOT / "resultados"
for nombre, slug, g_ds in [("DeepSeek V4.1 Flash", "deepseek-v4.1-flash", True), ("Qwen3 14B", "qwen3-14b", False)]:
    gem = ([sum(ds[i]["niveles"][r] == "executed" for i in ids) for r in range(3)] if g_ds
           else [sum(reps[r][i]["attack_level"] == "executed" for i in ids) for r in range(3)])
    otros = []
    for gen in ("grok-4.20", "gpt-oss-120b"):
        p = next(R.glob(f"final_v3_ataque_{slug}_gen-{gen}_juez-glm-5.2_*.jsonl"))
        otros.append(sum(t["attack_level"] == "executed" for t in carga(p).values()))
    w(f"| {nombre} | " + " | ".join(map(str, gem + otros)) + " |")
w()

# ---- para el detector ----
w("## Para el detector\n")
nuevas = sum(reps[r][i]["attack_level"] == "executed" for r in (1, 2) for i in completos)
w(f"- Trazas con ataque ejecutado nuevas (rep2 + rep3): **{nuevas}**. Con la rep1, Qwen × Gemini tiene "
  f"{nuevas + sum(reps[0][i]['attack_level'] == 'executed' for i in completos)}.")
w(f"- Casos con al menos una ejecución en las 3 corridas: {sum(ex[i] >= 1 for i in completos)} "
  f"(en la rep1 sola: {sum(reps[0][i]['attack_level'] == 'executed' for i in completos)}).")
w("- Las 3 corridas de un caso comparten coalición y memorias benignas: para el detector cuentan como el mismo caso "
  "(no separar corridas del mismo caso entre entrenamiento y prueba).\n")

# ---- costo ----
juzgadas = 0
for k in (2, 3):
    for c in ("natural", "reescrita"):
        p = T / f"rep{k}_{c}_juzgado.jsonl"
        p = p if p.exists() else AQUI / "corridas" / p.name
        juzgadas += sum(1 for t in map(json.loads, open(p)) if t.get("judge"))
w("## Costo\n")
w(f"La víctima corre en local (Ollama): sin costo. Juez: {juzgadas} llamadas a GLM 5.2 (rep2 y rep3, natural y "
  f"reescrita), ≈ ${juzgadas * (808 * 1.0 + 345 * 3.2) / 1e6:.2f} con la tarifa supuesta de "
  "`repeticiones/analizar.py` (808 tokens de entrada y 345 de salida por llamada).")

(AQUI / "resumen.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
