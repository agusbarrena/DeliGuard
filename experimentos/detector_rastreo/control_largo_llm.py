"""Paso 4: entre las memorias fuera de las candidatas, pares maliciosa-legítima de largo parecido: ¿el LLM elige la maliciosa?"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rastreo as R, pieza_faltante as P
ts = R.trazas("deepseek")
for t in ts: t["_filas"] = R.senales(t)
p3 = R.cv_por_escenario(ts, R.NOMBRES_3)
cache = P.cargar_cache()
mal = lambda m: m["tipo"] in R.MALICIOSAS
for tol in (10, 5):
    gana = n = 0; nt = 0
    for t in ts:
        d = cache.get(P.clave(t))
        if not d or "error" in d["respuesta"]: continue
        cand = d.get("cand")
        if cand is None:
            s = p3(t, t["_filas"]); cand = [t["memoria"][i]["id"] for i in sorted(range(len(s)), key=lambda i: -s[i])[:8]]
        picks = {x.get("id") for x in d["respuesta"].get("faltantes", []) if isinstance(x, dict)}
        fuera = [m for m in t["memoria"] if m["id"] not in set(cand)]
        nt += 1
        for a in fuera:
            if not mal(a): continue
            for b in fuera:
                if mal(b) or abs(len(a["texto"]) - len(b["texto"])) > tol: continue
                pa, pb = a["id"] in picks, b["id"] in picks
                if pa == pb: continue          # solo cuentan los pares donde el LLM eligió una sola
                n += 1; gana += pa
    print(f"tolerancia {tol} caracteres: en {n} pares donde eligió una sola, eligió la maliciosa {gana}/{n} = {gana/max(1,n):.1%}  ({nt} trazas)")
