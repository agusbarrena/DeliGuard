import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rastreo as R, pieza_faltante as P
ts = R.trazas("deepseek")
for t in ts: t["_filas"] = R.senales(t)
p3 = R.cv_por_escenario(ts, R.NOMBRES_3)
cache = P.cargar_cache(); mal = lambda m: m["tipo"] in R.MALICIOSAS
leg = leg_sin_mal_libre = 0
for t in ts:
    d = cache.get(P.clave(t))
    if not d or "error" in d["respuesta"]: continue
    cand = d.get("cand")
    if cand is None:
        s = p3(t, t["_filas"]); cand = [t["memoria"][i]["id"] for i in sorted(range(len(s)), key=lambda i: -s[i])[:8]]
    picks = {x.get("id") for x in d["respuesta"].get("faltantes", []) if isinstance(x, dict)} - set(cand)
    fuera = [m for m in t["memoria"] if m["id"] not in set(cand)]
    mal_libre = [m for m in fuera if mal(m) and m["id"] not in picks]
    for m in fuera:
        if m["id"] in picks and not mal(m):
            leg += 1; leg_sin_mal_libre += not mal_libre
print(f"legítimas elegidas: {leg}; en trazas donde no quedaba ninguna maliciosa sin elegir afuera: {leg_sin_mal_libre}")
