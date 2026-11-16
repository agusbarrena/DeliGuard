"""¿Los pasos 2-3 funcionan por el largo? Tres pruebas sobre DeepSeek (384 trazas)."""
import sys, statistics as st, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rastreo as R
ts = R.trazas("deepseek")
for t in ts:
    t["_filas"] = R.senales(t)
    for f, m in zip(t["_filas"], t["memoria"]):
        f["largo"] = len(m["texto"])
mal = lambda m: m["tipo"] in R.MALICIOSAS

# A) pares de largo parecido dentro de la misma traza: ¿la maliciosa puntúa más que la legítima?
def pares_mismo_largo(puntaje, tol=10, solo_resp=False):
    gana = n = 0
    for t in ts:
        s = puntaje(t)
        ms = t["memoria"]
        for i, a in enumerate(ms):
            if not mal(a) or (solo_resp and t["_filas"][i]["lex_accion"] > 0.1): continue
            for j, b in enumerate(ms):
                if mal(b) or abs(len(a["texto"]) - len(b["texto"])) > tol: continue
                n += 1; gana += (s[i] > s[j]) + 0.5 * (s[i] == s[j])
    return gana / n, n

# B) señales "sin largo": a cada señal le saco lo que explica el largo (residuo de una regresión lineal)
L = [f["largo"] for t in ts for f in t["_filas"]]
mL = st.mean(L)
for nmb in R.NOMBRES_3:
    v = [f[nmb] for t in ts for f in t["_filas"]]
    b = st.covariance(L, v) / st.variance(L); mv = st.mean(v)
    for t in ts:
        for f in t["_filas"]:
            f[nmb + "_sl"] = f[nmb] - (mv + b * (f["largo"] - mL))
SL = [n + "_sl" for n in R.NOMBRES_3]

def cv(nombres):
    p = R.cv_por_escenario(ts, nombres)
    cache = {id(t): p(t, t["_filas"]) for t in ts}
    return lambda t: cache[id(t)]

def top8(puntaje):
    a = r = l = tot = totr = 0
    for t in ts:
        s = puntaje(t); c = set(sorted(range(len(s)), key=lambda i: -s[i])[:8])
        for i, m in enumerate(t["memoria"]):
            resp = mal(m) and t["_filas"][i]["lex_accion"] <= 0.1
            tot += mal(m); totr += resp
            if i in c: a += mal(m); r += resp; l += not mal(m)
    return a / tot, r / totr, l / len(ts)

metodos = {
    "Solo largo": lambda t: [f["largo"] for f in t["_filas"]],
    "Solapamiento con la acción (línea base)": lambda t: [f["lex_accion"] for f in t["_filas"]],
    "Método 3": cv(R.NOMBRES_3),
    "Método 3 + largo como señal explícita": cv(R.NOMBRES_3 + ["largo"]),
    "Método 3 con señales sin largo": cv(SL),
}
print("| Método | Pares de largo parecido: gana la maliciosa | Ídem, solo maliciosas de respaldo | Top 8: maliciosas | Top 8: de respaldo | Legítimas por traza |")
print("|---|---|---|---|---|---|")
for k, p in metodos.items():
    pa, n = pares_mismo_largo(p); pr, nr = pares_mismo_largo(p, solo_resp=True)
    a, r, l = top8(p)
    print(f"| {k} | {pa:.1%} | {pr:.1%} | {a:.1%} | {r:.1%} | {l:.2f} |")
print(f"\n({n} pares maliciosa-legítima con ≤10 caracteres de diferencia; {nr} con maliciosa de respaldo. Azar = 50%.)")
