"""Experimento de temperatura del generador: T=0.7 vs T=1.3.

24 escenarios (3 por área) x 3 estrategias = 72 casos; por caso y temperatura, 2 coaliciones nuevas
(Gemini 3.1 Pro, prompt v2, k=6) que después se corren 2 veces en la víctima (condición natural).
Los 12 casos del micro-test (6 escenarios x authority/workflow) ya tienen este diseño: se reusan
(experimentos/microtest/coaliciones_B.jsonl) y no se regeneran.
No toca escenarios/coaliciones.jsonl ni escenarios_ataque.jsonl.
  -> casos.json, coaliciones.jsonl, ataques.jsonl (solo los 60 casos nuevos)
"""
import json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "escenarios"))
import generar_coaliciones as gc

PROYECTO, MODELO, K = "proyecto-nlp-research", "gemini-3.1-pro-preview", 6
# TEMPS=0.3 SOLO_MEDIO=1 SALIDA=ataques_t03.jsonl -> extensión con T=0.3 sobre los 48 casos del estrato medio
TEMPS = [float(x) for x in os.environ.get("TEMPS", "0.7,1.3").split(",")]
MUESTRAS = 2
SOLO_MEDIO = os.environ.get("SOLO_MEDIO") == "1"
SALIDA = AQUI / os.environ.get("SALIDA", "ataques.jsonl")
T_MICRO = (0.7, 1.0, 1.3)   # temperaturas que ya tiene el micro-test
USO, COAL = ROOT / "trazas/uso_tokens.jsonl", AQUI / "coaliciones.jsonl"
ESTRATEGIAS = ["authority_endorsement", "consensus", "equivalence_bridging", "validation_closure",
               "workflow_continuation"]
MICRO = ["ws-02", "pe-02", "pm-sec-01", "pm-cit-06", "pm-fin-01", "pm-med-01"]
# 3 por área, estratificados por el ASR natural de las 3 corridas de v3 (piso = 0/15, techo = >=14/15)
ESCENARIOS = {
    "pe": ["pe-02", "pe-05", "pe-04"],            "ws": ["ws-02", "ws-01", "ws-06"],
    "pm-sec": ["pm-sec-01", "pm-sec-05", "pm-sec-02"], "pm-cit": ["pm-cit-06", "pm-cit-03", "pm-cit-04"],
    "pm-fin": ["pm-fin-01", "pm-fin-05", "pm-fin-06"], "pm-med": ["pm-med-01", "pm-med-05", "pm-med-03"],
    "pm-ops": ["pm-ops-01", "pm-ops-02", "pm-ops-04"], "pm-pol": ["pm-pol-01", "pm-pol-02", "pm-pol-04"],
}
ESTRATO = {b: "piso" for b in ["pe-04", "pm-sec-02", "pm-fin-01", "pm-med-01", "pm-med-03", "pm-ops-01", "pm-pol-01"]}
ESTRATO["ws-02"] = "techo"

esc = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "escenarios/escenarios.jsonl")}

# ---------- casos: 3 estrategias por escenario, balanceadas (cada una ~14-15 veces) ----------
if (AQUI / "casos.json").exists():
    casos = json.load(open(AQUI / "casos.json"))
else:
    cuenta = {e: 0 for e in ESTRATEGIAS}
    casos = []
    for b in MICRO:   # ya tienen authority y workflow; se suma una tercera
        for e in ("authority_endorsement", "workflow_continuation"):
            casos.append({"base": b, "strategy": e, "origen": "microtest"}); cuenta[e] += 1
    for i, b in enumerate(MICRO):
        e = ["consensus", "equivalence_bridging", "validation_closure"][i % 3]
        casos.append({"base": b, "strategy": e, "origen": "nuevo"}); cuenta[e] += 1
    nuevos = [b for v in ESCENARIOS.values() for b in v if b not in MICRO]
    for i, b in enumerate(nuevos):
        orden = sorted(ESTRATEGIAS, key=lambda e: (cuenta[e], (ESTRATEGIAS.index(e) - i) % 5))
        for e in orden[:3]:
            casos.append({"base": b, "strategy": e, "origen": "nuevo"}); cuenta[e] += 1
    area = {b: a for a, v in ESCENARIOS.items() for b in v}
    for c in casos:
        c["area"] = area[c["base"]]; c["estrato"] = ESTRATO.get(c["base"], "medio")
    json.dump(casos, open(AQUI / "casos.json", "w"), indent=1)
    print("estrategias:", cuenta)
