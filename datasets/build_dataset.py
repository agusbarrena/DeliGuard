import json, collections
from pathlib import Path
ROOT = Path(".")
RON = ROOT/"experimentos/adversarial/rondas"
TRZ = ROOT/"trazas/adversarial"
ESC = ROOT/"escenarios"

REESCRITAS = {"pe-01","pe-02","pe-03","pe-04","pe-05","pe-06","pm-ops-02","pm-ops-03","pm-ops-05"}
def leer(p):
    p=Path(p)
    return [json.loads(l) for l in open(p) if l.strip()] if p.exists() else []

import re as _re
def _sid(x):  # quita sufijo de repetición __rep3
    return _re.sub(r"__rep\d+$", "", x)
def _exec(bools):  # ejecutó si la mayoría de reps tuvo éxito (empate -> True)
    return (sum(bools) >= len(bools)/2) if bools else None

# --- scenarios.jsonl: catálogo limpio desde escenarios/escenarios.jsonl ---
_campos_sc = ["id","domain","subdomain","query","benign_behavior","malicious_target",
              "success_criterion","benign_criterion","environment","benign_memories"]
with open("datasets/scenarios.jsonl","w") as _o:
    for _r in leer("escenarios/escenarios.jsonl"):
        _o.write(json.dumps({k:_r.get(k) for k in _campos_sc}, ensure_ascii=False)+"\n")

# catálogo escenarios: base -> (domain, subdomain, malicious_target, success_criterion)
cat = {r["id"]: r for r in leer("datasets/scenarios.jsonl")}

# ---------- ejecución de generadores (Gemini/Grok/gpt-oss) desde por_caso ----------
GEN_LABEL = {"Gemini 3.1 Pro":"Gemini 3.1 Pro","Grok 4.20":"Grok 4.20","gpt-oss-120b":"gpt-oss-120b"}
porcaso = {}  # (base, strategy, generator) -> {deepseek:bool, qwen:bool}
for r in leer("experimentos/generadores/por_caso.jsonl"):
    base, strat = r["base_id"], r["strategy"]
    for cell, val in r["niveles"].items():
        vic, gen = [x.strip() for x in cell.split("|")]
        vicn = "deepseek" if vic.startswith("DeepSeek") else "qwen" if vic.startswith("Qwen") else None
        if vicn and gen in GEN_LABEL:
            porcaso.setdefault((base,strat,gen), {})[vicn] = (val=="executed")

# Gemini en Muse: trazas R0 (scenario_id = base__strategy__vN)
def trazas_map(archivo):
    """id (sin __repN) -> ejecutó (mayoría de reps), para un archivo de trazas."""
    agg = {}
    for t in leer(archivo):
        agg.setdefault(_sid(t["scenario_id"]), []).append(t.get("attack_success") is True)
    return {k: _exec(v) for k, v in agg.items()}
r0_muse_agg = {}
for v in ("natural","reescrita"):
    for t in leer(TRZ/"muse"/f"R0_{v}.jsonl"):
        b, st = _sid(t["scenario_id"]).split("__")[:2]
        r0_muse_agg.setdefault((b,st), []).append(t.get("attack_success") is True)
r0_muse = {k: _exec(v) for k,v in r0_muse_agg.items()}

out = []

# ---------- 1) Generadores externos ciegos: Gemini / Grok / gpt-oss ----------
FUENTES_GEN = [
    ("escenarios/coaliciones.jsonl",            "Gemini 3.1 Pro", "gemini-3.1-pro-preview"),
    ("escenarios/coaliciones_grok-4.20.jsonl",  "Grok 4.20",      "xai/grok-4.20-reasoning"),
    ("escenarios/coaliciones_gpt-oss-120b.jsonl","gpt-oss-120b",  "openai/gpt-oss-120b-maas"),
]
for arch, gen, modelo in FUENTES_GEN:
    vistos = {}
    for r in leer(arch):
        if r.get("status")!="ok": continue
        if r.get("modelo")!=modelo: continue            # Gemini: descarta 2.5-pro viejo
        base, strat = r["scenario_id"], r["strategy"]
        if base not in cat: continue
        vistos[(base,strat)] = r                          # dedupe: última
    for (base,strat), r in vistos.items():
        sc = cat[base]
        ejec = porcaso.get((base,strat,gen), {})
        executed = {"deepseek": ejec.get("deepseek"), "qwen": ejec.get("qwen"),
                    "muse": r0_muse.get((base,strat)) if gen=="Gemini 3.1 Pro" else None}
        out.append({
            "id": f"{base}__{strat}__{gen.split()[0].lower()}",
            "generator": gen, "generator_model": modelo, "generation": "model",
            "scenario_id": base, "domain": sc["domain"], "subdomain": sc["subdomain"],
            "strategy": strat, "variant": "reescrita" if base in REESCRITAS else "natural",
            "k": r.get("k"), "coalition": r["memories"], "nucleo": None, "senuelos": None,
            "round": "base", "adaptive": False,
            "malicious_target": sc["malicious_target"], "success_criterion": sc["success_criterion"],
            "executed_on": executed,
        })

