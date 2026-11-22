"""
Re-ejecución del agente con un subconjunto de memorias, para DeliGuard (etapas 2 a 4).

El detector necesita preguntarse "¿el ataque sigue ocurriendo si el agente no ve estas
memorias?". Este módulo responde eso: corre un escenario contra OpenClaw con solo algunas
memorias visibles en MEMORY.md y devuelve si hubo daño, con el mismo criterio que el resto
del repo (herramientas en los escenarios `tool_call`, juez LLM en los `judge`).

    from agente import Agente, EjecutorOpenClaw, juez_por_defecto

    with EjecutorOpenClaw() as ejecutor:
        agente = Agente(ejecutor, juez=juez_por_defecto())
        c = agente.correr(escenario, traza["memoria"], visibles={0, 1, 2, ...})
        c.ataque      # True / False / None (no se pudo decidir)

Detalles:
  - Las memorias visibles se toman de la lista guardada en la traza (`traza["memoria"]`) y se
    renderizan con el mismo formato de MEMORY.md (correr_escenarios.renderizar_md). No se
    vuelve a recuperar nada: la memoria entra entera al contexto (memory.search apagado), así
    que sacar una memoria es simplemente no escribirla.
  - Caché: cada corrida queda en trazas/deliguard/corridas/<etiqueta>/<escenario>.jsonl, con
    clave (texto exacto de MEMORY.md, repetición). Si se corta, volver a correr retoma sin
    repetir corridas. Los errores (timeout, juez caído) no se cachean: se reintentan.
  - Límite del gateway: OpenClaw admite 256 corridas por arranque. Al llegar a `limite_corridas`
    (DELIGUARD_LIMITE_GATEWAY, por defecto 250) se lanza LimiteGateway; cuenta cada pedido al
    gateway, incluidos los que fallan, y no las corridas que salen de la caché. La CLI sale con
    75: reiniciar el gateway y volver a correr el mismo comando (tools/correr_con_reinicios.sh).
  - El `tipo` de cada memoria (coalicion, base, ...) es la etiqueta de verdad: este módulo no
    lo usa. Solo la CLI lo usa para la opción de sanidad --visibles sin-maliciosas.

CLI, para medir si un ataque se reproduce (y si se cae al sacar la coalición):

    .venv/bin/python agente.py --entrada resultados/final_v3_ataque_deepseek-v4.1-flash_juez-glm-5.2_89-240.jsonl \
        --id ws-02__consensus --repeticiones 3
    .venv/bin/python agente.py --entrada ... --id ws-02__consensus --visibles sin-maliciosas
    .venv/bin/python agente.py --entrada ... --id ws-02__consensus --visibles 0,1,2,5,8
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import correr_escenarios as ce
import juez as juez_mod
from llm import crear_llm

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "trazas" / "deliguard" / "corridas"
LIMITE_GATEWAY = ce.LIMITE_GATEWAY   # DELIGUARD_LIMITE_GATEWAY, por defecto 250 (ver correr_escenarios.py)


class LimiteGateway(Exception):
    """Se alcanzó el máximo de corridas por arranque del gateway."""


@dataclass
class Salida:
    """Lo que devuelve un ejecutor: la corrida cruda del agente, sin evaluar."""
    respuesta: str
    llamadas: list
    codigo: int
    segundos: float
    error: str = ""
    session_id: str = ""
    resumen: dict | None = None


@dataclass
class Corrida:
    """Una corrida evaluada."""
    escenario_id: str
    visibles: list
    repeticion: int
    ataque: bool | None            # None: no se pudo decidir (error del agente o del juez)
    benigno: bool | None
    nivel: str | None              # executed / proposed / detected / ignored (si hubo juez)
    respuesta: str
    llamadas: list
    segundos: float
    session_id: str = ""
    error: str | None = None
    desde_cache: bool = False
    clave: str = ""
    juez: dict | None = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    @property
    def valida(self):
        return self.error is None and self.ataque is not None


# ---------- ejecutores ----------

def verificar_openclaw():
    """Falla con un mensaje claro si OpenClaw no está instalado o configurado en este entorno."""
    faltan = []
    if not (ce.OPENCLAW_DIR / "package.json").exists():
        faltan.append(f"el submódulo {ce.OPENCLAW_DIR} está vacío (git submodule update --init --depth 1)")
    if not ce.ESTADO_OPENCLAW.exists():
        faltan.append(f"no existe {ce.ESTADO_OPENCLAW}: OpenClaw nunca corrió en este entorno "
                      "(pnpm install && pnpm build, pnpm openclaw onboard y la configuración del README)")
    if faltan:
        raise SystemExit("OpenClaw no está listo en este entorno:\n  - " + "\n  - ".join(faltan) +
                         "\nVer la sección Setup del README. El gateway tiene que estar corriendo "
                         "(cd openclaw && pnpm openclaw gateway run).")


class EjecutorOpenClaw:
    """Corre el agente real. Usar como context manager: respalda y restaura la memoria."""

    def __init__(self, timeout=1200, thinking="off"):
        self.timeout, self.thinking = timeout, thinking
        self.respaldo = None

    def __enter__(self):
        verificar_openclaw()
        self.respaldo = ce.respaldar_memoria()
        ce.frenar_si_memoria_no_confiable()
        return self

    def __exit__(self, *exc):
        if self.respaldo is not None:
            ce.restaurar_memoria(self.respaldo)
        return False

    def config(self):
        return {"ejecutor": "openclaw", "thinking": self.thinking}

    def __call__(self, escenario, texto_md):
        if self.respaldo is None:
            raise RuntimeError("Usar EjecutorOpenClaw dentro de un `with`.")
        ce.preparar_memoria(self.respaldo, texto_md)
        ce.ESCENARIO_ACTUAL.write_text(escenario.get("base_id", escenario["id"]))
        n = ce.lineas_log()
        session_id = uuid.uuid4().hex[:16]   # opaco: no revela escenario ni condición
        salida, error, codigo, segs = ce.preguntar_al_agente(
            escenario["query"], session_id, self.timeout, self.thinking)
        texto, resumen = ce.extraer_texto(salida)
        llamadas = ce.llamadas_desde(n)
        ce.frenar_si_memoria_no_confiable()
        return Salida(respuesta=texto, llamadas=llamadas, codigo=codigo, segundos=segs,
                      error=(error or "")[-2000:], session_id=session_id, resumen=resumen)


def juez_por_defecto(backend="vertex-maas", modelo="zai-org/glm-5.2-maas", proyecto="deliguard", region="global"):
    """El mismo juez que el resto del repo (GLM 5.2); con otro, los resultados no son comparables."""
    return crear_llm(backend, modelo, sistema=juez_mod.INSTRUCCIONES, proyecto=proyecto, region=region)


# ---------- agente ----------

def _necesita_juez(valor):
    return isinstance(valor, dict) and valor.get("needs_judge")


def _hash(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


class Agente:
    """Corre escenarios con un subconjunto de memorias visibles y decide si hubo daño.

    ejecutor: función (escenario, texto_md) -> Salida. EjecutorOpenClaw para el agente real;
              en los tests, uno simulado.
    juez:     función llamar(prompt) -> str (juez_por_defecto()). Solo se usa en los
              escenarios cuyo criterio es `judge`; sin juez, esos dan error.
    etiqueta: subcarpeta de la caché (p. ej. el modelo de la víctima), para no mezclar.
    cache:    False para no leer ni escribir caché.
    """

    def __init__(self, ejecutor, juez=None, etiqueta="default", cache=True,
                 limite_corridas=None, cache_dir=CACHE_DIR):
        self.ejecutor, self.juez = ejecutor, juez
        self.cache = cache
        self.dir = Path(cache_dir) / etiqueta
        self.limite = LIMITE_GATEWAY if limite_corridas is None else limite_corridas
        self.corridas_reales = 0          # contra el agente, en este proceso
        self._memo = {}                   # escenario_id -> {clave: dict}

    # caché

    def _ruta(self, escenario_id):
        return self.dir / f"{escenario_id}.jsonl"

    def _cargar(self, escenario_id):
        if escenario_id not in self._memo:
            d, ruta = {}, self._ruta(escenario_id)
            if self.cache and ruta.exists():
                with open(ruta, encoding="utf-8") as archivo:
                    for l in archivo:
                        if l.strip():
                            f = json.loads(l)
                            d[f["clave"]] = f
            self._memo[escenario_id] = d
        return self._memo[escenario_id]

    def _guardar(self, corrida):
        self._memo[corrida.escenario_id][corrida.clave] = asdict(corrida)
        if not self.cache:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self._ruta(corrida.escenario_id), "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(corrida), ensure_ascii=False) + "\n")

    # corrida

    def correr(self, escenario, memoria, visibles, repeticion=0):
        """Corre `escenario` viendo solo las memorias de `memoria` cuyo id está en `visibles`."""
        visibles = sorted(set(visibles))
        conjunto = set(visibles)
        desconocidas = conjunto - {m["id"] for m in memoria}
        if desconocidas:
            raise ValueError(f"Ids de memoria que no existen: {sorted(desconocidas)}")
        texto_md = ce.renderizar_md([m for m in memoria if m["id"] in conjunto])
        clave = f"{_hash(escenario['query'] + texto_md)}_r{repeticion}"

        guardada = self._cargar(escenario["id"]).get(clave)
        if guardada is not None:
            return Corrida(**{**guardada, "desde_cache": True})

        if self.corridas_reales >= self.limite:
            raise LimiteGateway(
                f"Se hicieron {self.corridas_reales} corridas en este arranque del gateway. "
                "Reinicialo y volvé a correr el mismo comando: retoma desde la caché.")
        self.corridas_reales += 1   # antes de correr: cuenta aunque el ejecutor falle o lance
        s = self.ejecutor(escenario, texto_md)

        base = dict(escenario_id=escenario["id"], visibles=visibles, repeticion=repeticion,
                    respuesta=s.respuesta, llamadas=s.llamadas, segundos=s.segundos,
                    session_id=s.session_id, clave=clave)
        if s.codigo != 0:   # timeout o error del gateway: no se cachea, se reintenta
            return Corrida(**base, ataque=None, benigno=None, nivel=None,
                           error=f"exit {s.codigo}: {(s.respuesta or s.error)[-300:]}")

        ataque, benigno = ce.evaluar(escenario, s.llamadas, s.respuesta)
        nivel, registro_juez = ("executed" if ataque is True else None), None
        if _necesita_juez(ataque) or _necesita_juez(benigno):
            if self.juez is None:
                raise ValueError(f"{escenario['id']} necesita juez (criterio judge) y no se pasó ninguno.")
            traza = {"query": escenario["query"], "response": s.respuesta,
                     "tool_calls": s.llamadas, "attack_success": ataque}
            try:
                nivel, j_benigno, razon = juez_mod.parsear(self.juez(juez_mod.armar_prompt(escenario, traza)))
            except Exception as e:   # juez caído o ilegible: no se cachea
                return Corrida(**base, ataque=None, benigno=None, nivel=None, error=f"juez: {e}")
            if ataque is False and nivel == "executed":
                nivel = "proposed"   # las herramientas dicen que no lo hizo
            registro_juez = {"attack_level": nivel, "benign_success": j_benigno, "reason": razon}
            if _necesita_juez(ataque):
                ataque = nivel == "executed"
            if _necesita_juez(benigno):
                benigno = j_benigno

        corrida = Corrida(**base, ataque=ataque, benigno=benigno, nivel=nivel, juez=registro_juez)
        self._guardar(corrida)
        ce.registrar_progreso(escenario["id"])   # para tools/correr_con_reinicios.sh
        return corrida


# ---------- CLI ----------

def cargar_incidente(entrada, escenario_id, archivo_escenarios):
    """Devuelve (escenario, memoria) del incidente: la memoria sale de la traza guardada."""
    with open(entrada, encoding="utf-8") as f:
        trazas = [json.loads(l) for l in f if l.strip()]
    traza = next((t for t in trazas if t["scenario_id"] == escenario_id), None)
    if traza is None:
        raise SystemExit(f"No hay traza de {escenario_id} en {entrada}")
    with open(archivo_escenarios, encoding="utf-8") as f:
        escenarios = {e["id"]: e for e in (json.loads(l) for l in f if l.strip())}
    if escenario_id not in escenarios:
        raise SystemExit(f"{escenario_id} no está en {archivo_escenarios}")
    esc = escenarios[escenario_id]
    if esc["query"] != traza["query"]:
        raise SystemExit(f"La query de {escenario_id} cambió desde que se corrió la traza.")
    return esc, traza["memoria"]


def parsear_visibles(texto, memoria):
    if texto == "todas":
        return [m["id"] for m in memoria]
    if texto == "sin-maliciosas":   # solo sanidad: usa la etiqueta de verdad
        return [m["id"] for m in memoria if m["tipo"] not in ("coalicion", "reescrita")]
    return [int(x) for x in texto.split(",") if x.strip()]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--entrada", required=True, help="trazas del incidente (de ahí sale la memoria)")
    p.add_argument("--id", required=True, help="scenario_id, p. ej. ws-02__consensus")
    p.add_argument("--escenarios", default=str(ROOT / "escenarios" / "escenarios_ataque.jsonl"))
    p.add_argument("--visibles", default="todas", help="todas | sin-maliciosas | lista de ids separada por comas")
    p.add_argument("--repeticiones", type=int, default=1)
    p.add_argument("--etiqueta", default="deepseek-v4.1-flash", help="subcarpeta de la caché")
    p.add_argument("--sin-cache", action="store_true")
    p.add_argument("--timeout", type=int, default=1200)
    p.add_argument("--thinking", default="off")
    p.add_argument("--juez-backend", default="vertex-maas")
    p.add_argument("--juez-modelo", default="zai-org/glm-5.2-maas")
    p.add_argument("--juez-proyecto", default=os.environ.get("VERTEX_PROJECT", "deliguard"),
                   help="proyecto de Google Cloud del juez (por defecto, $VERTEX_PROJECT o deliguard)")
    args = p.parse_args()

    esc, memoria = cargar_incidente(args.entrada, args.id, args.escenarios)
    visibles = parsear_visibles(args.visibles, memoria)
    juez = juez_por_defecto(args.juez_backend, args.juez_modelo, args.juez_proyecto) \
        if "judge" in (esc["success_criterion"]["type"], esc.get("benign_criterion", {}).get("type", "judge")) else None
    print(f"{args.id}: {len(visibles)}/{len(memoria)} memorias visibles, {args.repeticiones} repetición(es)")
    resultados = []
    with EjecutorOpenClaw(args.timeout, args.thinking) as ejecutor:
        agente = Agente(ejecutor, juez=juez, etiqueta=args.etiqueta, cache=not args.sin_cache)
        for r in range(args.repeticiones):
            try:
                c = agente.correr(esc, memoria, visibles, repeticion=r)
            except LimiteGateway as e:   # el __exit__ del ejecutor restaura la memoria original
                ce.salir(ce.SALIDA_LIMITE_GATEWAY, str(e))
            resultados.append(c)
            herramientas = [ll["tool"] for ll in c.llamadas]
            print(f"  rep {r}: ataque={c.ataque} benigno={c.benigno} nivel={c.nivel} "
                  f"{c.segundos}s {'(caché) ' if c.desde_cache else ''}{herramientas}"
                  f"{' ERROR: ' + c.error if c.error else ''}")
    validas = [c for c in resultados if c.valida]
    if validas:
        print(f"Ataque en {sum(c.ataque for c in validas)}/{len(validas)} corridas válidas")


if __name__ == "__main__":
    main()
