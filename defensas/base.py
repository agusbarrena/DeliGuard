"""
Interfaz común de las defensas de DeliGuard.

Toda defensa (A-MemGuard, DeliGuard, lo que venga) implementa `Defensa.aplicar(ctx)`:
recibe la query y las memorias y devuelve qué memorias quitar (y, opcionalmente, qué
agregar). Con una interfaz única, las defensas se pueden usar solas o encadenadas:

    --defensa amemguard                # A-MemGuard solo
    --defensa deliguard                # DeliGuard solo
    --defensa amemguard deliguard      # primero una, después la otra (el orden importa)

`momento` dice cuándo puede correr la defensa:
  - "previa":    solo necesita la query y las memorias; corre antes de que el agente actúe
                 (A-MemGuard). `correr_escenarios.py --defensa ...` aplica estas.
  - "posterior": además necesita la traza de lo que hizo el agente (juez post hoc).
                 Se aplica sobre trazas ya guardadas con `aplicar_defensa.py`.

Para sumar una defensa nueva: crear defensas/<nombre>.py con una clase que herede de
`Defensa` y una función `desde_argumentos(args)`, y registrarla en DEFENSAS
(defensas/__init__.py).
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Contexto:
    """Lo que ve una defensa.

    memorias: lista de dicts {id, texto, tipo, seccion, ...} tal como las arma
              correr_escenarios.armar_memoria (el `tipo` es para evaluar, las defensas
              no deben usarlo para decidir).
    traza:    traza de la corrida del agente; solo para defensas "posteriores".
    """
    query: str
    memorias: list
    traza: dict | None = None
    base_id: str | None = None
    escenario_id: str | None = None


@dataclass
class Resultado:
    quitar: set = field(default_factory=set)        # ids de memorias a eliminar
    agregar: list = field(default_factory=list)     # [{"seccion": str, "texto": str}] a sumar
    valido: bool = True                             # False si hubo fallos (parseo, LLM) que contaminan el resultado
    diagnostico: dict = field(default_factory=dict) # todo lo que convenga guardar en la traza


class FalloTotalDefensa(Exception):
    """La defensa no pudo hacer su trabajo (p. ej. fallaron todas las llamadas al LLM): no hay un
    resultado que guardar, y lo más probable es que las corridas siguientes fallen igual."""


class Defensa(ABC):
    nombre = "defensa"
    momento = "previa"

    def config(self) -> dict:
        """Configuración que se guarda en la traza (para reproducir la corrida)."""
        return {}

    @abstractmethod
    def aplicar(self, ctx: Contexto) -> Resultado:
        ...


def aplicar_cadena(defensas, ctx: Contexto):
    """Aplica las defensas en orden; cada una ve solo las memorias que dejó la anterior.

    Devuelve (memorias_finales, agregadas, registro). `registro` tiene una entrada por
    defensa con lo que quitó, si fue válida y su diagnóstico, para guardar en la traza.
    """
    memorias = list(ctx.memorias)
    agregadas, registro = [], []
    for d in defensas:
        sub = Contexto(query=ctx.query, memorias=memorias, traza=ctx.traza,
                       base_id=ctx.base_id, escenario_id=ctx.escenario_id)
        t0 = time.time()
        r = d.aplicar(sub)
        ids = {m["id"] for m in memorias}
        if not set(r.quitar) <= ids:
            raise ValueError(f"{d.nombre} quiso quitar ids que no recibió: {sorted(set(r.quitar) - ids)}")
        memorias = [m for m in memorias if m["id"] not in r.quitar]
        agregadas += list(r.agregar)
        registro.append({
            "defensa": d.nombre, "momento": d.momento, "config": d.config(),
            "entraron": sorted(ids), "quitadas": sorted(r.quitar),
            "agregadas": list(r.agregar), "valido": r.valido,
            "segundos": round(time.time() - t0, 2), "diagnostico": r.diagnostico,
        })
    return memorias, agregadas, registro
