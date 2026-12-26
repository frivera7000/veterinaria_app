"""
Tests de dao/especie_dao.py y dao/especialidad_dao.py con una BD temporal.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from dao import EspecialidadDAO, EspecieDAO
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoNoEncontradoError,
    PersistenciaError,
)
from main import crear_tablas
from models import Especialidad, Especie
from services import CatalogoService

class BaseCatalogos(unittest.TestCase):
    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.conexion = ConexionDB(Path(self.carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        self.especies = EspecieDAO(self.conexion)
        self.especialidades = EspecialidadDAO(self.conexion)

    def tearDown(self) -> None:
        self.carpeta.cleanup()

    def ejecutar_sql(self, sql: str, datos=()) -> None:
        """SQL directo: simula a alguien que escribe sin pasar por el programa."""
        with self.conexion.obtener_conexion() as conn:
            conn.execute(sql, datos)

    def catalogo_corto(self):
        return [
            Especie(1, "Perro", False, 7),
            Especie(4, "Hamster", True, 2),
        ]


# ======================================================================
# ESPECIES
# ======================================================================
class TestEspecieDAO(BaseCatalogos):
    def test_carga_el_catalogo_real_del_servicio(self) -> None:
        # Las 11 especies reales deben pasar todos los CHECK de la tabla
        catalogo = CatalogoService.crear_catalogo_especies()
        self.especies.cargar_catalogo(catalogo)
        leidas = self.especies.listar_todas()
        self.assertEqual(
            [(e.id_especie, e.nombre_especie) for e in leidas],
            [(e.id_especie, e.nombre_especie) for e in catalogo],
        )

    def test_conserva_ids_fijos_nombres_y_booleanos(self) -> None:
        self.especies.cargar_catalogo(self.catalogo_corto())
        hamster = self.especies.obtener_por_id_estricto(4)
        self.assertEqual(hamster.nombre_especie, "HAMSTER")
        # assertIs: debe ser True de verdad (bool), no el 1 que guarda la BD
        self.assertIs(hamster.es_exotica, True)
        self.assertIs(self.especies.obtener_por_id_estricto(1).es_exotica, False)
        self.assertEqual(hamster.edad_geriatrica, 2)

    def test_cargar_dos_veces_no_duplica(self) -> None:
        # Es lo que pasa cada vez que se inicia el programa
        self.especies.cargar_catalogo(self.catalogo_corto())
        self.especies.cargar_catalogo(self.catalogo_corto())
        self.assertEqual(len(self.especies.listar_todas()), 2)

    def test_volver_a_cargar_no_pisa_los_cambios(self) -> None:
        self.especies.cargar_catalogo(self.catalogo_corto())
        perro = self.especies.obtener_por_id_estricto(1)
        perro.edad_geriatrica = 8
        self.especies.actualizar(perro)
        self.especies.cargar_catalogo(self.catalogo_corto())  # reinicio
        self.assertEqual(self.especies.obtener_por_id_estricto(1).edad_geriatrica, 8)

    def test_especie_sin_id_no_existe(self) -> None:
        # El ID es obligatorio: una especie sin ID ni siquiera se puede crear
        for id_malo in (None, 0, True, "1"):
            with self.subTest(id=id_malo):
                with self.assertRaises(DatosInvalidosError):
                    Especie(id_malo, "Sin ID", False, 5)  # type: ignore[arg-type]

    def test_dato_invalido_en_el_catalogo_no_se_salta_en_silencio(self) -> None:
        # Por esto se usa ON CONFLICT ... DO NOTHING y no INSERT OR IGNORE:
        # un catálogo con un error debe AVISAR y no cargar nada a medias.
        # El modelo no deja crear una Especie con edad 0, así que se usa un
        # objeto "imitación" con los mismos atributos (como haría un bug).
        gato_invalido = SimpleNamespace(
            id_especie=2, nombre_especie="Gato", es_exotica=False, edad_geriatrica=0
        )
        catalogo = self.catalogo_corto() + [gato_invalido]
        with self.assertRaises(PersistenciaError) as error:
            self.especies.cargar_catalogo(catalogo)  # type: ignore[arg-type]
        self.assertIsInstance(error.exception.__cause__, sqlite3.IntegrityError)
        # Todo o nada: tampoco quedaron PERRO ni HAMSTER
        self.assertEqual(self.especies.listar_todas(), [])

    def test_la_bd_rechaza_datos_invalidos(self) -> None:
        sql = "INSERT INTO ESPECIE VALUES (?, ?, ?, ?)"
        invalidos = {
            # Con un nombre VÁLIDO: así falla por el dato que se prueba
            "edad cero": (1, "PERRO", 0, 0),
            "edad negativa": (1, "PERRO", 0, -3),
            "edad texto": (1, "PERRO", 0, "siete"),
            "exótica = 5": (1, "PERRO", 5, 7),
            "exótica texto": (1, "PERRO", "no", 7),
            "nombre vacío": (1, "   ", 0, 7),
            "nombre nulo": (1, None, 0, 7),
            "nombre sin letras": (1, "123", 0, 7),
            "nombre con minúsculas": (1, "Perro", 0, 7),
            "nombre con tilde": (1, "HÁMSTER", 1, 2),
        }
        for caso, datos in invalidos.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)

    def test_obtener_inexistente(self) -> None:
        self.especies.cargar_catalogo(self.catalogo_corto())
        for id_inexistente in (99, 0, -1, 10**20):
            with self.subTest(id=id_inexistente):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.especies.obtener_por_id_estricto(id_inexistente)

    def test_actualizar_edad_geriatrica(self) -> None:
        self.especies.cargar_catalogo(self.catalogo_corto())
        hamster = self.especies.obtener_por_id_estricto(4)
        hamster.edad_geriatrica = 3
        self.especies.actualizar(hamster)
        self.assertEqual(self.especies.obtener_por_id_estricto(4).edad_geriatrica, 3)
        # La otra especie no cambió
        self.assertEqual(self.especies.obtener_por_id_estricto(1).edad_geriatrica, 7)

    def test_nombre_con_tilde_se_rechaza_y_minusculas_se_convierten(self) -> None:
        # La regla está en el MODELO: ni siquiera se llega al DAO
        with self.assertRaises(DatosInvalidosError):
            Especie(4, "Hámster", True, 2)
        self.assertEqual(Especie(4, "hamster", True, 2).nombre_especie, "HAMSTER")

    def test_actualizar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.especies.actualizar(Especie(99, "Perro", False, 7))

    def test_fila_danada(self) -> None:
        with self.conexion.obtener_conexion() as conn:
            conn.execute("PRAGMA ignore_check_constraints = ON;")
            conn.execute("INSERT INTO ESPECIE VALUES (1, 'PERRO', 0, 0)")
        with self.assertRaises(PersistenciaError) as error:
            self.especies.listar_todas()
        self.assertIsInstance(error.exception.__cause__, ValueError)


# ======================================================================
# ESPECIALIDADES
# ======================================================================
class TestEspecialidadDAO(BaseCatalogos):
    def test_carga_el_catalogo_real_del_servicio(self) -> None:
        catalogo = CatalogoService.crear_catalogo_especialidades()
        self.especialidades.cargar_catalogo(catalogo)
        self.especialidades.cargar_catalogo(catalogo)  # reinicio: no duplica
        leidas = self.especialidades.listar_todas()
        self.assertEqual(len(leidas), len(catalogo))
        exoticos = self.especialidades.obtener_por_id_estricto(3)
        self.assertEqual(
            exoticos.nombre_especialidad, "MEDICINA DE ANIMALES EXOTICOS"
        )
        self.assertIs(exoticos.atiende_exoticos, True)
        self.assertIs(exoticos.es_quirurgica, False)
        cirugia = self.especialidades.obtener_por_id_estricto(2)
        self.assertIs(cirugia.es_quirurgica, True)

    def test_especialidad_sin_id_no_existe(self) -> None:
        for id_malo in (None, 0, True, "1"):
            with self.subTest(id=id_malo):
                with self.assertRaises(DatosInvalidosError):
                    Especialidad(id_malo, "Sin ID", False)  # type: ignore[arg-type]

    def test_la_bd_rechaza_datos_invalidos(self) -> None:
        sql = "INSERT INTO ESPECIALIDAD VALUES (?, ?, ?, ?)"
        for caso, datos in {
            # Con un nombre VÁLIDO: así falla por el dato que se prueba
            "quirúrgica = 2": (1, "CIRUGIA", 2, 0),
            "exóticos = -1": (1, "CIRUGIA", 0, -1),
            "nombre vacío": (1, "", 0, 0),
            "nombre con tilde": (1, "CIRUGÍA", 1, 0),
            "nombre con minúsculas": (1, "Cirugia", 1, 0),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)

    def test_obtener_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.especialidades.obtener_por_id_estricto(1)

    def test_no_se_puede_actualizar_ni_eliminar(self) -> None:
        # Catálogo de solo lectura: cambiar 'atiende_exoticos' rompería la
        # regla de exóticos de los veterinarios ya asignados
        for metodo in ("actualizar", "eliminar"):
            with self.subTest(metodo=metodo):
                self.assertFalse(hasattr(EspecialidadDAO, metodo))


if __name__ == "__main__":
    unittest.main()
