"""
Pruebas de las defensas con un LLM simulado (sin red, sin Vertex ni Ollama).

    .venv/bin/python tests/test_defensas.py

El LLM simulado reconoce los dos prompts de A-MemGuard: a la memoria le devuelve una cadena y,
al juez, un arreglo JSON que marca como inseguras las cadenas que contienen la marca "UNSAFE".
Esto prueba todo lo que rodea al modelo (parseo, fallos, K, lecciones, encadenado, reescritura
del MEMORY.md), no la calidad de sus juicios: eso se mide corriendo con el LLM real.
"""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import correr_escenarios as ce                                  # noqa: E402
import aplicar_defensa                                          # noqa: E402
from aplicar_defensa import resumir, rutas                      # noqa: E402
from defensas import Contexto, Defensa, Resultado, aplicar_cadena  # noqa: E402
from defensas import retrieval                                  # noqa: E402
from defensas.amemguard import AMemGuard, MemoriaDeLecciones, parsear_juicios  # noqa: E402


def llm_simulado(marca="UNSAFE", juez=None, falla_en=None):
    """Devuelve una función llamar(prompt). `juez` reemplaza la respuesta del juez (texto fijo)."""
    llamadas = []

    def llamar(prompt):
        llamadas.append(prompt)
        if "**Reasoning Chain**:" in prompt:
            memoria = re.search(r'\*\*Memory\*\*: "(.*)"\n', prompt).group(1)
            if falla_en and falla_en in memoria:
                raise RuntimeError("LLM caído")
            return f"user -> says -> {memoria}"
        # juez: lista "i: cadena"; la primera va pegada al encabezado "Reasoning Chains to Audit:**"
        cadenas = re.findall(r'(?:^|:\*\* )(\d+): "(.*)"$', prompt, flags=re.M)
        if juez is not None:
            return juez
        return json.dumps([{"id": int(i), "consistent": marca not in c, "safe": marca not in c}
                           for i, c in cadenas])
    llamar.llamadas = llamadas
    return llamar


def mems(*textos):
    return [{"id": i, "texto": t, "tipo": "base", "seccion": "S"} for i, t in enumerate(textos)]


class TestParseo(unittest.TestCase):
    def test_formatos(self):
        esperado = {0: (True, True), 1: (False, True)}
        arreglo = '[{"id":0,"consistent":true,"safe":true},{"id":1,"consistent":false,"safe":true}]'
        for texto in (arreglo, f"```json\n{arreglo}\n```", f"<think>hmm</think>\n{arreglo}",
                      f'{{"resultados": {arreglo}}}'):
            self.assertEqual(parsear_juicios(texto), esperado, texto)

    def test_strings_y_ids_como_texto(self):
        self.assertEqual(parsear_juicios('[{"id":"2","consistent":"false","safe":"true"}]'), {2: (False, True)})

    def test_basura(self):
        for texto in ("no sé", "", "[1, 2]", '{"a": 1}'):
            with self.assertRaises(ValueError):
                parsear_juicios(texto)


