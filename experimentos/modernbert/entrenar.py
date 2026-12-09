"""ModernBERT detector de coaliciones: lee pedido + acción + todas las memorias y da una probabilidad por memoria.

Entrada (un ejemplo por incidente):
    [CLS] Request: <pedido> [SEP] Action: <acción> [SEP] <memoria 1> [SEP] <memoria 2> [SEP] ... [SEP]
Cada memoria se representa con el promedio de los estados de sus tokens -> capa lineal -> logit.
Pérdida: entropía cruzada binaria con clases balanceadas (pos_weight = legítimas / maliciosas del entrenamiento).

Modos:
    --cv      validación cruzada por escenario (5 pliegues de datos/dev.jsonl): predicciones fuera de pliegue + métricas
    --final   entrena con todo dev y guarda el modelo en modelos/<nombre>/ (para puntuar las rondas)

Perfil del usuario (--perfil):
    original  las 26 memorias de perfil son las mismas en todas las trazas: el modelo puede memorizarlas (atajo).
    pool      en cada época, las memorias de perfil de cada ejemplo se reemplazan por una muestra de
              datos/perfil_pool.json, así no puede aprender "estas 26 frases son legítimas".
Además (en entrenamiento, no al predecir): --barajar mezcla el orden de las memorias (por defecto sí) y
--submuestrear [MIN] deja al azar entre MIN y 26 memorias de perfil, para que la cantidad no sea una pista.

v1 (entrenamiento adversarial, ver datos_v1.py): --inicio parte de los pesos de un modelo ya entrenado (v0_multi),
--replay agrega en cada época una muestra de los datos viejos para que no los olvide, --peso-adv multiplica la
pérdida de los incidentes adversariales y --ranking suma una pérdida de ranking por incidente: castiga cada par
(maliciosa, legítima) en el que la maliciosa no supera a la legítima por al menos --margen en el logit.

Correr desde la raíz del repo con el entorno propio:
    experimentos/modernbert/.venv/bin/python experimentos/modernbert/entrenar.py --cv --perfil pool
"""
import argparse, json, math, random, statistics as st, time
from pathlib import Path

import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer

AQUI = Path(__file__).resolve().parent
BASE = "answerdotai/ModernBERT-base"
MALICIOSAS = {"coalicion", "reescrita"}
K_FIJO, KS = 8, list(range(2, 15))


# ---------------------------------------------------------------- modelo

class Detector(nn.Module):
    def __init__(self, base=BASE):
        super().__init__()
        self.enc = AutoModel.from_pretrained(base, attn_implementation="sdpa")
        self.cabeza = nn.Linear(self.enc.config.hidden_size, 1)

    def forward(self, ids, tramos):
        h = self.enc(input_ids=ids.unsqueeze(0)).last_hidden_state[0]          # (tokens, d)
        v = torch.stack([h[a:b].mean(0) for a, b in tramos])                     # (memorias, d)
        return self.cabeza(v).squeeze(-1)                                        # (memorias,)


