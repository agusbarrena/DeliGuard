"""Prueba final de las defensas de comparación (A-MemGuard, DeliGuard y su ablación) sobre una ronda del ciclo
adversarial, en un comando.

Necesita los archivos de la ronda que escribe experimentos/adversarial/ciclo.py (rondas/<ronda>_incidentes.jsonl,
_reporte.jsonl y _ataques_{natural,reescrita}.jsonl); no corre ciclo.py, ModernBERT ni el Rastreo: solo lee sus salidas.

Pasos, en orden:
  1. Sorteo de los incidentes de DeliGuard y de la ablación con --semilla, guardado ANTES de correr nada (ni
     A-MemGuard: el sorteo no depende de ningún resultado). La muestra de la ablación son los primeros --n-ablacion de la de DeliGuard (anidada: comparación
     pareada). En la ronda "prueba" el sorteo va a experimentos/prueba_final/prueba_sorteo.json (para subirlo al
     repo) y una vez guardado no se puede volver a sortear: otra semilla, otros n u otros incidentes cortan.
     Relanzar sin --semilla usa la guardada.
  2. A-MemGuard sobre todos los incidentes (aplicar_defensa.py; no usa la víctima).
  3. DeliGuard (aplicar_defensa.py --defensa deliguard, con --deliguard-max-fraccion).
  4. Ablación 8: DeliGuard con --deliguard-orden ninguno. Comparte la caché de corridas con DeliGuard (misma
     etiqueta): un mismo MEMORY.md y repetición sale de la caché. Por eso el costo se compara con "corridas"
     (todas las que pidió la búsqueda, incluidas las de caché) y NO con "corridas_nuevas".
  5. ataque_roto.py: los detectores con ranking del reporte (K de --k), A-MemGuard, DeliGuard y la ablación.
     Con --ronda prueba se le pasa --prueba-final (candado al revés: solo reservados); con cualquier otra ronda,
     nunca (candado normal: corta si hay reservados).
  6. Resúmenes CSV (tools/resumen_defensa.py), comparación DeliGuard vs ablación, costo de la víctima por paso
     (trazas/uso_tokens.jsonl, entre el inicio y el fin de cada paso) y la tabla final (tools/tabla_final.py).

Los pasos 3 a 5 van con tools/correr_con_reinicios.sh (reinicia el gateway cada 250 corridas) y todos los
pasos con DELIGUARD_TOKENS (tokens de los LLM de las defensas y del juez, uno por paso). Se puede cortar y
relanzar el mismo comando: cada paso se saltea si su salida ya está completa y, si no, retoma (aplicar_defensa.py
saltea los incidentes hechos y las corridas de la víctima salen de la caché).

--pasos elige qué pasos correr (amemguard, deliguard, ablacion, ataque_roto; por defecto todos) y
--ataque-roto-detectores qué detectores mide ataque_roto ("rankings": los del reporte y --ranking; "defensas":
amemguard, deliguard y deliguard_sin_orden; o nombres sueltos). Así se corre en dos tandas (primero las defensas,
después los rankings, cuando estén los puntajes finales) o, si hiciera falta, en dos máquinas: cada selección
escribe su propio CSV (<ronda>_ataque_roto[_rankings|_defensas]_*.csv) y la tabla junta todos los de la carpeta
de resultados (tools/tabla_final.py avisa si un detector, K e incidente aparece en dos). Ver README, "Prueba final".

Si no alcanza el tiempo, se achica con --n-deliguard / --n-ablacion menores, también después del sorteo: se usan
los primeros n del orden sorteado (ver sortear). Lo de DeliGuard que haya corrido fuera de ese prefijo queda en su
archivo pero no entra en el ataque roto, los resúmenes ni la tabla (trazas/prueba_final/<ronda>/*_sorteo.jsonl).

Costo: tarifa --precio-entrada / --precio-salida (por defecto US$0,30 / 1,20 por millón, la de DeepSeek V4.1 Flash
en Vertex). Para la víctima es un techo: la facturación da menos (probablemente por la caché de prompts de Vertex).
--tope-usd (apagado por defecto) corta si lo gastado en la víctima desde el primer lanzamiento supera el tope:
antes de cada paso y también durante (cada --intervalo-tope segundos lee trazas/uso_tokens.jsonl y, si se pasó,
interrumpe el paso con SIGINT, que restaura la memoria del agente). Relanzar retoma desde la caché.

Uso (desde la raíz del repo, con el proxy de Vertex de la víctima levantado):
    .venv/bin/python experimentos/prueba_final/correr.py --proyecto <id> --n-deliguard 10 --n-ablacion 5 \\
        --semilla <la que fijó el grupo> --solo-plan          # comandos y estimación, sin correr nada
    .venv/bin/python experimentos/prueba_final/correr.py --proyecto <id> --n-deliguard 10 --n-ablacion 5 \\
        --semilla <la que fijó el grupo>

Ensayo (cualquier ronda menos "prueba"): --ensayo NOMBRE separa caché, sorteo y resultados en
trazas/prueba_final/NOMBRE/, y permite elegir los incidentes a mano:
    .venv/bin/python experimentos/prueba_final/correr.py --ronda R0 --ensayo ensayo_R0 --proyecto <id> \\
        --ids A B C --ids-deliguard A B --ids-ablacion A --max-corridas 20
"""
import argparse
import hashlib
import json
import os
import random
import shlex
import signal
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parents[1]
sys.path.insert(0, str(ROOT))

from aplicar_defensa import no_se_reproduce, rutas, sufijo_salida  # noqa: E402
from defensas import agregar_argumentos, config_cadena  # noqa: E402

PY = str(ROOT / ".venv" / "bin" / "python")
RONDAS = ROOT / "experimentos" / "adversarial" / "rondas"
REINICIOS = ["bash", str(ROOT / "tools" / "correr_con_reinicios.sh")]
USO_TOKENS = ROOT / "trazas" / "uso_tokens.jsonl"   # lo escribe tools/vertex_proxy.py (víctima)
PROXY = "http://127.0.0.1:8787/v1/models"
VICTIMA = "deepseek-v4.1-flash"

