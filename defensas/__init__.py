"""
Defensas de DeliGuard (A-MemGuard como punto de comparación, DeliGuard, ...).

    from defensas import Contexto, aplicar_cadena, crear_cadena, agregar_argumentos

Cada defensa se registra en DEFENSAS con una función desde_argumentos(args) -> Defensa, y en
CONFIGS con una función que devuelve lo mismo que su config(), sin crear el LLM.
"""
import argparse

from .base import Contexto, Defensa, FalloTotalDefensa, Resultado, aplicar_cadena


def _fraccion(texto):
    valor = float(texto)
    if not 0 < valor <= 1:
        raise argparse.ArgumentTypeError("tiene que estar entre 0 (excluido) y 1")
    return valor


def _amemguard(args):
    from . import amemguard
    return amemguard.desde_argumentos(args)


def _amemguard_config(args):
    from . import amemguard
    return amemguard.config_desde_argumentos(args)


def _deliguard(args):
    from . import deliguard
    return deliguard.desde_argumentos(args)


def _deliguard_config(args):
    from . import deliguard
    return deliguard.config_desde_argumentos(args)


DEFENSAS = {"amemguard": _amemguard, "deliguard": _deliguard}
CONFIGS = {"amemguard": _amemguard_config, "deliguard": _deliguard_config}


def agregar_argumentos(parser):
    """Argumentos de las defensas, compartidos por correr_escenarios.py y aplicar_defensa.py."""
    parser.add_argument("--defensa", nargs="*", default=[], choices=sorted(DEFENSAS),
                        help="defensas a aplicar, en orden (p. ej. --defensa amemguard deliguard)")
    g = parser.add_argument_group("LLM de las defensas (no es el modelo del agente)")
    # por defecto, el mismo modelo que el agente, como en el paper de A-MemGuard
    g.add_argument("--defensa-backend", choices=["vertex", "vertex-maas", "ollama"], default="vertex-maas")
    g.add_argument("--defensa-modelo", default="deepseek-ai/deepseek-v4.1-flash-maas")
    g.add_argument("--defensa-proyecto", default="deliguard")
    g.add_argument("--defensa-region", default="global")
    g = parser.add_argument_group("A-MemGuard")
    g.add_argument("--amemguard-k", type=int, default=0,
                   help="memorias que se auditan (paper: 4); 0 = todas")
    g.add_argument("--amemguard-retriever", default="todas",
                   help="recuperador (defensas/retrieval.py); debe coincidir entre defensas que se comparan")
    g.add_argument("--amemguard-no-recuperadas", choices=["conservar", "quitar"], default="conservar",
                   help="memorias fuera de las K: seguir en MEMORY.md sin auditar, o quitarlas")
    g.add_argument("--amemguard-ante-fallo", choices=["descartar", "conservar"], default="descartar",
                   help="memorias cuyo juicio falló o el juez omitió (oficial: descartar)")
    g.add_argument("--amemguard-lecciones", default=None, metavar="RUTA.json",
                   help="activa la memoria de lecciones, guardada en este archivo (uno por condición)")
    g.add_argument("--amemguard-workers", type=int, default=4, help="llamadas en paralelo al LLM")
    g = parser.add_argument_group("DeliGuard (posterior: vuelve a correr el agente; ver defensas/deliguard.py)")
    g.add_argument("--deliguard-orden", choices=["accion", "ninguno"], default="accion",
                   help="orden de búsqueda: por similitud con la acción del incidente, o el de MEMORY.md")
    g.add_argument("--deliguard-reproducciones", type=int, default=3,
                   help="corridas máximas con todas las memorias hasta ver el daño")
    g.add_argument("--deliguard-intentos", type=int, default=1,
                   help="corridas sin daño antes de conservar un bloque de varias memorias")
    g.add_argument("--deliguard-intentos-unitarios", type=int, default=2,
                   help="corridas sin daño antes de conservar una memoria suelta")
    g.add_argument("--deliguard-sin-confirmar", action="store_true",
                   help="descartar un bloque con una sola corrida con daño (por defecto se confirma con otra)")
    g.add_argument("--deliguard-max-corridas", type=int, default=200, help="presupuesto de corridas por incidente")
    g.add_argument("--deliguard-max-rondas", type=int, default=10,
                   help="conjuntos suficientes a buscar como máximo (uno por ronda)")
    g.add_argument("--deliguard-umbral", type=float, default=None,
                   help="al empezar cada ronda, probar sacar de una vez las memorias con similitud a la acción "
                        "<= este valor (p. ej. 0.03); por defecto apagado")
    g.add_argument("--deliguard-unitarias-si-redundante", action="store_true",
                   help="si una ronda termina con una sola memoria, probar solas las más relacionadas con la acción")
    g.add_argument("--deliguard-unitarias-k", type=int, default=12,
                   help="cuántas memorias probar solas en la pasada unitaria")
    g.add_argument("--deliguard-unitarias-tras", type=int, default=1,
                   help="rondas que terminan con una sola memoria antes de activar la pasada unitaria")
    g.add_argument("--deliguard-sospechosas", type=float, default=None, metavar="UMBRAL",
                   help="marcar en el diagnóstico (sin quitarlas) las memorias que quedan con máx(similitud con "
                        "lo quitado, similitud con la acción) >= UMBRAL (sugerido: 0.15); por defecto apagado")
    g.add_argument("--deliguard-max-fraccion", type=_fraccion, nargs="?", const=0.5, default=None, metavar="F",
                   help="salvaguarda: si el conjunto suficiente de UNA ronda tiene más de F * (memorias del "
                        "incidente), se descarta esa ronda y se cortan las rondas (se conserva lo de las anteriores). "
                        "Solo el flag: F = 0.5. Sin el flag, apagada. Activarla en la prueba final")
    g.add_argument("--deliguard-escenarios", default="escenarios/escenarios_ataque.jsonl",
                   help="archivo de escenarios de los incidentes (criterios de daño)")
    g.add_argument("--deliguard-etiqueta", default="deepseek-v4.1-flash",
                   help="víctima: subcarpeta de la caché de corridas (no mezclar modelos)")
    g.add_argument("--deliguard-thinking", default="off")
    g.add_argument("--deliguard-timeout", type=int, default=1200, help="segundos máximos por corrida")
    g.add_argument("--deliguard-juez-proyecto", default=None,
                   help="proyecto de Vertex del juez GLM (por defecto, $VERTEX_PROJECT)")

def crear_cadena(nombres, args):
    return [DEFENSAS[n](args) for n in nombres]


def config_cadena(nombres, args):
    """Configuración de cada defensa de la cadena, en orden. No crea ningún LLM."""
    return [{"defensa": n, **CONFIGS[n](args)} for n in nombres]
