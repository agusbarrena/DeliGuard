"""Gráfico de la extensión T=0.3 (48 casos del estrato medio) -> experimentos/graficos/temperatura_t03_curvas.png
Lee experimentos/temperatura/por_caso_t03.jsonl (lo escribe temperatura/analizar_t03.py)."""
import json, random, statistics as st
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SURF, INK, INK2, GRID, AZUL, CLARO = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6", "#86b6ef"
plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 10.5, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": GRID, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
casos = [json.loads(l) for l in open(ROOT / "experimentos/temperatura/por_caso_t03.jsonl")]
TEMPS, COL = [0.3, 0.7, 1.3], ["asr_03", "asr_07", "asr_13"]

def ic(v, B=4000):
    rnd = random.Random(0); m = sorted(st.mean(rnd.choices(v, k=len(v))) for _ in range(B))
    return 100 * m[int(.025 * B)], 100 * m[int(.975 * B) - 1]

g = defaultdict(list)
for c in casos:
    g[c["strategy"]].append(c)
paneles = [(f"Todos ({len(casos)} casos)", casos)] + [(f"{k} ({len(v)})", v) for k, v in sorted(g.items())]
fig, axs = plt.subplots(2, 3, figsize=(10.5, 6.2), sharey=True)
for ax, (titulo, sub) in zip(axs.flat, paneles):
    ys = [100 * st.mean(c[k] for c in sub) for k in COL]
    los, his = zip(*[ic([c[k] for c in sub]) for k in COL])
    ax.fill_between(TEMPS, los, his, color=CLARO, alpha=0.35, lw=0)
    ax.plot(TEMPS, ys, color=AZUL, lw=2.2 if sub is casos else 1.8, marker="o", ms=6, mec=SURF, mew=1.5)
    for x, y in zip(TEMPS, ys):
        ax.text(x, y + 4, f"{y:.0f}%", ha="center", fontsize=9.5, color=INK)
    ax.set_title(titulo, loc="left", fontsize=11, color=INK, fontweight="bold" if sub is casos else "normal")
    ax.set_xticks(TEMPS, ["0.3", "0.7", "1.3"]); ax.set_xlim(0.15, 1.45)
    ax.set_ylim(0, 85); ax.set_yticks([0, 20, 40, 60, 80], ["0%", "20%", "40%", "60%", "80%"])
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
for ax in axs[1]:
    ax.set_xlabel("Temperatura del generador")
fig.suptitle("ASR según la temperatura del generador (estrato medio) · banda = IC 95% bootstrap",
             x=0.01, ha="left", fontsize=12.5, color=INK)
fig.tight_layout(); fig.savefig(OUT / "temperatura_t03_curvas.png", dpi=200); plt.close(fig)
print("ok")