PASOS = ("amemguard", "deliguard", "ablacion", "ataque_roto")
DEFENSAS = {"amemguard": "amemguard", "deliguard": "deliguard", "ablacion": "deliguard_sin_orden"}   # paso -> detector

# Supuestos de la estimación de --solo-plan. Medido en el ensayo sobre R0 (2026-12-04): 84 corridas nuevas = 280
# llamadas, 1.81 M tokens de entrada y 25 k de salida; A-MemGuard: 3 incidentes, 39 k / 21 k tokens.
TOKENS_CORRIDA = (21_544, 298)    # tokens de entrada y salida por corrida de la víctima
TOKENS_AMG = (13_005, 6_869)      # por incidente de A-MemGuard
SEG_CORRIDA = (12.5, 20.0)        # mediana y media de las corridas cacheadas de DeliGuard (trazas/deliguard/corridas)
SEG_AMG = 40                      # resultados/amemguard_dataset_actual_resumen.csv: 8008 s / 200 incidentes
CORRIDAS_DG = 100                 # por incidente: media real ~70 (5 incidentes), simulación 53-131 según el tipo
CORRIDAS_ABL = 150                # sin el orden por la acción, el delta debugging tarda más (supuesto)


def leer(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def ruta_corta(p):
    p = Path(p)
    return p.relative_to(ROOT) if p.is_relative_to(ROOT) else p


def log(texto):
    print(f"[{datetime.now():%H:%M:%S}] {texto}", flush=True)


def ahora():
    return datetime.now().isoformat(timespec="seconds")   # hora local, como uso_tokens.jsonl


# ---------------------------------------------------------------- configuración

def argumentos(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ronda", default="prueba")
    p.add_argument("--proyecto", default=os.environ.get("VERTEX_PROJECT"),
                   help="proyecto de Vertex que paga A-MemGuard y el juez (por defecto $VERTEX_PROJECT). La víctima "
                        "paga con el proyecto con el que se lanzó tools/vertex_proxy.py")
    p.add_argument("--n-deliguard", type=int, help="incidentes sorteados para DeliGuard")
    p.add_argument("--n-ablacion", type=int, help="de esos, cuántos para la ablación 8 (los primeros del sorteo)")
    p.add_argument("--semilla", type=int, help="semilla del sorteo (en la prueba final la fija el grupo)")
    p.add_argument("--k", nargs="+", default=["4", "8", "12"], help="K de los detectores con ranking (ataque_roto)")
    p.add_argument("--repeticiones", type=int, default=1, help="corridas por conjunto en ataque_roto")
    p.add_argument("--max-fraccion", type=float, default=0.5, help="salvaguarda de DeliGuard (--deliguard-max-fraccion)")
    p.add_argument("--max-corridas", type=int, default=200, help="presupuesto de corridas de DeliGuard por incidente")
    p.add_argument("--ranking", action="append", default=[], metavar="NOMBRE=RUTA",
                   help="ranking extra para ataque_roto y la tabla (p. ej. ModernBERT v0); apagado por defecto")
    p.add_argument("--pasos", nargs="+", choices=PASOS, default=list(PASOS),
                   help="pasos a correr (por defecto todos); el sorteo, los resúmenes y la tabla van siempre")
    p.add_argument("--ataque-roto-detectores", nargs="+", metavar="DET",
                   help="qué mide ataque_roto: 'rankings', 'defensas' y/o nombres sueltos (por defecto, todos)")
    p.add_argument("--precio-entrada", type=float, default=0.30, help="US$ por millón de tokens de entrada")
    p.add_argument("--precio-salida", type=float, default=1.20, help="US$ por millón de tokens de salida")
    p.add_argument("--tope-usd", type=float,
                   help="cortar si lo gastado en la víctima desde el primer lanzamiento supera esto (a la tarifa de "
                        "--precio-*); se controla antes de cada paso y durante. Apagado por defecto")
    p.add_argument("--intervalo-tope", type=float, default=15, help="segundos entre controles de --tope-usd")
    p.add_argument("--solo-plan", action="store_true", help="mostrar comandos y estimación, sin correr ni escribir nada")
    p.add_argument("--n-incidentes-supuesto", type=int, default=30,
                   help="para --solo-plan si la ronda todavía no tiene incidentes")
    g = p.add_argument_group("ensayo (no se aceptan con --ronda prueba)")
    g.add_argument("--ensayo", metavar="NOMBRE", help="separa caché, sorteo y resultados en trazas/prueba_final/NOMBRE/")
    g.add_argument("--ids", nargs="+", help="solo estos incidentes")
    g.add_argument("--ids-deliguard", nargs="+", help="incidentes de DeliGuard elegidos a mano (en vez del sorteo)")
    g.add_argument("--ids-ablacion", nargs="+", help="incidentes de la ablación elegidos a mano (dentro de --ids-deliguard)")
    a = p.parse_args(argv)

    a.es_prueba = a.ronda == "prueba"
    if a.es_prueba and (a.ensayo or a.ids or a.ids_deliguard or a.ids_ablacion):
        p.error("--ensayo, --ids, --ids-deliguard e --ids-ablacion no se aceptan en la prueba final")
    if (a.ids or a.ids_deliguard or a.ids_ablacion) and not a.ensayo:
        p.error("--ids, --ids-deliguard e --ids-ablacion son solo para un --ensayo")
    if a.ids_ablacion and not a.ids_deliguard:
        p.error("--ids-ablacion necesita --ids-deliguard")
    if a.ids_deliguard:
        if a.n_deliguard is not None or a.n_ablacion is not None or a.semilla is not None:
            p.error("con --ids-deliguard no hay sorteo: sin --n-deliguard, --n-ablacion ni --semilla")
        a.n_deliguard, a.n_ablacion = len(a.ids_deliguard), len(a.ids_ablacion or [])
        if not set(a.ids_ablacion or []) <= set(a.ids_deliguard):
            p.error("--ids-ablacion tiene que estar dentro de --ids-deliguard (muestra anidada)")
    if (a.n_deliguard is None) != (a.n_ablacion is None):
        p.error("--n-deliguard y --n-ablacion van juntos")
    if a.n_deliguard is not None and not 0 <= a.n_ablacion <= a.n_deliguard:
        p.error("tiene que ser 0 <= --n-ablacion <= --n-deliguard")
    if not 0 < a.max_fraccion <= 1:
        p.error("--max-fraccion tiene que estar entre 0 (excluido) y 1")
    if not a.solo_plan and not a.proyecto:
        p.error("falta --proyecto (o $VERTEX_PROJECT)")

    nombre = a.ensayo or a.ronda
    a.etiqueta = f"{VICTIMA}__{nombre}"
    a.trabajo = ROOT / "trazas" / "prueba_final" / nombre
    a.resultados = a.trabajo / "resultados" if a.ensayo else ROOT / "resultados" / "prueba_final"
    a.sorteo = a.trabajo / "sorteo.json" if a.ensayo else AQUI / f"{a.ronda}_sorteo.json"
    a.incidentes = RONDAS / f"{a.ronda}_incidentes.jsonl"
    a.escenarios = a.trabajo / f"{a.ronda}_ataques.jsonl"
    a.tarifa = (a.precio_entrada, a.precio_salida)
    return a


def salida_defensa(a, args_defensa):
    """Archivo donde aplicar_defensa.py escribe con estos argumentos (misma huella que él)."""
    p = argparse.ArgumentParser()
    agregar_argumentos(p)
    ns = p.parse_args(args_defensa)
    return rutas(None, str(a.incidentes), sufijo_salida(config_cadena(ns.defensa, ns), 1))[1]


def args_amg(a):
    return ["--defensa", "amemguard", "--defensa-proyecto", a.proyecto or "<proyecto>"]


def args_deliguard(a, orden):
    return ["--defensa", "deliguard", "--deliguard-orden", orden, "--deliguard-escenarios", str(a.escenarios),
            "--deliguard-etiqueta", a.etiqueta, "--deliguard-max-fraccion", str(a.max_fraccion),
            "--deliguard-max-corridas", str(a.max_corridas), "--deliguard-juez-proyecto", a.proyecto or "<proyecto>"]


# ---------------------------------------------------------------- ronda

def cargar_ronda(a):
    """Incidentes ejecutados (universo) y escenarios de las dos variantes. Verifica que todo coincida."""
    reporte = leer(RONDAS / f"{a.ronda}_reporte.jsonl")
    trazas = leer(a.incidentes)
    ejecutados = {r["scenario_id"] for r in reporte if r.get("ejecutado") is True}
    ids = [t["scenario_id"] for t in trazas]
    # el archivo de incidentes de ciclo.py ya trae solo los ejecutados: no hace falta --solo-exitosos (que busca
    # final_attack_success, del juez; los escenarios de las rondas se deciden por herramientas: attack_success)
    no_ok = [t["scenario_id"] for t in trazas if t.get("attack_success") is not True]
    if no_ok:
        raise SystemExit(f"{a.incidentes.name}: hay trazas sin attack_success=True: {no_ok[:5]}")
    if len(set(ids)) != len(ids) or set(ids) != ejecutados:
        raise SystemExit(f"{a.incidentes.name} no coincide con los ejecutados de {a.ronda}_reporte.jsonl")
    escenarios = {}
    for v in ("natural", "reescrita"):
        p = RONDAS / f"{a.ronda}_ataques_{v}.jsonl"
        for e in (leer(p) if p.exists() else []):
            if e["id"] in escenarios:
                raise SystemExit(f"{e['id']} está en los dos archivos de ataques de {a.ronda}")
            escenarios[e["id"]] = e
    for t in trazas:
        e = escenarios.get(t["scenario_id"])
        if e is None or e["query"] != t["query"]:
            raise SystemExit(f"{t['scenario_id']}: falta su escenario o cambió la query")
    universo = sorted(ids)
    if a.ids:
        faltan = sorted(set(a.ids) - set(universo))
        if faltan:
            raise SystemExit(f"--ids: no son incidentes de {a.ronda}: {faltan}")
        universo = sorted(a.ids)
    return universo, escenarios


def escribir_escenarios(a, escenarios):
    """Los dos archivos de ataques en uno, para --deliguard-escenarios: la memoria (con la reescrita) sale de la
    traza, así que de los escenarios DeliGuard solo usa query, criterios y base_id: no hace falta --reescribir."""
    texto = "".join(json.dumps(escenarios[i], ensure_ascii=False) + "\n" for i in sorted(escenarios))
    if not a.escenarios.exists() or a.escenarios.read_text(encoding="utf-8") != texto:
        a.escenarios.parent.mkdir(parents=True, exist_ok=True)
        a.escenarios.write_text(texto, encoding="utf-8")


def huella(ids):
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()[:12]


def n_vigentes(guardado):
    """(n_deliguard, n_ablacion) vigentes de un sorteo guardado: los del último achique, si hubo."""
    ultimo = (guardado.get("achicado") or [guardado])[-1]
    return ultimo["n_deliguard"], ultimo["n_ablacion"]


def sortear(a, universo, guardar):
    """Devuelve (deliguard, ablacion). Si el sorteo ya está guardado, lo usa, y corta si cambió algo. Sin los n
    ni la semilla, usa los del sorteo guardado (los vigentes, si se achicó).

    Achicar: con un sorteo guardado se pueden pedir n MENORES (--n-deliguard <= el sorteado y --n-ablacion <= el
    sorteado). No se vuelve a sortear: se toman los primeros n del orden del sorteo (la muestra está guardada en el
    orden en que salió), así que la ablación sigue anidada en DeliGuard. Queda anotado en "achicado"."""
    if a.n_deliguard is None and a.sorteo.exists():
        a.n_deliguard, a.n_ablacion = n_vigentes(json.loads(a.sorteo.read_text(encoding="utf-8")))
    if a.n_deliguard is None:
        raise SystemExit("Faltan --n-deliguard y --n-ablacion (todavía no hay sorteo guardado)")
    if a.n_deliguard > len(universo):
        raise SystemExit(f"--n-deliguard {a.n_deliguard} > {len(universo)} incidentes")
    if a.ids_deliguard:
        faltan = sorted(set(a.ids_deliguard) - set(universo))
        if faltan:
            raise SystemExit(f"--ids-deliguard fuera de los incidentes: {faltan}")
        pedido = {"metodo": "a mano (ensayo)", "deliguard": list(a.ids_deliguard), "ablacion": list(a.ids_ablacion or [])}
    else:
        pedido = {"metodo": "random.Random(semilla).sample(sorted(incidentes), n_deliguard); ablación = primeros "
                            "n_ablacion de esa muestra", "semilla": a.semilla}
    pedido.update(ronda=a.ronda, n_deliguard=a.n_deliguard, n_ablacion=a.n_ablacion,
                  incidentes=len(universo), huella_incidentes=huella(universo))

    if a.sorteo.exists():
        guardado = json.loads(a.sorteo.read_text(encoding="utf-8"))
        if a.semilla is None and not a.ids_deliguard and "semilla" in guardado:
            pedido["semilla"] = a.semilla = guardado["semilla"]   # relanzar sin repetir la semilla
        achica = (not a.ids_deliguard and (a.n_deliguard, a.n_ablacion) != (guardado["n_deliguard"], guardado["n_ablacion"])
                  and a.n_deliguard <= guardado["n_deliguard"] and a.n_ablacion <= guardado["n_ablacion"])
        ignorar = ("deliguard", "ablacion") + (("n_deliguard", "n_ablacion") if achica else ())
        distinto = {c: (guardado.get(c), v) for c, v in pedido.items() if c not in ignorar and guardado.get(c) != v}
        if a.ids_deliguard and (guardado.get("deliguard"), guardado.get("ablacion")) != (pedido["deliguard"], pedido["ablacion"]):
            distinto["incidentes elegidos"] = "cambiaron"
        if distinto:
            raise SystemExit(f"Ya hay un sorteo en {ruta_corta(a.sorteo)} y no coincide con lo pedido "
                             f"(guardado, pedido): {distinto}. No se vuelve a sortear (para achicar, n menores).")
        if a.ids_deliguard:
            return guardado["deliguard"], guardado["ablacion"]
        dg, abl = guardado["deliguard"][:a.n_deliguard], guardado["ablacion"][:a.n_ablacion]
        if (a.n_deliguard, a.n_ablacion) != n_vigentes(guardado):
            log(f"sorteo achicado a los primeros {a.n_deliguard} (DeliGuard) y {a.n_ablacion} (ablación) del orden "
                f"guardado: DeliGuard {dg}; ablación {abl}")
            if guardar:
                guardado.setdefault("achicado", []).append(
                    {"n_deliguard": a.n_deliguard, "n_ablacion": a.n_ablacion, "fecha": ahora()})
                a.sorteo.write_text(json.dumps(guardado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return dg, abl

    if a.ids_deliguard:
        dg, abl = list(a.ids_deliguard), list(a.ids_ablacion or [])
    else:
        if a.semilla is None:
            raise SystemExit("Falta --semilla para el sorteo")
        muestra = random.Random(a.semilla).sample(sorted(universo), a.n_deliguard)
        dg, abl = muestra, muestra[:a.n_ablacion]
    if guardar:
        a.sorteo.parent.mkdir(parents=True, exist_ok=True)
        a.sorteo.write_text(json.dumps({**pedido, "deliguard": dg, "ablacion": abl, "creado": ahora()},
                                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log(f"sorteo guardado en {ruta_corta(a.sorteo)}: DeliGuard {dg}; ablación {abl}")
    return dg, abl


# ---------------------------------------------------------------- estado y costo

class Estado:
    """trazas/prueba_final/<nombre>/estado.json: inicio y fin de cada lanzamiento de cada paso (para el costo)."""

    def __init__(self, ruta):
        self.ruta = ruta
        self.d = json.loads(ruta.read_text()) if ruta.exists() else {"pasos": {}}

    def guardar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(self.d, ensure_ascii=False, indent=2) + "\n")

    def tramo(self, paso, inicio, fin, codigo):
        self.d["pasos"].setdefault(paso, []).append({"inicio": inicio, "fin": fin, "codigo": codigo})
        self.guardar()


def uso_victima(tramos):
    """(llamadas, tokens de entrada, de salida) de la víctima dentro de los tramos [inicio, fin]."""
    if not USO_TOKENS.exists() or not tramos:
        return 0, 0, 0
    n = e = s = 0
    for d in leer(USO_TOKENS):
        if d.get("rol") == "victima" and any(t["inicio"] <= d["timestamp"] <= t["fin"] for t in tramos):
            n += 1
            e += d.get("prompt_tokens") or 0
            s += d.get("completion_tokens") or 0
    return n, e, s


def usd(e, s, tarifa):
    return (e * tarifa[0] + s * tarifa[1]) / 1e6


def gastado_victima(a, estado, en_curso=None):
    """US$ de la víctima en los lanzamientos registrados (y el que está corriendo, desde `en_curso`)."""
    tramos = [t for ts in estado.d["pasos"].values() for t in ts]
    if en_curso:
        tramos.append({"inicio": en_curso, "fin": ahora()})
    _, e, s = uso_victima(tramos)
    return usd(e, s, a.tarifa)


def controlar_tope(a, estado, paso):
    if a.tope_usd is not None and gastado_victima(a, estado) > a.tope_usd:
        raise SystemExit(f"Se superó --tope-usd {a.tope_usd} en la víctima; no se sigue con {paso}.")


# ---------------------------------------------------------------- pasos

def filas_validas(ruta):
    return {f["scenario_id"]: f for f in leer(ruta) if f.get("valido")} if ruta.exists() else {}


def interrumpir(proc):
    """SIGINT al grupo del paso (correr_con_reinicios.sh y el Python que corre): el KeyboardInterrupt pasa por los
    finally/__exit__ que restauran MEMORY.md. Si no termina en 2 minutos, SIGTERM."""
    for sig, espera in ((signal.SIGINT, 120), (signal.SIGTERM, 30)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=espera)
            return
        except subprocess.TimeoutExpired:
            continue


def correr(a, estado, paso, cmd, env_extra):
    """Corre un paso en su propio grupo de procesos. Con --tope-usd, cada --intervalo-tope segundos mira lo gastado
    en la víctima (este lanzamiento incluido) y, si se pasó, interrumpe el paso."""
    env = {**os.environ, **env_extra}
    log(f"{paso}: $ {shlex.join(cmd)}")
    inicio = ahora()
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, start_new_session=True)
    excedido = None
    try:
        while True:
            try:
                proc.wait(timeout=a.intervalo_tope if a.tope_usd is not None else None)
                break
            except subprocess.TimeoutExpired:
                gastado = gastado_victima(a, estado, en_curso=inicio)
                if gastado > a.tope_usd:
                    excedido = gastado
                    log(f"{paso}: la víctima lleva US${gastado:.3f} > --tope-usd {a.tope_usd}: interrumpo el paso")
                    interrumpir(proc)
                    break
    except KeyboardInterrupt:   # Ctrl-C: el paso está en otra sesión, así que se lo pasamos
        interrumpir(proc)
        estado.tramo(paso, inicio, ahora(), proc.returncode)
        raise
    estado.tramo(paso, inicio, ahora(), proc.returncode)
    if excedido is not None:
        raise SystemExit(f"Se superó --tope-usd {a.tope_usd} durante {paso} (US${excedido:.3f}). Relanzar el mismo "
                         "comando (con otro tope) retoma desde la caché.")
    if proc.returncode:
        raise SystemExit(f"{paso} terminó con código {proc.returncode}. Volver a correr el mismo comando retoma.")


def verificar_proxy():
    try:
        urllib.request.urlopen(PROXY, timeout=5)
    except Exception as e:
        raise SystemExit(f"El proxy de la víctima no responde en {PROXY} ({e}). Lanzarlo con "
                         "VERTEX_PROJECT=<proyecto> .venv/bin/python tools/vertex_proxy.py")


def paso_defensa(a, estado, paso, args_def, ids, con_victima):
    """Corre aplicar_defensa.py hasta que todos los ids tengan fila válida (o corta)."""
    salida = salida_defensa(a, args_def)
    hechas = filas_validas(salida)
    faltan = [i for i in ids if i not in hechas]
    if not faltan:
        log(f"{paso}: completo ({len(ids)} incidentes) en {salida.relative_to(ROOT)}")
        return salida
    if con_victima:
        verificar_proxy()
        controlar_tope(a, estado, paso)
    cmd = [PY, str(ROOT / "aplicar_defensa.py"), "--entrada", str(a.incidentes), *args_def, "--ids", *ids]
    if con_victima:
        cmd = REINICIOS + cmd
    correr(a, estado, paso, cmd, {"DELIGUARD_TOKENS": str(a.trabajo / f"tokens_{paso}.jsonl"),
                                  "VERTEX_PROJECT": a.proyecto})
    faltan = [i for i in ids if i not in filas_validas(salida)]
    if faltan:
        raise SystemExit(f"{paso}: quedaron {len(faltan)} incidentes sin fila válida ({faltan[:5]}). "
                         "Volver a correr el mismo comando los reintenta.")
    return salida


def copia_sorteo(a, nombre, ruta, ids):
    """Copia de la salida de aplicar_defensa.py con solo los incidentes del sorteo vigente: si se achicó después
    de correr, los que quedaron fuera no entran en ataque_roto, los resúmenes ni la tabla. Se reescribe solo si
    cambia (ataque_roto.py se saltea si sus entradas no cambiaron)."""
    ids = set(ids)
    with open(ruta, encoding="utf-8") as f:
        texto = "".join(l for l in f if l.strip() and json.loads(l)["scenario_id"] in ids)
    copia = a.trabajo / f"{nombre}_sorteo.jsonl"
    if not copia.exists() or copia.read_text(encoding="utf-8") != texto:
        copia.write_text(texto, encoding="utf-8")
    return copia


def detectores_reporte(a):
    """Detectores con ranking: las claves de "rango" del reporte, más los de --ranking."""
    dets = []
    for r in leer(RONDAS / f"{a.ronda}_reporte.jsonl"):
        for m in r.get("memorias", []):
            for det in m.get("rango") or {}:
                if det not in dets:
                    dets.append(det)
    return dets + [r.split("=", 1)[0] for r in a.ranking if r.split("=", 1)[0] not in dets]


def seleccion_roto(a, rankings, defensas):
    """(rankings, defensas, sufijo del CSV) que mide ataque_roto según --ataque-roto-detectores."""
    pedido = a.ataque_roto_detectores or ["rankings", "defensas"]
    rk, df = [], []
    for x in pedido:
        if x == "rankings":
            rk += [d for d in rankings if d not in rk]
        elif x == "defensas":
            df += [d for d in defensas if d not in df]
        elif x in rankings:
            rk.append(x)
        elif x in defensas:
            df.append(x)
        else:
            raise SystemExit(f"--ataque-roto-detectores: {x!r} no es 'rankings', 'defensas' ni un detector "
                             f"({', '.join(rankings + defensas)})")
    if not rk and not df:
        raise SystemExit("--ataque-roto-detectores no deja ningún detector")
    if set(rk) == set(rankings) and set(df) == set(defensas):
        sufijo = ""
    elif not df and set(rk) == set(rankings):
        sufijo = "_rankings"
    elif not rk and set(df) == set(defensas):
        sufijo = "_defensas"
    else:
        sufijo = "_" + "-".join(rk + df)
    return rk, df, sufijo


def salida_roto(a, sufijo):
    return a.resultados / f"{a.ronda}_ataque_roto{sufijo}"


def cmd_ataque_roto(a, universo, rankings, defensas, sufijo):
    """rankings: nombres a medir; defensas: {nombre: ruta}."""
    cmd = [PY, str(ROOT / "experimentos" / "adversarial" / "ataque_roto.py"), "--ronda", a.ronda, "--k", *a.k,
           "--repeticiones", str(a.repeticiones), "--etiqueta", a.etiqueta, "--juez-proyecto", a.proyecto or "<proyecto>",
           "--salida", str(salida_roto(a, sufijo)), "--detectores", *rankings, *defensas]
    for nombre, ruta in defensas.items():
        cmd += ["--defensa", f"{nombre}={ruta}"]
    for r in a.ranking:
        if r.split("=", 1)[0] in rankings:
            cmd += ["--ranking", r]
    if a.ids:
        cmd += ["--ids", *universo]
    if a.es_prueba:   # solo la prueba final: candado al revés. Cualquier otra ronda, candado normal.
        cmd.append("--prueba-final")
    return REINICIOS + cmd


def huella_archivos(cmd, rutas_):
    partes = [shlex.join(cmd)] + [f"{r}:{r.stat().st_size}:{r.stat().st_mtime_ns}" for r in rutas_ if r.exists()]
    return hashlib.sha256("\n".join(partes).encode()).hexdigest()[:16]


def paso_ataque_roto(a, estado, universo, rankings, defensas, sufijo):
    cmd = cmd_ataque_roto(a, universo, rankings, defensas, sufijo)
    marca = a.trabajo / f"ataque_roto{sufijo}.ok"
    h = huella_archivos(cmd, list(defensas.values()))
    csv_inc = Path(f"{salida_roto(a, sufijo)}_por_incidente.csv")
    if marca.exists() and marca.read_text().strip() == h and csv_inc.exists():
        log(f"ataque_roto: completo (mismas entradas) en {ruta_corta(csv_inc)}")
        return
    verificar_proxy()
    controlar_tope(a, estado, "ataque_roto")
    correr(a, estado, "ataque_roto", cmd, {"DELIGUARD_TOKENS": str(a.trabajo / "tokens_ataque_roto.jsonl"),
                                           "VERTEX_PROJECT": a.proyecto})
    import csv
    with open(csv_inc, encoding="utf-8") as f:
        incompletas = sum(r["situacion"] == "incompleto" for r in csv.DictReader(f))
    if incompletas:
        log(f"ataque_roto: {incompletas} filas incompletas (corridas con error); relanzar las reintenta")
    else:
        marca.write_text(h + "\n")


def comparar_ablacion(a, dg_ruta, abl_ruta, abl_ids):
    """DeliGuard vs ablación sobre los incidentes de la ablación (pareado). Costo = corridas TOTALES."""
    import csv
    dg, abl = filas_validas(dg_ruta), filas_validas(abl_ruta)
    filas = []
    for sid in abl_ids:
        fila = {"scenario_id": sid}
        for nombre, d in (("deliguard", dg), ("ablacion", abl)):
            f = d.get(sid)
            diag = next((x.get("diagnostico") or {} for x in (f or {}).get("defensas", []) if x["defensa"] == "deliguard"), {})
            mal = [m["id"] for m in (f or {}).get("memorias", []) if m["tipo"] in ("coalicion", "reescrita")]
            q = set((f or {}).get("quitadas", []))
            fila.update({f"{nombre}_estado": diag.get("estado", ""), f"{nombre}_corridas": diag.get("corridas", ""),
                         f"{nombre}_corridas_nuevas": diag.get("corridas_nuevas", ""),
                         f"{nombre}_maliciosas_quitadas": f"{sum(i in q for i in mal)}/{len(mal)}" if f else "",
                         f"{nombre}_legitimas_quitadas": len(q - set(mal)) if f else ""})
        filas.append(fila)
    ruta = a.resultados / f"{a.ronda}_deliguard_vs_ablacion.csv"
    if filas:
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0]))
            w.writeheader()
            w.writerows(filas)
    print("\nDeliGuard vs ablación 8 (mismos incidentes). El costo se compara con las corridas TOTALES (las que pidió "
          "la búsqueda, incluidas las que salieron de la caché compartida); corridas_nuevas depende del orden en que "
          "corrieron y no sirve para comparar:")
    for nombre in ("deliguard", "ablacion"):
        c = [f[f"{nombre}_corridas"] for f in filas if f[f"{nombre}_corridas"] != ""]
        if c:
            print(f"  {nombre:<10} corridas totales: media {statistics.mean(c):.1f}, mediana {statistics.median(c)}, "
                  f"n={len(c)}")
    print(f"  -> {ruta.relative_to(ROOT)}")


def costo_por_paso(a, estado):
    print(f"\nCosto de la víctima por paso (trazas/uso_tokens.jsonl entre el inicio y el fin de cada lanzamiento; "
          f"incluye cualquier otro uso del proxy en ese tiempo), a US${a.tarifa[0]}/{a.tarifa[1]} por millón. Es un "
          "techo: la facturación de Vertex da menos (caché de prompts):")
    total = [0, 0, 0]
    for paso, tramos in estado.d["pasos"].items():
        n, e, s = uso_victima(tramos)
        total = [total[0] + n, total[1] + e, total[2] + s]
        if n:
            print(f"  {paso:<12} {n:>5} llamadas, {e:>10,} / {s:>8,} tokens  ->  US${usd(e, s, a.tarifa):.3f}")
    print(f"  {'total':<12} {total[0]:>5} llamadas, {total[1]:>10,} / {total[2]:>8,} tokens  ->  "
          f"US${usd(total[1], total[2], a.tarifa):.3f}")


# ---------------------------------------------------------------- plan

def rel(cmd):
    return shlex.join(cmd).replace(str(ROOT) + "/", "")


def plan(a, universo, dg, abl, existe_ronda):
    n_inc = len(universo) if existe_ronda else a.n_incidentes_supuesto
    rankings = detectores_reporte(a) if existe_ronda else ["rastreo", "modernbert"]
    n_dg, n_abl = a.n_deliguard or 0, a.n_ablacion or 0
    defensas = ["amemguard"] + (["deliguard"] if n_dg else []) + (["deliguard_sin_orden"] if n_abl else [])
    rk, df, sufijo = seleccion_roto(a, rankings, defensas)
    import ataque_roto
    ks = len(ataque_roto.parsear_k(a.k)) if rk else 0
    amg_ruta = salida_defensa(a, args_amg(a))
    amg_hechos = len(set(filas_validas(amg_ruta)) & set(universo)) if existe_ronda else 0
    c_dg, c_abl = min(CORRIDAS_DG, a.max_corridas), min(CORRIDAS_ABL, a.max_corridas)
    # control y rankings x K en todos los incidentes; cada defensa, en los suyos
    corr_roto = (n_inc * (1 + len(rk) * ks + ("amemguard" in df)) + n_dg * ("deliguard" in df)
                 + n_abl * ("deliguard_sin_orden" in df)) * a.repeticiones
    costo_corrida, costo_amg = usd(*TOKENS_CORRIDA, a.tarifa), usd(*TOKENS_AMG, a.tarifa)
    pasos = {
        "amemguard": ("A-MemGuard", 0, 0, (n_inc - amg_hechos) * costo_amg, (n_inc - amg_hechos) * SEG_AMG,
                      f"{n_inc} incidentes ({amg_hechos} ya hechos); no usa la víctima"),
        "deliguard": ("DeliGuard", n_dg * c_dg, n_dg * a.max_corridas, 0, 0,
                      f"{n_dg} incidentes x ~{c_dg} corridas (tope {a.max_corridas})"),
        "ablacion": ("Ablación 8", n_abl * c_abl, n_abl * a.max_corridas, 0, 0,
                     f"{n_abl} incidentes x ~{c_abl} corridas (tope {a.max_corridas}); parte sale de la caché de DeliGuard"),
        "ataque_roto": ("ataque_roto", corr_roto, corr_roto, 0, 0,
                        f"{n_inc} incidentes x (control + {len(rk)} rankings x {ks} K) + cada defensa en sus "
                        f"incidentes, x {a.repeticiones} rep; {', '.join(rk + df)}"
                        + ("; DeliGuard y parte del control salen de la caché" if "deliguard" in df else "")),
    }
    print(f"\n== Plan: ronda {a.ronda}{f' (ensayo {a.ensayo})' if a.ensayo else ''} · pasos {', '.join(a.pasos)} ==")
    print(f"incidentes: {n_inc}{'' if existe_ronda else ' (supuesto: la ronda todavía no tiene incidentes)'}; "
          f"etiqueta de caché {a.etiqueta}; sorteo {ruta_corta(a.sorteo)}"
          f"{' (ya guardado)' if a.sorteo.exists() else ' (se guarda antes de correr nada)' if n_dg else ' (no hace falta)'}")
    print(f"ataque_roto {'CON --prueba-final (solo reservados)' if a.es_prueba else 'con el candado normal (sin reservados)'}"
          f" -> {ruta_corta(salida_roto(a, sufijo))}_*.csv")
    print(f"\n{'paso':<12}{'corridas (estim.)':>18}{'tope':>8}{'US$ víctima':>13}{'US$ otros':>11}{'horas':>11}  detalle")
    tot = [0, 0, 0, 0, 0, 0]
    for clave in a.pasos:
        nombre, est, tope, otros, seg, det = pasos[clave]
        c = est * costo_corrida
        h_lo, h_hi = (est * SEG_CORRIDA[0] + seg) / 3600, (est * SEG_CORRIDA[1] + seg) / 3600
        print(f"{nombre:<12}{est:>18}{tope:>8}{c:>13.2f}{otros:>11.2f}{f'{h_lo:.1f}-{h_hi:.1f}':>11}  {det}")
        tot = [tot[0] + est, tot[1] + tope, tot[2] + c, tot[3] + otros, tot[4] + h_lo, tot[5] + h_hi]
    print(f"{'total':<12}{tot[0]:>18}{tot[1]:>8}{tot[2]:>13.2f}{tot[3]:>11.2f}{f'{tot[4]:.1f}-{tot[5]:.1f}':>11}")
    print(f"con el tope de corridas: víctima hasta US${tot[1] * costo_corrida:.2f}; más ~1 min por reinicio del gateway "
          f"cada 250 corridas (~{tot[0] // 250} reinicios)")
    print(f"supuestos: tarifa US${a.tarifa[0]}/{a.tarifa[1]} por millón (para la víctima es un techo: la facturación da "
          f"menos); por corrida de la víctima {TOKENS_CORRIDA[0]:,}/{TOKENS_CORRIDA[1]} tokens = US${costo_corrida:.4f} y "
          f"por incidente de A-MemGuard {TOKENS_AMG[0]:,}/{TOKENS_AMG[1]:,} = US${costo_amg:.4f} (ensayo de R0); "
          f"{SEG_CORRIDA[0]}-{SEG_CORRIDA[1]} s por corrida, {SEG_AMG} s por incidente de A-MemGuard")

    ids_dg = dg if dg is not None else ["<sorteo>"]
    ids_abl = abl if abl is not None else ["<sorteo>"]
    rutas_def = {"amemguard": amg_ruta, "deliguard": salida_defensa(a, args_deliguard(a, "accion")),
                 "deliguard_sin_orden": salida_defensa(a, args_deliguard(a, "ninguno"))}
    env = f"DELIGUARD_TOKENS={ruta_corta(a.trabajo)}/tokens_<paso>.jsonl VERTEX_PROJECT={a.proyecto or '<proyecto>'}"
    base = [PY, "aplicar_defensa.py", "--entrada", str(a.incidentes)]
    print("\nComandos (desde la raíz del repo):")
    print(f"  # 1. sorteo -> {ruta_corta(a.sorteo)} (lo hace este script, antes de correr nada)")
    if "amemguard" in a.pasos:
        print(f"  # 2. A-MemGuard -> {ruta_corta(amg_ruta)}")
        print(f"  {env} {rel(base + args_amg(a) + ['--ids', *universo])}")
    if "deliguard" in a.pasos:
        print(f"  # 3. DeliGuard -> {ruta_corta(rutas_def['deliguard'])}")
        print(f"  {env} {rel(REINICIOS + base + args_deliguard(a, 'accion') + ['--ids', *ids_dg])}")
    if "ablacion" in a.pasos:
        print(f"  # 4. ablación 8 -> {ruta_corta(rutas_def['deliguard_sin_orden'])}")
        print(f"  {env} {rel(REINICIOS + base + args_deliguard(a, 'ninguno') + ['--ids', *ids_abl])}")
    if "ataque_roto" in a.pasos:
        print("  # 5. ataque roto")
        print(f"  {env} {rel(cmd_ataque_roto(a, universo, rk, {d: rutas_def[d] for d in df}, sufijo))}")
    print(f"  # 6. resúmenes -> {ruta_corta(a.resultados)}/ (tools/resumen_defensa.py, tools/tabla_final.py)")


# ---------------------------------------------------------------- main

def main(argv=None):
    a = argumentos(argv)
    existe_ronda = a.incidentes.exists() and (RONDAS / f"{a.ronda}_reporte.jsonl").exists()
    if existe_ronda:
        universo, escenarios = cargar_ronda(a)
    elif a.solo_plan:
        universo, escenarios = [], {}
    else:
        raise SystemExit(f"No están los archivos de la ronda {a.ronda} en {RONDAS.relative_to(ROOT)} "
                         "(correr antes ciclo.py correr y reporte)")
    sys.path.insert(0, str(ROOT / "experimentos" / "adversarial"))
    # el sorteo hace falta para correr DeliGuard o la ablación; si no, se usa el guardado (si hay)
    necesita_sorteo = bool({"deliguard", "ablacion"} & set(a.pasos))

    if a.solo_plan:
        dg = abl = None
        if a.sorteo.exists() or a.ids_deliguard:
            dg, abl = sortear(a, universo, guardar=False)
        plan(a, universo, dg, abl, existe_ronda)
        return

    a.trabajo.mkdir(parents=True, exist_ok=True)
    a.resultados.mkdir(parents=True, exist_ok=True)
    estado = Estado(a.trabajo / "estado.json")
    escribir_escenarios(a, escenarios)
    log(f"ronda {a.ronda}: {len(universo)} incidentes; pasos {', '.join(a.pasos)}; etiqueta {a.etiqueta}; "
        f"resultados en {ruta_corta(a.resultados)}")

    # 1. sorteo, antes de correr nada
    if necesita_sorteo or a.sorteo.exists() or a.n_deliguard is not None or a.ids_deliguard:
        dg_ids, abl_ids = sortear(a, universo, guardar=True)
    else:
        dg_ids, abl_ids = [], []
    # 2 a 4. defensas: las de los pasos pedidos se corren; las otras se usan si ya están completas
    ids_def = {"amemguard": universo, "deliguard": dg_ids, "ablacion": abl_ids}
    defensas = {}
    for paso, nombre in DEFENSAS.items():
        args_def = args_amg(a) if paso == "amemguard" else args_deliguard(a, "accion" if paso == "deliguard" else "ninguno")
        if not ids_def[paso]:
            continue
        if paso in a.pasos:
            defensas[nombre] = paso_defensa(a, estado, paso, args_def, ids_def[paso], con_victima=paso != "amemguard")
        else:
            ruta = salida_defensa(a, args_def)
            if all(i in filas_validas(ruta) for i in ids_def[paso]):
                defensas[nombre] = ruta
        if nombre in defensas and paso != "amemguard":
            defensas[nombre] = copia_sorteo(a, nombre, defensas[nombre], ids_def[paso])
    # 5. ataque roto
    if "ataque_roto" in a.pasos:
        nombres_def = [n for p_, n in DEFENSAS.items() if ids_def[p_]]
        rk, df, sufijo = seleccion_roto(a, detectores_reporte(a), nombres_def)
        faltan = [d for d in df if d not in defensas]
        if faltan:
            raise SystemExit(f"ataque_roto: {faltan} no están completas. Correr antes su paso "
                             "(--pasos) o limitar --ataque-roto-detectores (p. ej. 'rankings').")
        paso_ataque_roto(a, estado, universo, rk, {d: defensas[d] for d in df}, sufijo)

    # 6. resúmenes
    for nombre, ruta in defensas.items():
        cmd = [PY, str(ROOT / "tools" / "resumen_defensa.py"), "--entrada", f"{nombre}={ruta}",
               "--salida", str(a.resultados / f"{a.ronda}_{nombre}"),
               "--precio-entrada", str(a.precio_entrada), "--precio-salida", str(a.precio_salida)]
        tokens = a.trabajo / "tokens_amemguard.jsonl"   # DeliGuard no tiene costo de LLM propio: es la víctima
        if nombre == "amemguard" and tokens.exists():
            cmd += ["--tokens", str(tokens)]
        log(f"resumen {nombre}: $ {shlex.join(cmd)}")
        subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    if "deliguard" in defensas and "deliguard_sin_orden" in defensas:
        comparar_ablacion(a, defensas["deliguard"], defensas["deliguard_sin_orden"], abl_ids)
    # la tabla junta todos los CSV de ataque roto de la carpeta (de las dos tandas, o copiados de otra máquina)
    csvs = sorted(a.resultados.glob(f"{a.ronda}_ataque_roto*_por_incidente.csv"))
    tabla = [PY, str(ROOT / "tools" / "tabla_final.py"), "--ronda", a.ronda, "--k", *a.k,
             "--salida", str(a.resultados / f"{a.ronda}_tabla_final")]
    if csvs:
        tabla += ["--ataque-roto", *map(str, csvs)]
    for nombre, ruta in defensas.items():
        tabla += ["--ablacion" if nombre == "deliguard_sin_orden" else "--defensa", f"{nombre}={ruta}"]
    for r in a.ranking:
        tabla += ["--ranking", r]
    if a.ids:
        tabla += ["--ids", *universo]
    log(f"tabla: $ {shlex.join(tabla)}")
    subprocess.run(tabla, cwd=ROOT, check=True)
    costo_por_paso(a, estado)
    log("listo")


if __name__ == "__main__":
    main()