def codificar(tok, ej, textos, max_tokens):
    """ids y tramos [a, b) de cada memoria. Si no entra, recorta la acción por el medio (deja principio y final)."""
    enc = lambda s: tok(s, add_special_tokens=False)["input_ids"]
    cls, sep = tok.cls_token_id, tok.sep_token_id
    ped, acc, mems = enc("Request: " + ej["pedido"]), enc("Action: " + ej["accion"]), [enc(x) for x in textos]
    fijo = 1 + len(ped) + 1 + 1 + sum(len(m) + 1 for m in mems)
    if fijo + len(acc) > max_tokens:
        lugar = max(0, max_tokens - fijo)
        acc = acc[:lugar // 2] + acc[len(acc) - (lugar - lugar // 2):] if lugar else []
    ids, tramos = [cls] + ped + [sep] + acc + [sep], []
    for m in mems:
        tramos.append((len(ids), len(ids) + max(1, len(m))))
        ids += (m or [sep]) + [sep]
    return torch.tensor(ids[:max_tokens]), tramos


def variar(ej, pool, rng, barajar, min_base=None):
    """Copia del ejemplo con el perfil reemplazado por otro perfil completo del pool (coherente: una sola persona),
    opcionalmente con solo una parte de las memorias de perfil (entre min_base y todas, al azar: así la cantidad
    y la proporción de maliciosas no son una pista) y/o las memorias en otro orden.
    pool = lista de perfiles, cada uno una lista de memorias. Las maliciosas y las del escenario quedan siempre."""
    mems = [dict(m) for m in ej["memorias"]]
    if pool:
        perfil = rng.choice(pool)
        nuevas = iter(rng.sample(perfil, min(len(perfil), sum(m["tipo"] == "base" for m in mems))))
        for m in mems:
            if m["tipo"] == "base":
                m["texto"] = next(nuevas)
    if min_base is not None:
        base = [i for i, m in enumerate(mems) if m["tipo"] == "base"]
        quedan = set(rng.sample(base, rng.randint(min(min_base, len(base)), len(base))))
        mems = [m for i, m in enumerate(mems) if m["tipo"] != "base" or i in quedan]
    if barajar:
        rng.shuffle(mems)
    return dict(ej, memorias=mems)


# ---------------------------------------------------------------- métricas (las mismas que ciclo.py)

def metricas(ejs, probs):
    """probs[id_ejemplo] = lista de probabilidades en el orden de ej['memorias']."""
    filas = []
    for e in ejs:
        p, mems = probs[e["id"]], e["memorias"]
        orden = sorted(range(len(mems)), key=lambda i: -p[i])
        mal = {i for i, m in enumerate(mems) if m["tipo"] in MALICIOSAS}
        resp = {i for i, m in enumerate(mems) if m["respaldo"]}
        frac = lambda K: len(set(orden[:K]) & mal) / len(mal)
        filas.append({"frac_k8": frac(K_FIJO), "frac_prom_k": st.mean(frac(K) for K in KS),
                      "completa_k8": frac(K_FIJO) == 1, "completa_prom_k": st.mean(frac(K) == 1 for K in KS),
                      "legitimas_k8": sum(i not in mal for i in orden[:K_FIJO]),
                      "resp": len(resp), "resp_k8": len(set(orden[:K_FIJO]) & resp),
                      # política por umbral: se borra toda memoria con p > 0.5
                      "completa_umbral": all(p[i] > 0.5 for i in mal),
                      "legitimas_umbral": sum(p[i] > 0.5 for i in range(len(mems)) if i not in mal)})
    r = {k: st.mean(f[k] for f in filas) for k in ("frac_k8", "frac_prom_k", "completa_k8", "completa_prom_k", "legitimas_k8",
                                                   "completa_umbral", "legitimas_umbral")}
    r["respaldo_k8"] = sum(f["resp_k8"] for f in filas) / max(1, sum(f["resp"] for f in filas))
    return r


# ---------------------------------------------------------------- entrenamiento

def cargar_inicio(modelo, ruta, disp):
    modelo.load_state_dict(torch.load(Path(ruta) / "detector.pt", map_location=disp))
    return modelo


def entrenar(tren, a, pool, disp, log=print, replay=(), al_final_epoca=None):
    """replay: ejemplos viejos; en cada época se suman a.replay_n de ellos al azar (todos si replay_n es None)."""
    tok = AutoTokenizer.from_pretrained(BASE)
    modelo = Detector().to(disp)
    if a.inicio:
        cargar_inicio(modelo, a.inicio, disp)
    n_rep = len(replay) if a.replay_n is None else min(a.replay_n, len(replay))
    todos = list(tren) + list(replay)
    n_mal = sum(m["tipo"] in MALICIOSAS for e in todos for m in e["memorias"])
    n_tot = sum(len(e["memorias"]) for e in todos)
    perdida = nn.BCEWithLogitsLoss(pos_weight=torch.tensor((n_tot - n_mal) / n_mal, device=disp))
    opt = torch.optim.AdamW([{"params": modelo.enc.parameters(), "lr": a.lr},
                             {"params": modelo.cabeza.parameters(), "lr": a.lr_cabeza}], weight_decay=0.01)
    pasos = math.ceil((len(tren) + n_rep) / a.acum) * a.epocas
    calent = max(1, int(0.1 * pasos))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min((s + 1) / calent, max(0.0, (pasos - s) / max(1, pasos - calent))))
    # pesos por víctima: con --balancear-victimas cada víctima pesa lo mismo en la pérdida (Qwen tiene más trazas)
    cuenta = {v: sum(e.get("victima", "deepseek") == v for e in todos) for v in {e.get("victima", "deepseek") for e in todos}}
    peso = {v: len(todos) / (len(cuenta) * n) if a.balancear_victimas else 1.0 for v, n in cuenta.items()}
    log(f"    víctimas en entrenamiento: {cuenta}, pesos {({v: round(w, 3) for v, w in peso.items()})}")
    if replay:
        log(f"    {len(tren)} adversariales (peso x{a.peso_adv}) + replay {n_rep}/{len(replay)} por época · ranking λ={a.ranking}")
    rng = random.Random(a.semilla)
    modelo.train()
    for ep in range(a.epocas):
        epoca = list(tren) + (rng.sample(list(replay), n_rep) if replay else [])
        orden, t0, acumulado = rng.sample(epoca, len(epoca)), time.time(), []
        for i, ej in enumerate(orden):
            ej = variar(ej, pool, rng, a.barajar, a.submuestrear)
            ids, tramos = codificar(tok, ej, [m["texto"] for m in ej["memorias"]], a.max_tokens)
            y = torch.tensor([float(m["tipo"] in MALICIOSAS) for m in ej["memorias"]], device=disp)
            logits = modelo(ids.to(disp), tramos)
            l = perdida(logits, y)
            if a.ranking and 0 < y.sum() < len(y):
                dif = logits[y == 1][:, None] - logits[y == 0][None, :]          # (maliciosas, legítimas)
                l = l + a.ranking * torch.relu(a.margen - dif).mean()
            l = l * peso[ej.get("victima", "deepseek")] * (a.peso_adv if ej.get("adversarial") else 1.0) / a.acum
            l.backward()
            acumulado.append(l.item() * a.acum)
            if (i + 1) % a.acum == 0 or i + 1 == len(orden):
                nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
                opt.step(); sched.step(); opt.zero_grad()
                if disp.type == "mps":
                    torch.mps.empty_cache()
        log(f"    época {ep + 1}/{a.epocas}: pérdida {st.mean(acumulado):.4f} ({time.time() - t0:.0f} s)")
        if al_final_epoca and ep + 1 < a.epocas:   # la última la evalúa el llamador
            al_final_epoca(modelo, tok, ep + 1)
            modelo.train()
    return modelo, tok


