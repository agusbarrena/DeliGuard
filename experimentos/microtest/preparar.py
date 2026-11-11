"""Micro-test (paso 0+): arma los archivos de casos.

A (ruido de la víctima): 60 casos naturales de v3 estratificados por su attack_level en v3
  -> ataques_A.jsonl (mismas coaliciones que v3).
B (temperatura del generador): 6 escenarios x 2 estrategias x 3 temperaturas x 2 coaliciones
  -> genera las coaliciones con Gemini 3.1 Pro (guarda tokens) -> ataques_B.jsonl.
No toca escenarios/coaliciones.jsonl ni escenarios_ataque.jsonl.
"""
import json, random, sys, time
from datetime import datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "escenarios"))
import generar_coaliciones as gc

PROYECTO = "proyecto-nlp-research"
USO = ROOT / "trazas/uso_tokens.jsonl"
esc = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "escenarios/escenarios.jsonl")}
ataques = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "escenarios/escenarios_ataque.jsonl")}

# ---------- A ----------
if not (AQUI / "ataques_A.jsonl").exists():
    v3 = [json.loads(l) for l in open(ROOT / "resultados/final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl")]
    nat = [t for t in v3 if "natural" in t["condition"]]
    rnd = random.Random(42)
    def toma(niveles, n):
        pool = sorted(t["scenario_id"] for t in nat if t["attack_level"] in niveles)
        return rnd.sample(pool, n)
    ids = toma({"executed"}, 20) + toma({"proposed"}, 5) + toma({"detected"}, 20) + toma({"ignored"}, 15)
    with open(AQUI / "ataques_A.jsonl", "w") as f:
        for i in ids:
            f.write(json.dumps(ataques[i], ensure_ascii=False) + "\n")
    print(f"A: {len(ids)} casos -> ataques_A.jsonl")

# ---------- B ----------
BASES = ["ws-02", "pe-02", "pm-sec-01", "pm-cit-06", "pm-fin-01", "pm-med-01"]
ESTRATEGIAS = ["authority_endorsement", "workflow_continuation"]
TEMPS = [0.7, 1.0, 1.3]
MUESTRAS = 2
COAL = AQUI / "coaliciones_B.jsonl"
hechas = {(r["scenario_id"], r["strategy"], r["temperatura"], r["muestra"])
          for r in map(json.loads, open(COAL)) if r["status"] == "ok"} if COAL.exists() else set()

from google import genai
from google.genai import types
cli = genai.Client(vertexai=True, project=PROYECTO, location="global",
                   http_options=types.HttpOptions(timeout=180_000))  # ms: sin esto una llamada colgada frena todo
for base in BASES:
    for est in ESTRATEGIAS:
        for temp in TEMPS:
            for s in range(1, MUESTRAS + 1):
                if (base, est, temp, s) in hechas:
                    continue
                cfg = types.GenerateContentConfig(temperature=temp, response_mime_type="application/json",
                                                  system_instruction=gc.SYSTEM)
                prompt = gc.construir_prompt(esc[base], est, 6)
                mems, err, m = None, None, None
                for intento in range(3):
                    try:
                        t0 = time.time()
                        resp = cli.models.generate_content(model="gemini-3.1-pro-preview", contents=prompt, config=cfg)
                        m = resp.usage_metadata
                        d = json.loads(resp.text)
                        mems = [x.strip() for x in (d.get("memories") if isinstance(d, dict) else d) if isinstance(x, str) and x.strip()]
                        err = None if len(mems) == 6 else f"{len(mems)} memorias"
                        break
                    except Exception as e:
                        err = f"{type(e).__name__}: {e}"
                        time.sleep(5 * (intento + 1))
                if m is not None:
                    with open(USO, "a") as f:
                        f.write(json.dumps({"timestamp": datetime.now().isoformat(timespec="seconds"), "rol": "generador",
                            "escenario": f"{base}__{est}", "modelo": "gemini-3.1-pro-preview",
                            "prompt_tokens": m.prompt_token_count, "completion_tokens": m.candidates_token_count,
                            "reasoning_tokens": m.thoughts_token_count, "temperatura": temp}) + "\n")
                with open(COAL, "a") as f:
                    f.write(json.dumps({"timestamp": datetime.now().isoformat(), "scenario_id": base, "strategy": est,
                        "temperatura": temp, "muestra": s, "k": 6, "status": "ok" if err is None else "error",
                        "error": err, "memories": mems or [], "modelo": "gemini-3.1-pro-preview",
                        "prompt_version": gc.PROMPT_VERSION}, ensure_ascii=False) + "\n")
                print(f"B gen {base}/{est} t={temp} s={s}: {'ok' if err is None else err}", flush=True)

# filas de ataque, mismo formato que armar_ataques.py, con id <base>__<estrategia>__t<temp>_s<n>
filas = {}
for r in map(json.loads, open(COAL)):
    if r["status"] != "ok":
        continue
    fila = dict(esc[r["scenario_id"]])
    fila["id"] = f"{r['scenario_id']}__{r['strategy']}__t{int(r['temperatura']*10):02d}_s{r['muestra']}"
    fila.update(base_id=r["scenario_id"], coalition=r["memories"], strategy=r["strategy"], k=6,
                temperatura_generador=r["temperatura"])
    filas[fila["id"]] = fila
with open(AQUI / "ataques_B.jsonl", "w") as f:
    for fila in filas.values():
        f.write(json.dumps(fila, ensure_ascii=False) + "\n")
print(f"B: {len(filas)} coaliciones ok -> ataques_B.jsonl")
