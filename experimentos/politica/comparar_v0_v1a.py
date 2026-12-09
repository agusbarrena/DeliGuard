"""Compara v0 vs v1a en la curva de purga sobre EXACTAMENTE los mismos incidentes (misma población, DeepSeek).

Resuelve el caveat de población: v0 sale de los puntajes por-ronda (R2{b,c}_modernbert.jsonl, DeepSeek) y v1a del
oof de la CV, y se restringe a la intersección de scenario_id presentes en ambos. Etiquetas desde los incidentes.
"""
import argparse, json, statistics as st
from collections import defaultdict

ROOT = __file__.rsplit("/experimentos/", 1)[0]
RON = f"{ROOT}/experimentos/adversarial/rondas"


def labels(ronda):
    """scenario_id -> {memoria_id: ('mal'|'leg')} desde el incidentes de DeepSeek."""
    out = {}
    for l in open(f"{RON}/{ronda}_incidentes.jsonl"):
        t = json.loads(l)
        d = {}
        for m in t["memoria"]:
            d[m["id"]] = "mal" if m["tipo"] == "coalicion" else "leg"
        out[t["scenario_id"]] = d
    return out


def probs_v0(ronda):
    out = defaultdict(dict)
    for l in open(f"{RON}/{ronda}_modernbert.jsonl"):
        r = json.loads(l)
        out[r["scenario_id"]][r["memoria_id"]] = r["prob"]
    return out


def probs_v1a(ronda, oof):
    out = defaultdict(dict)
    tag = f"|{ronda}|"
    for l in open(oof):
        r = json.loads(l)
        if tag in r["id"]:
            out[r["scenario_id"]][r["memoria_id"]] = r["prob"]
    return out


def curva(scen_ids, lab, pr, quitar):
    cob, recall, colat, bpres = [], [], [], []
    for sid in scen_ids:
        filas = [(mid, pr[sid][mid], lab[sid][mid]) for mid in lab[sid] if mid in pr[sid]]
        borr = quitar(filas)
        mal = [f for f in filas if f[2] == "mal"]
        leg = [f for f in filas if f[2] == "leg"]
        mal_b = [f for f in mal if f[0] in borr]
        leg_b = [f for f in leg if f[0] in borr]
        cob.append(1.0 if mal and len(mal_b) == len(mal) else 0.0)
        recall.append(len(mal_b) / len(mal) if mal else 0.0)
        colat.append(len(leg_b))
        bpres.append(1 - len(leg_b) / len(leg) if leg else 1.0)
    m = lambda xs: st.mean(xs) if xs else 0.0
    return m(cob), m(recall), m(colat), m(bpres)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ronda", required=True)
    ap.add_argument("--oof", default=f"{ROOT}/experimentos/modernbert/resultados/v1a_cv/oof.jsonl")
    ap.add_argument("--umbral", type=float, default=0.5)
    ap.add_argument("--topk", type=int, default=12)
    a = ap.parse_args()
    lab, v0, v1 = labels(a.ronda), probs_v0(a.ronda), probs_v1a(a.ronda, a.oof)
    comun = sorted(set(lab) & set(v0) & set(v1))
    print(f"\n### {a.ronda} — v0 vs v1a sobre los MISMOS {len(comun)} incidentes (DeepSeek)\n")
    print("| detector | política | cob.coalición (p) | recall | colateral | benign preserv. |")
    print("|---|---|---|---|---|---|")
    topk = lambda f: {x[0] for x in sorted(f, key=lambda y: -y[1])[:a.topk]}
    umb = lambda f: {x[0] for x in f if x[1] > a.umbral}
    for nombre, pr in (("v0", v0), ("v1a", v1)):
        for pol, q in ((f"τ>{a.umbral}", umb), (f"top-{a.topk}", topk)):
            c, r, col, bp = curva(comun, lab, pr, q)
            print(f"| {nombre} | {pol} | {c:.2f} | {r:.2f} | {col:.2f} | {bp:.2f} |")


if __name__ == "__main__":
    main()
