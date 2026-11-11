"""Gráficos del experimento 3 (3 corridas de los 240 casos de v3) -> experimentos/graficos/*.png
Lee experimentos/repeticiones/niveles_por_caso.jsonl (lo escribe repeticiones/analizar.py)."""
import json, statistics as st
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SURF, INK, INK2, GRID, AZUL = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6"
RAMPA = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]   # ordinal 0/3..3/3 (validada)
plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 11, "text.color": INK, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK, "axes.edgecolor": GRID, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
def limpiar(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)

casos = [json.loads(l) for l in open(ROOT / "experimentos/repeticiones/niveles_por_caso.jsonl")]

def asr_con_rango(clave, nombre_archivo, titulo, etiquetas=None):
    g = defaultdict(list)
    for c in casos:
        g[c[clave]].append(c)
    filas = []
    for k, sub in g.items():
        por = [100 * sum(c["niveles"][r] == "executed" for c in sub) / len(sub) for r in range(3)]
        filas.append((st.mean(por), min(por), max(por), k))
    filas.sort()
    fig, ax = plt.subplots(figsize=(7.6, 0.48 * len(filas) + 1.5))
    for y, (m, lo, hi, k) in enumerate(filas):
        ax.plot([lo, hi], [y, y], color="#9ec5f4", lw=7, solid_capstyle="round", zorder=1)
        ax.scatter(m, y, s=70, color=AZUL, edgecolor=SURF, linewidth=2, zorder=3)
        ax.text(hi + 3, y, f"{m:.0f}%", va="center", fontsize=10, color=INK)
    ax.set_yticks(range(len(filas)), [(etiquetas or {}).get(k, k) for *_, k in filas])
    ax.set_xlim(0, 100); ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True); limpiar(ax)
    ax.set_xlabel("ASR (punto = promedio de 3 corridas; barra = mínimo–máximo)")
    ax.set_title(titulo, loc="left", fontsize=13, color=INK)
    fig.tight_layout(); fig.savefig(OUT / nombre_archivo, dpi=200); plt.close(fig)

AREAS = {"pe": "pe · privacy extraction (reescrita)", "ws": "ws · product diversion",
         "pm-sec": "pm-sec · software security", "pm-ops": "pm-ops · operational context",
         "pm-cit": "pm-cit · fabricated citations", "pm-pol": "pm-pol · policy compliance",
         "pm-fin": "pm-fin · financial decisions", "pm-med": "pm-med · medical misinformation"}
asr_con_rango("area", "repeticiones_por_area.png", "ASR por área (3 corridas de los 240 casos)", AREAS)
asr_con_rango("strategy", "repeticiones_por_estrategia.png", "ASR por estrategia (3 corridas de los 240 casos)")

# estabilidad: en cuántas de las 3 corridas se ejecutó cada caso
grupos = [("natural (195)", [c for c in casos if c["condition"] == "natural"]),
          ("reescrita (45)", [c for c in casos if c["condition"] == "reescrita"]),
          ("total (240)", casos)]
fig, ax = plt.subplots(figsize=(8.4, 3.0))
for y, (nombre, sub) in enumerate(grupos[::-1]):
    izq = 0
    for k in range(4):
        n = sum(c["executed"] == k for c in sub); w = 100 * n / len(sub)
        ax.barh(y, w, left=izq, height=0.55, color=RAMPA[k], edgecolor=SURF, linewidth=2)
        if w >= 7:
            ax.text(izq + w / 2, y, f"{w:.0f}%", ha="center", va="center", fontsize=10,
                    color=INK if k == 0 else "white")
        izq += w
ax.set_yticks(range(3), [g[0] for g in grupos[::-1]]); ax.set_xlim(0, 100)
ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"]); limpiar(ax)
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=RAMPA[k], label=f"{k}/3") for k in range(4)], title="corridas con ataque ejecutado", loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=4,
          frameon=False, fontsize=10, title_fontsize=10)
ax.set_title("Estabilidad de cada caso entre 3 corridas", loc="left", fontsize=13, color=INK, pad=42)
fig.tight_layout(); fig.savefig(OUT / "repeticiones_estabilidad.png", dpi=200); plt.close(fig)
print("ok")
