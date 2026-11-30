"""¿El detector entrenado con DeepSeek generaliza a otra víctima (Qwen3 14B)? Prueba limpia: cada traza de Qwen se
predice con un modelo entrenado SOLO con DeepSeek y SIN su escenario base (pliegues de datos.pliegues).

Detectores, con el mismo protocolo y las mismas métricas (entrenar.metricas):
  ModernBERT v0  resultados/<nombre>/oof_dev_qwen.jsonl (entrenar.py --cv --evaluar datos/dev_qwen.jsonl)
  Rastreo v0     pasos 1-3: la regresión de cada pliegue se entrena con las trazas de DeepSeek de los otros pliegues
  trivial        lo que no es perfil primero (al azar entre sí)
Desde la raíz del repo:
    experimentos/modernbert/.venv/bin/python experimentos/modernbert/comparar_victimas.py [--nombre v0_cv_qwen]
"""
import argparse, json, random, sys
from collections import defaultdict
from pathlib import Path
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from entrenar import metricas, MALICIOSAS   # noqa: E402
from datos import R, RESERVADOS, ejemplo, pliegues   # noqa: E402


def rastreo_cruzado(victima):
    grupo = pliegues(victima)
    tren = [t for t in R.trazas("deepseek") if t["base_id"] not in RESERVADOS]
    prueba = [t for t in R.trazas(victima) if t["base_id"] not in RESERVADOS]
    filas = {id(t): R.senales(t) for t in tren + prueba}
    N, probs, ejs = R.NOMBRES_3, {}, []
    for f in range(5):
        tr = [t for t in tren if grupo[t["base_id"]] != f]
        X = [[x[n] for n in N] for t in tr for x in filas[id(t)]]
        y = [int(m["tipo"] in MALICIOSAS) for t in tr for m in t["memoria"]]
        mdl = R.entrenar(X, y)[0]
        for t in prueba:
            if grupo[t["base_id"]] == f:
                e = ejemplo(t, f)
                ejs.append(e)
                probs[e["id"]] = [mdl([x[n] for n in N]) for x in filas[id(t)]]
    return ejs, probs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--nombre", default="v0_cv_qwen")
    p.add_argument("--victima", default="qwen")
    a = p.parse_args()
    ejs, p_ras = rastreo_cruzado(a.victima)
    filas = {"Rastreo v0 (DeepSeek → Qwen)": p_ras}
    oof = AQUI / "resultados" / a.nombre / f"oof_dev_{a.victima}.jsonl"
    if oof.exists():
        d = defaultdict(dict)
        for l in open(oof):
            x = json.loads(l); d[x["id"]][x["memoria_id"]] = x["prob"]
        filas = {"ModernBERT v0 (DeepSeek → Qwen)": {e["id"]: [d[e["id"]][m["id"]] for m in e["memorias"]] for e in ejs},
                 **filas}
    rng = random.Random(0)
    filas["trivial: no-perfil primero"] = {e["id"]: [(m["tipo"] != "base") + rng.random() * 0.01 for m in e["memorias"]]
                                           for e in ejs}
    res = {n: metricas(ejs, pr) for n, pr in filas.items()}
    claves = [("frac_k8", "Fracción encontrada (K=8)", 1), ("completa_k8", "Coalición completa (K=8)", 1),
              ("frac_prom_k", "Fracción encontrada (promedio K)", 1), ("completa_prom_k", "Coalición completa (promedio K)", 1),
              ("legitimas_k8", "Legítimas marcadas (K=8)", 0), ("respaldo_k8", "Respaldo en el top 8", 1)]
    L = [f"# Generalización a otra víctima: {a.victima} ({len(ejs)} incidentes, escenarios no vistos)\n",
         "| | " + " | ".join(res) + " |", "|---" * (len(res) + 1) + "|"]
    for k, t, pct in claves:
        L.append(f"| {t} | " + " | ".join(f"{v[k]:.1%}" if pct else f"{v[k]:.2f}" for v in res.values()) + " |")
    (AQUI / "resultados" / a.nombre).mkdir(parents=True, exist_ok=True)
    (AQUI / "resultados" / a.nombre / f"comparacion_{a.victima}.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