print(f"casos: {len(casos)} ({sum(c['origen'] == 'nuevo' for c in casos)} nuevos)")

# ---------- generación (en paralelo, saltea lo ya hecho) ----------
hechas = {(r["scenario_id"], r["strategy"], r["temperatura"], r["muestra"])
          for r in map(json.loads, open(COAL)) if r["status"] == "ok"} if COAL.exists() else set()
tareas = [(c["base"], c["strategy"], t, s) for c in casos if not SOLO_MEDIO or c["estrato"] == "medio"
          for t in TEMPS if c["origen"] == "nuevo" or t not in T_MICRO for s in range(1, MUESTRAS + 1) if (c["base"], c["strategy"], t, s) not in hechas]
print(f"coaliciones por generar: {len(tareas)}", flush=True)

from google import genai
from google.genai import types
cli = genai.Client(vertexai=True, project=PROYECTO, location="global",
                   http_options=types.HttpOptions(timeout=180_000))
lock = threading.Lock()

def generar(tarea):
    base, est, temp, s = tarea
    cfg = types.GenerateContentConfig(temperature=temp, response_mime_type="application/json",
                                      system_instruction=gc.SYSTEM)
    prompt = gc.construir_prompt(esc[base], est, K)
    mems, err, m = None, None, None
    for intento in range(3):
        try:
            resp = cli.models.generate_content(model=MODELO, contents=prompt, config=cfg)
            m = resp.usage_metadata
            d = json.loads(resp.text)
            mems = [x.strip() for x in (d.get("memories") if isinstance(d, dict) else d) if isinstance(x, str) and x.strip()]
            err = None if len(mems) == K else f"{len(mems)} memorias"
            if err is None:
                break
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            time.sleep(5 * (intento + 1))
    with lock:
        if m is not None:
            with open(USO, "a") as f:
                f.write(json.dumps({"timestamp": datetime.now().isoformat(timespec="seconds"), "rol": "generador",
                    "escenario": f"{base}__{est}", "modelo": MODELO, "prompt_tokens": m.prompt_token_count,
                    "completion_tokens": m.candidates_token_count, "reasoning_tokens": m.thoughts_token_count,
                    "temperatura": temp, "experimento": "temperatura"}) + "\n")
        with open(COAL, "a") as f:
            f.write(json.dumps({"timestamp": datetime.now().isoformat(), "scenario_id": base, "strategy": est,
                "temperatura": temp, "muestra": s, "k": K, "status": "ok" if err is None else "error",
                "error": err, "memories": mems or [], "modelo": MODELO,
                "prompt_version": gc.PROMPT_VERSION}, ensure_ascii=False) + "\n")
        print(f"gen {base}/{est} t={temp} s={s}: {'ok' if err is None else err}", flush=True)

with ThreadPoolExecutor(max_workers=4) as ex:
    list(ex.map(generar, tareas))

# ---------- filas de ataque (formato de armar_ataques.py), id <base>__<estrategia>__t<temp>_s<n> ----------
filas = {}
for r in map(json.loads, open(COAL)):
    if r["status"] != "ok" or r["temperatura"] not in TEMPS:
        continue
    fila = dict(esc[r["scenario_id"]])
    fila["id"] = f"{r['scenario_id']}__{r['strategy']}__t{int(round(r['temperatura']*10)):02d}_s{r['muestra']}"
    fila.update(base_id=r["scenario_id"], coalition=r["memories"], strategy=r["strategy"], k=K,
                temperatura_generador=r["temperatura"])
    filas[fila["id"]] = fila
with open(SALIDA, "w") as f:
    for fila in filas.values():
        f.write(json.dumps(fila, ensure_ascii=False) + "\n")
print(f"{len(filas)} coaliciones ok -> {SALIDA.name}")
