"""
Tests de dao/medicamento_dao.py con una BD temporal (nunca la real).
"""

import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import get_args, get_type_hints
from unittest.mock import patch

import dao
from dao import MedicamentoDAO
from dao.ayudantes import construir, ids_en_json
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    PersistenciaError,
    ReferenciaIntegridadError,
    VetCareError,
)
from main import crear_tablas
from models import Medicamento
from utils.validaciones import STOCK_MAXIMO


class ConexionQueFallaAlFinal(ConexionDB):
    """Conexión de prueba: si 'fallar' es True, falla justo antes del commit."""

    fallar = False

    @contextmanager
    def obtener_conexion(self):
        with super().obtener_conexion() as conn:
            yield conn
            if self.fallar:
                raise sqlite3.OperationalError("disk full")


class BaseMedicamentoDAO(unittest.TestCase):
    """setUp común: una BD temporal nueva y vacía para cada test."""

    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.conexion = ConexionDB(Path(self.carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        self.dao = MedicamentoDAO(self.conexion)

    def tearDown(self) -> None:
        self.carpeta.cleanup()

    def guardar(self, nombre="Amoxicilina 500mg", precio=5000, stock=10):
        """Inserta un medicamento válido por defecto y devuelve el objeto que
        arma el DAO (ya con su ID)."""
        return self.dao.insertar(nombre, precio, stock)

    def id_de(self, medicamento: Medicamento) -> int:
        assert medicamento.id_medicamento is not None
        return medicamento.id_medicamento

    def ejecutar_sql(self, sql: str, datos=()) -> None:
        """SQL directo: simula a alguien que escribe sin pasar por el programa."""
        with self.conexion.obtener_conexion() as conn:
            conn.execute(sql, datos)

    def nombres(self, medicamentos) -> list:
        return [m.nombre_comercial for m in medicamentos]


# ======================================================================
# TABLA
# ======================================================================
class TestTabla(BaseMedicamentoDAO):
    def test_crear_dos_veces_no_borra_los_datos(self) -> None:
        # Es lo que pasa cada vez que se inicia el programa
        self.guardar()
        crear_tablas(self.conexion)
        self.assertEqual(self.nombres(self.dao.listar_todos()), ["AMOXICILINA 500MG"])

    def test_la_bd_rechaza_datos_invalidos_aunque_se_salte_el_modelo(self) -> None:
        sql = "INSERT INTO MEDICAMENTO (nombre_comercial, precio, stock) VALUES (?,?,?)"
        invalidos = {
            "precio cero": ("A", 0, 1),
            "precio negativo": ("A", -500, 1),
            "precio texto": ("A", "abc", 1),
            "precio decimal": ("A", 5.5, 1),
            "precio nulo": ("A", None, 1),
            "stock negativo": ("A", 100, -1),
            "stock texto": ("A", 100, "abc"),
            "nombre nulo": (None, 100, 1),
            "nombre vacío": ("", 100, 1),
            "nombre sin letras": ("12345", 100, 1),
            "nombre con minúsculas": ("Amoxi", 100, 1),
            "nombre con tilde": ("ÁCIDO", 100, 1),
            "nombre con ñ": ("NIÑO", 100, 1),
        }
        for caso, datos in invalidos.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)
        self.assertEqual(self.dao.listar_todos(), [])


# ======================================================================
# AYUDANTE construir (fila -> objeto)
# ======================================================================
class TestConstruir(unittest.TestCase):
    def test_lo_que_el_constructor_no_acepta_es_persistencia_error(self) -> None:
        casos = {
            "dato vacío": ((1, "X", None, 1), DatosInvalidosError),
            "falta un dato": ((1, "X", 100), TypeError),
            "sobra un dato": ((1, "X", 100, 1, "otro"), TypeError),
        }
        for caso, (valores, causa) in casos.items():
            with self.subTest(caso=caso):
                with self.assertRaises(PersistenciaError) as error:
                    construir(Medicamento, *valores)
                # La causa real no se pierde
                self.assertIsInstance(error.exception.__cause__, causa)


class TestIdsEnJson(unittest.TestCase):
    def test_siempre_es_una_lista_nunca_none(self) -> None:
        # None en el SQL podría leerse como "sin filtro" y traer TODO
        self.assertEqual(ids_en_json([7, 2, 7]), "[2, 7]")
        for ids in ([], [None, True, 0, "1 OR 1=1"]):
            with self.subTest(ids=ids):
                self.assertEqual(ids_en_json(ids), "[]")


# ======================================================================
# C: CREATE
# ======================================================================
class TestInsertar(BaseMedicamentoDAO):
    def test_asigna_los_id_de_la_bd(self) -> None:
        self.assertEqual(self.guardar("Uno").id_medicamento, 1)
        self.assertEqual(self.guardar("Dos").id_medicamento, 2)

    def test_lo_guardado_se_lee_igual(self) -> None:
        self.guardar("Amoxicilina 500mg", 5000, 10)
        leido = self.dao.obtener_por_id_estricto(1)
        self.assertIsInstance(leido, Medicamento)
        self.assertEqual(leido.id_medicamento, 1)
        self.assertEqual(leido.nombre_comercial, "AMOXICILINA 500MG")
        self.assertEqual((leido.precio, leido.stock), (5000, 10))

    def test_nombre_duplicado_sin_importar_espacios(self) -> None:
        self.guardar("Amoxicilina 500mg")
        for repetido in ("AMOXICILINA 500MG", "amoxicilina 500 mg", "Amoxicilina500mg"):
            with self.subTest(nombre=repetido):
                with self.assertRaises(ElementoDuplicadoError) as error:
                    self.dao.insertar(repetido, 5000, 10)
                # 'from error': conserva el error técnico original
                self.assertIsInstance(error.exception.__cause__, sqlite3.IntegrityError)
        self.assertEqual(len(self.dao.listar_todos()), 1)

    def test_otra_dosis_no_es_duplicado(self) -> None:
        self.guardar("Amoxicilina 500mg")
        self.guardar("Amoxicilina 250mg")
        self.assertEqual(len(self.dao.listar_todos()), 2)

    def test_el_dao_tambien_limpia_y_rechaza_datos_invalidos(self) -> None:
        # El modelo limpia (validar_datos) ANTES del INSERT: nada a medias
        self.assertEqual(self.guardar("amoxicilina  500mg").nombre_comercial,
                         "AMOXICILINA 500MG")
        for datos in (("", 5000, 1), ("X", 0, 1), ("X", 1, -1), ("X", None, 1)):
            with self.subTest(datos=datos):
                with self.assertRaises(DatosInvalidosError):
                    self.dao.insertar(*datos)
        self.assertEqual(len(self.dao.listar_todos()), 1)

    def test_el_objeto_nace_con_su_id(self) -> None:
        # No existe un medicamento "sin guardar": el ID es obligatorio
        for id_malo in (None, 0, -1, True, "1"):
            with self.subTest(id=id_malo):
                with self.assertRaises(DatosInvalidosError):
                    Medicamento(id_malo, "X", 1, 1)  # type: ignore[arg-type]

    def test_si_falla_al_confirmar_no_queda_nada(self) -> None:
        # El INSERT funciona, pero la transacción falla al final (disco lleno)
        self.dao = MedicamentoDAO(ConexionQueFallaAlFinal(self.conexion.ruta_db))
        with patch.object(ConexionQueFallaAlFinal, "fallar", True):
            with self.assertRaises(PersistenciaError):
                self.dao.insertar("Amoxicilina", 5000, 10)
        self.assertEqual(self.dao.listar_todos(), [])

    def test_numero_que_no_cabe_en_la_bd(self) -> None:
        # Al insertar lo frena el modelo (PRECIO_MAXIMO); al actualizar solo el
        # precio, el DAO igual se defiende: sin traducir, OverflowError
        # cerraría el programa
        with self.assertRaises(DatosInvalidosError):
            self.dao.insertar("Caro", 10**20, 1)
        medicamento = self.guardar()
        with self.assertRaises(PersistenciaError) as error:
            self.dao.actualizar_precio(self.id_de(medicamento), 10**20)
        self.assertIsInstance(error.exception.__cause__, OverflowError)


# ======================================================================
# R: READ
# ======================================================================
class TestLeer(BaseMedicamentoDAO):
    def test_listar_vacio(self) -> None:
        self.assertEqual(self.dao.listar_todos(), [])

    def test_listar_en_orden_alfabetico(self) -> None:
        for nombre in ("Meloxicam", "Amoxicilina", "Ivermectina"):
            self.guardar(nombre)
        self.assertEqual(
            self.nombres(self.dao.listar_todos()),
            ["AMOXICILINA", "IVERMECTINA", "MELOXICAM"],
        )

    def test_listar_por_ids_trae_solo_esos(self) -> None:
        # Lo usa ConsultaDAO: solo los medicamentos de las recetas que leyó
        amoxicilina = self.guardar("Amoxicilina")
        self.guardar("Meloxicam")
        ivermectina = self.guardar("Ivermectina")
        ids = [self.id_de(ivermectina), self.id_de(amoxicilina), 99]
        self.assertEqual(
            self.nombres(self.dao.listar_por_ids(ids)), ["AMOXICILINA", "IVERMECTINA"]
        )
        # Lo que no puede ser ID se descarta (un ataque es solo un texto más)
        for ids in ([], ["1 OR 1=1", "' OR '1'='1", True, 1.0, None, 0, 10**20]):
            with self.subTest(ids=ids):
                self.assertEqual(self.dao.listar_por_ids(ids), [])

    def test_estricto_lanza_error_si_no_existe(self) -> None:
        self.guardar()
        # 10**20 no cabe en SQLite: también debe decir "no existe"
        for id_inexistente in (99999, 0, -1, 2**63, 10**20):
            with self.subTest(id=id_inexistente):
                with self.assertRaises(ElementoNoEncontradoError) as error:
                    self.dao.obtener_por_id_estricto(id_inexistente)
                self.assertIsInstance(error.exception, VetCareError)
                self.assertIn(str(id_inexistente), str(error.exception))

    def test_existe_nombre(self) -> None:
        self.assertIs(self.dao.existe_nombre("Amoxicilina 500mg"), False)
        self.guardar("Amoxicilina 500mg")
        for escrito in (
            "amoxicilina 500mg",
            " AMOXICILINA  500 MG ",
            "Amoxicilina500mg",
        ):
            with self.subTest(nombre=escrito):
                # assertIs: tiene que ser True de verdad, no algo "parecido"
                self.assertIs(self.dao.existe_nombre(escrito), True)
        # Es exacto: una parte del nombre u otra dosis no bastan
        for distinto in ("Amoxicilina", "Amoxicilina 250mg"):
            with self.subTest(nombre=distinto):
                self.assertIs(self.dao.existe_nombre(distinto), False)

    def test_obtener_por_nombre_estricto(self) -> None:
        guardado = self.guardar("Amoxicilina 500mg")
        self.guardar("Amoxicilina 250mg")
        for escrito in (
            "amoxicilina 500mg",
            " AMOXICILINA  500 MG ",
            "Amoxicilina500mg",
        ):
            with self.subTest(nombre=escrito):
                leido = self.dao.obtener_por_nombre_estricto(escrito)
                self.assertEqual(leido.id_medicamento, guardado.id_medicamento)
        # Exacto: una parte del nombre no basta, y un ataque es solo texto
        for distinto in ("Amoxicilina", "Meloxicam", "' OR '1'='1"):
            with self.subTest(nombre=distinto):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_nombre_estricto(distinto)

    def test_ningun_dao_devuelve_opcionales(self) -> None:
        # Regla del proyecto: los DAO no devuelven Optional (objeto o None).
        # Revisa TODOS los DAO de la carpeta dao/, también los que se agreguen.
        for nombre_clase in dao.__all__:
            clase = getattr(dao, nombre_clase)
            for nombre in dir(clase):
                if nombre.startswith("_"):
                    continue
                tipo = get_type_hints(getattr(clase, nombre)).get("return")
                with self.subTest(metodo=f"{nombre_clase}.{nombre}"):
                    self.assertFalse(
                        type(None) in get_args(tipo), f"{nombre} devuelve {tipo}"
                    )

    def test_buscar_por_termino(self) -> None:
        for nombre in ("Amoxicilina 500mg", "Amoxicilina 250mg", "Meloxicam"):
            self.guardar(nombre)
        for escrito in ("amoxi", "AMOXI", "  Amoxi  "):
            with self.subTest(termino=escrito):
                self.assertEqual(
                    self.nombres(self.dao.buscar_por_termino(escrito)),
                    ["AMOXICILINA 250MG", "AMOXICILINA 500MG"],
                )
        self.assertEqual(self.dao.buscar_por_termino("no existe"), [])

    def test_comodines_de_like_se_buscan_como_texto(self) -> None:
        # En LIKE, % = "cualquier texto" y _ = "cualquier letra". Sin
        # escaparlos, buscar "%" o "_" traería TODOS los medicamentos.
        # (_ y \ ya no se aceptan en un nombre, pero sí se pueden ESCRIBIR
        # al buscar: tampoco deben traer todo ni dar error.)
        for nombre in ("Suero 0.9%", "Amoxicilina", "Meloxicam"):
            self.guardar(nombre)
        casos = {"%": ["SUERO 0.9%"], "_": [], "\\": [], "0.9%": ["SUERO 0.9%"]}
        for termino, esperado in casos.items():
            with self.subTest(termino=termino):
                self.assertEqual(
                    self.nombres(self.dao.buscar_por_termino(termino)), esperado
                )

    def test_fila_danada_se_informa_como_error_de_persistencia(self) -> None:
        # Se apagan los CHECK para simular un archivo modificado a la fuerza
        with self.conexion.obtener_conexion() as conn:
            conn.execute("PRAGMA ignore_check_constraints = ON;")
            conn.execute(
                "INSERT INTO MEDICAMENTO (nombre_comercial, precio, stock)"
                " VALUES ('MALO', -5, 1)"
            )
        with self.assertRaises(PersistenciaError) as error:
            self.dao.listar_todos()
        self.assertIsInstance(error.exception.__cause__, ValueError)


# ======================================================================
# U: UPDATE
# ======================================================================
class TestActualizar(BaseMedicamentoDAO):
    def test_guarda_los_cambios(self) -> None:
        medicamento = self.guardar("Parasetamol", 5000, 10)
        medicamento.nombre_comercial = "Paracetamol"
        medicamento.precio = 6500
        medicamento.stock = 25
        self.dao.actualizar(medicamento)

        leido = self.dao.obtener_por_id_estricto(self.id_de(medicamento))
        self.assertEqual(leido.nombre_comercial, "PARACETAMOL")
        self.assertEqual((leido.precio, leido.stock), (6500, 25))

    def test_solo_cambia_el_medicamento_indicado(self) -> None:
        uno, dos = self.guardar("Uno", 1000, 1), self.guardar("Dos", 2000, 2)
        uno.precio = 9999
        self.dao.actualizar(uno)
        leido = self.dao.obtener_por_id_estricto(self.id_de(dos))
        self.assertEqual((leido.precio, leido.stock), (2000, 2))

    def test_inexistente_o_sin_guardar(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar(Medicamento(99, "X", 1, 1))

    def test_no_puede_tomar_el_nombre_de_otro(self) -> None:
        self.guardar("Uno")
        dos = self.guardar("Dos")
        dos.nombre_comercial = "Uno"
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.actualizar(dos)
        leido = self.dao.obtener_por_id_estricto(self.id_de(dos))
        self.assertEqual(leido.nombre_comercial, "DOS")


# ======================================================================
# D: DELETE
# ======================================================================
class TestPrecioYStockSueltos(BaseMedicamentoDAO):
    """actualizar_precio y reponer_stock cambian UNA columna, en la BD."""

    def test_cambiar_el_precio_no_pisa_el_stock_de_otra_ventana(self) -> None:
        # Ventana A lee el medicamento (stock 10) para cambiarle el precio...
        leido_por_a = self.dao.obtener_por_id_estricto(self.id_de(self.guardar()))
        # ...mientras tanto, la ventana B repone 5 (stock 15 en la BD)
        self.dao.reponer_stock(self.id_de(leido_por_a), 5)
        # A guarda el precio nuevo. Con actualizar(leido_por_a) guardaría
        # también su stock viejo (10) y se perderían las 5 unidades de B.
        leido_por_a.precio = 6500
        self.dao.actualizar_precio(self.id_de(leido_por_a), leido_por_a.precio)
        final = self.dao.obtener_por_id_estricto(self.id_de(leido_por_a))
        self.assertEqual((final.precio, final.stock), (6500, 15))

    def test_reponer_desde_dos_ventanas_suma_las_dos(self) -> None:
        medicamento = self.guardar(stock=10)
        self.dao.reponer_stock(self.id_de(medicamento), 5)  # ventana A
        self.dao.reponer_stock(self.id_de(medicamento), 7)  # ventana B
        leido = self.dao.obtener_por_id_estricto(self.id_de(medicamento))
        self.assertEqual(leido.stock, 22)

    def test_la_bd_sigue_cuidando_los_valores(self) -> None:
        # El servicio valida antes, pero si alguien se lo salta, el CHECK frena
        medicamento = self.guardar(stock=10)
        with self.assertRaises(PersistenciaError):
            self.dao.actualizar_precio(self.id_de(medicamento), 0)
        with self.assertRaises(PersistenciaError):
            self.dao.reponer_stock(self.id_de(medicamento), -50)  # quedaría -40
        leido = self.dao.obtener_por_id_estricto(self.id_de(medicamento))
        self.assertEqual((leido.precio, leido.stock), (5000, 10))

    def test_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar_precio(99, 6500)
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.reponer_stock(99, 5)

    def test_actualizar_nombre_no_pisa_el_stock_de_otra_ventana(self) -> None:
        medicamento = self.guardar("Amoxisilina", stock=10)
        self.dao.reponer_stock(self.id_de(medicamento), 5)  # otra ventana
        self.dao.actualizar_nombre(self.id_de(medicamento), "AMOXICILINA")
        leido = self.dao.obtener_por_id_estricto(self.id_de(medicamento))
        self.assertEqual((leido.nombre_comercial, leido.stock), ("AMOXICILINA", 15))
        # Al nombre de OTRO: el UNIQUE lo frena (sin contar espacios)
        self.guardar("Meloxicam")
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.actualizar_nombre(self.id_de(medicamento), "MELOXI CAM")
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar_nombre(99, "IBUPROFENO")

    def test_reponer_no_pasa_el_stock_maximo_ni_con_dos_ventanas(self) -> None:
        # Las dos ventanas leen stock 99.990 y cada una quiere reponer 10:
        # el servicio de cada una lo aprueba (99.990 + 10 = 100.000), pero
        # la segunda dejaría 100.010. El "AND stock + ? <= ?" del SQL la frena.
        medicamento = self.guardar(stock=STOCK_MAXIMO - 10)
        self.dao.reponer_stock(self.id_de(medicamento), 10)  # ventana A
        with self.assertRaises(OperacionInvalidaError):
            self.dao.reponer_stock(self.id_de(medicamento), 10)  # ventana B
        leido = self.dao.obtener_por_id_estricto(self.id_de(medicamento))
        self.assertEqual(leido.stock, STOCK_MAXIMO)


class TestEliminar(BaseMedicamentoDAO):
    def test_elimina_solo_el_indicado(self) -> None:
        uno = self.guardar("Uno")
        self.guardar("Dos")
        self.dao.eliminar(self.id_de(uno))
        self.assertEqual(self.nombres(self.dao.listar_todos()), ["DOS"])

    def test_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.eliminar(99)

    def test_un_id_eliminado_no_se_reutiliza(self) -> None:
        self.guardar("Uno")
        dos = self.guardar("Dos")
        self.dao.eliminar(self.id_de(dos))
        self.assertEqual(self.guardar("Tres").id_medicamento, 3)

    def test_no_se_elimina_si_esta_en_una_receta(self) -> None:
        # Tabla de prueba: la real (RECETA_MEDICA) llega con su propio DAO
        medicamento = self.guardar()
        self.ejecutar_sql(
            "CREATE TABLE RECETA_PRUEBA (id INTEGER PRIMARY KEY, id_medicamento"
            " INTEGER NOT NULL REFERENCES MEDICAMENTO(id_medicamento))"
        )
        self.ejecutar_sql(
            "INSERT INTO RECETA_PRUEBA (id_medicamento) VALUES (?)",
            (medicamento.id_medicamento,),
        )
        with self.assertRaises(ReferenciaIntegridadError) as error:
            self.dao.eliminar(self.id_de(medicamento))
        self.assertIsInstance(error.exception, PersistenciaError)
        self.assertIsInstance(error.exception.__cause__, sqlite3.IntegrityError)
        self.assertEqual(len(self.dao.listar_todos()), 1)


# ======================================================================
# SEGURIDAD
# ======================================================================
class TestSeguridad(BaseMedicamentoDAO):
    ATAQUES = (
        "' OR '1'='1",
        "' OR 1=1 --",
        "'; DROP TABLE MEDICAMENTO; --",
        "' UNION SELECT 1, name, 1, 1 FROM sqlite_master --",
    )

    def setUp(self) -> None:
        super().setUp()
        self.guardar("Amoxicilina")
        self.guardar("Meloxicam")

    def test_inyeccion_en_las_busquedas_no_devuelve_nada(self) -> None:
        for ataque in self.ATAQUES:
            with self.subTest(ataque=ataque):
                self.assertEqual(self.dao.buscar_por_termino(ataque), [])
                self.assertIs(self.dao.existe_nombre(ataque), False)
        # La tabla sigue ahí, con sus dos filas
        self.assertEqual(len(self.dao.listar_todos()), 2)

    def test_inyeccion_al_insertar_se_guarda_como_simple_texto(self) -> None:
        ataque = "X'); DROP TABLE MEDICAMENTO; --"
        # 1a barrera: el MODELO no lo acepta como nombre (lista blanca), y el
        # DAO lo limpia con el modelo antes del INSERT
        with self.assertRaises(DatosInvalidosError):
            self.dao.insertar(ataque, 5000, 1)
        # 2a barrera: aunque llegara a la BD (cambio de nombre directo), los
        # '?' lo guardan como TEXTO y la tabla sigue ahí
        medicamento = self.dao.listar_todos()[0]
        self.dao.actualizar_nombre(self.id_de(medicamento), ataque)
        with self.conexion.obtener_conexion() as conn:
            nombres = [
                fila[0]
                for fila in conn.execute("SELECT nombre_comercial FROM MEDICAMENTO")
            ]
        self.assertEqual(len(nombres), 2)  # la tabla sigue con sus dos filas
        self.assertIn(ataque, nombres)

    def test_error_de_bd_no_muestra_detalles_tecnicos(self) -> None:
        self.ejecutar_sql("DROP TABLE MEDICAMENTO")
        with self.assertRaises(PersistenciaError) as error:
            self.dao.listar_todos()
        self.assertIsInstance(error.exception.__cause__, sqlite3.OperationalError)
        for detalle in ("MEDICAMENTO", "no such table", "SELECT"):
            self.assertNotIn(detalle, str(error.exception))


if __name__ == "__main__":
    unittest.main()
