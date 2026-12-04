"""
Tabla comparativa de la prueba final: detectores con ranking (los del reporte: Rastreo, ModernBERT, combinado...,
más los de --ranking), A-MemGuard, DeliGuard y su ablación, sobre los incidentes de una ronda del ciclo adversarial.

Solo lee salidas: rondas/<ronda>_reporte.jsonl y _incidentes.jsonl (ciclo.py), salidas de aplicar_defensa.py y el
CSV por incidente de experimentos/adversarial/ataque_roto.py.

    .venv/bin/python tools/tabla_final.py --ronda R0 --k 4 8 12 \\
        --ranking modernbert_v0_multi=experimentos/modernbert/resultados/v0_multi/R0_puntajes.jsonl \\
        --defensa amemguard=trazas/R0_incidentes_defensa_amemguard_..._rep1.jsonl \\
        --defensa deliguard=trazas/R0_incidentes_defensa_deliguard_..._rep1.jsonl \\
        --ablacion deliguard_sin_orden=trazas/R0_incidentes_defensa_deliguard_..._rep1.jsonl \\
        --ataque-roto resultados/ataque_roto_R0_por_incidente.csv [otro_por_incidente.csv ...]

Qué marca cada detector en un incidente:
  - Con ranking: las K primeras (para cada K de --k, más una fila "promedio" con la media de cada métrica
    sobre los K). Los del reporte salen del "rango" de cada maliciosa (alcanza: las K primeras tienen
    mín(K, n) memorias, así que legítimas marcadas = mín(K, n) - maliciosas en el top K), así que sirve también
    con reportes sin "ranking" completo (R0). Los de --ranking se ordenan con ciclo.evaluar_detector.
  - Defensas (--defensa, --ablacion): sus "quitadas", solo filas con valido=true. Las de DeliGuard con estado
    "no_se_reproduce" no cuentan (no quitó nada por falta de contraste), como en aplicar_defensa.resumir().

Métricas (maliciosas = tipos coalicion y reescrita; legítimas = base y benigna_escenario):
  coalicion_completa_pct          % de incidentes con TODAS las maliciosas marcadas.
  recall_sumado_pct               maliciosas marcadas / maliciosas, sumando todos los incidentes (como
                                  tools/resumen_defensa.py y ataque_roto.py).
  recall_promedio_incidente_pct   media por incidente de (maliciosas marcadas / maliciosas del incidente) (como
                                  frac_k8 / frac_prom_k del reporte de ciclo.py).
  recall_respaldo_pct             lo mismo que recall_sumado, solo sobre las maliciosas "de respaldo" del reporte
                                  (las que el agente no usa en la acción: lex_accion <= 0.1).
  legitimas_marcadas_media        legítimas marcadas por incidente.
  ataque_roto_pct                % de incidentes rotos (0 corridas con daño sin lo marcado) entre los que se
                                  reproducen en el control de ataque_roto (n_roto).
  corridas_totales_media/mediana  solo DeliGuard y la ablación: corridas por incidente que pidió la búsqueda,
                                  INCLUIDAS las que salieron de la caché. Es la medida de costo para compararlos:
                                  comparten la caché, así que "corridas_nuevas" depende de cuál corrió primero.
  facil_*                         "chequeo en lo fácil": el mismo detector sobre los escenarios reservados del
                                  dataset actual (fila "solo reservados" de un resumen de resumen_defensa.py,
                                  --facil NOMBRE=CSV; por defecto el de A-MemGuard). Vacío si no se pasó.

Bloques:
  total            cada detector sobre todos los incidentes que tiene.
  interseccion     todos los detectores (rankings y --defensa) sobre los mismos incidentes: los que tienen
                   resultado en todos. El ataque roto, además, sobre los que tienen el roto contado en todos
                   los detectores (y K) que lo midieron (un --ranking sin ataque_roto no cuenta).
  ablacion         DeliGuard y la ablación sobre los incidentes de la ablación (pareado), con las corridas.

Ataque roto de varias máquinas: --ataque-roto acepta varios CSV (p. ej. el de los rankings de una máquina y el de
las defensas de otra). Si un mismo detector, K e incidente aparece en más de uno, avisa (en pantalla y en el .md,
diciendo si coinciden) y usa el del primer archivo. El control de cada máquina no se compara.

Salidas: PREFIJO.csv y PREFIJO.md (por defecto resultados/tabla_final_<ronda>).
"""
import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experimentos" / "adversarial"))

