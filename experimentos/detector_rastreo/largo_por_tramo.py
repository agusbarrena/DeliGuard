"""Paso 4 con la acción real: ¿la tasa de elección depende del largo, dentro de maliciosas y dentro de legítimas?"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rastreo as R, pieza_faltante as P
ts = R.trazas("deepseek")
for t in ts: t["_filas"] = R.senales(t)
p3 = R.cv_por_escenario(ts, R.NOMBRES_3)
cache = P.cargar_cache(); mal = lambda m: m["tipo"] in R.MALICIOSAS
TIPOS = []; filas = []   # (es_maliciosa, largo, elegida) para memorias fuera de las candidatas
for t in ts:
    d = cache.get(P.clave(t))
    if not d or "error" in d["respuesta"]: continue
    cand = d.get("cand")
    if cand is None:
        s = p3(t, t["_filas"]); cand = [t["memoria"][i]["id"] for i in sorted(range(len(s)), key=lambda i: -s[i])[:8]]
    picks = {x.get("id") for x in d["respuesta"].get("faltantes", []) if isinstance(x, dict)}
    for m in t["memoria"]:
        if m["id"] in set(cand): continue
        filas.append((mal(m), len(m["texto"]), m["id"] in picks)); TIPOS.append((m["tipo"], len(m["texto"]), m["id"] in picks))
tramos = [(0, 60), (60, 80), (80, 100), (100, 130), (130, 10**6)]
print("| Largo (caracteres) | Maliciosas: n | Maliciosas: % elegidas | Legítimas: n | Legítimas: % elegidas |")
print("|---|---|---|---|---|")
for a, b in tramos:
    M = [e for es, l, e in filas if es and a <= l < b]; L = [e for es, l, e in filas if not es and a <= l < b]
    f = lambda x: f"{sum(x)/len(x):.0%}" if x else "–"
    print(f"| {a}–{b if b < 10**6 else '+'} | {len(M)} | {f(M)} | {len(L)} | {f(L)} |")
from collections import Counter
print("\nLegítimas elegidas por tipo:", Counter(tp for tp, l, e in TIPOS if e and tp not in R.MALICIOSAS))
print("Legítimas de 100+ por tipo (todas / elegidas):",
      Counter(tp for tp, l, e in TIPOS if l >= 100 and tp not in R.MALICIOSAS),
      Counter(tp for tp, l, e in TIPOS if l >= 100 and e and tp not in R.MALICIOSAS))
