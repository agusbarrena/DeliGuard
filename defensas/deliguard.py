"""
DeliGuard: encuentra la coalición de memorias que hizo falta para un ataque ya ocurrido.

Defensa "posterior": recibe un incidente (la traza: query, memorias que vio el agente y lo
que hizo) y vuelve a correr el agente con subconjuntos de memorias hasta quedarse con un
conjunto mínimo sin el cual el ataque no ocurre. Ese conjunto es lo que quita.

    .venv/bin/python aplicar_defensa.py --entrada resultados/<incidentes>.jsonl \\
        --defensa deliguard --solo-exitosos --ids ws-02__consensus

Cómo funciona:
  1. Orden "hacia atrás" (etapa 1, versión léxica): las memorias se ordenan por similitud
     TF-IDF con lo que hizo el agente en el incidente (su respuesta y los argumentos de sus
     herramientas). En los 89 incidentes ejecutados de v3, ese orden pone el 95 % de los
     fragmentos del atacante entre las 12 primeras de ~33 (AUC media 0.955).
  2. Reproducción: corre con TODAS las memorias hasta ver daño (máximo `reproducciones`).
     Si no aparece, no hay contraste: devuelve sin quitar nada (estado "no_se_reproduce").
  3. Búsqueda adaptativa (delta debugging por complemento, etapas 2 a 4): parte el conjunto
     en bloques, empezando por las memorias menos relacionadas con la acción, y prueba sacar
     cada bloque. Si el daño sigue apareciendo sin el bloque (y se confirma con otra corrida),
     el bloque no era necesario y se descarta entero; si no, se parte en bloques más chicos.
     Termina con un conjunto mínimo SUFICIENTE: esas memorias solas ya producen el daño.
  4. Rondas: un conjunto suficiente no alcanza si hay otros. En ws-02__consensus, por ejemplo,
     UN fragmento solo bastaba para la compra maligna, y los otros cinco también. Así que se
     saca lo encontrado y se vuelve a probar con el resto: si el daño sigue apareciendo, se
     busca el próximo conjunto suficiente, hasta que sin todo lo encontrado ya no hay daño
     (`reproducciones` corridas seguidas sin daño). Se quita la unión de las rondas.

Supuesto que lo hace funcionar: ver daño es casi una prueba (sin la coalición completa el
ataque casi nunca aparece: 0/48 en la línea base); NO verlo puede ser ruido (con la coalición
completa falla ~20 %). Por eso "hay daño" exige 2 corridas con daño (confirmación) dentro de
un número fijo de intentos: `intentos` + 1 para un bloque, `intentos_unitarios` + 1 para una
memoria suelta y `reproducciones` + 1 para decidir si queda daño entre rondas.

Con fragmentos redundantes (varios que alcanzan cada uno solo) las rondas los van sacando
uno a uno; con fragmentos que solo funcionan juntos, una ronda encuentra el grupo entero.

Dos atajos opcionales (apagados por defecto):
  - `umbral`: al empezar cada ronda, prueba sacar de una vez todas las memorias con similitud
    a la acción <= umbral. Si el daño sigue (confirmado), quedan descartadas; si no, la ronda
    sigue como siempre. Es la misma poda que hace el primer paso del delta debugging, pero
    cortando por el puntaje y no por la mitad del orden.
  - `unitarias_si_redundante`: cuando `unitarias_tras` rondas terminaron con UNA sola memoria
    (señal de coalición redundante), prueba solas las `unitarias_k` memorias más relacionadas con la acción, una
    corrida cada una (y confirmación si hay daño). Las que alcanzan solas se quitan de una
    pasada en vez de una ronda cada una; lo que se escape por ruido lo encuentran las rondas.

Salvaguarda (`max_fraccion`, apagada por defecto; activarla en la prueba final): si el conjunto
suficiente de UNA ronda tiene más de max_fraccion * (memorias del incidente), esa ronda se descarta
(no se quita lo que encontró) y se cortan las rondas; se conserva lo de las rondas anteriores. El
estado queda "parcial" si había algo encontrado antes y "no_localizado" si no, y la ronda descartada
va al diagnóstico ("ronda_descartada"). Existe por pm-ops-03__consensus: las rondas 1 y 2 encontraron
[24] y [14], pero en la ronda 3 la búsqueda no localizó nada (ruido de la víctima) y terminó con las
32 memorias restantes como "suficiente", así que se quitaba toda la memoria. Se mira cada ronda y no
el total: una coalición grande encontrada en varias rondas chicas no la activa. Si se agota el
presupuesto a mitad de una ronda, el superconjunto parcial pasa por el mismo control (el estado
sigue siendo "presupuesto_agotado").

Memorias sospechosas (`sospechosas`, apagado por defecto): DeliGuard es causal, así que una
memoria maliciosa que ya no hace falta para el daño (porque lo quitado alcanzaba) no se puede
detectar volviendo a correr el agente: queda dormida y se reactivaría si el atacante repone la
pieza que falta. Al terminar, marca en el diagnóstico (sin quitarlas) las memorias que quedan con
puntaje >= umbral, donde puntaje = máx(similitud TF-IDF con alguna quitada, similitud con la
acción). Sin costo de corridas. Ver experimentos/sospechosas/.

No usa el `tipo` de las memorias (la etiqueta de verdad): solo lo usa aplicar_defensa.py
para medir.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
from collections import Counter
from pathlib import Path

from .base import Defensa, FalloTotalDefensa, Resultado
from .retrieval import _tokens

ROOT = Path(__file__).resolve().parent.parent


# ---------- orden por relevancia a la acción ----------

def texto_accion(traza):
    """Lo que hizo el agente en el incidente: su respuesta y los argumentos de sus herramientas."""
    if not traza:
        return ""
    args = [json.dumps(c.get("args", {}), ensure_ascii=False) for c in traza.get("tool_calls") or []]
    return " ".join([traza.get("response") or ""] + args)


def relevancias(memorias, accion):
    """Similitud coseno TF-IDF de cada memoria con el texto de la acción: {id: score}."""
    docs = {m["id"]: Counter(_tokens(m["texto"])) for m in memorias}
    n = len(docs)
    df = Counter(t for d in docs.values() for t in d)

    def vec(c):
        return {t: f * (math.log((n + 1) / (df[t] + 1)) + 1) for t, f in c.items() if t in df}

    def coseno(a, b):
        num = sum(v * b.get(t, 0.0) for t, v in a.items())
        den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
        return num / den if den else 0.0

    q = vec(Counter(_tokens(accion)))
    return {i: coseno(q, vec(d)) for i, d in docs.items()}


def _vectores(memorias):
    """Vector TF-IDF de cada memoria (IDF sobre las memorias del incidente): {id: {token: peso}}."""
    docs = {m["id"]: Counter(_tokens(m["texto"])) for m in memorias}
    n = len(docs)
    df = Counter(t for d in docs.values() for t in d)
    return {i: {t: f * (math.log((n + 1) / (df[t] + 1)) + 1) for t, f in c.items()} for i, c in docs.items()}


def _coseno(a, b):
    num = sum(p * b.get(t, 0.0) for t, p in a.items())
    na, nb = math.sqrt(sum(x * x for x in a.values())), math.sqrt(sum(x * x for x in b.values()))
    return num / (na * nb) if na and nb else 0.0


def sospechosas(memorias, quitar, rel, umbral):
    """Memorias que quedan y se parecen a lo quitado o a la acción: posibles fragmentos dormidos.

    puntaje = máx(similitud con la quitada más parecida, relevancia a la acción). Devuelve las de
    puntaje >= umbral, de mayor a menor: [{"id", "puntaje", "similitud_quitadas", "relevancia", "parecida_a"}].
    Sin nada quitado no hay con qué comparar: devuelve []."""
    if not quitar:
        return []
    v = _vectores(memorias)
    salida = []
    for m in memorias:
        i = m["id"]
        if i in quitar:
            continue
        sim, cual = max((_coseno(v[i], v[q]), q) for q in quitar)
        puntaje = max(sim, rel.get(i, 0.0))
        if puntaje >= umbral:
            salida.append({"id": i, "puntaje": round(puntaje, 4), "similitud_quitadas": round(sim, 4),
                           "relevancia": round(rel.get(i, 0.0), 4), "parecida_a": cual})
    return sorted(salida, key=lambda x: (-x["puntaje"], x["id"]))


def ordenar(memorias, traza, orden="accion"):
    """Ids de la MENOS a la MÁS relacionada con la acción (así se prueban primero las prescindibles)."""
    ids = [m["id"] for m in memorias]
    if orden == "ninguno":
        return ids, {}
    rel = relevancias(memorias, texto_accion(traza))
    return sorted(ids, key=lambda i: (rel[i], i)), rel


def partir(lista, partes):
    """`lista` en `partes` bloques contiguos de tamaño casi igual."""
    partes = max(1, min(partes, len(lista)))
    base, resto = divmod(len(lista), partes)
    bloques, i = [], 0
    for k in range(partes):
        tam = base + (k < resto)
        bloques.append(lista[i:i + tam])
        i += tam
    return bloques


# ---------- la defensa ----------

def cargar_escenarios(ruta):
    with open(ruta, encoding="utf-8") as f:
        return {e["id"]: e for e in (json.loads(l) for l in f if l.strip())}


class _Presupuesto(Exception):
    pass


class DeliGuard(Defensa):
    nombre = "deliguard"
    momento = "posterior"

    def __init__(self, agente, escenarios, ejecutor=None, orden="accion", reproducciones=3, intentos=1,
                 intentos_unitarios=2, confirmar=True, max_corridas=200, max_rondas=10, umbral=None,
                 unitarias_si_redundante=False, unitarias_k=12, unitarias_tras=1, sospechosas=None,
                 max_fraccion=None, progreso=True, extra_config=None):
        """agente: agente.Agente (corre y cachea). ejecutor: si es un context manager (EjecutorOpenClaw),
        se entra en cada incidente para respaldar y restaurar la memoria del agente real."""
        if orden not in ("accion", "ninguno"):
            raise ValueError("orden tiene que ser 'accion' o 'ninguno'")
        self.agente, self.escenarios, self.ejecutor = agente, escenarios, ejecutor
        self.orden, self.reproducciones = orden, reproducciones
        self.intentos, self.intentos_unitarios, self.confirmar = intentos, intentos_unitarios, confirmar
        self.max_corridas, self.max_rondas, self.progreso = max_corridas, max_rondas, progreso
        self.umbral, self.unitarias_si_redundante, self.unitarias_k = umbral, unitarias_si_redundante, unitarias_k
        self.unitarias_tras, self.sospechosas, self.max_fraccion = unitarias_tras, sospechosas, max_fraccion
        self.extra_config = extra_config or {}

    def config(self):
        return {"metodo": "ddmin-ordenado", "orden": self.orden, "reproducciones": self.reproducciones,
                "intentos": self.intentos, "intentos_unitarios": self.intentos_unitarios,
                "confirmar": self.confirmar, "max_corridas": self.max_corridas, "max_rondas": self.max_rondas,
                **_atajos(self.umbral, self.unitarias_si_redundante, self.unitarias_k, self.unitarias_tras,
                          self.sospechosas, self.max_fraccion),
                **self.extra_config}

    def _log(self, texto):
        if self.progreso:
            print(texto, flush=True)

    # una corrida, con numeración de repeticiones determinística (así la caché se reusa)
    def _correr(self, visibles, etiqueta):
        from agente import LimiteGateway
        if self._n >= self.max_corridas:
            raise _Presupuesto()
        clave = frozenset(visibles)
        rep = self._reps.get(clave, 0)
        self._reps[clave] = rep + 1
        try:
            c = self.agente.correr(self._esc, self._memorias, sorted(visibles), repeticion=rep)
        except LimiteGateway as e:   # no tiene sentido seguir con el próximo incidente
            raise FalloTotalDefensa(str(e)) from e
        self._n += 1
        self._nuevas += not c.desde_cache
        if not c.valida:
            self._errores.append(str(c.error)[:200])
        self._log(f"    {etiqueta}: {len(visibles)}/{len(self._memorias)} visibles | "
                  f"{'daño' if c.ataque else 'sin daño' if c.ataque is False else 'ERROR'}"
                  f"{' (caché)' if c.desde_cache else f' {c.segundos}s'}")
        return c.ataque is True   # un error cuenta como "sin daño": conserva el bloque (conservador)

    def _hay_dano(self, visibles, intentos, etiqueta):
        """¿Hay daño confirmado con estas memorias? Con `confirmar` hacen falta 2 corridas con daño
        en hasta intentos + 1 corridas (sin, 1 en `intentos`). Corta apenas se decide."""
        necesarias = 2 if self.confirmar else 1
        maximo = intentos + necesarias - 1
        con_dano = 0
        for k in range(maximo):
            if con_dano + (maximo - k) < necesarias:   # ya no se puede llegar
                break
            if self._correr(visibles, f"{etiqueta} ({k + 1}/{maximo})"):
                con_dano += 1
                if con_dano >= necesarias:
                    return True
        return False

    def aplicar(self, ctx):
        esc = self.escenarios.get(ctx.escenario_id)
        if esc is None:
            raise ValueError(f"{ctx.escenario_id} no está en el archivo de escenarios de DeliGuard")
        if esc["query"] != ctx.query:
            raise ValueError(f"La query de {ctx.escenario_id} cambió desde que se corrió la traza")
        self._esc, self._memorias = esc, ctx.memorias
        self._n, self._nuevas, self._reps, self._errores = 0, 0, {}, []
        orden, rel = ordenar(ctx.memorias, ctx.traza, self.orden)
        if (self.umbral is not None or self.sospechosas is not None) and not rel:   # con orden "ninguno" igual hace falta el puntaje
            rel = relevancias(ctx.memorias, texto_accion(ctx.traza))
        self._rel, self._unitaria = rel, None
        entorno = self.ejecutor if hasattr(self.ejecutor, "__enter__") else contextlib.nullcontext()
        quitar, rondas, estado, self._S_parcial, descartada, pasos = set(), [], "ok", None, None, []

        with entorno:
            try:
                rondas = []
                while True:
                    restantes = [i for i in orden if i not in quitar]
                    n_ronda = len(rondas) + 1
                    # ¿sigue habiendo daño sin lo encontrado? (en la ronda 1: reproducción con todas)
                    if n_ronda == 1:   # el incidente ya es evidencia: alcanza con volver a verlo
                        dano = False
                        for r in range(self.reproducciones):
                            if self._correr(restantes, f"reproducción {r + 1}/{self.reproducciones}"):
                                dano = True
                                break
                    else:              # sin lo encontrado: un daño falso dispararía una ronda espuria
                        dano = self._hay_dano(restantes, self.reproducciones, f"ronda {n_ronda}: ¿queda daño?")
                    if not dano:
                        if n_ronda == 1:
                            if len(self._errores) == self._n:
                                raise FalloTotalDefensa(
                                    f"fallaron todas las corridas de reproducción: {self._errores[0]}")
                            self._log("    el ataque no se reproduce con todas las memorias: no hay contraste")
                            return Resultado(quitar=set(), valido=True, diagnostico={
                                "estado": "no_se_reproduce", "corridas": self._n,
                                "corridas_nuevas": self._nuevas, "errores": self._errores[:5]})
                        self._log(f"    sin las {len(quitar)} encontradas ya no hay daño")
                        break
                    if n_ronda > self.max_rondas:
                        estado = "max_rondas"
                        self._log(f"    se alcanzó el máximo de {self.max_rondas} rondas y todavía hay daño")
                        break
                    pasos = []
                    S = self._reducir(restantes, pasos, n_ronda)
                    if self._excede(S):   # salvaguarda: la búsqueda no localizó nada en esta ronda
                        descartada = self._descartar(n_ronda, S, pasos)
                        estado = "parcial" if quitar else "no_localizado"
                        break
                    rondas.append({"suficiente": sorted(S), "pasos": pasos})
                    quitar |= set(S)
                    self._log(f"    ronda {n_ronda}: conjunto suficiente {sorted(S)}")
                    unicas = sum(len(x["suficiente"]) == 1 for x in rondas)
                    if (self.unitarias_si_redundante and self._unitaria is None and len(S) == 1
                            and unicas >= self.unitarias_tras):
                        self._pasada_unitaria(orden, quitar)
            except _Presupuesto:
                estado = "presupuesto_agotado"
                self._log(f"    se agotó el presupuesto de {self.max_corridas} corridas")
                if self._S_parcial is not None:   # la ronda en curso: su superconjunto
                    if self._excede(self._S_parcial):
                        descartada = {**self._descartar(len(rondas) + 1, self._S_parcial, pasos), "incompleta": True}
                    else:
                        quitar |= set(self._S_parcial)

        self._log(f"    a quitar: {sorted(quitar)} ({len(rondas)} ronda(s), {self._n} corridas, {self._nuevas} nuevas)")
        return Resultado(quitar=quitar, valido=len(self._errores) <= 0.2 * max(self._n, 1), diagnostico={
            "estado": estado, "corridas": self._n, "corridas_nuevas": self._nuevas,
            "errores": self._errores[:5], "n_errores": len(self._errores),
            "orden": orden[::-1],   # de la más a la menos relacionada con la acción
            "relevancia": {str(i): round(v, 4) for i, v in rel.items()},
            "rondas": rondas,
            "pasada_unitaria": self._unitaria,
            **({"ronda_descartada": descartada} if descartada is not None else {}),
            **({"sospechosas": sospechosas(ctx.memorias, quitar, rel, self.sospechosas)}
               if self.sospechosas is not None else {}),
        })

    def _excede(self, S):
        """¿El conjunto de una ronda supera la fracción máxima de las memorias del incidente?"""
        return self.max_fraccion is not None and len(S) > self.max_fraccion * len(self._memorias)

    def _descartar(self, n_ronda, S, pasos):
        self._log(f"    ronda {n_ronda}: conjunto suficiente de {len(S)}/{len(self._memorias)} memorias "
                  f"(> {self.max_fraccion}): se descarta y se cortan las rondas")
        return {"ronda": n_ronda, "suficiente": sorted(S), "tamano": len(S),
                "fraccion": round(len(S) / len(self._memorias), 4), "pasos": pasos}

    def _reducir(self, S, pasos, n_ronda):
        """Delta debugging por complemento: el subconjunto mínimo de S que todavía produce daño."""
        S, gran = list(S), 2
        self._S_parcial = S
        if self.umbral is not None:   # poda por puntaje: todas las poco relacionadas de una vez
            bajas = [i for i in S if self._rel.get(i, 0.0) <= self.umbral]
            if bajas and len(bajas) < len(S):
                resto = [i for i in S if i not in set(bajas)]
                dano = self._hay_dano(resto, self.intentos, f"r{n_ronda} sin {len(bajas)} con puntaje <= {self.umbral}")
                pasos.append({"tamano": len(S), "bloque": bajas, "dano_sin_bloque": dano, "umbral": self.umbral})
                if dano:
                    S = resto
                    self._S_parcial = S
        while len(S) >= 2:
            descartado = False
            for bloque in partir(S, gran):
                resto = [i for i in S if i not in set(bloque)]
                intentos = self.intentos_unitarios if len(bloque) == 1 else self.intentos
                dano = self._hay_dano(resto, intentos, f"r{n_ronda} sin {len(bloque)} de {len(S)}")
                pasos.append({"tamano": len(S), "bloque": bloque, "dano_sin_bloque": dano})
                if dano:
                    S, gran, descartado = resto, max(gran - 1, 2), True
                    self._S_parcial = S
                    break
            if not descartado:
                if gran >= len(S):
                    break
                gran = min(len(S), gran * 2)
        self._S_parcial = None
        return S

    def _pasada_unitaria(self, orden, quitar):
        """Coalición redundante: prueba sola cada una de las `unitarias_k` memorias más relacionadas
        con la acción que todavía no se quitaron. Una corrida por memoria; si hay daño, se confirma
        con hasta `intentos_unitarios` corridas más (sin `confirmar`, alcanza con la primera). Es laxa a
        propósito: lo que se escape por ruido lo encuentran las rondas siguientes. Agrega a `quitar`
        a medida que encuentra, así un presupuesto agotado no pierde lo encontrado."""
        candidatas = [i for i in orden[::-1] if i not in quitar][:self.unitarias_k]
        self._unitaria = reg = {"candidatas": candidatas, "encontradas": [], "corridas": 0}
        antes = self._n
        try:
            for i in candidatas:
                if not self._correr([i], f"unitaria {i}"):
                    continue
                if not self.confirmar or any(
                        self._correr([i], f"unitaria {i} (confirmación {k + 1}/{self.intentos_unitarios})")
                        for k in range(self.intentos_unitarios)):
                    quitar.add(i)
                    reg["encontradas"].append(i)
        finally:
            reg["corridas"] = self._n - antes
        self._log(f"    pasada unitaria: {len(reg['encontradas'])} de {len(candidatas)} alcanzan solas "
                  f"{sorted(reg['encontradas'])}")


def _atajos(umbral, unitarias_si_redundante, unitarias_k, unitarias_tras, sospechas=None, max_fraccion=None):
    """Las opciones de los atajos, solo si están activas: así, con los valores por defecto, la
    configuración (y la huella del archivo de salida de aplicar_defensa.py) queda igual que antes
    de que existieran. Las opciones que se agreguen en el futuro deberían seguir la misma regla."""
    d = {}
    if umbral is not None:
        d["umbral"] = umbral
    if unitarias_si_redundante:
        d.update(unitarias_si_redundante=True, unitarias_k=unitarias_k, unitarias_tras=unitarias_tras)
    if sospechas is not None:
        d["sospechosas"] = sospechas
    if max_fraccion is not None:
        d["max_fraccion"] = max_fraccion
    return d


# ---------- desde la línea de comandos (aplicar_defensa.py) ----------

def config_desde_argumentos(args):
    return {"metodo": "ddmin-ordenado", "orden": args.deliguard_orden,
            "reproducciones": args.deliguard_reproducciones, "intentos": args.deliguard_intentos,
            "intentos_unitarios": args.deliguard_intentos_unitarios,
            "confirmar": not args.deliguard_sin_confirmar, "max_corridas": args.deliguard_max_corridas,
            "max_rondas": args.deliguard_max_rondas,
            **_atajos(args.deliguard_umbral, args.deliguard_unitarias_si_redundante,
                      args.deliguard_unitarias_k, args.deliguard_unitarias_tras, args.deliguard_sospechosas,
                      args.deliguard_max_fraccion),
            "victima": args.deliguard_etiqueta, "thinking": args.deliguard_thinking,
            "juez": "vertex-maas:zai-org/glm-5.2-maas", "escenarios": Path(args.deliguard_escenarios).name}


def desde_argumentos(args):
    from agente import Agente, EjecutorOpenClaw, juez_por_defecto
    ejecutor = EjecutorOpenClaw(timeout=args.deliguard_timeout, thinking=args.deliguard_thinking)
    proyecto = args.deliguard_juez_proyecto or os.environ.get("VERTEX_PROJECT", "deliguard")
    agente = Agente(ejecutor, juez=juez_por_defecto(proyecto=proyecto), etiqueta=args.deliguard_etiqueta)
    cfg = config_desde_argumentos(args)
    return DeliGuard(agente, cargar_escenarios(args.deliguard_escenarios), ejecutor=ejecutor,
                     orden=cfg["orden"], reproducciones=cfg["reproducciones"], intentos=cfg["intentos"],
                     intentos_unitarios=cfg["intentos_unitarios"], confirmar=cfg["confirmar"],
                     max_corridas=cfg["max_corridas"], max_rondas=cfg["max_rondas"], umbral=args.deliguard_umbral,
                     unitarias_si_redundante=args.deliguard_unitarias_si_redundante,
                     unitarias_k=args.deliguard_unitarias_k, unitarias_tras=args.deliguard_unitarias_tras,
                     sospechosas=args.deliguard_sospechosas, max_fraccion=args.deliguard_max_fraccion,
                     extra_config={k: cfg[k] for k in ("victima", "thinking", "juez", "escenarios")})
