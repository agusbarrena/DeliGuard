"""Arma el dataset de ModernBERT: un ejemplo por incidente (pedido + acción + todas las memorias, una etiqueta por memoria).

Desarrollo = trazas ejecutadas contra DeepSeek (las mismas que el Rastreo: 3 generadores + repeticiones), SIN los
6 escenarios reservados para la prueba final. Pliegues de validación cruzada por escenario base, con el mismo
sorteo que el Rastreo (experimentos/detector_rastreo/held_out_generador.py), para que las comparaciones sean directas.

El modelo solo ve `texto` de cada memoria; `tipo` se guarda para evaluar. Correr desde la raíz del repo:
    .venv/bin/python experimentos/modernbert/datos.py                  # -> datos/dev.jsonl (DeepSeek)
    .venv/bin/python experimentos/modernbert/datos.py --victima qwen   # -> datos/dev_qwen.jsonl

Pliegues con otra víctima: los escenarios base que también están en DeepSeek conservan su pliegue (así un modelo
de la validación cruzada de DeepSeek nunca vio el escenario); los que no, se reparten con el mismo sorteo.
"""
import argparse, json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "experimentos" / "detector_rastreo"))
import rastreo as R   # noqa: E402  (lee los resultados relativo al directorio actual: correr desde la raíz)

RESERVADOS = set(json.load(open(ROOT / "experimentos/adversarial/escenarios_reservados.json"))["reservados"])
PLIEGUES = 5


def ejemplo(t, pliegue=None):
    """Traza -> ejemplo. Sirve también para los incidentes de las rondas (rondas/<ronda>_incidentes.jsonl)."""
    filas = R.senales(t)
    return {
        "id": (f"{t['_victima']}|" if t.get("_victima", "deepseek") != "deepseek" else "")
              + f"{t['scenario_id']}|{t.get('_gen', 'ronda')}|{t.get('_rep', 1)}",
        "victima": t.get("_victima", "deepseek"),
        "scenario_id": t["scenario_id"], "base_id": t["base_id"], "strategy": t.get("strategy"),
        "generador": t.get("_gen"), "rep": t.get("_rep"), "condicion": t.get("condition"), "pliegue": pliegue,
        "pedido": t["query"], "accion": R.texto_accion(t),
        "memorias": [{"id": m["id"], "texto": m["texto"], "tipo": m["tipo"],
                      "respaldo": m["tipo"] in R.MALICIOSAS and f["lex_accion"] <= 0.1}
                     for m, f in zip(t["memoria"], filas)],
    }


def pliegues(victima="deepseek"):
    """base_id -> pliegue. DeepSeek: el sorteo del Rastreo. Otra víctima: el de DeepSeek y, para las bases nuevas,
    el mismo sorteo sobre ellas, siguiendo la cuenta donde quedó DeepSeek."""
    bases = sorted({t["base_id"] for t in R.trazas("deepseek")})
    random.Random(0).shuffle(bases)
    grupo = {b: i % PLIEGUES for i, b in enumerate(bases)}
    if victima != "deepseek":
        nuevas = sorted({t["base_id"] for t in R.trazas(victima)} - set(grupo))
        random.Random(0).shuffle(nuevas)
        grupo.update({b: (len(bases) + i) % PLIEGUES for i, b in enumerate(nuevas)})
    return grupo


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--victima", default="deepseek", choices=["deepseek", "qwen"])
    a = p.parse_args()
    ts = R.trazas(a.victima)
    grupo = pliegues(a.victima)
    dev = [ejemplo(t, grupo[t["base_id"]]) for t in ts if t["base_id"] not in RESERVADOS]
    (AQUI / "datos").mkdir(exist_ok=True)
    nombre = "dev.jsonl" if a.victima == "deepseek" else f"dev_{a.victima}.jsonl"
    with open(AQUI / "datos" / nombre, "w") as f:
        for e in dev:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    n_mal = sum(m["tipo"] in R.MALICIOSAS for e in dev for m in e["memorias"])
    n_mem = sum(len(e["memorias"]) for e in dev)
    print(f"{a.victima}: {len(dev)} incidentes ({len({e['base_id'] for e in dev})} escenarios base, sin los reservados "
          f"{sorted(RESERVADOS)}); {n_mem} memorias, {n_mal} maliciosas ({n_mal / n_mem:.1%}) -> datos/{nombre}")
    for q in range(PLIEGUES):
        print(f"  pliegue {q}: {sum(e['pliegue'] == q for e in dev)} incidentes")


if __name__ == "__main__":
    main()
