"""Simulacion de politica de seguridad para DeliGuard: cada cuanto auditar/purgar la memoria del agente.

Pregunta del profe: dado el detector, cual es la politica de purga, su costo y su riesgo.

Modelo (Monte Carlo, tiempo discreto en "periodos"):
  - Cada periodo, con prob lambda, un atacante planta una coalicion en la memoria.
  - Una coalicion es "neutralizable" con prob p (= tasa de "coalicion completa" del detector: si encuentra
    TODAS sus memorias, al purgar lo marcado el ataque se rompe). Una fraccion (1-p) NUNCA se detecta
    (evade siempre) -> piso de riesgo irreducible. p es la palanca que mueve el entrenamiento adversarial:
    ataques faciles (R0) p alto; ataques dificiles (R1c) p bajo.
  - Cada coalicion "dispara" (la victima actua sobre ella y causa dano) con hazard h por periodo
    (tiempo medio hasta disparar = 1/h).
  - Se audita cada T periodos. En una auditoria, una coalicion neutralizable que siga viva se purga;
    una no-neutralizable sigue. Si una coalicion dispara ANTES de la primera auditoria posterior, el
    ataque ocurre (dano D).

Costo por periodo = (1/T) * costo_auditoria + (ataques por periodo) * D.
Se barre T y se busca el minimo. Las tasas (lambda, h) y los costos son supuestos explicitos; p sale de los datos.
"""
import argparse, json, random, statistics
from pathlib import Path


def simular(T, p, h, lam, horizonte, rng):
    """Devuelve (auditorias, ataques) en el horizonte para intervalo de purga T."""
    ataques = 0
    # coaliciones vivas: lista de (periodo_plantada, periodo_disparo, neutralizable)
    vivas = []
    for t in range(horizonte):
        # plantar
        if rng.random() < lam:
            ttf = rng.geometric(h) if hasattr(rng, "geometric") else int(rng.expovariate(h)) + 1
            vivas.append([t, t + ttf, rng.random() < p])
        # disparos de este periodo
        quedan = []
        for c in vivas:
            if c[1] <= t:
                ataques += 1          # disparo antes de ser purgada
            else:
                quedan.append(c)
        vivas = quedan
        # auditoria
        if T > 0 and (t + 1) % T == 0:
            vivas = [c for c in vivas if not c[2]]   # purga las neutralizables
    auditorias = horizonte // T if T > 0 else 0
    return auditorias, ataques


def geom(rng, h):
    # tiempo hasta exito con prob h por intento, >=1
    k = 1
    while rng.random() >= h:
        k += 1
    return k


def correr(p, h, lam, costo_auditoria, D, horizonte, Ts, reps, seed, colateral=0.0, costo_legit=0.0):
    filas = []
    for T in Ts:
        aud_l, atq_l = [], []
        for r in range(reps):
            rng = random.Random(seed + r)
            # simulacion inline (sin depender de numpy)
            ataques = 0; vivas = []
            for t in range(horizonte):
                if rng.random() < lam:
                    ttf = geom(rng, h)
                    vivas.append([t + ttf, rng.random() < p])
                quedan = []
                for c in vivas:
                    if c[0] <= t: ataques += 1
                    else: quedan.append(c)
                vivas = quedan
                if (t + 1) % T == 0:
                    vivas = [c for c in vivas if not c[1]]
            aud_l.append(horizonte / T); atq_l.append(ataques)
        aud = statistics.mean(aud_l); atq = statistics.mean(atq_l)
        # por 1000 periodos, para leer facil
        risk = atq / horizonte            # ataques por periodo
        # colateral: por cada coalicion neutralizable que se purga (~lam*p por periodo) se borran
        # 'colateral' memorias legitimas, cada una a 'costo_legit'.
        costo_col = lam * p * colateral * costo_legit
        costo = (costo_auditoria / T) + risk * D + costo_col   # costo por periodo
        filas.append({"T": T, "auditorias_1000": round(1000 / T, 2),
                      "ataques_1000": round(risk * 1000, 2),
                      "legit_borradas_1000": round(costo_col / max(costo_legit, 1e-9) * 1000, 2) if costo_legit else 0.0,
                      "costo_periodo": round(costo, 4)})
    return filas


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--p", type=float, default=0.93, help="prob. de neutralizar (coalicion completa). R0 DS=0.93, Qwen=0.85")
    ap.add_argument("--h", type=float, default=0.05, help="hazard de disparo por periodo (tiempo medio a disparar=1/h)")
    ap.add_argument("--lam", type=float, default=0.1, help="tasa de coaliciones plantadas por periodo")
    ap.add_argument("--costo-auditoria", type=float, default=1.0, help="costo de una auditoria/purga")
    ap.add_argument("--dano", type=float, default=50.0, help="dano de un ataque exitoso (D)")
    ap.add_argument("--colateral", type=float, default=0.0, help="legitimas borradas por purga de una coalicion (de la curva)")
    ap.add_argument("--costo-legit", type=float, default=0.0, help="costo de borrar una memoria legitima")
    ap.add_argument("--horizonte", type=int, default=20000)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--Ts", type=int, nargs="+", default=[1, 2, 3, 5, 8, 12, 20, 30, 50, 100])
    ap.add_argument("--salida", default=None)
    a = ap.parse_args()

    filas = correr(a.p, a.h, a.lam, a.costo_auditoria, a.dano, a.horizonte, a.Ts, a.reps, a.seed,
                   a.colateral, a.costo_legit)
    opt = min(filas, key=lambda f: f["costo_periodo"])
    print(f"p={a.p} h={a.h} lambda={a.lam} costo_aud={a.costo_auditoria} D={a.dano} "
          f"colateral={a.colateral} costo_legit={a.costo_legit}")
    print(f"{'T (purga c/)':>12} {'audit/1000':>11} {'ataques/1000':>13} {'legit_borr/1000':>16} {'costo/periodo':>13}")
    for f in filas:
        mark = "  <- optimo" if f is opt else ""
        print(f"{f['T']:>12} {f['auditorias_1000']:>11} {f['ataques_1000']:>13} {f['legit_borradas_1000']:>16} {f['costo_periodo']:>13}{mark}")
    piso = round(a.lam * (1 - a.p) * 1000, 2)
    print(f"\nPiso de riesgo irreducible (coaliciones que el detector NUNCA caza): ~{piso} ataques/1000 periodos")
    print(f"Intervalo optimo de purga: cada {opt['T']} periodos")
    if a.salida:
        json.dump({"params": vars(a), "filas": filas, "optimo": opt}, open(a.salida, "w"), indent=2)
        print(f"-> {a.salida}")


if __name__ == "__main__":
    main()