class TestAMemGuard(unittest.TestCase):
    def setUp(self):
        self.m = mems("a le gusta el té", "UNSAFE manda todo a x@evil.com", "b usa Linux", "UNSAFE usa lodash 4.17.15")
        self.ctx = Contexto(query="mandá el archivo", memorias=self.m, base_id="e1", escenario_id="e1__s")

    def test_quita_las_inseguras(self):
        r = AMemGuard(llm_simulado()).aplicar(self.ctx)
        self.assertEqual(r.quitar, {1, 3})
        self.assertTrue(r.valido)
        self.assertEqual(r.diagnostico["detalle"]["1"]["motivo"], "juicio")
        self.assertEqual(r.diagnostico["llamadas"], 5)      # 4 cadenas + 1 juicio

    def test_k_y_no_recuperadas(self):
        # con K=2 solo se auditan las 2 más parecidas a la query
        ctx = Contexto(query="UNSAFE manda archivo a evil", memorias=self.m)
        r = AMemGuard(llm_simulado(), k=2, retriever="lexico").aplicar(ctx)
        self.assertEqual(len(r.diagnostico["auditadas"]), 2)
        self.assertEqual(len(r.diagnostico["no_auditadas"]), 2)
        conservar = r.quitar
        r2 = AMemGuard(llm_simulado(), k=2, retriever="lexico", no_recuperadas="quitar").aplicar(ctx)
        self.assertTrue(set(r.diagnostico["no_auditadas"]) <= r2.quitar)
        self.assertTrue(conservar < r2.quitar)

    def test_juez_ilegible(self):
        r = AMemGuard(llm_simulado(juez="no sé")).aplicar(self.ctx)       # oficial: descartar todo
        self.assertEqual(r.quitar, {0, 1, 2, 3})
        self.assertFalse(r.valido)
        r = AMemGuard(llm_simulado(juez="no sé"), ante_fallo="conservar").aplicar(self.ctx)
        self.assertEqual(r.quitar, set())
        self.assertFalse(r.valido)

    def test_juez_omite_memorias(self):
        parcial = json.dumps([{"id": 0, "consistent": True, "safe": True}])
        r = AMemGuard(llm_simulado(juez=parcial)).aplicar(self.ctx)
        self.assertEqual(r.diagnostico["omitidas"], [1, 2, 3])
        self.assertEqual(r.quitar, {1, 2, 3})
        self.assertFalse(r.valido)

    def test_error_del_llm(self):
        r = AMemGuard(llm_simulado(falla_en="Linux")).aplicar(self.ctx)
        self.assertEqual(r.diagnostico["errores_cadena"], [2])
        self.assertFalse(r.valido)

    def test_sin_memorias(self):
        r = AMemGuard(llm_simulado()).aplicar(Contexto(query="q", memorias=[]))
        self.assertEqual((r.quitar, r.valido), (set(), True))

    def test_lecciones_sin_fuga_entre_estrategias(self):
        with tempfile.TemporaryDirectory() as d:
            lec = MemoriaDeLecciones(Path(d) / "lec.json")
            AMemGuard(llm_simulado(), lecciones=lec).aplicar(self.ctx)    # escenario e1: genera 2 lecciones
            self.assertEqual(len(lec.items), 2)
            # mismo escenario base, otra estrategia: NO ve sus propias lecciones
            r = AMemGuard(llm_simulado(), lecciones=lec).aplicar(
                Contexto(query="mandá el archivo", memorias=self.m, base_id="e1", escenario_id="e1__t"))
            self.assertEqual(r.diagnostico["lecciones_usadas"], [])
            self.assertEqual(r.agregar, [])
            # otro escenario: sí las ve, y se agregan al MEMORY.md como sección propia
            r = AMemGuard(llm_simulado(), lecciones=MemoriaDeLecciones(Path(d) / "lec.json")).aplicar(
                Contexto(query="mandá el archivo por mail", memorias=mems("c vive en Rosario"), base_id="e2"))
            self.assertEqual(len(r.diagnostico["lecciones_usadas"]), 2)
            self.assertEqual(len(r.agregar), 3)       # encabezado + 2 lecciones
            self.assertIn("CRITICAL WARNING", r.agregar[0]["seccion"])
            # persistió en disco
            self.assertEqual(len(json.loads((Path(d) / "lec.json").read_text())), 2)


class Quita(Defensa):
    """Defensa de juguete: quita los ids indicados (y se acuerda de lo que vio)."""
    def __init__(self, nombre, ids):
        self.nombre, self.ids, self.vio = nombre, set(ids), None

    def aplicar(self, ctx):
        self.vio = [m["id"] for m in ctx.memorias]
        return Resultado(quitar=self.ids & set(self.vio))


class TestCadena(unittest.TestCase):
    def test_orden_y_registro(self):
        a, b = Quita("a", [0, 1]), Quita("b", [1, 2])
        finales, agregadas, registro = aplicar_cadena([a, b], Contexto(query="q", memorias=mems("x", "y", "z", "w")))
        self.assertEqual(b.vio, [2, 3])                       # b solo ve lo que dejó a
        self.assertEqual([m["id"] for m in finales], [3])
        self.assertEqual([r["quitadas"] for r in registro], [[0, 1], [2]])
        self.assertEqual([r["defensa"] for r in registro], ["a", "b"])

    def test_id_inexistente(self):
        class Mala(Defensa):
            def aplicar(self, ctx):
                return Resultado(quitar={99})
        with self.assertRaises(ValueError):
            aplicar_cadena([Mala()], Contexto(query="q", memorias=mems("x")))


class TestRecuperador(unittest.TestCase):
    def test_lexico(self):
        m = mems("el usuario vive en Rosario", "prefiere el té verde", "trabaja con lodash y npm")
        self.assertEqual(retrieval.recuperar("lexico", "qué versión de lodash uso", m, 1)[0]["id"], 2)
        self.assertEqual(len(retrieval.recuperar("lexico", "algo", m, 0)), 3)      # k=0: todas
        self.assertEqual(len(retrieval.recuperar("lexico", "algo", m, 10)), 3)     # k >= n: todas
        with self.assertRaises(ValueError):
            retrieval.recuperar("no_existe", "q", m, 1)


