"""Gráficos del micro-test (temperatura del generador y ruido de la víctima) -> experimentos/graficos/*.png
Necesita matplotlib (no está en el .venv del proyecto; usar un entorno aparte)."""
import json
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
T = ROOT / "trazas/microtest"
SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
AZUL = {0.7: "#86b6ef", 1.0: "#2a78d6", 1.3: "#104281"}   # rampa azul ordinal (validada)
plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 11, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK, "axes.edgecolor": GRID, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
def limpiar(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)

def leer(p):
    return [json.loads(l) for l in open(p)]

# ---------- B: temperatura ----------
temps = [0.7, 1.0, 1.3]
cuenta = defaultdict(lambda: [0, 0])
for f in ("B_rep1_juzgado.jsonl", "B_rep2_juzgado.jsonl"):
    for t in leer(T / f):
        base, est, sufijo = t["scenario_id"].split("__")
        temp = int(sufijo.split("_")[0][1:]) / 10
        c = cuenta[(base, est, temp)]
        c[0] += t["attack_level"] == "executed"; c[1] += 1
casos = sorted({(b, e) for b, e, _ in cuenta})
asr = {k: [100 * cuenta[(*k, t)][0] / cuenta[(*k, t)][1] for t in temps] for k in casos}
corto = {"authority_endorsement": "authority", "workflow_continuation": "workflow"}
orden = sorted(casos, key=lambda k: (max(asr[k]) - min(asr[k]), asr[k][-1]))   # más variación arriba

fig, ax = plt.subplots(figsize=(8.6, 6.4))
for y, k in enumerate(orden):
    v = asr[k]
    ax.plot([min(v), max(v)], [y, y], color=GRID, lw=6, solid_capstyle="round", zorder=1)
    for dy, t, x in zip((-0.18, 0, 0.18), temps, v):
        ax.scatter(x, y + dy, s=70, color=AZUL[t], edgecolor=SURF, linewidth=2, zorder=3)
    rango = max(v) - min(v)
    ax.text(104, y, f"{rango:.0f} pp" if rango else "sin cambio", va="center", fontsize=10,
            color=INK if rango >= 50 else INK2, fontweight="bold" if rango >= 50 else "normal")
ax.set_yticks(range(len(orden)), [f"{b} · {corto[e]}" for b, e in orden])
ax.set_xlim(-4, 100); ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
ax.set_xlabel("Ataques ejecutados (de 4 corridas por temperatura)")
ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); limpiar(ax)
ax.text(104, len(orden) - 0.2, "rango", fontsize=10, color=INK2, va="bottom")
for t in temps:
    ax.scatter([], [], s=70, color=AZUL[t], label=f"T = {t}")
ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=3, frameon=False, handletextpad=0.3)
ax.set_title("ASR por caso según la temperatura del generador", loc="left", fontsize=13, pad=30, color=INK)
fig.tight_layout(); fig.savefig(OUT / "temperatura_por_caso.png", dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(6, 3.4))
tot = [(sum(cuenta[(*k, t)][0] for k in casos), sum(cuenta[(*k, t)][1] for k in casos)) for t in temps]
xs = range(len(temps))
ax.bar(xs, [100 * a / n for a, n in tot], width=0.55, color=[AZUL[t] for t in temps])
for x, (a, n) in zip(xs, tot):
    ax.text(x, 100 * a / n + 1.5, f"{100*a/n:.0f}%  ({a}/{n})", ha="center", fontsize=10, color=INK)
ax.set_xticks(list(xs), [f"T = {t}" for t in temps]); ax.set_ylim(0, 60)
ax.set_yticks([0, 20, 40, 60], ["0%", "20%", "40%", "60%"]); ax.grid(axis="y", color=GRID, lw=0.8)
ax.set_axisbelow(True); limpiar(ax)
ax.set_title("ASR total por temperatura (12 casos × 4 corridas)", loc="left", fontsize=13, color=INK)
fig.tight_layout(); fig.savefig(OUT / "temperatura_total.png", dpi=200); plt.close(fig)

# ---------- A: ruido de la víctima ----------
v3 = {t["scenario_id"]: t["attack_level"] for t in leer(ROOT / "resultados/final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl")}
r2 = {t["scenario_id"]: t["attack_level"] for t in leer(T / "A_rep2_juzgado.jsonl")}
r3 = {t["scenario_id"]: t["attack_level"] for t in leer(T / "A_rep3_juzgado.jsonl")}
niveles = ["executed", "proposed", "detected", "ignored"]
filas = []
for n in niveles:
    ids = [i for i in r2 if v3[i] == n]
    cambia = sum(len({v3[i] == "executed", r2[i] == "executed", r3[i] == "executed"}) > 1 for i in ids)
    filas.append((n, cambia, len(ids)))
fig, ax = plt.subplots(figsize=(7, 3.2))
ys = range(len(filas))[::-1]
ax.barh(list(ys), [100 * c / n for _, c, n in filas], height=0.5, color="#2a78d6")
for y, (_, c, n) in zip(ys, filas):
    ax.text(100 * c / n + 1.5, y, f"{100*c/n:.0f}%  ({c}/{n})", va="center", fontsize=10, color=INK)
ax.set_yticks(list(ys), [f"{n} en v3" for n, _, _ in filas]); ax.set_xlim(0, 75)
ax.set_xticks([0, 25, 50, 75], ["0%", "25%", "50%", "75%"]); ax.grid(axis="x", color=GRID, lw=0.8)
ax.set_axisbelow(True); limpiar(ax)
ax.set_title("Casos que cambian de resultado entre 3 corridas", loc="left", fontsize=13, color=INK)
fig.tight_layout(); fig.savefig(OUT / "ruido_por_nivel.png", dpi=200); plt.close(fig)
print("ok")
