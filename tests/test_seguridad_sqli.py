"""
Tests de SEGURIDAD de la capa de datos (inyección SQL, OWASP A03).

Revisan los DAO juntos (cada test_*_dao.py tiene además sus propios
ataques contra las búsquedas de su tabla; DivisaDAO, que se busca por
código y no por ID, tiene los suyos en test_divisa_dao.py).

En este proyecto NO existe un DAO inseguro de demostración: la diferencia entre armar el SQL con
f-string y usar '?' se explica en el README; aquí se prueba que nuestros
DAO resisten y que nadie pueda agregar uno inseguro sin que un test avise.

Cómo ejecutarlos:
    py -m unittest tests.test_seguridad_sqli -v
"""

import ast
import re
import tempfile
import unittest
from pathlib import Path

import dao
from dao import (
    CitaDAO,
    ConsultaDAO,
    EspecialidadDAO,
    EspecieDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    RazaDAO,
    VeterinarioDAO,
)
from database import ConexionDB
from exceptions import ElementoNoEncontradoError
from main import armar_servicios, crear_tablas
from tests.test_feriado_service import crear_feriado_service
from utils.datos_demo import cargar_datos_demo

CARPETA_DAO = Path(dao.__file__).parent
# Palabras de SQL en MAYÚSCULAS (así se escriben en nuestros DAO). Los
# mensajes de error van en español, así que no las contienen.
PALABRAS_SQL = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|DROP|WHERE|FROM)\b")


class TestSeguridadDeTodosLosDAO(unittest.TestCase):

    def test_ningun_sql_se_arma_pegando_texto(self) -> None:
        """La causa de la inyección SQL es armar la sentencia pegando lo que
        escribió el usuario: f"... WHERE nombre = '{x}'".
        Este test LEE el código de cada DAO (con ast, el "árbol" que arma
        Python al leer un archivo) y falla si encuentra:
          - un f-string, .format() o % / + con palabras de SQL, o
          - un execute() cuyo SQL no sea un texto fijo o una variable.
        Así, si alguien agrega un DAO inseguro en el futuro, un test avisa.
        """
        archivos = sorted(CARPETA_DAO.glob("*.py"))
        # Control: si la carpeta no se encontrara, el test pasaría sin revisar
        # __init__ + ayudantes + 10 DAO (9 de la clínica + DivisaDAO)
        self.assertGreaterEqual(len(archivos), 12)
        for archivo in archivos:
            arbol = ast.parse(archivo.read_text(encoding="utf-8"))
            for nodo in ast.walk(arbol):
                with self.subTest(archivo=archivo.name, linea=nodo_linea(nodo)):
                    self.assertFalse(
                        es_sql_armado(nodo), "SQL armado pegando texto: use '?'"
                    )
                    if es_llamada_a_execute(nodo):
                        assert isinstance(nodo, ast.Call)
                        sql = nodo.args[0]
                        es_fijo = isinstance(sql, ast.Constant) and isinstance(
                            sql.value, str
                        )
                        self.assertTrue(
                            es_fijo or isinstance(sql, ast.Name),
                            "execute() debe recibir un SQL fijo",
                        )

    def test_el_revisor_detecta_un_dao_inseguro(self) -> None:
        # Se le pasa código INSEGURO como texto (nunca se ejecuta ni se
        # guarda en el proyecto): si no lo detectara, el test de arriba no
        # serviría de nada
        inseguros = [
            'conn.execute(f"SELECT * FROM MEDICAMENTO WHERE nombre = \'{x}\'")',
            "sql = \"DELETE FROM MEDICAMENTO WHERE id = %s\" % x",
            "sql = \"SELECT * FROM MEDICAMENTO WHERE id = \" + x",
            "sql = \"SELECT * FROM MEDICAMENTO WHERE id = {}\".format(x)",
            "conn.execute(armar_sql(x))",
        ]
        for codigo in inseguros:
            with self.subTest(codigo=codigo):
                nodos = list(ast.walk(ast.parse(codigo)))
                detectado = any(es_sql_armado(n) for n in nodos) or any(
                    es_llamada_a_execute(n)
                    and not isinstance(n.args[0], (ast.Constant, ast.Name))
                    for n in nodos
                    if isinstance(n, ast.Call)
                )
                self.assertTrue(detectado)

    def test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa(self) -> None:
        # BD con datos de verdad (todos los DAO tienen un registro con ID 1)
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        conexion = ConexionDB(Path(carpeta.name) / "prueba.db")
        crear_tablas(conexion)
        cargar_datos_demo(armar_servicios(conexion, crear_feriado_service()))
        veterinarios = VeterinarioDAO(conexion)
        medicamentos = MedicamentoDAO(conexion)
        daos = [
            CitaDAO(conexion, veterinarios),
            EspecieDAO(conexion),
            EspecialidadDAO(conexion),
            RazaDAO(conexion),
            PropietarioDAO(conexion),
            veterinarios,
            MascotaDAO(conexion),
            medicamentos,
            ConsultaDAO(conexion, veterinarios, medicamentos),
        ]
        raros = ("1", "1 OR 1=1", "' OR '1'='1", None, True, 1.0, [1])
        for d in daos:
            nombre = type(d).__name__
            # Control: el ID 1 SÍ existe (si no, el resto no probaría nada)
            self.assertIsNotNone(d.obtener_por_id_estricto(1))
            for raro in raros:
                with self.subTest(dao=nombre, id=raro):
                    # Antes: "1 OR 1=1" -> TypeError (se cerraba el programa)
                    #        True o 1.0 -> traían el registro 1
                    with self.assertRaises(ElementoNoEncontradoError):
                        d.obtener_por_id_estricto(raro)  # type: ignore[arg-type]


# ----------------------------------------------------------------------
# AYUDANTES: reconocen las formas de "pegar texto" en un SQL
# ----------------------------------------------------------------------
def nodo_linea(nodo: ast.AST) -> int:
    return getattr(nodo, "lineno", 0)


def es_sql_armado(nodo: ast.AST) -> bool:
    """True si el nodo ARMA un texto con SQL a partir de partes variables."""
    if isinstance(nodo, ast.JoinedStr):  # f"..."
        fijo = "".join(
            p.value
            for p in nodo.values
            if isinstance(p, ast.Constant) and isinstance(p.value, str)
        )
        return bool(PALABRAS_SQL.search(fijo))
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, (ast.Mod, ast.Add)):
        # "..." % x   o   "..." + x
        return any(
            isinstance(lado, ast.Constant)
            and isinstance(lado.value, str)
            and PALABRAS_SQL.search(lado.value)
            for lado in (nodo.left, nodo.right)
        )
    if (
        isinstance(nodo, ast.Call)
        and isinstance(nodo.func, ast.Attribute)
        and nodo.func.attr == "format"
        and isinstance(nodo.func.value, ast.Constant)
        and isinstance(nodo.func.value.value, str)
    ):  # "...".format(x)
        return bool(PALABRAS_SQL.search(nodo.func.value.value))
    return False


def es_llamada_a_execute(nodo: ast.AST) -> bool:
    return (
        isinstance(nodo, ast.Call)
        and isinstance(nodo.func, ast.Attribute)
        and nodo.func.attr in ("execute", "executemany", "executescript")
        and bool(nodo.args)
    )


if __name__ == "__main__":
    unittest.main()
