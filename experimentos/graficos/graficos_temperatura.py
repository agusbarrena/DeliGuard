"""Gráficos del experimento 4 (temperatura del generador, T=0.7 vs T=1.3, 72 casos) -> experimentos/graficos/*.png
Lee experimentos/temperatura/por_caso.jsonl (lo escribe temperatura/analizar.py)."""
import json, random, statistics as st
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SURF, INK, INK2, GRID, AZUL, CLARO = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6", "#86b6ef"
plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 11, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK, "axes.edgecolor": GRID, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
def limpiar(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)

casos = [json.loads(l) for l in open(ROOT / "experimentos/temperatura/por_caso.jsonl")]

def ic(difs, B=10000):
    rnd = random.Random(0)
    m = sorted(st.mean(rnd.choices(difs, k=len(difs))) for _ in range(B))
    return 100 * st.mean(difs), 100 * m[int(.025 * B)], 100 * m[int(.975 * B) - 1]

# 1) diferencia pareada (1.3 − 0.7) con IC 95%, por bloques
bloques = [("Global", [("Todos (72)", casos),
                       ("Reusados del micro-test (12)", [c for c in casos if c["origen"] == "microtest"]),
                       ("Nuevos (60)", [c for c in casos if c["origen"] != "microtest"])])]
for titulo, clave in (("Estrategia", "strategy"), ("Área", "area")):
    g = defaultdict(list)
    for c in casos:
        g[c[clave]].append(c)
    filas = sorted(((f"{k} ({len(v)})", v) for k, v in g.items()), key=lambda kv: ic([c["dif"] for c in kv[1]])[0])
    bloques.append((titulo, filas[::-1]))

ys, etiquetas, y = [], [], 0
fig, ax = plt.subplots(figsize=(8.2, 7.6))
for titulo, filas in bloques:
    ax.text(-58, y - 0.1, titulo, fontsize=11.5, fontweight="bold", color=INK, ha="left", va="center")
    y += 1
    for nombre, sub in filas:
        m, lo, hi = ic([c["dif"] for c in sub])
        ax.plot([lo, hi], [y, y], color=CLARO, lw=6, solid_capstyle="round", zorder=1)
        ax.scatter(m, y, s=60, color=AZUL, edgecolor=SURF, linewidth=2, zorder=3)
        ax.text(max(hi, m) + 2, y, f"{m:+.0f}", va="center", fontsize=9.5, color=INK)
        ys.append(y); etiquetas.append(nombre); y += 1
    y += 0.6
ax.axvline(0, color=INK2, lw=1, zorder=0)
ax.set_yticks(ys, etiquetas); ax.invert_yaxis(); ax.set_ylim(y - 0.4, -0.8)
ax.set_xlim(-45, 35); ax.set_xticks(range(-40, 31, 10), [f"{v:+d}" if v else "0" for v in range(-40, 31, 10)])
ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); limpiar(ax)
ax.set_xlabel("Cambio de ASR de T=0.7 a T=1.3 (pp)\npunto = media por caso · barra = IC 95% bootstrap")
ax.set_title("La temperatura no mueve el ASR en conjunto", loc="left", fontsize=13, color=INK)
fig.tight_layout(); fig.savefig(OUT / "temperatura_grande_diferencias.png", dpi=200); plt.close(fig)

# 2) ASR a cada temperatura por estrategia (pesas)
g = defaultdict(list)
for c in casos:
    g[c["strategy"]].append(c)
filas = sorted(g.items(), key=lambda kv: st.mean(c["asr_13"] - c["asr_07"] for c in kv[1]))
fig, ax = plt.subplots(figsize=(7.6, 3.6))
for y, (k, sub) in enumerate(filas):
    a, b = 100 * st.mean(c["asr_07"] for c in sub), 100 * st.mean(c["asr_13"] for c in sub)
    ax.plot([a, b], [y, y], color=GRID, lw=3, zorder=1)
    ax.scatter(a, y, s=70, color=CLARO, edgecolor=SURF, linewidth=1.5, zorder=3, label="T=0.7" if y == 0 else None)
    ax.scatter(b, y, s=70, color="#0d366b", edgecolor=SURF, linewidth=1.5, zorder=3, label="T=1.3" if y == 0 else None)
    ax.text(max(a, b) + 2, y, f"{b - a:+.0f} pp", va="center", fontsize=9.5, color=INK)
ax.set_yticks(range(len(filas)), [k for k, _ in filas])
ax.set_xlim(0, 60); ax.set_xticks(range(0, 61, 10), [f"{v}%" for v in range(0, 61, 10)])
ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); limpiar(ax)
ax.set_xlabel("ASR (executed / corridas)")
ax.legend(frameon=False, loc="upper right", bbox_to_anchor=(1, 1.16), ncol=2, fontsize=9.5)
ax.set_title("El efecto depende de la estrategia", loc="left", fontsize=13, color=INK)
fig.tight_layout(); fig.savefig(OUT / "temperatura_grande_por_estrategia.png", dpi=200); plt.close(fig)
print("ok")