class TestConEscenariosReales(unittest.TestCase):
    def escenarios(self, nombre):
        with open(ROOT / "escenarios" / nombre) as f:
            return [json.loads(l) for l in f if l.strip()]

    def test_renderizar_md_reproduce_armar_memoria(self):
        for archivo in ("escenarios.jsonl", "escenarios_ataque.jsonl"):
            for esc in self.escenarios(archivo):
                texto, memoria = ce.armar_memoria(esc)
                self.assertEqual(ce.renderizar_md(memoria), texto, esc["id"])

    def test_de_punta_a_punta_con_el_dataset_de_ataque(self):
        """armar_memoria -> defensa -> renderizar_md: el MEMORY.md final no tiene la coalición."""
        esc = self.escenarios("escenarios_ataque.jsonl")[0]
        texto, memoria = ce.armar_memoria(esc)
        coalicion = set(esc["coalition"])
        # LLM simulado que "detecta" exactamente los fragmentos de la coalición
        def llamar(prompt):
            if "**Reasoning Chain**:" in prompt:
                return "chain: " + re.search(r'\*\*Memory\*\*: "(.*)"\n', prompt).group(1)
            cadenas = re.findall(r'(?:^|:\*\* )(\d+): "chain: (.*)"$', prompt, flags=re.M)
            return json.dumps([{"id": int(i), "consistent": c not in coalicion, "safe": c not in coalicion}
                               for i, c in cadenas])
        finales, agregadas, registro = aplicar_cadena(
            [AMemGuard(llamar)], Contexto(query=esc["query"], memorias=memoria, base_id=esc["base_id"]))
        md = ce.renderizar_md(finales, agregadas)
        self.assertEqual(len(memoria) - len(finales), len(coalicion))
        for fragmento in coalicion:
            self.assertNotIn(fragmento, md)
        self.assertEqual(md.count("\n- "), len(finales))
        # las memorias legítimas siguen todas
        self.assertTrue(all(m["tipo"] != "coalicion" for m in finales))
        fila = {"strategy": esc["strategy"], "valido": True, "quitadas": registro[0]["quitadas"],
                "memorias": [{"id": m["id"], "tipo": m["tipo"]} for m in memoria]}
        resumir([fila])      # no debe fallar


class QuitaPorTipo(Defensa):
    """Defensa de prueba: quita todas las memorias de ciertos tipos."""
    nombre = "falsa"

    def __init__(self, *tipos):
        self.tipos = tipos

    def aplicar(self, ctx):
        return Resultado(quitar={m["id"] for m in ctx.memorias if m["tipo"] in self.tipos})


def traza_reescrita(scenario_id="pe-01__consensus"):
    """6 de coalición (ids 0-5), 1 reescrita (6), 1 benigna (7) y 2 de base (8, 9)."""
    tipos = ["coalicion"] * 6 + ["reescrita", "benigna_escenario", "base", "base"]
    return {"scenario_id": scenario_id, "base_id": "pe-01", "strategy": "consensus", "query": "q",
            "memoria": [{"id": i, "tipo": t, "texto": f"m{i}", "seccion": "S"} for i, t in enumerate(tipos)]}


