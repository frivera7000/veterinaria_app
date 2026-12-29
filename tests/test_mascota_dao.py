"""
Tests de dao/mascota_dao.py con una BD temporal (nunca la real).

Cada test crea primero las tablas "padre": el catálogo de especies y dos
propietarios, porque MASCOTA apunta a ellos con sus FK.
"""

import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from dao import EspecieDAO, MascotaDAO, PropietarioDAO, RazaDAO
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    PersistenciaError,
    ReferenciaIntegridadError,
)
from main import crear_tablas
from models import Mascota, Propietario
from services import CatalogoService

# IDs de especie y también de su raza NO ESPECIFICADA
PERRO, GATO = 1, 2
PUG, BEAGLE, PERSA = 104, 117, 202
NACIMIENTO = date(2015, 3, 15)


class BaseMascotaDAO(unittest.TestCase):
    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.conexion = ConexionDB(Path(self.carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        # Padres antes que hijos
        self.especies = EspecieDAO(self.conexion)
        self.especies.cargar_catalogo(CatalogoService.crear_catalogo_especies())
        self.razas = RazaDAO(self.conexion)
        self.razas.cargar_catalogo(CatalogoService.crear_catalogo_razas())
        self.propietarios = PropietarioDAO(self.conexion)
        self.ana = self.propietarios.insertar(
            "12345678-5", "Ana", "Pérez", "912345678", "Los Ángeles"
        )
        self.pedro = self.propietarios.insertar(
            "11111111-1", "Pedro", "Díaz", "998877665", "Los Ángeles"
        )
        self.dao = MascotaDAO(self.conexion)

    def tearDown(self) -> None:
        self.carpeta.cleanup()

    def id_de(self, objeto) -> int:
        """ID de una mascota o de un propietario ya guardado."""
        valor = getattr(objeto, "id_mascota", None) or objeto.id_propietario
        assert valor is not None
        return valor

    def guardar(self, nombre="Firulais", id_raza=PERRO, dueno=None, nacio=None):
        return self.dao.insertar(
            self.id_de(dueno or self.ana),
            nombre,
            nacio or NACIMIENTO,
            self.razas.obtener_por_id_estricto(id_raza),
        )

    def ejecutar_sql(self, sql: str, datos=()) -> None:
        """SQL directo: simula a alguien que escribe sin pasar por el programa."""
        with self.conexion.obtener_conexion() as conn:
            conn.execute(sql, datos)

    def nombres(self, mascotas) -> list:
        return [m.nombre for m in mascotas]


# ======================================================================
# TABLA
# ======================================================================
class TestTabla(BaseMascotaDAO):
    SQL = (
        "INSERT INTO MASCOTA"
        " (nombre, fecha_nacimiento, id_propietario, id_especie, id_raza)"
        " VALUES (?1, ?2, ?3, ?4, ?4)"  # la raza NO ESPECIFICADA de esa especie
    )

    def test_la_bd_rechaza_fechas_imposibles_o_mal_escritas(self) -> None:
        for fecha in (
            "2025-02-31",  # el 31 de febrero no existe
            "2023-02-29",  # 2023 no fue bisiesto
            "15-03-2015",  # formato de pantalla, no ISO
            "2015-3-5",  # sin ceros
            "hola",
            20150315,  # número (STRICT lo pasa a texto, pero no es fecha)
            None,
        ):
            with self.subTest(fecha=fecha):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(self.SQL, ("Luna", fecha, 1, PERRO))
        # Una fecha válida de año bisiesto sí entra
        self.ejecutar_sql(self.SQL, ("Luna", "2024-02-29", 1, PERRO))

    def test_la_bd_rechaza_nombres_sin_normalizar_y_fk_inexistentes(self) -> None:
        for caso, datos in {
            "nombre vacío": ("", "2015-03-15", 1, PERRO),
            "espacio al inicio": (" Luna", "2015-03-15", 1, PERRO),
            "doble espacio": ("Luna  Rosa", "2015-03-15", 1, PERRO),
            "dueño inexistente": ("Luna", "2015-03-15", 99, PERRO),
            "especie inexistente": ("Luna", "2015-03-15", 1, 99),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(self.SQL, datos)


    def test_la_bd_exige_que_raza_y_especie_calcen(self) -> None:
        # Aunque alguien escriba directo en la tabla: un gato no puede ser PUG
        sql = (
            "INSERT INTO MASCOTA"
            " (nombre, fecha_nacimiento, id_propietario, id_especie, id_raza)"
            " VALUES ('Luna', '2015-03-15', 1, ?, ?)"
        )
        for especie, raza in ((GATO, PUG), (PERRO, 999), (PERRO, None)):
            with self.subTest(especie=especie, raza=raza):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, (especie, raza))
        self.ejecutar_sql(sql, (PERRO, PUG))
        with self.assertRaises(sqlite3.IntegrityError):
            self.ejecutar_sql("UPDATE MASCOTA SET id_especie = ?", (GATO,))


# ======================================================================
# C: INSERTAR
# ======================================================================
class TestInsertar(BaseMascotaDAO):
    def test_guarda_y_lee_igual_con_tildes_y_ene(self) -> None:
        guardada = self.guardar("ÑOÑO", GATO)
        self.assertEqual(guardada.id_mascota, 1)
        leida = self.dao.obtener_por_id_estricto(1)
        self.assertIsInstance(leida, Mascota)
        self.assertEqual(leida.nombre, "Ñoño")  # normalizado por el modelo
        # La fecha vuelve como date (no como texto)
        self.assertEqual(leida.fecha_nacimiento, NACIMIENTO)
        self.assertIsInstance(leida.fecha_nacimiento, date)
        self.assertEqual(leida.especie.id_especie, GATO)
        self.assertEqual(leida.consultas, [])  # nace sin consultas

    def test_la_fecha_se_guarda_en_formato_iso(self) -> None:
        self.guardar()
        with self.conexion.obtener_conexion() as conn:
            texto = conn.execute("SELECT fecha_nacimiento FROM MASCOTA").fetchone()[0]
        self.assertEqual(texto, "2015-03-15")

    def test_duplicado_del_mismo_dueno_y_especie(self) -> None:
        self.guardar("Ñoño", GATO)
        for repetido in ("Ñoño", "ñoño", "ÑOÑO", "  ñoño "):
            with self.subTest(nombre=repetido):
                gato = self.razas.obtener_por_id_estricto(GATO)
                with self.assertRaises(ElementoDuplicadoError):
                    self.dao.insertar(self.id_de(self.ana), repetido, NACIMIENTO, gato)
        self.assertEqual(len(self.dao.listar_todas()), 1)

    def test_mismo_nombre_con_otra_especie_u_otro_dueno_es_valido(self) -> None:
        self.guardar("Luna", PERRO)
        self.guardar("Luna", GATO)
        self.guardar("Luna", PERRO, dueno=self.pedro)
        self.assertEqual(len(self.dao.listar_todas()), 3)

    def test_dueno_inexistente(self) -> None:
        perro = self.razas.obtener_por_id_estricto(1)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.insertar(99, "Luna", NACIMIENTO, perro)
        self.assertEqual(self.dao.listar_todas(), [])

    def test_datos_invalidos_no_llegan_a_la_bd(self) -> None:
        perro = self.razas.obtener_por_id_estricto(1)
        with self.assertRaises(DatosInvalidosError):
            self.dao.insertar(self.id_de(self.ana), "12345", NACIMIENTO, perro)
        with self.assertRaises(DatosInvalidosError):  # sin ID no existe una mascota
            Mascota(None, "Luna", NACIMIENTO, perro)  # type: ignore[arg-type]
        self.assertEqual(self.dao.listar_todas(), [])


# ======================================================================
# R: LEER
# ======================================================================
class TestLeer(BaseMascotaDAO):
    def test_listar_todas_en_orden_de_registro(self) -> None:
        self.guardar("Rocky", dueno=self.pedro)
        self.guardar("Firulais")
        self.assertEqual(self.nombres(self.dao.listar_todas()), ["Rocky", "Firulais"])

    def test_agrupar_por_propietario(self) -> None:
        # Todas las mascotas en UNA lectura, cada una con el ID de su dueño
        self.guardar("Firulais")
        self.guardar("Rocky", dueno=self.pedro)
        self.guardar("Luna", GATO)
        grupos = self.dao.agrupar_por_propietario()
        self.assertEqual(
            self.nombres(grupos[self.id_de(self.ana)]), ["Firulais", "Luna"]
        )
        self.assertEqual(self.nombres(grupos[self.id_de(self.pedro)]), ["Rocky"])
        self.assertEqual(grupos.get(99, []), [])  # sin mascotas: no aparece
        # Mapa de identidad: los dos perros comparten el MISMO objeto PERRO
        firulais = grupos[self.id_de(self.ana)][0]
        rocky = grupos[self.id_de(self.pedro)][0]
        self.assertIs(firulais.especie, rocky.especie)

    def test_listar_por_propietario_trae_solo_las_suyas(self) -> None:
        self.guardar("Firulais")
        self.guardar("Luna", GATO)
        self.guardar("Rocky", dueno=self.pedro)
        self.assertEqual(
            self.nombres(self.dao.listar_por_propietario(self.id_de(self.ana))),
            ["Firulais", "Luna"],
        )
        self.assertEqual(
            self.nombres(self.dao.listar_por_propietario(self.id_de(self.pedro))),
            ["Rocky"],
        )
        # Dueño sin mascotas (o inexistente): lista vacía, nunca None
        self.assertEqual(self.dao.listar_por_propietario(99), [])

    def test_mascotas_de_la_misma_especie_comparten_un_objeto(self) -> None:
        self.guardar("Firulais", PERRO)
        self.guardar("Rocky", PERRO, dueno=self.pedro)
        firulais, rocky = self.dao.listar_todas()
        self.assertIs(firulais.especie, rocky.especie)

    def test_dos_razas_comparten_la_especie_pero_no_la_raza(self) -> None:
        self.guardar("Firulais", PUG)
        self.guardar("Rocky", BEAGLE)
        self.guardar("Toby", PUG)
        self.guardar("Michi", PERSA)
        firulais, rocky, toby, michi = self.dao.listar_todas()
        self.assertIs(firulais.raza, toby.raza)
        self.assertIs(firulais.especie, rocky.especie)
        self.assertEqual(
            [m.raza.nombre_raza for m in (firulais, rocky, toby, michi)],
            ["PUG", "BEAGLE", "PUG", "PERSA"],
        )
        self.assertEqual(michi.especie.nombre_especie, "GATO")
        self.assertIs(michi.raza.es_braquicefala, True)
        # Leer una sola trae lo mismo
        self.assertEqual(self.dao.obtener_por_id_estricto(2).raza.id_raza, BEAGLE)

    def test_obtener_inexistente(self) -> None:
        for id_inexistente in (99, 0, -1, 10**20):
            with self.subTest(id=id_inexistente):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_id_estricto(id_inexistente)

    def test_existe_igual(self) -> None:
        self.guardar("Ñoño", GATO)
        id_ana = self.id_de(self.ana)
        self.assertIs(self.dao.existe_igual(id_ana, "Ñoño", GATO), True)
        self.assertIs(self.dao.existe_igual(id_ana, "Ñoño", PERRO), False)
        self.assertIs(self.dao.existe_igual(id_ana, "Luna", GATO), False)
        id_pedro = self.id_de(self.pedro)
        self.assertIs(self.dao.existe_igual(id_pedro, "Ñoño", GATO), False)

    def test_obtener_id_propietario(self) -> None:
        # La mascota no conoce a su dueño: la BD lo responde con un WHERE
        luna = self.guardar("Luna", dueno=self.pedro)
        firulais = self.guardar("Firulais")
        self.assertEqual(
            self.dao.obtener_id_propietario(self.id_de_mascota(luna)),
            self.id_de(self.pedro),
        )
        self.assertEqual(
            self.dao.obtener_id_propietario(self.id_de_mascota(firulais)),
            self.id_de(self.ana),
        )
        for raro in (99, 0, "1 OR 1=1", True, None):
            with self.subTest(id=raro):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_id_propietario(raro)  # type: ignore[arg-type]

    @staticmethod
    def id_de_mascota(mascota: Mascota) -> int:
        assert mascota.id_mascota is not None
        return mascota.id_mascota

    def test_fecha_danada_en_la_bd(self) -> None:
        with self.conexion.obtener_conexion() as conn:
            conn.execute("PRAGMA ignore_check_constraints = ON;")
            conn.execute(TestTabla.SQL, ("Luna", "hola", 1, PERRO))
        with self.assertRaises(PersistenciaError) as error:
            self.dao.listar_todas()
        self.assertIsInstance(error.exception.__cause__, ValueError)

    def test_fecha_futura_en_la_bd_la_rechaza_el_modelo(self) -> None:
        # La BD no puede revisar "no futura" (SQLite no deja usar 'hoy' en un
        # CHECK), pero el modelo sí, al leer: la segunda barrera funciona
        manana = (date.today() + timedelta(days=1)).isoformat()
        self.ejecutar_sql(TestTabla.SQL, ("Luna", manana, 1, PERRO))
        with self.assertRaises(PersistenciaError):
            self.dao.listar_todas()


# ======================================================================
# U y D
# ======================================================================
class TestActualizarYEliminar(BaseMascotaDAO):
    def test_actualiza_nombre_fecha_raza_y_especie(self) -> None:
        mascota = self.guardar("Firulais", PERRO)
        mascota.nombre = "firulais segundo"
        mascota.fecha_nacimiento = date(2016, 1, 1)
        mascota.raza = self.razas.obtener_por_id_estricto(PERSA)
        self.dao.actualizar(mascota)
        leida = self.dao.obtener_por_id_estricto(self.id_de(mascota))
        self.assertEqual(leida.nombre, "Firulais Segundo")
        self.assertEqual(leida.fecha_nacimiento, date(2016, 1, 1))
        self.assertEqual(leida.raza.id_raza, PERSA)
        self.assertEqual(leida.especie.id_especie, GATO)

    def test_no_puede_quedar_igual_a_otra_del_mismo_dueno(self) -> None:
        self.guardar("Luna", PERRO)
        otra = self.guardar("Rocky", PERRO)
        otra.nombre = "LUNA"
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.actualizar(otra)
        leida = self.dao.obtener_por_id_estricto(self.id_de(otra))
        self.assertEqual(leida.nombre, "Rocky")

    def test_actualizar_inexistente(self) -> None:
        perro = self.razas.obtener_por_id_estricto(PERRO)
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar(Mascota(99, "Luna", NACIMIENTO, perro))

    def test_eliminar(self) -> None:
        firulais = self.guardar("Firulais")
        self.guardar("Luna", GATO)
        self.dao.eliminar(self.id_de(firulais))
        self.assertEqual(self.nombres(self.dao.listar_todas()), ["Luna"])
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.eliminar(self.id_de(firulais))

    def test_no_se_elimina_si_tiene_consultas(self) -> None:
        # Tabla de prueba: la real (CONSULTA) llega con su propio DAO
        mascota = self.guardar()
        self.ejecutar_sql(
            "CREATE TABLE CONSULTA_PRUEBA (id INTEGER PRIMARY KEY, id_mascota"
            " INTEGER NOT NULL REFERENCES MASCOTA(id_mascota))"
        )
        self.ejecutar_sql(
            "INSERT INTO CONSULTA_PRUEBA (id_mascota) VALUES (?)",
            (mascota.id_mascota,),
        )
        with self.assertRaises(ReferenciaIntegridadError) as error:
            self.dao.eliminar(self.id_de(mascota))
        self.assertIn("consultas", str(error.exception))
        self.assertEqual(len(self.dao.listar_todas()), 1)

    def test_propietario_con_mascotas_no_se_puede_eliminar(self) -> None:
        # Ahora con la tabla MASCOTA REAL (antes se probaba con una de prueba)
        mascota = self.guardar()
        with self.assertRaises(ReferenciaIntegridadError) as error:
            self.propietarios.eliminar(self.id_de(self.ana))
        self.assertIn("mascotas", str(error.exception))
        # Sin mascotas, sí se puede
        self.dao.eliminar(self.id_de(mascota))
        self.propietarios.eliminar(self.id_de(self.ana))


class TestSeguridad(BaseMascotaDAO):
    def test_inyeccion_en_existe_igual(self) -> None:
        self.guardar()
        for ataque in ("' OR '1'='1", "x'; DROP TABLE MASCOTA; --"):
            with self.subTest(ataque=ataque):
                self.assertIs(
                    self.dao.existe_igual(self.id_de(self.ana), ataque, PERRO), False
                )
        self.assertEqual(len(self.dao.listar_todas()), 1)


class TestFechaDanada(BaseMascotaDAO):
    def test_fecha_con_otra_forma_se_rechaza_al_leer(self) -> None:
        # date.fromisoformat solo aceptaría las dos primeras
        mascota = self.guardar()
        for fecha in ("20150315", "2015-W11-7", "2015-02-31", "2015-03-15x", ""):
            with self.subTest(fecha=fecha):
                with self.conexion.obtener_conexion() as conn:
                    # Archivo modificado a mano: se apagan los CHECK
                    conn.execute("PRAGMA ignore_check_constraints = ON;")
                    conn.execute("UPDATE MASCOTA SET fecha_nacimiento = ?;", (fecha,))
                with self.assertRaises(PersistenciaError) as error:
                    self.dao.obtener_por_id_estricto(self.id_de(mascota))
                self.assertIn("fecha dañada", str(error.exception))


if __name__ == "__main__":
    unittest.main()