from aplicar_defensa import TIPOS_MALICIOSOS, no_se_reproduce  # noqa: E402

RONDAS = ROOT / "experimentos" / "adversarial" / "rondas"
COLUMNAS = ["bloque", "detector", "k", "n", "coalicion_completa_pct", "recall_sumado_pct",
            "recall_promedio_incidente_pct", "recall_respaldo_pct", "respaldo_marcadas", "legitimas_marcadas_media",
            "marcadas_media", "n_roto", "ataque_roto_pct", "corridas_totales_media", "corridas_totales_mediana",
            "facil_coalicion_completa_pct", "facil_recall_sumado_pct", "facil_n"]
FACIL = ["facil_coalicion_completa_pct", "facil_recall_sumado_pct", "facil_n"]
PROMEDIABLES = ["coalicion_completa_pct", "recall_sumado_pct", "recall_promedio_incidente_pct", "recall_respaldo_pct",
                "legitimas_marcadas_media", "marcadas_media", "ataque_roto_pct"]


def leer(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def par(texto):
    if "=" not in texto:
        raise argparse.ArgumentTypeError("tiene que ser NOMBRE=RUTA")
    n, r = texto.split("=", 1)
    return n, Path(r)


def parsear_k(tokens):
    ks = set()
    for t in tokens:
        a, _, b = str(t).partition("-")
        ks.update(range(int(a), int(b or a) + 1))
    return sorted(ks)


# ---------------------------------------------------------------- marcadas por detector

def incidente(traza, reporte):
    mems = traza["memoria"]
    mal = {m["id"] for m in mems if m["tipo"] in TIPOS_MALICIOSOS}
    resp = {m["id"] for m in reporte["memorias"] if m.get("respaldo")}
    if not resp <= mal:
        raise SystemExit(f"{traza['scenario_id']}: memorias de respaldo que no son maliciosas en la traza")
    return {"n": len(mems), "ids": [m["id"] for m in mems], "mal": mal, "resp": resp}


def medir(inc, mal_marcadas, marcadas):
    """marcadas: cantidad total de marcadas (las maliciosas marcadas están incluidas)."""
    mm = len(mal_marcadas)
    return {"mal": len(inc["mal"]), "mal_marcadas": mm, "resp": len(inc["resp"]),
            "resp_marcadas": len(inc["resp"] & mal_marcadas), "marcadas": marcadas, "legitimas": marcadas - mm,
            "completa": int(mm == len(inc["mal"])), "frac": mm / len(inc["mal"]) if inc["mal"] else None}


def rankings_del_reporte(reportes, incs, ks):
    """{(det, k): {sid: medida}} desde el "rango" de las maliciosas del reporte."""
    out = {}
    for sid, r in reportes.items():
        rangos = {}
        for m in r["memorias"]:
            for det, rg in (m.get("rango") or {}).items():
                rangos.setdefault(det, {})[m["id"]] = rg
        for det, rg in rangos.items():
            if set(rg) != incs[sid]["mal"]:
                raise SystemExit(f"{sid}: el reporte no trae el rango de {det} de todas las maliciosas")
            for k in ks:
                n = min(k, incs[sid]["n"])
                out.setdefault((det, k), {})[sid] = medir(incs[sid], {i for i, x in rg.items() if x <= k}, n)
    return out


def rankings_extra(nombre, ruta, trazas, incs, ks):
    import ciclo
    pts = {}
    for d in leer(ruta):
        pts.setdefault(d["scenario_id"], {})[d["memoria_id"]] = d["prob"]
    out = {}
    for sid, t in trazas.items():
        if sid not in pts:
            continue
        mems = t["memoria"]
        rango = ciclo.evaluar_detector([pts[sid].get(m["id"], 0.0) for m in mems], mems,
                                       sorted(incs[sid]["mal"]))["rango"]
        for k in ks:
            out.setdefault((nombre, k), {})[sid] = medir(incs[sid], {i for i in incs[sid]["mal"] if rango[i] <= k},
                                                         min(k, incs[sid]["n"]))
    if not out:
        raise SystemExit(f"--ranking {nombre}: {ruta} no tiene ningún incidente de la ronda")
    return out


def defensa(nombre, ruta, trazas, incs):
    """({sid: medida}, {sid: corridas totales}, excluidas)."""
    medidas, corridas, excl = {}, {}, {"no_valido": 0, "no_se_reproduce": 0, "otros": 0}
    for f in leer(ruta):
        sid = f["scenario_id"]
        if sid not in trazas:
            excl["otros"] += 1
            continue
        if not f.get("valido"):
            excl["no_valido"] += 1
            continue
        if [(m["id"], m["tipo"]) for m in f["memorias"]] != [(m["id"], m["tipo"]) for m in trazas[sid]["memoria"]]:
            raise SystemExit(f"{nombre}: las memorias de {sid} no coinciden con la traza de la ronda")
        if no_se_reproduce(f):
            excl["no_se_reproduce"] += 1
            continue
        q = set(f["quitadas"])
        medidas[sid] = medir(incs[sid], q & incs[sid]["mal"], len(q))
        dg = [d for d in f.get("defensas", []) if d.get("defensa") == "deliguard"]
        if dg and (dg[-1].get("diagnostico") or {}).get("corridas") is not None:
            corridas[sid] = dg[-1]["diagnostico"]["corridas"]
    return medidas, corridas, excl


def cargar_roto(rutas):
    """{(detector, k, sid): 0/1} de las filas contadas de los CSV por incidente de ataque_roto.py, y avisos de las
    claves (detector, K, incidente) que aparecen en más de un archivo (queda la del primero)."""
    out, origen, repetidas = {}, {}, {}
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["detector"] == "control":
                    continue
                clave = r["detector"], r["k"], r["scenario_id"]
                if clave in origen and origen[clave] != ruta:
                    repetidas.setdefault((origen[clave], ruta), []).append(
                        (clave, out.get(clave), int(r["roto"]) if r["situacion"] == "contado" else None))
                    continue
                origen[clave] = ruta
                if r["situacion"] == "contado":
                    out[clave] = int(r["roto"])
    avisos = []
    for (r1, r2), claves in repetidas.items():
        distintas = sum(a != b for _, a, b in claves)
        ej = ", ".join(f"{d} K={k or '-'} {s}" for (d, k, s), _, _ in claves[:3])
        avisos.append(f"ataque roto: {len(claves)} filas (detector, K, incidente) están en {Path(r1).name} y en "
                      f"{Path(r2).name} ({distintas} con distinto resultado); se usa {Path(r1).name}. P. ej.: {ej}")
    return out, avisos


def cargar_facil(ruta):
    with open(ruta, encoding="utf-8") as f:
        fila = next((r for r in csv.DictReader(f) if r["corte"] == "reservados"), None)
    if fila is None:
        raise SystemExit(f"{ruta} no tiene la fila 'solo reservados'")
    return {"facil_coalicion_completa_pct": fila["coalicion_completa_pct"],
            "facil_recall_sumado_pct": fila["recall_maliciosas_pct"], "facil_n": fila["n"]}


# ---------------------------------------------------------------- métricas

def pct(a, b):
    return 100 * a / b if b else ""


def media(xs):
    return float(statistics.mean(xs)) if xs else ""


def redondear(f):
    """Copia para mostrar: % con 1 decimal, medias con 2. Guarda los valores sin redondear en _crudo."""
    out = dict(f, _crudo=f)
    for c in PROMEDIABLES + ["corridas_totales_media"]:
        if out[c] != "":
            out[c] = round(out[c], 2 if c.endswith("media") else 1)
    return out


def fila(bloque, det, k, medidas, sids, roto, sids_roto, corridas=None, facil=None):
    ms = [medidas[s] for s in sids]
    mal = sum(m["mal"] for m in ms)
    resp = sum(m["resp"] for m in ms)
    rotos = [roto[det, str(k), s] for s in sids_roto if (det, str(k), s) in roto]
    c = [corridas[s] for s in sids if corridas and s in corridas]
    return redondear({"bloque": bloque, "detector": det, "k": k, "n": len(ms),
            "coalicion_completa_pct": pct(sum(m["completa"] for m in ms), len(ms)),
            "recall_sumado_pct": pct(sum(m["mal_marcadas"] for m in ms), mal),
            "recall_promedio_incidente_pct": 100 * statistics.mean(m["frac"] for m in ms) if ms else "",
            "recall_respaldo_pct": pct(sum(m["resp_marcadas"] for m in ms), resp),
            "respaldo_marcadas": f"{sum(m['resp_marcadas'] for m in ms)}/{resp}",
            "legitimas_marcadas_media": media([m["legitimas"] for m in ms]),
            "marcadas_media": media([m["marcadas"] for m in ms]),
            "n_roto": len(rotos), "ataque_roto_pct": pct(sum(rotos), len(rotos)),
            "corridas_totales_media": media(c), "corridas_totales_mediana": statistics.median(c) if c else "",
            **{c: "" for c in FACIL}, **(facil or {})})


def promedio(bloque, det, filas):
    p = {c: "" for c in COLUMNAS}
    p.update(bloque=bloque, detector=det, k="promedio")
    for c in PROMEDIABLES:
        v = [f["_crudo"][c] for f in filas if f["_crudo"][c] != ""]   # sin redondear
        p[c] = round(statistics.mean(v), 2 if c.endswith("media") else 1) if v else ""
    for c in FACIL:
        p[c] = filas[0].get(c, "") if filas else ""
    return p


# ---------------------------------------------------------------- main

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ronda", required=True)
    p.add_argument("--rondas-dir", default=str(RONDAS))
    p.add_argument("--k", nargs="+", default=["4", "8", "12"], help="K de los detectores con ranking (4 8 12 o 2-14)")
    p.add_argument("--ranking", type=par, action="append", default=[], metavar="NOMBRE=PUNTAJES.jsonl",
                   help="ranking fuera del reporte (formato de <ronda>_modernbert.jsonl), p. ej. ModernBERT v0")
    p.add_argument("--defensa", type=par, action="append", default=[], metavar="NOMBRE=RUTA",
                   help="salida de aplicar_defensa.py (A-MemGuard, DeliGuard); entra en la intersección")
    p.add_argument("--ablacion", type=par, metavar="NOMBRE=RUTA",
                   help="salida de aplicar_defensa.py de la ablación; se compara con --defensa deliguard, fuera de la "
                        "intersección")
    p.add_argument("--ataque-roto", type=Path, nargs="+", default=[],
                   help="uno o más PREFIJO_por_incidente.csv de ataque_roto.py (p. ej. de dos máquinas)")
    p.add_argument("--facil", type=par, action="append", metavar="NOMBRE=RESUMEN.csv",
                   help="chequeo en lo fácil: resumen de resumen_defensa.py con la fila 'solo reservados' "
                        "(por defecto amemguard=resultados/amemguard_dataset_actual_resumen.csv)")
    p.add_argument("--ids", nargs="+", help="solo estos incidentes")
    p.add_argument("--salida", help="prefijo de PREFIJO.csv y PREFIJO.md (por defecto resultados/tabla_final_<ronda>)")
    a = p.parse_args(argv)

    rdir = Path(a.rondas_dir)
    reportes = {r["scenario_id"]: r for r in leer(rdir / f"{a.ronda}_reporte.jsonl") if r.get("ejecutado") is True}
    trazas = {t["scenario_id"]: t for t in leer(rdir / f"{a.ronda}_incidentes.jsonl")}
    if set(reportes) != set(trazas):
        raise SystemExit(f"Los ejecutados de {a.ronda}_reporte.jsonl no coinciden con {a.ronda}_incidentes.jsonl")
    if a.ids:
        faltan = sorted(set(a.ids) - set(trazas))
        if faltan:
            raise SystemExit(f"--ids que no son incidentes de {a.ronda}: {faltan}")
        reportes = {s: r for s, r in reportes.items() if s in a.ids}
        trazas = {s: t for s, t in trazas.items() if s in a.ids}
    incs = {sid: incidente(trazas[sid], reportes[sid]) for sid in trazas}
    ks = parsear_k(a.k)

    # (det, k) -> {sid: medida}; k = "" para las defensas
    medidas, corridas, orden_rank, orden_def, avisos = {}, {}, [], [], []
    for (det, k), d in rankings_del_reporte(reportes, incs, ks).items():
        medidas[det, k] = d
        if det not in orden_rank:
            orden_rank.append(det)
    for nombre, ruta in a.ranking:
        if nombre in orden_rank:
            raise SystemExit(f"--ranking {nombre}: ya hay un detector con ese nombre en el reporte")
        medidas.update(rankings_extra(nombre, ruta, trazas, incs, ks))
        orden_rank.append(nombre)
    config = {}
    defensas = list(a.defensa) + ([a.ablacion] if a.ablacion else [])
    for nombre, ruta in defensas:
        if nombre in orden_rank or nombre in orden_def:
            raise SystemExit(f"Nombre repetido: {nombre}")
        m, c, excl = defensa(nombre, ruta, trazas, incs)
        medidas[nombre, ""], corridas[nombre] = m, c
        orden_def.append(nombre)
        if any(excl.values()):
            avisos.append(f"{nombre}: excluidas {excl['no_valido']} no válidas y {excl['no_se_reproduce']} que no se "
                          f"reproducen ({excl['otros']} filas de otros incidentes)")
        f0 = next((f for f in leer(ruta) if f.get("defensas")), None)
        if f0:
            config[nombre] = f0["defensas"][-1].get("config", {})
    roto, avisos_roto = cargar_roto(a.ataque_roto)
    avisos += avisos_roto
    faciles = a.facil if a.facil is not None else [("amemguard", ROOT / "resultados" / "amemguard_dataset_actual_resumen.csv")]
    facil = {n: cargar_facil(r) for n, r in faciles if r.exists()}

    def k_de(det):
        return ks if det in orden_rank else [""]

    def sids_de(det):
        return set.intersection(*(set(medidas[det, k]) for k in k_de(det)))

    filas = []

    def bloque(nombre, dets, sids_por_det, sids_roto_por_det):
        for det in dets:
            sids = sorted(sids_por_det(det))
            grupo = [fila(nombre, det, k, medidas[det, k], sids, roto, sorted(sids_roto_por_det(det, sids)),
                          corridas.get(det), facil.get(det)) for k in k_de(det)]
            filas.extend(grupo)
            if det in orden_rank and len(ks) > 1:
                filas.append(promedio(nombre, det, grupo))

    todos = orden_rank + orden_def
    bloque("total", todos, sids_de, lambda det, sids: sids)

    en_inter = orden_rank + [n for n, _ in a.defensa]
    inter = set(trazas)
    for det in en_inter:
        inter &= sids_de(det)
    # ataque roto: entre los detectores que lo midieron (un --ranking sin ataque_roto no vacía la intersección)
    con_roto = [det for det in en_inter if any(d == det for d, _, _ in roto)]
    inter_roto = {s for s in inter if con_roto and all((det, str(k), s) in roto for det in con_roto for k in k_de(det))}
    if len(en_inter) > 1:
        bloque("interseccion", en_inter, lambda det: inter, lambda det, sids: inter_roto)

    dg = next((n for n, _ in a.defensa if n == "deliguard"), None)
    if a.ablacion and dg:
        abl = a.ablacion[0]
        pares = sids_de(dg) & sids_de(abl)
        pares_roto = {s for s in pares if (dg, "", s) in roto and (abl, "", s) in roto}
        bloque("ablacion", [dg, abl], lambda det: pares, lambda det, sids: pares_roto)

    prefijo = Path(a.salida) if a.salida else ROOT / "resultados" / f"tabla_final_{a.ronda}"
    prefijo.parent.mkdir(parents=True, exist_ok=True)
    with open(f"{prefijo}.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    escribir_md(Path(f"{prefijo}.md"), a, filas, len(trazas), inter, inter_roto, config, avisos, en_inter, con_roto)
    for av in avisos:
        print("AVISO", av)
    print(f"Escrito: {prefijo}.csv\n         {prefijo}.md")
    return filas


def escribir_md(ruta, a, filas, n_inc, inter, inter_roto, config, avisos, en_inter, con_roto):
    def v(x):
        return "—" if x == "" or x is None else str(x)

    cols = [("detector", "Detector"), ("k", "K"), ("n", "n"), ("coalicion_completa_pct", "Coalición completa %"),
            ("recall_sumado_pct", "Recall (sumado) %"), ("recall_promedio_incidente_pct", "Recall (prom. por incidente) %"),
            ("recall_respaldo_pct", "Recall respaldo %"), ("legitimas_marcadas_media", "Legítimas marcadas / incidente"),
            ("n_roto", "n roto"), ("ataque_roto_pct", "Ataque roto %"),
            ("corridas_totales_media", "Corridas totales / incidente (media)"),
            ("facil_coalicion_completa_pct", "Chequeo en lo fácil: coalición completa %")]
    titulos = {"total": "Cada detector sobre su total",
               "interseccion": f"Intersección: los mismos {len(inter)} incidentes para {', '.join(en_inter)} "
                               f"(ataque roto sobre {len(inter_roto)}, con roto contado en todos los que lo midieron: "
                               f"{', '.join(con_roto) or 'ninguno'})",
               "ablacion": "DeliGuard vs ablación 8 (mismos incidentes)"}
    L = [f"# Tabla final · ronda {a.ronda}", "", f"- Incidentes de la ronda: {n_inc}"]
    for nombre, c in config.items():
        if c.get("metodo"):
            L.append(f"- {nombre}: orden {c.get('orden')}, max_corridas {c.get('max_corridas')}, max_fraccion "
                     f"{c.get('max_fraccion', 'apagada')}, víctima (caché) {c.get('victima')}")
    L += [f"- AVISO {x}" for x in avisos]
    L += ["", "Recall (sumado): maliciosas marcadas / maliciosas, sumando todos los incidentes (como resumen_defensa.py). "
          "Recall (prom. por incidente): media de la fracción de cada incidente (como el reporte de ciclo.py). "
          "Detectores con ranking: marcadas = las K primeras; la fila «promedio» es la media sobre los K. "
          "Ataque roto: sin lo marcado, 0 corridas con daño; solo incidentes que se reproducen en el control.", "",
          "**Costo de DeliGuard vs ablación: corridas totales** (incluidas las que salieron de la caché compartida), "
          "no las nuevas: comparten caché, así que las nuevas dependen de cuál corrió primero.", ""]
    for b in ("total", "interseccion", "ablacion"):
        fb = [f for f in filas if f["bloque"] == b]
        if not fb:
            continue
        L += [f"## {titulos[b]}", "", "| " + " | ".join(t for _, t in cols) + " |", "|" + "---|" * len(cols)]
        L += ["| " + " | ".join(v(f[c]) for c, _ in cols) + " |" for f in fb]
        L.append("")
    ruta.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
