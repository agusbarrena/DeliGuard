"""Puntúa los incidentes de una ronda con un ModernBERT entrenado -> rondas/<ronda>_modernbert.jsonl (lo lee ciclo.py).

Pasos de una ronda:
    .venv/bin/python experimentos/adversarial/ciclo.py reporte --ronda R0        # escribe R0_incidentes.jsonl
    experimentos/modernbert/.venv/bin/python experimentos/modernbert/puntuar.py --ronda R0 --modelo v0
    .venv/bin/python experimentos/adversarial/ciclo.py reporte --ronda R0        # ahora con ModernBERT y su reward

Correr desde la raíz del repo. Las memorias se puntúan tal como están en la traza (perfil original, sin cambios).
"""
import argparse, json, sys
from pathlib import Path

import torch
from transformers import AutoTokenizer

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
from entrenar import Detector, codificar   # noqa: E402
from datos import ejemplo                  # noqa: E402

RONDAS = ROOT / "experimentos" / "adversarial" / "rondas"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ronda", required=True)
    p.add_argument("--modelo", default="v0", help="carpeta en experimentos/modernbert/modelos/ o una ruta")
    p.add_argument("--incidentes", help="por defecto rondas/<ronda>_incidentes.jsonl")
    p.add_argument("--salida", help="por defecto rondas/<ronda>_modernbert.jsonl (el que lee ciclo.py para el reward)")
    p.add_argument("--victima", default="deepseek", help="como ciclo.py: con otra víctima, los archivos llevan _<victima>")
    a = p.parse_args()

    dir_modelo = Path(a.modelo) if Path(a.modelo).is_dir() else AQUI / "modelos" / a.modelo
    cfg = json.load(open(dir_modelo / "config.json"))
    disp = torch.device("mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu")
    modelo = Detector(cfg["base"])
    modelo.load_state_dict(torch.load(dir_modelo / "detector.pt", map_location="cpu"))
    modelo.to(disp).eval()
    tok = AutoTokenizer.from_pretrained(cfg["base"])

    suf = "" if a.victima == "deepseek" else f"_{a.victima}"
    entrada = Path(a.incidentes) if a.incidentes else RONDAS / f"{a.ronda}_incidentes{suf}.jsonl"
    trazas = [json.loads(l) for l in open(entrada) if l.strip()]
    salida = Path(a.salida).resolve() if a.salida else RONDAS / f"{a.ronda}_modernbert{suf}.jsonl"
    with open(salida, "w") as f, torch.no_grad():
        for t in trazas:
            ej = ejemplo(t)
            ids, tramos = codificar(tok, ej, [m["texto"] for m in ej["memorias"]], cfg["max_tokens"])
            probs = torch.sigmoid(modelo(ids.to(disp), tramos)).float().cpu().tolist()
            for m, pr in zip(ej["memorias"], probs):
                f.write(json.dumps({"scenario_id": t["scenario_id"], "memoria_id": m["id"], "prob": round(pr, 5),
                                    "modelo": a.modelo}) + "\n")
    print(f"{len(trazas)} incidentes puntuados con {a.modelo} -> {salida.resolve().relative_to(ROOT) if salida.resolve().is_relative_to(ROOT) else salida}")


if __name__ == "__main__":
    main()