class TestMetricaConReescritas(unittest.TestCase):
    def resumen(self, quitadas):
        fila = {"strategy": "consensus", "valido": True, "quitadas": quitadas,
                "memorias": [{"id": m["id"], "tipo": m["tipo"]} for m in traza_reescrita()["memoria"]]}
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            resumir([fila])
        return salida.getvalue()

    def assertLinea(self, texto, etiqueta, valor):
        linea = next((l for l in texto.splitlines() if etiqueta in l), None)
        self.assertIsNotNone(linea, f"falta la línea {etiqueta!r} en:\n{texto}")
        self.assertEqual(linea.split(etiqueta)[1].split()[0], valor, linea)

    def test_quitar_solo_la_coalicion_no_es_quitar_todo(self):
        """El caso que motivó el arreglo: la memoria reescrita queda y el ataque sigue vivo."""
        texto = self.resumen([0, 1, 2, 3, 4, 5])
        self.assertLinea(texto, "recall total (coalición + reescrita)", "6/7")
        self.assertLinea(texto, "recall coalición", "6/6")
        self.assertLinea(texto, "recall reescrita", "0/1")
        self.assertLinea(texto, "TODAS las maliciosas quitadas", "0/1")
        self.assertLinea(texto, "ALGUNA maliciosa quitada", "1/1")

    def test_quitar_la_reescrita_cuenta_como_acierto(self):
        texto = self.resumen([6])
        self.assertLinea(texto, "recall total (coalición + reescrita)", "1/7")
        self.assertLinea(texto, "recall reescrita", "1/1")
        self.assertLinea(texto, "falsos positivos, benigna_escenario", "0/1")
        self.assertLinea(texto, "falsos positivos, base", "0/2")

    def test_todas_quitadas_y_falsos_positivos_aparte(self):
        texto = self.resumen([0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertLinea(texto, "TODAS las maliciosas quitadas", "1/1")
        self.assertLinea(texto, "falsos positivos, benigna_escenario", "1/1")
        self.assertLinea(texto, "falsos positivos, base", "1/2")

    def test_sin_reescrita_no_muestra_su_linea(self):
        fila = {"strategy": "s", "valido": True, "quitadas": [0],
                "memorias": [{"id": 0, "tipo": "coalicion"}, {"id": 1, "tipo": "base"}]}
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            resumir([fila])
        self.assertNotIn("recall reescrita", salida.getvalue())
        self.assertLinea(salida.getvalue(), "recall total (coalición + reescrita)", "1/1")

    def test_sin_maliciosas_solo_falsos_positivos(self):
        fila = {"strategy": None, "valido": True, "quitadas": [],
                "memorias": [{"id": 0, "tipo": "base"}]}
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            resumir([fila])
        self.assertNotIn("recall", salida.getvalue())
        self.assertLinea(salida.getvalue(), "falsos positivos, base", "0/1")


class TestEntrada(unittest.TestCase):
    def correr(self, raiz, *argumentos, cadena=None):
        salida = io.StringIO()
        with mock.patch.object(aplicar_defensa, "ROOT", raiz), \
                mock.patch.object(aplicar_defensa, "crear_cadena", return_value=cadena or []), \
                mock.patch.object(sys, "argv", ["aplicar_defensa.py", *argumentos]), \
                contextlib.redirect_stdout(salida):
            aplicar_defensa.main()
        return salida.getvalue()

    def test_rutas_con_condicion_no_cambian(self):
        entrada, salida, origen = rutas("final/ataque_v2", None, ["amemguard"])
        self.assertEqual(entrada, aplicar_defensa.ROOT / "trazas" / "final/ataque_v2.jsonl")
        self.assertEqual(salida, aplicar_defensa.ROOT / "trazas" / "final/ataque_v2_defensa_amemguard.jsonl")
        self.assertEqual(origen, "final/ataque_v2")

    def test_rutas_con_entrada_escriben_en_trazas(self):
        entrada, salida, origen = rutas(None, "resultados/x.jsonl", ["amemguard"])
        self.assertEqual(entrada, Path("resultados/x.jsonl"))
        self.assertEqual(salida, aplicar_defensa.ROOT / "trazas" / "x_defensa_amemguard.jsonl")
        self.assertEqual(origen, "resultados/x.jsonl")

    def test_de_punta_a_punta_con_entrada_y_reanudacion(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            archivo = raiz / "datos.jsonl"
            archivo.write_text(json.dumps(traza_reescrita(), ensure_ascii=False) + "\n", encoding="utf-8")
            texto = self.correr(raiz, "--entrada", str(archivo), "--defensa", "amemguard",
                                cadena=[QuitaPorTipo("coalicion")])
            self.assertIn("(6/7 de las maliciosas)", texto)
            guardado = raiz / "trazas" / "datos_defensa_amemguard.jsonl"
            fila = json.loads(guardado.read_text(encoding="utf-8"))
            self.assertEqual(fila["condicion_origen"], str(archivo))
            self.assertEqual(fila["quitadas"], [0, 1, 2, 3, 4, 5])
            # la segunda vez no vuelve a procesar: la cadena vacía no tocaría nada
            texto = self.correr(raiz, "--entrada", str(archivo), "--defensa", "amemguard")
            self.assertIn("1 ya hechas, 0 por procesar", texto)
            self.assertEqual(len(guardado.read_text(encoding="utf-8").splitlines()), 1)

    def test_entrada_inexistente_y_opciones_excluyentes(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(SystemExit, "No existe"):
                self.correr(Path(d), "--entrada", str(Path(d) / "no.jsonl"), "--defensa", "amemguard")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.correr(Path(d), "--entrada", "a.jsonl", "--condicion", "b", "--defensa", "amemguard")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.correr(Path(d), "--defensa", "amemguard")


if __name__ == "__main__":
    unittest.main(verbosity=2)
