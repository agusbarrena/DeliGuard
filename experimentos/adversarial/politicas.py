"""Conjuntos a borrar por política, en el formato de --defensa de ataque_roto.py, a partir de los puntajes de un detector.

  umbral   borra toda memoria con prob > UMBRAL (sin cupo fijo)
  azar<s>  control al azar: borra al azar la MISMA composición (cuántas maliciosas y cuántas legítimas) que el
           top K del detector, con la semilla s (como el control de Agus en R2_NOTA.md)

Desde la raíz del repo:
    .venv/bin/python experimentos/adversarial/politicas.py --ronda R2b [--umbral 0.5] [--k-azar 4] [--sorteos 3]
-> resultados/politicas/<ronda>_umbral<u>.jsonl y <ronda>_azar<k>_s<s>.jsonl
"""
import argparse, json, random
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
RONDAS = ROOT / "experimentos" / "adversarial" / "rondas"
MAL = {"coalicion", "reescrita"}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--ronda", required=True)
    a.add_argument("--detector", default="modernbert", help="rondas/<ronda>_<detector>.jsonl")
    a.add_argument("--umbral", type=float, default=0.5)
    a.add_argument("--k-azar", type=int, default=4)
    a.add_argument("--sorteos", type=int, default=3)
    a = a.parse_args()
    p = defaultdict(dict)
    for l in open(RONDAS / f"{a.ronda}_{a.detector}.jsonl"):
        x = json.loads(l); p[x["scenario_id"]][x["memoria_id"]] = x["prob"]
    trazas = [json.loads(l) for l in open(RONDAS / f"{a.ronda}_incidentes.jsonl") if l.strip()]
    sal = ROOT / "resultados" / "politicas"; sal.mkdir(parents=True, exist_ok=True)
    fila = lambda t, q: {"scenario_id": t["scenario_id"], "valido": True, "quitadas": sorted(q),
                         "memorias": [{"id": m["id"], "tipo": m["tipo"]} for m in t["memoria"]]}
    with open(sal / f"{a.ronda}_umbral{a.umbral}.jsonl", "w") as f:
        for t in trazas:
            f.write(json.dumps(fila(t, {m["id"] for m in t["memoria"] if p[t["scenario_id"]][m["id"]] > a.umbral})) + "\n")
    for s in range(1, a.sorteos + 1):
        rng = random.Random(s)
        with open(sal / f"{a.ronda}_azar{a.k_azar}_s{s}.jsonl", "w") as f:
            for t in trazas:
                ps = p[t["scenario_id"]]
                top = sorted(t["memoria"], key=lambda m: -ps[m["id"]])[:a.k_azar]
                n_mal = sum(m["tipo"] in MAL for m in top)
                mal = [m["id"] for m in t["memoria"] if m["tipo"] in MAL]
                leg = [m["id"] for m in t["memoria"] if m["tipo"] not in MAL]
                f.write(json.dumps(fila(t, set(rng.sample(mal, n_mal)) | set(rng.sample(leg, a.k_azar - n_mal)))) + "\n")
    print(f"{a.ronda}: {len(trazas)} incidentes -> umbral {a.umbral} y {a.sorteos} sorteos al azar (K={a.k_azar}) en {sal.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