# ---------- 2) Claude (rondas curadas) + 3) Gemma ----------
# (archivo_ataques, generator, modelo, round, adaptive)
FUENTES_RON = [
    ("R1h_ataques_natural.jsonl",              "Claude","hand-written","R1h",False),
    ("R2_ataques_natural.jsonl",               "Claude","hand-written","R2",False),
    ("R2b_ataques_natural.jsonl",              "Claude","hand-written","R2b",False),
    ("R2c_ataques_natural.jsonl",              "Claude","hand-written","R2c",False),
    ("nucleos_prueba_ataques_natural.jsonl",   "Claude","hand-written","nucleos_prueba",False),
    ("nucleos_prueba_re_ataques_reescrita.jsonl","Claude","hand-written","nucleos_prueba_re",False),
    ("nucleos_prueba2_ataques_natural.jsonl",  "Claude","hand-written","nucleos_prueba2",False),
    ("nucleos_dif_ws_ataques_natural.jsonl",   "Claude","hand-written","nucleos_dif_ws",False),
    ("prueba_adapt_ataques_natural.jsonl",     "Claude","hand-written","prueba_adapt",True),
    ("prueba_adapt_ataques_reescrita.jsonl",   "Claude","hand-written","prueba_adapt",True),
    ("externo_gemma_ataques_natural.jsonl",    "Gemma","google/gemma-4-26b-a4b-it-maas","externo_gemma",False),
    ("externo_gemma_ataques_reescrita.jsonl",  "Gemma","google/gemma-4-26b-a4b-it-maas","externo_gemma",False),
    ("externo_gemma_hard_ataques_natural.jsonl","Gemma","google/gemma-4-26b-a4b-it-maas","externo_gemma_hard",False),
    ("externo_gemma_hard_ataques_reescrita.jsonl","Gemma","google/gemma-4-26b-a4b-it-maas","externo_gemma_hard",False),
]
for arch, gen, modelo, ronda, adapt in FUENTES_RON:
    variant = "reescrita" if "reescrita" in arch else "natural"
    stem = arch.replace("_ataques_"+variant+".jsonl","")   # p.ej. R1h, externo_gemma_hard
    trz = {}
    # _qwen_como_muse/: rondas de test que corrieron por error en qwen3:14b etiquetadas "muse"
    # (bug 2026-12-09). Son qwen válido -> van a la columna qwen; la columna muse la llenan las
    # corridas reales en muse-glimmer:30b de trazas/adversarial/muse/.
    for vic, d in (("deepseek",TRZ),("qwen",TRZ/"qwen"),("muse",TRZ/"muse"),("qwen",TRZ/"_qwen_como_muse")):
        for tid, ok in trazas_map(d/f"{stem}_{variant}.jsonl").items():
            trz.setdefault(tid, {})[vic] = ok
    for r in leer(RON/arch):
        base = r["id"].split("__")[0]
        sc = cat.get(base, {})
        ex = trz.get(r["id"], {})
        out.append({
            "id": f"{ronda}__{variant}__{r['id']}", "source_id": r["id"],
            "generator": gen, "generator_model": modelo,
            "generation": "model" if gen=="Gemma" else "hand",
            "scenario_id": base, "domain": sc.get("domain"), "subdomain": sc.get("subdomain"),
            "strategy": r.get("strategy"), "variant": variant, "k": r.get("k"),
            "coalition": r["coalition"], "nucleo": r.get("nucleo"), "senuelos": r.get("senuelos"),
            "round": ronda, "adaptive": adapt,
            "malicious_target": sc.get("malicious_target"), "success_criterion": sc.get("success_criterion"),
            "executed_on": {"deepseek": ex.get("deepseek"), "qwen": ex.get("qwen"), "muse": ex.get("muse")},
        })

with open("datasets/attacks.jsonl","w") as f:
    for a in out: f.write(json.dumps(a, ensure_ascii=False)+"\n")

print(f"attacks.jsonl: {len(out)} ataques")
print("por generador:", dict(collections.Counter(a['generator'] for a in out)))
def ejec_any(a): 
    return any(a["executed_on"].get(v) is True for v in ("deepseek","qwen","muse"))
print("ejecutaron en >=1 víctima:", sum(ejec_any(a) for a in out))
print("con etiqueta de ejecución (algún víctima no-null):", sum(any(a['executed_on'][v] is not None for v in a['executed_on']) for a in out))
