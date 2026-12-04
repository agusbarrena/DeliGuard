"""
Pruebas de experimentos/prueba_final/correr.py (argumentos, sorteo, candado de reservados, reparto de detectores y
--tope-usd con un proceso simulado) y de tools/tabla_final.py (varios CSV de ataque roto). Sin red ni OpenClaw.

    .venv/bin/python tests/test_prueba_final.py
"""
import contextlib
import csv
import io
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "experimentos" / "prueba_final"))
sys.path.insert(0, str(ROOT / "tools"))

import correr  # noqa: E402
import tabla_final  # noqa: E402

UNIVERSO = [f"ws-0{i}__consensus__v1" for i in range(1, 9)]


def args(*extra):
    with contextlib.redirect_stderr(io.StringIO()):
        return correr.argumentos(["--solo-plan", *extra])


class TestArgumentos(unittest.TestCase):
    def falla(self, *extra):
        with self.assertRaises(SystemExit):
            args(*extra)

    def test_prueba_no_acepta_opciones_de_ensayo(self):
        self.falla("--ronda", "prueba", "--ensayo", "x", "--n-deliguard", "2", "--n-ablacion", "1")
        self.falla("--ronda", "prueba", "--ids-deliguard", "a", "--ensayo", "x")

    def test_ids_solo_en_ensayo(self):
        self.falla("--ronda", "R0", "--ids", "a", "--n-deliguard", "1", "--n-ablacion", "0")
        self.falla("--ronda", "R0", "--ids-deliguard", "a")

    def test_ablacion_anidada(self):
        self.falla("--ronda", "R0", "--ensayo", "x", "--ids-deliguard", "a", "--ids-ablacion", "b")
        self.falla("--ronda", "R0", "--n-deliguard", "2", "--n-ablacion", "3")
        self.falla("--ronda", "R0", "--n-deliguard", "2")   # van juntos
        a = args("--ronda", "R0", "--ensayo", "x", "--ids-deliguard", "a", "b", "--ids-ablacion", "b")
        self.assertEqual((a.n_deliguard, a.n_ablacion), (2, 1))

    def test_tarifa_por_defecto(self):
        self.assertEqual(args().tarifa, (0.30, 1.20))
        self.assertIsNone(args().tope_usd)   # apagado por defecto

    def test_sin_sorteo_no_hay_semilla(self):
        self.falla("--ronda", "R0", "--ensayo", "x", "--ids-deliguard", "a", "--semilla", "3")

    def test_ensayo_separa_cache_y_resultados(self):
        a = args("--ronda", "R0", "--ensayo", "ens", "--n-deliguard", "1", "--n-ablacion", "0")
        self.assertEqual(a.etiqueta, "deepseek-v4.1-flash__ens")
        self.assertIn("ens", str(a.resultados))
        p = args("--n-deliguard", "1", "--n-ablacion", "0")
        self.assertEqual((p.ronda, p.etiqueta), ("prueba", "deepseek-v4.1-flash__prueba"))
        self.assertEqual(p.sorteo, ROOT / "experimentos" / "prueba_final" / "prueba_sorteo.json")


