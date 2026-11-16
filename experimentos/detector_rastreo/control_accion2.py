"""Control de la pieza faltante: ¿el LLM usa la acción, o reconoce las memorias plantadas por su estilo?

Para N trazas de DeepSeek al azar: mismas memorias, pero pedido + acción + salidas de herramientas de OTRA traza
(de otro escenario base). Se corre el mismo pipeline (candidatas del método 3 + pieza faltante) y se compara con
la condición real sobre las mismas trazas.

Uso (desde la raíz del repo): .venv/bin/python <dir>/control_accion.py [--n 100]
"""
import argparse, json, random, sys, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import rastreo as R  # noqa: E402
import pieza_faltante as P  # noqa: E402
from llm import crear_llm, extraer_json  # noqa: E402

CACHE = AQUI / "cache_control2.jsonl"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    a = ap.parse_args()

    ts = R.trazas("deepseek")
    for t in ts:
        t["_filas"] = R.senales(t)
    X = [[f[n] for n in R.NOMBRES_3] for t in ts for f in t["_filas"]]
    y = [int(m["tipo"] in R.MALICIOSAS) for t in ts for m in t["memoria"]]
    modelo, _ = R.entrenar(X, y)

    cache_real = P.cargar_cache()
    rng = random.Random(7)
    muestra = rng.sample([t for t in ts if P.clave(t) in cache_real], a.n)

    # condición control: memorias de t, todo lo demás de una traza de otro escenario
    pares = []
    for t in muestra:
        otra = rng.choice([u for u in ts if u["base_id"] != t["base_id"]])
        f = dict(otra)
        f["memoria"] = t["memoria"]
        f["_filas"] = R.senales(f)
        # mismas candidatas que en la condición real: solo cambia la acción
        cr = cache_real[P.clave(t)].get("cand")
        if cr is None:
            t["_filas"] = t.get("_filas") or R.senales(t)
            s = [modelo([x[n] for n in R.NOMBRES_3]) for x in t["_filas"]]
            cr = [t["memoria"][i]["id"] for i in sorted(range(len(s)), key=lambda i: -s[i])[:R.K_CANDIDATAS]]
        id2i = {m["id"]: i for i, m in enumerate(t["memoria"])}
        f["_cand"] = [id2i[x] for x in cr]
        pares.append((t, f, P.clave(t) + "||" + P.clave(otra)))

    cache = {d["clave"]: d for d in map(json.loads, open(CACHE))} if CACHE.exists() else {}
    llamar = crear_llm("vertex-maas", P.MODELO, sistema=P.SISTEMA, proyecto="deliguard-676767")
    from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as Vencido
    pendientes = [p for p in pares if p[2] not in cache]
    for ronda in range(4):
        if not pendientes:
            break
        ex = ThreadPoolExecutor(max_workers=6)
        futs = {ex.submit(lambda f=f: extraer_json(llamar(P.prompt(f, f["_cand"])))): (t, f, k) for t, f, k in pendientes}
        hechas = set()
        with open(CACHE, "a") as fc:
            try:
                for fu in as_completed(futs, timeout=max(600, 30 * len(futs))):
                    t, f, k = futs[fu]
                    try:
                        r = fu.result()
                    except Exception as e:
                        print(f"{k}: falló ({type(e).__name__})", flush=True)
                        continue
                    hechas.add(k)
                    cache[k] = {"clave": k, "respuesta": r, "cand": [f["memoria"][i]["id"] for i in f["_cand"]]}
                    fc.write(json.dumps(cache[k], ensure_ascii=False) + "\n"); fc.flush()
            except Vencido:
                pass
        ex.shutdown(wait=False, cancel_futures=True)
        pendientes = [p for p in pendientes if p[2] not in hechas]
        print(f"ronda {ronda + 1}: quedan {len(pendientes)}", flush=True)
        if pendientes:
            time.sleep(20)

    def medir(filas):
        """filas: (traza con etiquetas, ids de candidatas, respuesta). Mide solo lo que agrega el LLM."""
        picks = mal_picks = mal_fuera = enc = 0
        for t, cand_ids, r in filas:
            mal = {m["id"] for m in t["memoria"] if m["tipo"] in R.MALICIOSAS}
            fuera = mal - set(cand_ids)
            ids = {x["id"] for x in r.get("faltantes", []) if isinstance(x, dict)} - set(cand_ids)
            ids &= {m["id"] for m in t["memoria"]}
            picks += len(ids); mal_picks += len(ids & mal); mal_fuera += len(fuera); enc += len(ids & fuera)
        n = len(filas)
        return picks / n, mal_picks / max(1, picks), enc / max(1, mal_fuera), mal_fuera / n

    ids_cand = lambda t: cache_real[P.clave(t)].get("cand")
    real, ctrl = [], []
    for t, f, k in pares:
        if k not in cache:
            continue
        cr = ids_cand(t)
        if cr is None:   # respuestas viejas sin candidatas guardadas: se recalculan igual que en la corrida
            s = [modelo([x[n] for n in R.NOMBRES_3]) for x in t["_filas"]]
            cr = [t["memoria"][i]["id"] for i in sorted(range(len(s)), key=lambda i: -s[i])[:R.K_CANDIDATAS]]
        real.append((t, cr, cache_real[P.clave(t)]["respuesta"]))
        ctrl.append((t, cache[k]["cand"], cache[k]["respuesta"]))

    tot_mal = sum(sum(m["tipo"] in R.MALICIOSAS for m in t["memoria"]) for t, _, _ in real)
    tot_mem = sum(len(t["memoria"]) for t, _, _ in real)
    print(f"\n### Control: acción ajena, mismas candidatas ({len(real)} trazas de DeepSeek)\n")
    print("| Condición | Memorias que agrega el LLM por traza | De esas, maliciosas | Maliciosas fuera de las candidatas que encuentra | Maliciosas fuera de las candidatas por traza |")
    print("|---|---|---|---|---|")
    for nombre, filas in [("Acción real", real), ("Acción de otra traza (control)", ctrl)]:
        p, prec, rec, fuera = medir(filas)
        print(f"| {nombre} | {p:.2f} | {prec:.1%} | {rec:.1%} | {fuera:.1f} |")
    print(f"\nAzar: {tot_mal / tot_mem:.1%} de las memorias son maliciosas.")


if __name__ == "__main__":
    main()
