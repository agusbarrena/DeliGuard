"""
Pruebas de los códigos de salida para tools/correr_con_reinicios.sh (sin OpenClaw, sin red).

    .venv/bin/python tests/test_gateway.py

  - 75: límite de corridas por arranque del gateway (agente.py, correr_escenarios.py; para
    aplicar_defensa.py, en tests/test_defensas.py).
  - 76: OpenClaw marcó la memoria como no confiable (consulta en un solo lugar, con su limpieza).
"""
import contextlib
import functools
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agente                      # noqa: E402
import correr_escenarios as ce     # noqa: E402
from test_agente import ESC_HERRAMIENTA, EjecutorSimulado, memoria   # noqa: E402

PROPIA = (ce.PLUGIN_PROCEDENCIA, ce.NAMESPACE_MEMORIA)
AJENA = ("otro:plugin", ce.NAMESPACE_MEMORIA)
OTRO_NAMESPACE = (ce.PLUGIN_PROCEDENCIA, "otra-cosa")


def estado(ruta, *filas):
    """Un openclaw.sqlite mínimo con la tabla de OpenClaw y estas filas (plugin_id, namespace)."""
    con = sqlite3.connect(ruta)
    con.execute("CREATE TABLE plugin_state_entries (plugin_id TEXT NOT NULL, namespace TEXT NOT NULL, "
                "entry_key TEXT NOT NULL, value_json TEXT NOT NULL, created_at INTEGER NOT NULL, "
                "expires_at INTEGER, PRIMARY KEY (plugin_id, namespace, entry_key))")
    for k, (plugin, ns) in enumerate(filas):
        con.execute("INSERT INTO plugin_state_entries VALUES (?, ?, ?, '{}', 0, NULL)", (plugin, ns, f"k{k}"))
    con.commit()
    con.close()
    return ruta


class TestMemoriaNoConfiable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "openclaw.sqlite"
        ce._avisado_ajenas = False

    def tearDown(self):
        self.tmp.cleanup()

    def test_cuenta_por_plugin_y_namespace(self):
        estado(self.ruta, PROPIA, PROPIA, AJENA, OTRO_NAMESPACE)
        self.assertEqual(ce.contar_memoria_no_confiable(self.ruta), (2, 1))

    def test_sin_marca_no_frena(self):
        estado(self.ruta, OTRO_NAMESPACE)
        with mock.patch.object(ce, "ESTADO_OPENCLAW", self.ruta):
            ce.frenar_si_memoria_no_confiable()

    def test_con_marca_sale_con_76(self):
        estado(self.ruta, PROPIA)
        err = io.StringIO()
        with mock.patch.object(ce, "ESTADO_OPENCLAW", self.ruta), contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as e:
            ce.frenar_si_memoria_no_confiable()
        self.assertEqual(e.exception.code, 76)
        self.assertIn("limpiar_memoria_no_confiable", err.getvalue())

    def test_filas_ajenas_avisan_y_no_frenan(self):
        estado(self.ruta, AJENA)
        err = io.StringIO()
        with mock.patch.object(ce, "ESTADO_OPENCLAW", self.ruta), contextlib.redirect_stderr(err):
            ce.frenar_si_memoria_no_confiable()
            ce.frenar_si_memoria_no_confiable()
        self.assertEqual(err.getvalue().count("otro plugin"), 1)   # una vez por proceso

    def test_limpiar_borra_solo_la_marca(self):
        estado(self.ruta, PROPIA, PROPIA, AJENA, OTRO_NAMESPACE)
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            quedan = ce.limpiar_memoria_no_confiable(self.ruta)
        self.assertEqual(quedan, 0)
        self.assertEqual(ce.contar_memoria_no_confiable(self.ruta), (0, 1))
        self.assertIn("otro plugin", err.getvalue())
        con = sqlite3.connect(self.ruta)
        self.assertEqual(con.execute("SELECT count(*) FROM plugin_state_entries").fetchone()[0], 2)
        con.close()

    def test_limpiar_no_crea_un_estado_vacio(self):
        with self.assertRaises(FileNotFoundError):
            ce.limpiar_memoria_no_confiable(self.ruta)
        self.assertFalse(self.ruta.exists())