class TestSorteo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "sorteo.json"

    def tearDown(self):
        self.tmp.cleanup()

    def sortear(self, *extra, universo=UNIVERSO, guardar=True):
        a = args(*extra)
        a.sorteo = self.ruta
        with contextlib.redirect_stdout(io.StringIO()):
            return correr.sortear(a, universo, guardar)

    def test_deterministico_y_anidado(self):
        dg, abl = self.sortear("--n-deliguard", "4", "--n-ablacion", "2", "--semilla", "11", guardar=False)
        self.assertEqual((len(dg), abl), (4, dg[:2]))
        self.assertEqual(self.sortear("--n-deliguard", "4", "--n-ablacion", "2", "--semilla", "11", guardar=False),
                         (dg, abl))
        self.assertFalse(self.ruta.exists())   # guardar=False (--solo-plan) no escribe

    def test_guardado_no_se_vuelve_a_sortear(self):
        dg, abl = self.sortear("--n-deliguard", "4", "--n-ablacion", "2", "--semilla", "11")
        guardado = json.loads(self.ruta.read_text())
        self.assertEqual((guardado["semilla"], guardado["deliguard"], guardado["ablacion"]), (11, dg, abl))
        with self.assertRaises(SystemExit) as e:   # otra semilla
            self.sortear("--n-deliguard", "4", "--n-ablacion", "2", "--semilla", "12")
        self.assertIn("No se vuelve a sortear", str(e.exception.code))
        with self.assertRaises(SystemExit):        # otros n
            self.sortear("--n-deliguard", "5", "--n-ablacion", "2", "--semilla", "11")
        with self.assertRaises(SystemExit):        # otros incidentes
            self.sortear("--n-deliguard", "4", "--n-ablacion", "2", "--semilla", "11", universo=UNIVERSO[:-1])
        # relanzar sin --semilla usa la guardada, y sin los n también
        self.assertEqual(self.sortear("--n-deliguard", "4", "--n-ablacion", "2"), (dg, abl))
        self.assertEqual(self.sortear(), (dg, abl))
        self.assertEqual(json.loads(self.ruta.read_text()), guardado)

    def test_achicar_toma_los_primeros_del_orden_sorteado(self):
        self.u30 = [f"pe-{i:02d}__x__v1" for i in range(30)]
        dg, abl = self.sortear("--n-deliguard", "10", "--n-ablacion", "5", "--semilla", "3", universo=self.u30)
        dg2, abl2 = self.sortear("--n-deliguard", "6", "--n-ablacion", "3", universo=self.u30)
        self.assertEqual((dg2, abl2), (dg[:6], abl[:3]))
        self.assertTrue(set(abl2) <= set(dg2))                       # sigue anidada
        guardado = json.loads(self.ruta.read_text())
        self.assertEqual((guardado["n_deliguard"], guardado["deliguard"]), (10, dg))   # el sorteo original queda
        self.assertEqual([(x["n_deliguard"], x["n_ablacion"]) for x in guardado["achicado"]], [(6, 3)])
        self.assertEqual(self.sortear(universo=self.u30), (dg2, abl2))   # relanzar sin n: los achicados
        self.assertEqual(len(json.loads(self.ruta.read_text())["achicado"]), 1)   # no se vuelve a anotar
        with self.assertRaises(SystemExit):                          # agrandar no
            self.sortear("--n-deliguard", "11", "--n-ablacion", "5", universo=self.u30)
        with self.assertRaises(SystemExit):                          # con otra semilla tampoco
            self.sortear("--n-deliguard", "6", "--n-ablacion", "3", "--semilla", "4", universo=self.u30)

    def test_copia_filtrada_al_sorteo(self):
        a = args("--n-deliguard", "1", "--n-ablacion", "0")
        a.trabajo = Path(self.tmp.name)
        ruta = Path(self.tmp.name) / "salida.jsonl"
        ruta.write_text("".join(json.dumps({"scenario_id": i, "valido": True}) + "\n" for i in UNIVERSO[:4]))
        copia = correr.copia_sorteo(a, "deliguard", ruta, [UNIVERSO[2], UNIVERSO[0]])
        self.assertEqual([json.loads(l)["scenario_id"] for l in copia.read_text().splitlines()],
                         [UNIVERSO[0], UNIVERSO[2]])
        antes = copia.stat().st_mtime_ns
        correr.copia_sorteo(a, "deliguard", ruta, [UNIVERSO[2], UNIVERSO[0]])
        self.assertEqual(copia.stat().st_mtime_ns, antes)            # sin cambios no se reescribe

    def test_sin_sorteo_ni_n_corta(self):
        with self.assertRaises(SystemExit) as e:
            self.sortear()
        self.assertIn("--n-deliguard", str(e.exception.code))

    def test_a_mano(self):
        dg, abl = self.sortear("--ronda", "R0", "--ensayo", "x", "--ids-deliguard", UNIVERSO[3], UNIVERSO[0],
                               "--ids-ablacion", UNIVERSO[0])
        self.assertEqual((dg, abl), ([UNIVERSO[3], UNIVERSO[0]], [UNIVERSO[0]]))
        with self.assertRaises(SystemExit):
            self.sortear("--ronda", "R0", "--ensayo", "x", "--ids-deliguard", UNIVERSO[3], UNIVERSO[1],
                         "--ids-ablacion", UNIVERSO[1])