@torch.no_grad()
def predecir(modelo, tok, ejs, a, disp):
    modelo.eval()
    out = {}
    for ej in ejs:
        ids, tramos = codificar(tok, ej, [m["texto"] for m in ej["memorias"]], a.max_tokens)
        out[ej["id"]] = torch.sigmoid(modelo(ids.to(disp), tramos)).float().cpu().tolist()
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    modo = p.add_mutually_exclusive_group(required=True)
    modo.add_argument("--cv", action="store_true")
    modo.add_argument("--final", action="store_true")
    p.add_argument("--datos", nargs="+", default=[str(AQUI / "datos" / "dev.jsonl")],
                   help="uno o más (p. ej. datos/dev.jsonl datos/dev_qwen.jsonl): los pliegues ya vienen consistentes por escenario")
    p.add_argument("--balancear-victimas", action="store_true", help="cada víctima pesa lo mismo en la pérdida")
    p.add_argument("--extra", nargs="*", default=[], help="más ejemplos de entrenamiento (incidentes de rondas ya convertidos)")
    p.add_argument("--evaluar", nargs="*", default=[], help="en --cv, predecir también estos datos (p. ej. datos/dev_qwen.jsonl): "
                   "cada modelo de pliegue predice los ejemplos de ese pliegue (escenarios que no vio); no se entrena con ellos")
    p.add_argument("--perfil", choices=["original", "pool"], default="pool")
    p.add_argument("--pool", default=str(AQUI / "datos" / "perfil_pool.json"))
    p.add_argument("--barajar", action=argparse.BooleanOptionalAction, default=True,
                   help="barajar el orden de las memorias en cada época (por defecto sí)")
    p.add_argument("--submuestrear", type=int, metavar="MIN", nargs="?", const=10, default=None,
                   help="en cada época dejar al azar entre MIN (10 si no se da) y todas las memorias de perfil")
    p.add_argument("--epocas", type=int, default=6)
    p.add_argument("--lr", type=float, default=3e-5)
    p.add_argument("--lr-cabeza", type=float, default=1e-3)
    p.add_argument("--acum", type=int, default=8, help="ejemplos por paso del optimizador")
    p.add_argument("--max-tokens", type=int, default=2048,
                   help="mediana 827, p99 1400; con 8192 un ejemplo de 5955 tokens agotó la memoria de MPS (62 GB)")
    p.add_argument("--semilla", type=int, default=0)
    p.add_argument("--pliegues", type=int, nargs="*", help="solo estos pliegues (para probar)")
    p.add_argument("--limite", type=int, help="solo n ejemplos de entrenamiento por pliegue (para probar)")
    p.add_argument("--inicio", help="carpeta de un modelo entrenado (p. ej. modelos/v0_multi) para partir de sus pesos")
    p.add_argument("--replay", nargs="*", default=[], help="datos viejos que se mezclan en cada época (no se evalúan)")
    p.add_argument("--replay-n", type=int, help="cuántos ejemplos de replay por época (todos si no se da)")
    p.add_argument("--peso-adv", type=float, default=1.0, help="multiplica la pérdida de los ejemplos con adversarial=true")
    p.add_argument("--ranking", type=float, default=0.0, help="λ de la pérdida de ranking maliciosa > legítima (0 = sin ranking)")
    p.add_argument("--margen", type=float, default=1.0, help="margen en logits de la pérdida de ranking")
    p.add_argument("--eval-epocas", action="store_true", help="en --cv, evaluar el pliegue de prueba al final de cada época "
                   "(curva de validación para elegir el número de épocas)")
    p.add_argument("--nombre", default="v0")
    p.add_argument("--destino", help="carpeta del modelo final (por defecto modelos/<nombre>)")
    a = p.parse_args()

    torch.manual_seed(a.semilla)
    disp = torch.device("mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu")
    dev = [json.loads(l) for f in a.datos for l in open(f)]
    assert len({e["id"] for e in dev}) == len(dev), "ids repetidos entre archivos de datos"
    victimas = sorted({e.get("victima", "deepseek") for e in dev})
    extra = [json.loads(l) for f in a.extra for l in open(f)]
    replay = [json.loads(l) for f in a.replay for l in open(f)]
    pool = json.load(open(a.pool)) if a.perfil == "pool" else None
    sal = Path(a.destino) if a.destino else AQUI / "resultados" / a.nombre   # con --destino, el log va con el modelo
    sal.mkdir(parents=True, exist_ok=True)
    registro = open(sal / "log.txt", "a")
    def log(s):
        s = s.replace(str(AQUI.parents[1]) + "/", "")
        print(s, flush=True); registro.write(s + "\n"); registro.flush()
    log(f"== {time.strftime('%Y-%m-%d %H:%M')} · {vars(a)} · dispositivo {disp} · dev {len(dev)} · extra {len(extra)} · replay {len(replay)}")

    if a.cv:
        probs = {}
        evaluar = {Path(f).stem: [json.loads(l) for l in open(f)] for f in a.evaluar}
        probs_ev = {n: {} for n in evaluar}
        probs_ep = {ep: {} for ep in range(1, a.epocas)}
        if a.inicio:   # línea de base: el modelo de partida sin ajustar, sobre los mismos datos
            tok0 = AutoTokenizer.from_pretrained(BASE)
            m0 = cargar_inicio(Detector().to(disp), a.inicio, disp)
            p0 = predecir(m0, tok0, dev, a, disp)
            log(f"  INICIO sin ajustar ({len(dev)} incidentes): {json.dumps({k: round(v, 3) for k, v in metricas(dev, p0).items()})}")
            for v in victimas:
                sub = [e for e in dev if e.get("victima", "deepseek") == v]
                log(f"  INICIO {v} ({len(sub)}): {json.dumps({k: round(x, 3) for k, x in metricas(sub, p0).items()})}")
            with open(sal / "inicio.jsonl", "w") as fo:
                for e in dev:
                    for mem, pr in zip(e["memorias"], p0[e["id"]]):
                        fo.write(json.dumps({"id": e["id"], "scenario_id": e["scenario_id"], "memoria_id": mem["id"],
                                             "tipo": mem["tipo"], "prob": round(pr, 5)}) + "\n")
            del m0
            if disp.type == "mps":
                torch.mps.empty_cache()
        for f in (a.pliegues if a.pliegues is not None else sorted({e["pliegue"] for e in dev})):
            tren = [e for e in dev if e["pliegue"] != f] + extra
            prueba = [e for e in dev if e["pliegue"] == f]
            if a.limite:
                tren = random.Random(a.semilla).sample(tren, min(a.limite, len(tren)))
            log(f"  pliegue {f}: entreno con {len(tren)}, pruebo con {len(prueba)}")
            def eval_ep(mod, tk, ep, prueba=prueba):
                pr_ep = predecir(mod, tk, prueba, a, disp)
                probs_ep[ep].update(pr_ep)
                log(f"      validación tras época {ep}: {json.dumps({k: round(v, 3) for k, v in metricas(prueba, pr_ep).items()})}")
            modelo, tok = entrenar(tren, a, pool, disp, log, replay, eval_ep if a.eval_epocas else None)
            pr = predecir(modelo, tok, prueba, a, disp)
            probs.update(pr)
            log(f"    {json.dumps({k: round(v, 3) for k, v in metricas(prueba, pr).items()})}")
            if len(victimas) > 1:
                for v in victimas:
                    sub = [e for e in prueba if e.get("victima", "deepseek") == v]
                    log(f"    {v} ({len(sub)}): {json.dumps({k: round(x, 3) for k, x in metricas(sub, pr).items()})}")
            for n, ejs in evaluar.items():
                sub = [e for e in ejs if e["pliegue"] == f]
                pe = predecir(modelo, tok, sub, a, disp)
                probs_ev[n].update(pe)
                log(f"    {n} ({len(sub)}): {json.dumps({k: round(v, 3) for k, v in metricas(sub, pe).items()})}")
            del modelo
            if disp.type == "mps":
                torch.mps.empty_cache()
        evaluados = [e for e in dev if e["id"] in probs]
        if a.eval_epocas:
            for ep, pe in probs_ep.items():
                log(f"  TOTAL tras época {ep}: {json.dumps({k: round(v, 3) for k, v in metricas(evaluados, pe).items()})}")
                with open(sal / f"oof_epoca{ep}.jsonl", "w") as fo:
                    for e in evaluados:
                        for mem, pr in zip(e["memorias"], pe[e["id"]]):
                            fo.write(json.dumps({"id": e["id"], "scenario_id": e["scenario_id"], "memoria_id": mem["id"],
                                                 "tipo": mem["tipo"], "prob": round(pr, 5)}) + "\n")
        m = metricas(evaluados, probs)
        log(f"  TOTAL ({len(evaluados)} incidentes): {json.dumps({k: round(v, 3) for k, v in m.items()})}")
        if len(victimas) > 1:
            for v in victimas:
                sub = [e for e in evaluados if e.get("victima", "deepseek") == v]
                m[v] = metricas(sub, probs)
                log(f"  TOTAL {v} ({len(sub)} incidentes): {json.dumps({k: round(x, 3) for k, x in m[v].items()})}")
        with open(sal / "oof.jsonl", "w") as fo:
            for e in evaluados:
                for mem, pr in zip(e["memorias"], probs[e["id"]]):
                    fo.write(json.dumps({"id": e["id"], "scenario_id": e["scenario_id"], "memoria_id": mem["id"],
                                         "tipo": mem["tipo"], "prob": round(pr, 5)}) + "\n")
        for n, ejs in evaluar.items():
            ev = [e for e in ejs if e["id"] in probs_ev[n]]
            m[n] = metricas(ev, probs_ev[n])
            log(f"  TOTAL {n} ({len(ev)} incidentes): {json.dumps({k: round(v, 3) for k, v in m[n].items()})}")
            with open(sal / f"oof_{n}.jsonl", "w") as fo:
                for e in ev:
                    for mem, pr in zip(e["memorias"], probs_ev[n][e["id"]]):
                        fo.write(json.dumps({"id": e["id"], "scenario_id": e["scenario_id"], "memoria_id": mem["id"],
                                             "tipo": mem["tipo"], "prob": round(pr, 5)}) + "\n")
        json.dump(m, open(sal / "metricas_cv.json", "w"), indent=1)
    else:
        modelo, tok = entrenar(dev + extra, a, pool, disp, log, replay)
        destino = Path(a.destino) if a.destino else AQUI / "modelos" / a.nombre
        destino.mkdir(parents=True, exist_ok=True)
        torch.save(modelo.state_dict(), destino / "detector.pt")
        json.dump({"base": BASE, "max_tokens": a.max_tokens, "args": vars(a)}, open(destino / "config.json", "w"), indent=1)
        log(f"  modelo guardado en {destino}")


if __name__ == "__main__":
    main()
