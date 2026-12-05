"""
Tests de database/conexion.py.

Cada test usa un archivo .db dentro de una carpeta temporal que se borra al
terminar: nunca se toca la base de datos real del programa.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from database import RUTA_DB_POR_DEFECTO, ConexionDB


class BaseConexionTemporal(unittest.TestCase):
    """setUp común: una ConexionDB apuntando a una BD temporal con 2 tablas."""

    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.ruta = Path(self.carpeta.name) / "prueba.db"
        self.conexion = ConexionDB(self.ruta)
        # Tablas mínimas padre/hijo para probar transacciones y FK.
        with self.conexion.obtener_conexion() as conn:
            conn.execute(
                "CREATE TABLE PADRE (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE HIJO ("
                " id INTEGER PRIMARY KEY,"
                " id_padre INTEGER NOT NULL REFERENCES PADRE(id))"
            )

    def tearDown(self):
        # En Windows no se puede borrar un .db abierto: si este cleanup falla,
        # es señal de que alguna conexión quedó sin cerrar.
        self.carpeta.cleanup()

    def contar_padres(self) -> int:
        """Cuenta las filas de PADRE con una conexión NUEVA (lo realmente guardado)."""
        with self.conexion.obtener_conexion() as conn:
            return conn.execute("SELECT COUNT(*) FROM PADRE").fetchone()[0]


class TestRuta(unittest.TestCase):
    def test_ruta_por_defecto_es_absoluta_y_queda_en_database(self):
        self.assertTrue(RUTA_DB_POR_DEFECTO.is_absolute())
        self.assertEqual(RUTA_DB_POR_DEFECTO.parent.name, "database")
        self.assertEqual(RUTA_DB_POR_DEFECTO.suffix, ".db")

    def test_sin_argumento_usa_la_ruta_por_defecto(self):
        # Solo crear el objeto NO abre ni crea el archivo.
        self.assertEqual(ConexionDB().ruta_db, RUTA_DB_POR_DEFECTO)

    def test_acepta_ruta_como_texto(self):
        self.assertEqual(ConexionDB("otra.db").ruta_db, Path("otra.db"))


class TestConfiguracionConexion(BaseConexionTemporal):
    def test_crea_el_archivo_al_conectar(self):
        self.assertTrue(self.ruta.exists())

    def test_llaves_foraneas_activadas(self):
        with self.conexion.obtener_conexion() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_fk_rechaza_hijo_con_padre_inexistente(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.conexion.obtener_conexion() as conn:
                conn.execute("INSERT INTO HIJO (id_padre) VALUES (?)", (999,))

    def test_filas_se_leen_por_nombre_de_columna(self):
        with self.conexion.obtener_conexion() as conn:
            conn.execute("INSERT INTO PADRE (nombre) VALUES (?)", ("Ana",))
            fila = conn.execute("SELECT id, nombre FROM PADRE").fetchone()
        self.assertEqual(fila["nombre"], "Ana")


class TestTransacciones(BaseConexionTemporal):
    def test_commit_si_el_bloque_termina_bien(self):
        with self.conexion.obtener_conexion() as conn:
            conn.execute("INSERT INTO PADRE (nombre) VALUES (?)", ("Ana",))
            conn.execute("INSERT INTO PADRE (nombre) VALUES (?)", ("Luis",))
        self.assertEqual(self.contar_padres(), 2)

    def test_rollback_de_todo_el_bloque_si_hay_error(self):
        # La primera fila SÍ se insertó, pero el error posterior debe deshacerla:
        # todo o nada (lo que necesitará finalizar_consulta).
        with self.assertRaises(RuntimeError):
            with self.conexion.obtener_conexion() as conn:
                conn.execute("INSERT INTO PADRE (nombre) VALUES (?)", ("Ana",))
                raise RuntimeError("falla a mitad de la transacción")
        self.assertEqual(self.contar_padres(), 0)

    def test_rollback_si_falla_una_restriccion_de_la_bd(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.conexion.obtener_conexion() as conn:
                conn.execute("INSERT INTO PADRE (nombre) VALUES (?)", ("Ana",))
                conn.execute("INSERT INTO PADRE (nombre) VALUES (NULL)")
        self.assertEqual(self.contar_padres(), 0)

    def test_el_error_original_sube_sin_cambios(self):
        error = ValueError("original")
        with self.assertRaises(ValueError) as ctx:
            with self.conexion.obtener_conexion():
                raise error
        self.assertIs(ctx.exception, error)


class TestCierre(BaseConexionTemporal):
    def test_conexion_cerrada_al_salir_del_bloque(self):
        with self.conexion.obtener_conexion() as conn:
            pass
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_conexion_cerrada_aunque_haya_error(self):
        with self.assertRaises(RuntimeError):
            with self.conexion.obtener_conexion() as conn:
                raise RuntimeError("falla")
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