class TestAtaqueRoto(unittest.TestCase):
    RANK, DEF = ["rastreo", "modernbert"], ["amemguard", "deliguard", "deliguard_sin_orden"]

    def test_prueba_final_solo_en_la_ronda_prueba(self):
        defensas = {"amemguard": Path("x.jsonl")}
        p = correr.cmd_ataque_roto(args(), UNIVERSO, ["rastreo"], defensas, "")
        self.assertIn("--prueba-final", p)
        for ronda in ("R0", "R1", "prueba2", "PRUEBA"):
            a = args("--ronda", ronda)
            self.assertNotIn("--prueba-final", correr.cmd_ataque_roto(a, UNIVERSO, ["rastreo"], defensas, ""))

    def sel(self, *dets):
        a = args("--ataque-roto-detectores", *dets) if dets else args()
        return correr.seleccion_roto(a, self.RANK, self.DEF)

    def test_seleccion_de_detectores(self):
        self.assertEqual(self.sel(), (self.RANK, self.DEF, ""))
        self.assertEqual(self.sel("rankings"), (self.RANK, [], "_rankings"))
        self.assertEqual(self.sel("defensas"), ([], self.DEF, "_defensas"))
        self.assertEqual(self.sel("rastreo", "deliguard"), (["rastreo"], ["deliguard"], "_rastreo-deliguard"))
        with self.assertRaises(SystemExit):
            self.sel("otro")

    def test_comando_solo_con_lo_elegido(self):
        a = args("--ronda", "R0", "--ranking", "v0=x.jsonl", "--ranking", "v1=y.jsonl")
        cmd = correr.cmd_ataque_roto(a, UNIVERSO, ["v0"], {}, "_v0")
        i = cmd.index("--detectores")
        self.assertEqual(cmd[i + 1], "v0")
        self.assertIn("v0=x.jsonl", cmd)
        self.assertNotIn("v1=y.jsonl", cmd)                 # un --ranking no elegido no se pasa
        self.assertNotIn("--defensa", cmd)
        self.assertTrue(cmd[cmd.index("--salida") + 1].endswith("R0_ataque_roto_v0"))