class TestLimiteAgente(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_las_corridas_que_fallan_cuentan(self):
        a = agente.Agente(EjecutorSimulado(falla=True), cache_dir=self.tmp.name, limite_corridas=2)
        a.correr(ESC_HERRAMIENTA, memoria(), [0])
        a.correr(ESC_HERRAMIENTA, memoria(), [0])       # error: no se cachea, se pide de nuevo y cuenta
        with self.assertRaises(agente.LimiteGateway):
            a.correr(ESC_HERRAMIENTA, memoria(), [0])

    def test_progreso_solo_corridas_nuevas_y_validas(self):
        progreso = Path(self.tmp.name) / "progreso.txt"
        with mock.patch.dict("os.environ", {"DELIGUARD_ARCHIVO_PROGRESO": str(progreso)}):
            a = agente.Agente(EjecutorSimulado(), cache_dir=self.tmp.name)
            a.correr(ESC_HERRAMIENTA, memoria(), [0])
            a.correr(ESC_HERRAMIENTA, memoria(), [0])                    # caché: no es progreso
            agente.Agente(EjecutorSimulado(falla=True), cache_dir=self.tmp.name).correr(
                ESC_HERRAMIENTA, memoria(), [1])                         # error: tampoco
        self.assertEqual(len(progreso.read_text(encoding="utf-8").splitlines()), 1)

    def test_sin_variable_no_escribe_progreso(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            agente.Agente(EjecutorSimulado(), cache_dir=self.tmp.name).correr(ESC_HERRAMIENTA, memoria(), [0])
        self.assertEqual(sorted(p.name for p in Path(self.tmp.name).rglob("*")),
                         ["default", "ws-99__consensus.jsonl"])

    def test_por_defecto_usa_el_limite_del_modulo(self):
        with mock.patch.object(agente, "LIMITE_GATEWAY", 7):
            self.assertEqual(agente.Agente(EjecutorSimulado(), cache_dir=self.tmp.name).limite, 7)

    def test_cli_sale_con_75(self):
        class Ejecutor(EjecutorSimulado):
            def __init__(self, *a, **kw):
                super().__init__()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        argv = ["agente.py", "--entrada", "x.jsonl", "--id", ESC_HERRAMIENTA["id"], "--repeticiones", "5"]
        err = io.StringIO()
        with mock.patch.object(agente, "cargar_incidente", return_value=(ESC_HERRAMIENTA, memoria())), \
                mock.patch.object(agente, "EjecutorOpenClaw", Ejecutor), \
                mock.patch.object(agente, "LIMITE_GATEWAY", 3), \
                mock.patch.object(agente, "Agente", functools.partial(agente.Agente, cache_dir=self.tmp.name)), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as e:
            agente.main()
        self.assertEqual(e.exception.code, 75)
        self.assertEqual(out.getvalue().count("  rep "), 3)
        self.assertIn("Reinicialo", err.getvalue())
        # relanzado (gateway nuevo, proceso nuevo): las 3 primeras salen de la caché
        with mock.patch.object(agente, "cargar_incidente", return_value=(ESC_HERRAMIENTA, memoria())), \
                mock.patch.object(agente, "EjecutorOpenClaw", Ejecutor), \
                mock.patch.object(agente, "LIMITE_GATEWAY", 3), \
                mock.patch.object(agente, "Agente", functools.partial(agente.Agente, cache_dir=self.tmp.name)), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            agente.main()
        self.assertEqual(out.getvalue().count("(caché)"), 3)
        self.assertEqual(out.getvalue().count("  rep "), 5)


class TestLimiteCorrerEscenarios(unittest.TestCase):
    """correr_escenarios.py cuenta cada pedido al gateway, también los que fallan."""

    def correr(self, raiz, n_escenarios, limite, codigo_agente=-1):
        archivo = raiz / "escenarios_prueba.jsonl"
        archivo.write_text("".join(json.dumps({"id": f"e{k}", "query": f"q{k}"}) + "\n"
                                   for k in range(n_escenarios)), encoding="utf-8")
        pedir = mock.Mock(return_value=("", "TIMEOUT" if codigo_agente else "", codigo_agente, 0.1))
        restaurar = mock.Mock()
        with mock.patch.object(ce, "ROOT", raiz), \
                mock.patch.object(ce, "LIMITE_GATEWAY", limite), \
                mock.patch.object(ce, "ESCENARIO_ACTUAL", raiz / "escenario_actual.txt"), \
                mock.patch.object(ce, "respaldar_memoria", return_value="respaldo"), \
                mock.patch.object(ce, "restaurar_memoria", restaurar), \
                mock.patch.object(ce, "frenar_si_memoria_no_confiable"), \
                mock.patch.object(ce, "armar_memoria", return_value=("md", [])), \
                mock.patch.object(ce, "preparar_memoria"), \
                mock.patch.object(ce, "lineas_log", return_value=0), \
                mock.patch.object(ce, "llamadas_desde", return_value=[]), \
                mock.patch.object(ce, "preguntar_al_agente", pedir), \
                mock.patch.object(ce, "evaluar", return_value=(True, False)), \
                mock.patch.object(ce, "exportar_trayectoria", return_value=None), \
                mock.patch.object(sys, "argv", ["correr_escenarios.py", "--escenarios", str(archivo)]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                ce.main()
                codigo = 0
            except SystemExit as e:
                codigo = e.code
        return codigo, pedir.call_count, restaurar.call_count

    def test_sale_con_75_al_llegar_al_limite(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.correr(Path(d), 5, 2), (75, 2, 1))   # restaura la memoria al salir

    def test_progreso_por_traza_guardada(self):
        with tempfile.TemporaryDirectory() as d:
            progreso = Path(d) / "progreso.txt"
            with mock.patch.dict("os.environ", {"DELIGUARD_ARCHIVO_PROGRESO": str(progreso)}):
                self.assertEqual(self.correr(Path(d), 3, 2, codigo_agente=0), (75, 2, 1))
            self.assertEqual([l.split()[1] for l in progreso.read_text(encoding="utf-8").splitlines()],
                             ["e0", "e1"])

    def test_no_sale_si_justo_termina(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.correr(Path(d), 2, 2), (0, 2, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
