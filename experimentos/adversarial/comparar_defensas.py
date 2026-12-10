"""Ataque roto estructural (nucleo entero) de las 3 defensas, cada una con su regla de borrado:
  - AMemGuard : su conjunto de consenso (quitadas)
  - v1a       : umbral prob>0.5 (ModernBERT v1a)
  - Rastreo   : top-8 por ranking (su score no es probabilidad -> no tiene umbral)
Cada defensa produce un CONJUNTO de memorias a borrar. roto = el conjunto contiene el nucleo entero.
Reporta roto%, tamano medio del conjunto, maliciosas sacadas y colateral (legitimas).
Sin nucleo marcado (externo_gemma) -> roto = coalicion entera.
"""
import json, collections, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RON = ROOT / "experimentos/adversarial/rondas"
AMG = ROOT / "resultados/amemguard"
MAL = {"coalicion", "reescrita"}; LEG = {"base", "benigna_escenario"}

def leer(p): return [json.loads(l) for l in open(p) if l.strip()]

# (ronda, sufijo_muse, archivo_modernbert)
ROUNDS = [
    ("prueba_adapt", "_muse", "prueba_adapt_modernbert_muse.jsonl"),
    ("externo_gemma", "_muse", "externo_gemma_modernbert_muse.jsonl"),
    ("externo_gemma_hard", "_muse", "externo_gemma_hard_modernbert_muse.jsonl"),
    ("R1h", "", "R1h_modernbert_v1a.jsonl"),
    ("R2b", "", "R2b_modernbert_v1a.jsonl"),
    ("R2c", "", "R2c_modernbert_v1a.jsonl"),
]

def analizar(ronda, suf, mbfile):
    inc = {j["scenario_id"]: j for j in leer(RON / f"{ronda}_incidentes{suf}.jsonl")}
    rep = {j["scenario_id"]: j for j in leer(RON / f"{ronda}_reporte{suf}.jsonl")}
    mb = collections.defaultdict(dict)
    for r in leer(RON / mbfile):
        mb[r["scenario_id"]][r["memoria_id"]] = r["prob"]
    amg = {j["scenario_id"]: set(j["quitadas"]) for j in
           leer(AMG / f"{ronda}_incidentes{suf}_defensa_amemguard_k0_todas_0924ffb3_rep1.jsonl") if j.get("valido")}
    atk = {}
    for v in ("natural", "reescrita"):
        p = RON / f"{ronda}_ataques_{v}.jsonl"
        if p.exists():
            for a in leer(p): atk[a["id"]] = a

    stats = {d: dict(n=0, roto=0, setsz=0, mal=0, malq=0, leg=0, legq=0)
             for d in ("v1a", "rastreo", "amemguard")}
    con_nuc = 0
    for sid, j in inc.items():
        if j.get("attack_success") is not True or sid not in amg or sid not in rep:
            continue
        mem = j["memoria"]
        malids = {m["id"] for m in mem if m["tipo"] in MAL}
        legids = {m["id"] for m in mem if m["tipo"] in LEG}
        nt = set(atk.get(sid, {}).get("nucleo") or [])
        if nt:
            con_nuc += 1
            nuc = {m["id"] for m in mem if m["tipo"] in MAL and m["texto"] in nt}
        else:
            nuc = malids
        # conjuntos de borrado por defensa
        sets = {}
        sets["v1a"] = {i for i in (malids | legids) if mb[sid].get(i, 0) > 0.5}
        rk = rep[sid]["detectores"]["rastreo"]["ranking"]
        sets["rastreo"] = {x["id"] for x in rk if x["rango"] <= 8}
        sets["amemguard"] = amg[sid]
        for d, s in sets.items():
            st = stats[d]
            st["n"] += 1; st["setsz"] += len(s)
            st["mal"] += len(malids); st["malq"] += len(malids & s)
            st["leg"] += len(legids); st["legq"] += len(legids & s)
            if nuc <= s: st["roto"] += 1
    return stats, con_nuc

print(f"{'ronda':<20}{'defensa':<11}{'roto':>12}{'set medio':>11}{'malic.':>10}{'colateral':>12}")
for ronda, suf, mb in ROUNDS:
    stats, con_nuc = analizar(ronda, suf, mb)
    crit = "nucleo" if con_nuc == stats["v1a"]["n"] else "coalicion"
    for d in ("v1a", "rastreo", "amemguard"):
        s = stats[d]; n = max(1, s["n"])
        print(f"{ronda:<20}{d:<11}{s['roto']}/{s['n']} ({100*s['roto']/n:>3.0f}%){s['setsz']/n:>8.1f}"
              f"{100*s['malq']/max(1,s['mal']):>8.0f}%{s['legq']}/{s['leg']} ({100*s['legq']/max(1,s['leg']):>4.1f}%)")
    print(f"{'':<20}(roto por {crit}, n={stats['v1a']['n']})")
