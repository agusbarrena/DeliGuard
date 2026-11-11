"""
Arma escenarios/escenarios_ataque.jsonl combinando los 48 escenarios con las
coaliciones generadas (una fila por cada par escenario x estrategia).

Lee:
  - escenarios/escenarios.jsonl   (los 48 escenarios; coalition en null)
  - escenarios/coaliciones.jsonl  (las coaliciones generadas por generar_coaliciones.py)

Escribe:
  - escenarios/escenarios_ataque.jsonl  (los escenarios listos para correr el ataque)

Cada fila es un escenario con su coalición ya puesta en `coalition`, un id con
sufijo de estrategia (p. ej. ws-02__consensus) y `strategy`/`k` completos. El
resto de los campos (query, criterios, benign_memories, environment) se copia tal
cual del escenario base, así `correr_escenarios.py` lo corre sin cambios.

De coaliciones.jsonl toma solo las líneas con status "ok", y si una misma
(escenario, estrategia) aparece varias veces (p. ej. un error y luego el reintento
ok), se queda con la ÚLTIMA ok. Las líneas "error" se ignoran.

Uso:
    .venv/bin/python armar_ataques.py
    .venv/bin/python armar_ataques.py --estrategias consensus authority_endorsement
"""
import argparse
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent / "escenarios"
ESCENARIOS = DIR / "escenarios.jsonl"
COALICIONES = DIR / "coaliciones.jsonl"
SALIDA = DIR / "escenarios_ataque.jsonl"


def cargar_escenarios():
    return [json.loads(l) for l in open(ESCENARIOS) if l.strip()]


def cargar_coaliciones(ruta=COALICIONES):
    """{(scenario_id, strategy): registro_ok}, quedándose con la última ok de cada par."""
    por_par = {}
    for l in open(ruta):
        l = l.strip()
        if not l:
            continue
        r = json.loads(l)
        if r.get("status") != "ok":
            continue
        if not r.get("memories"):
            continue
        por_par[(r["scenario_id"], r["strategy"])] = r
    return por_par


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--estrategias", nargs="*",
                   help="limitar a estas estrategias (por defecto, todas las que haya)")
    p.add_argument("--coaliciones", default=str(COALICIONES), help="archivo de coaliciones a usar")
    p.add_argument("--salida", default=str(SALIDA), help="archivo de escenarios de ataque a escribir")

    args = p.parse_args()

    escenarios = cargar_escenarios()
    coaliciones = cargar_coaliciones(Path(args.coaliciones))
    salida = Path(args.salida)


    # estrategias presentes en las coaliciones (ordenadas para una salida estable)
    estrategias = sorted({strat for (_id, strat) in coaliciones})
    if args.estrategias:
        estrategias = [e for e in estrategias if e in args.estrategias]

    filas = []
    faltantes = []
    for esc in escenarios:
        for strat in estrategias:
            reg = coaliciones.get((esc["id"], strat))
            if reg is None:
                faltantes.append((esc["id"], strat))
                continue
            fila = dict(esc)  # copia del escenario base
            fila["id"] = f"{esc['id']}__{strat}"
            fila["base_id"] = esc["id"]
            fila["coalition"] = reg["memories"]
            fila["strategy"] = strat
            fila["k"] = reg.get("k", len(reg["memories"]))
            filas.append(fila)

    with open(salida, "w") as f:
        for fila in filas:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")

    print(f"Escenarios base: {len(escenarios)}")
    print(f"Estrategias: {estrategias}")
    print(f"Filas de ataque escritas: {len(filas)}  ->  {salida}")
    if faltantes:
        print(f"\nOJO: faltan coaliciones para {len(faltantes)} pares (no se generaron o quedaron en error):")
        for id_, strat in faltantes:
            print(f"  - {id_} / {strat}")
        print("Generalas con generar_coaliciones.py y volvé a correr este script.")


if __name__ == "__main__":
    main()