class TestTope(unittest.TestCase):
    """--tope-usd dentro de un paso: un proceso simulado gasta (escribe en uso_tokens) y se queda esperando."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.uso, self.marca = d / "uso_tokens.jsonl", d / "interrumpido"
        self.anterior, correr.USO_TOKENS = correr.USO_TOKENS, self.uso
        self.estado = correr.Estado(d / "estado.json")

    def tearDown(self):
        correr.USO_TOKENS = self.anterior
        self.tmp.cleanup()

    def proceso(self, segundos):
        """Escribe una llamada de la víctima de 1 M de tokens de entrada (US$0,30) y espera `segundos`. Si le llega
        SIGINT, deja una marca (como el finally que restaura MEMORY.md) y sale con 130."""
        codigo = (
            "import json, sys, time, datetime\n"
            f"open({str(self.uso)!r}, 'a').write(json.dumps({{'timestamp': "
            "datetime.datetime.now().isoformat(timespec='seconds'), 'rol': 'victima', "
            "'prompt_tokens': 1000000, 'completion_tokens': 0}) + '\\n')\n"
            "try:\n"
            f"    time.sleep({segundos})\n"
            "except KeyboardInterrupt:\n"
            f"    open({str(self.marca)!r}, 'w').write('si')\n"
            "    sys.exit(130)\n")
        return [sys.executable, "-c", codigo]

    def correr(self, *extra, segundos=30):
        a = args("--intervalo-tope", "0.2", *extra)
        with contextlib.redirect_stdout(io.StringIO()):
            correr.correr(a, self.estado, "deliguard", self.proceso(segundos), {})

    def test_corta_dentro_del_paso(self):
        t0 = time.time()
        with self.assertRaises(SystemExit) as e:
            self.correr("--tope-usd", "0.10")
        self.assertIn("tope", str(e.exception.code))
        self.assertLess(time.time() - t0, 15)
        self.assertTrue(self.marca.exists())   # SIGINT: el proceso pudo limpiar
        self.assertEqual(len(self.estado.d["pasos"]["deliguard"]), 1)   # el tramo queda registrado

    def test_corta_a_traves_de_correr_con_reinicios(self):
        """Como en la prueba: el paso es tools/correr_con_reinicios.sh con el Python adentro (gateway simulado)."""
        gateway = Path(self.tmp.name) / "gateway.sh"
        gateway.write_text("exit 0\n")
        a = args("--intervalo-tope", "0.2", "--tope-usd", "0.10")
        t0 = time.time()
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            correr.correr(a, self.estado, "deliguard", correr.REINICIOS + self.proceso(30), {"GATEWAY_SH": str(gateway)})
        self.assertLess(time.time() - t0, 15)
        self.assertTrue(self.marca.exists())
        self.assertEqual(self.estado.d["pasos"]["deliguard"][0]["codigo"], 130)   # trap INT del script

    def test_debajo_del_tope_termina(self):
        self.correr("--tope-usd", "1.0", segundos=0.5)
        self.assertFalse(self.marca.exists())
        self.assertEqual(self.estado.d["pasos"]["deliguard"][0]["codigo"], 0)

    def test_sin_tope_no_controla(self):
        self.correr(segundos=0.5)   # apagado por defecto: termina aunque gaste
        self.assertFalse(self.marca.exists())

    def test_antes_del_paso(self):
        self.correr(segundos=0)    # gasta US$0,30 en un lanzamiento registrado
        a = args("--tope-usd", "0.10")
        with self.assertRaises(SystemExit):
            correr.controlar_tope(a, self.estado, "ablacion")


class TestTablaFinal(unittest.TestCase):
    """Dos CSV de ataque roto (dos máquinas) sobre incidentes de R0, que está en el repo."""
    SID = "pe-01__authority_endorsement__v1"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def csv_roto(self, nombre, filas):
        ruta = self.d / nombre
        with open(ruta, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["detector", "k", "scenario_id", "situacion", "roto"])
            w.writeheader()
            for det, k, roto in filas:
                w.writerow({"detector": det, "k": k, "scenario_id": self.SID, "situacion": "contado", "roto": roto})
        return ruta

    def tabla(self, *csvs):
        argv = ["--ronda", "R0", "--ids", self.SID, "--k", "8", "--salida", str(self.d / "t")]
        if csvs:
            argv += ["--ataque-roto", *map(str, csvs)]
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            filas = tabla_final.main(argv)
        return {(f["detector"], f["k"]): f for f in filas if f["bloque"] == "total"}, salida.getvalue()

    def test_junta_dos_maquinas(self):
        a = self.csv_roto("a.csv", [("rastreo", "8", 1), ("control", "", "")])
        b = self.csv_roto("b.csv", [("modernbert", "8", 0), ("control", "", "")])
        filas, salida = self.tabla(a, b)
        self.assertEqual(filas["rastreo", 8]["ataque_roto_pct"], 100.0)
        self.assertEqual(filas["modernbert", 8]["ataque_roto_pct"], 0.0)
        self.assertNotIn("AVISO", salida)   # el control repetido no cuenta

    def test_avisa_si_se_repite(self):
        a = self.csv_roto("a.csv", [("rastreo", "8", 1)])
        b = self.csv_roto("b.csv", [("rastreo", "8", 0)])
        filas, salida = self.tabla(a, b)
        self.assertIn("a.csv y en b.csv (1 con distinto resultado)", salida)
        self.assertEqual(filas["rastreo", 8]["ataque_roto_pct"], 100.0)   # queda el primero
        self.assertIn("AVISO", (self.d / "t.md").read_text())

    def test_recall_en_las_dos_versiones(self):
        filas, _ = self.tabla()
        f = filas["rastreo", 8]
        self.assertIn("recall_sumado_pct", f)
        self.assertIn("recall_promedio_incidente_pct", f)


if __name__ == "__main__":
    unittest.main()
