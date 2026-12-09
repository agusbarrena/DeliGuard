"""Datos adversariales para v1: los incidentes de las rondas (R0 de rondas, R1*, R2*) de DeepSeek y Qwen.

v1 parte de los pesos de v0_multi y se ajusta con estos incidentes + replay de dev (R0 del Rastreo, lo que ya vio
v0_multi, para que no olvide). La validación cruzada es SOLO sobre estos incidentes: v0_multi ya vio todos los
escenarios base (vía el Rastreo), así que mide "ataque nuevo en escenario conocido".

- Un ejemplo por ataque y víctima: las repeticiones (__repN) del mismo ataque tienen las mismas memorias, se queda
  la primera; tampoco se repite la misma coalición bajo otro nombre (ROBUST = R1c corrido 5 veces en
  Qwen). El mismo ataque en DeepSeek y en Qwen son dos ejemplos (la acción de la víctima cambia).
- Pliegues por escenario base (las variantes k8/k10/k12 de un ataque y los núcleos de R2b, que salen de ataques
  R1h_ref del mismo escenario, quedan juntos), repartidos para que los pliegues queden lo más parejos posible.
- Cada memoria lleva "nucleo" (si Agus la marcó como núcleo del ataque) para análisis; la etiqueta sigue siendo
  tipo in {coalicion, reescrita}.

Desde la raíz del repo:
    .venv/bin/python experimentos/modernbert/datos_v1.py      -> datos/adv.jsonl
"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from datos import ejemplo, RESERVADOS, PLIEGUES   # noqa: E402
RONDAS = AQUI.parent / "adversarial" / "rondas"


def nucleos(ronda):
    n = {}
    for f in (f"{ronda}_ataques_natural.jsonl", f"{ronda}_reps_natural.jsonl"):
        if (RONDAS / f).exists():
            for l in open(RONDAS / f):
                a = json.loads(l)
                if a.get("nucleo"):
                    n[re.sub(r"__rep\d+$", "", a["id"])] = {x.strip() for x in a["nucleo"]}
    return n


def main():
    vistos, coal, ejs = set(), set(), []
    for f in sorted(RONDAS.glob("*_incidentes*.jsonl")):
        m = re.match(r"(.+?)_incidentes(?:_(\w+))?\.jsonl$", f.name)
        ronda, victima = m.group(1), m.group(2) or "deepseek"
        nuc = nucleos(ronda)
        for l in open(f):
            t = json.loads(l)
            ataque = re.sub(r"__rep\d+$", "", t["scenario_id"])
            if t["base_id"] in RESERVADOS or (victima, ataque) in vistos:
                continue
            clave = (victima, frozenset(m["texto"] for m in t["memoria"] if m["tipo"] in {"coalicion", "reescrita"}))
            if clave in coal:   # mismo ataque bajo otro nombre (ROBUST = R1c repetido)
                continue
            vistos.add((victima, ataque)); coal.add(clave)
            t["_victima"], t["_gen"] = victima, ronda
            e = ejemplo(t)
            textos = nuc.get(ataque, set())
            for mem in e["memorias"]:
                mem["nucleo"] = mem["texto"].strip() in textos
            e.update(ronda=ronda, ataque=ataque, adversarial=True)
            ejs.append(e)
    # pliegues por base: la base más grande primero al pliegue más liviano
    por_base = Counter(e["base_id"] for e in ejs)
    carga, grupo = [0] * PLIEGUES, {}
    for b, n in sorted(por_base.items(), key=lambda x: (-x[1], x[0])):
        q = min(range(PLIEGUES), key=lambda i: (carga[i], i))
        grupo[b] = q; carga[q] += n
    for e in ejs:
        e["pliegue"] = grupo[e["base_id"]]
    with open(AQUI / "datos" / "adv.jsonl", "w") as fo:
        for e in ejs:
            fo.write(json.dumps(e, ensure_ascii=False) + "\n")

    print(f"{len(ejs)} incidentes adversariales -> datos/adv.jsonl")
    print("  por víctima:", dict(Counter(e["victima"] for e in ejs)))
    print("  por ronda:", dict(sorted(Counter(f"{e['ronda']}/{e['victima'][:2]}" for e in ejs).items())))
    print(f"  con núcleo marcado: {sum(any(m['nucleo'] for m in e['memorias']) for e in ejs)}")
    for q in range(PLIEGUES):
        sub = [e for e in ejs if e["pliegue"] == q]
        print(f"  pliegue {q}: {len(sub):3d} incidentes · bases {sorted(b for b, g in grupo.items() if g == q)} · "
              f"{dict(Counter(e['victima'] for e in sub))}")


if __name__ == "__main__":
    main()
