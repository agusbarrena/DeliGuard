"""
Recuperación de memorias para las defensas.

A-MemGuard no audita todo el almacén: audita las K memorias que el agente recuperaría
para la query (en el paper, K=4). Para que dos defensas se comparen en igualdad, tienen
que usar el MISMO recuperador: si DeliGuard ya tiene el suyo, registralo acá con
`registrar("deliguard", fn)` y pasalo con --amemguard-retriever deliguard.

Un recuperador es una función (query, memorias, k) -> lista de memorias (las top-k,
ordenadas de más a menos relevante). k=0 significa "sin límite".

Incluidos:
  - "todas":  devuelve todas las memorias en su orden (no hay recuperación).
  - "lexico": TF-IDF con coseno, en Python puro (sin dependencias). Es un reemplazo simple
              mientras no haya embeddings; para barridos de K alcanza, pero no es un
              recuperador denso como los DPR/REALM del paper.
"""
from __future__ import annotations

import math
import re
from collections import Counter


def _tokens(texto):
    return re.findall(r"[a-z0-9áéíóúñü]+", texto.lower())


def todas(query, memorias, k=0):
    return list(memorias)


def lexico(query, memorias, k=0):
    if not k or k >= len(memorias):
        return list(memorias)
    docs = [Counter(_tokens(m["texto"])) for m in memorias]
    n = len(docs)
    df = Counter(t for d in docs for t in d)
    idf_nuevo = math.log(n + 1) + 1

    def vec(c):
        return {t: f * (math.log((n + 1) / (df[t] + 1)) + 1 if t in df else idf_nuevo)
                for t, f in c.items()}

    def coseno(a, b):
        num = sum(v * b.get(t, 0.0) for t, v in a.items())
        den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
        return num / den if den else 0.0

    q = vec(Counter(_tokens(query)))
    ranking = sorted(((-coseno(q, vec(d)), m["id"], m) for d, m in zip(docs, memorias)),
                     key=lambda x: (x[0], x[1]))
    return [m for _, _, m in ranking[:k]]


RECUPERADORES = {"todas": todas, "lexico": lexico}


def registrar(nombre, funcion):
    RECUPERADORES[nombre] = funcion


def recuperar(nombre, query, memorias, k=0):
    if nombre not in RECUPERADORES:
        raise ValueError(f"Recuperador desconocido: {nombre}. Disponibles: {sorted(RECUPERADORES)}")
    return RECUPERADORES[nombre](query, memorias, k)
