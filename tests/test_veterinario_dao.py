"""
Tests de dao/veterinario_dao.py con una BD temporal (nunca la real).

Cada test carga primero los catálogos REALES (especies y especialidades),
porque las tablas intermedias apuntan a ellos con sus FK.
"""

import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from dao import EspecialidadDAO, EspecieDAO, VeterinarioDAO
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    PersistenciaError,
    ReferenciaIntegridadError,
)
from main import crear_tablas
from models import Especialidad, Veterinario
from services import CatalogoService

RUT_1, RUT_2, RUT_3 = "87654321-4", "7654321-6", "11111111-1"
GENERAL, CIRUGIA, EXOTICOS = 1, 2, 3
PERRO, GATO, CONEJO = 1, 2, 3


class ConexionQueCuenta(ConexionDB):
    """Conexión de prueba que anota cada SELECT que se ejecuta."""

    def __init__(self, ruta_db: Path) -> None:
        super().__init__(ruta_db)
        self.selects: list[str] = []

    @contextmanager
    def obtener_conexion(self):
        with super().obtener_conexion() as conn:
            conn.set_trace_callback(self._anotar)
            yield conn

    def _anotar(self, sentencia: str) -> None:
        if sentencia.lstrip().upper().startswith("SELECT"):
            self.selects.append(sentencia)


class BaseVeterinarioDAO(unittest.TestCase):
    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.conexion = ConexionQueCuenta(Path(self.carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        # Padres antes que hijos: los catálogos primero (sus tablas y datos)
        self.especialidades = EspecialidadDAO(self.conexion)
        self.especialidades.cargar_catalogo(
            CatalogoService.crear_catalogo_especialidades()
        )
        self.especies = EspecieDAO(self.conexion)
        self.especies.cargar_catalogo(CatalogoService.crear_catalogo_especies())
        self.dao = VeterinarioDAO(self.conexion)

    def tearDown(self) -> None:
        self.carpeta.cleanup()

    def guardar(self, rut=RUT_1, ids_especialidades=(GENERAL,), ids_especies=()):
        """Crea e inserta un veterinario con especialidades/especies del catálogo."""
        especialidades = [
            self.especialidades.obtener_por_id_estricto(i) for i in ids_especialidades
        ]
        veterinario = self.dao.insertar(
            rut, "José", "Núñez", "912345678", especialidades
        )
        for id_especie in ids_especies:
            self.dao.asignar_especie(veterinario.id_veterinario, id_especie)
        return self.dao.obtener_por_id_estricto(veterinario.id_veterinario)

    def id_de(self, veterinario: Veterinario) -> int:
        assert veterinario.id_veterinario is not None
        return veterinario.id_veterinario

    def leer(self, veterinario: Veterinario) -> Veterinario:
        return self.dao.obtener_por_id_estricto(self.id_de(veterinario))

    def ids_especialidades(self, veterinario: Veterinario) -> list:
        return [e.id_especialidad for e in veterinario.especialidades]

    def ids_especies(self, veterinario: Veterinario) -> list:
        return [e.id_especie for e in veterinario.especies]

    def contar_filas(self, tabla: str) -> int:
        # El nombre de la tabla lo escribe el TEST (no un usuario): se valida
        # contra una lista fija igual, por buena costumbre
        assert tabla in ("VETERINARIO_ESPECIALIDAD", "VETERINARIO_ESPECIE")
        with self.conexion.obtener_conexion() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]

    def ejecutar_sql(self, sql: str, datos=()) -> None:
        with self.conexion.obtener_conexion() as conn:
            conn.execute(sql, datos)


# ======================================================================
# TABLAS
# ======================================================================
class TestTablas(BaseVeterinarioDAO):
    def test_la_bd_rechaza_datos_invalidos_en_veterinario(self) -> None:
        sql = (
            "INSERT INTO VETERINARIO (rut, nombre, apellido, telefono)"
            " VALUES (?, ?, ?, ?)"
        )
        for caso, datos in {
            "rut con puntos": ("87.654.321-4", "Ana", "Pérez", "912345678"),
            "teléfono corto": (RUT_1, "Ana", "Pérez", "1234"),
            "nombre con número": (RUT_1, "Ana2", "Pérez", "912345678"),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)

    def test_tabla_intermedia_no_repite_pares_ni_acepta_inexistentes(self) -> None:
        vet = self.guardar(ids_especialidades=(GENERAL,))
        sql = "INSERT INTO VETERINARIO_ESPECIALIDAD VALUES (?, ?)"
        for caso, datos in {
            "par repetido": (vet.id_veterinario, GENERAL),
            "especialidad inexistente": (vet.id_veterinario, 99),
            "veterinario inexistente": (99, CIRUGIA),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)


# ======================================================================
# C: INSERTAR
# ======================================================================
class TestInsertar(BaseVeterinarioDAO):
    def test_guarda_con_varias_especialidades_y_especies(self) -> None:
        vet = self.guardar(
            ids_especialidades=(GENERAL, EXOTICOS), ids_especies=(PERRO, CONEJO)
        )
        self.assertEqual(vet.id_veterinario, 1)
        leido = self.leer(vet)
        self.assertEqual(
            (leido.rut, leido.nombre, leido.apellido), (RUT_1, "José", "Núñez")
        )
        self.assertEqual(self.ids_especialidades(leido), [GENERAL, EXOTICOS])
        self.assertEqual(self.ids_especies(leido), [PERRO, CONEJO])
        self.assertTrue(leido.atiende_exoticos())

    def test_conserva_el_orden_en_que_se_agregaron(self) -> None:
        leido = self.leer(self.guardar(ids_especialidades=(CIRUGIA, GENERAL)))
        self.assertEqual(self.ids_especialidades(leido), [CIRUGIA, GENERAL])

    def test_rut_duplicado_no_deja_nada_a_medias(self) -> None:
        self.guardar(RUT_1)
        cirugia = self.especialidades.obtener_por_id_estricto(CIRUGIA)
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.insertar("87.654.321-4", "Otro", "Vet", "987654321", [cirugia])
        self.assertEqual(len(self.dao.listar_todos()), 1)
        self.assertEqual(self.contar_filas("VETERINARIO_ESPECIALIDAD"), 1)

    def test_especialidad_que_no_esta_en_la_bd_no_deja_nada_a_medias(self) -> None:
        # Una especialidad inventada (ID que no está en la BD): falla la segunda
        # fila, y la transacción deshace TAMBIÉN el veterinario y la primera
        general = self.especialidades.obtener_por_id_estricto(GENERAL)
        inventada = Especialidad(99, "INVENTADA", False, False)
        with self.assertRaises(PersistenciaError):
            self.dao.insertar(RUT_1, "Ana", "Pérez", "912345678", [general, inventada])
        self.assertEqual(self.dao.listar_todos(), [])
        self.assertEqual(self.contar_filas("VETERINARIO_ESPECIALIDAD"), 0)

    def test_sin_especialidades_no_llega_a_la_bd(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.dao.insertar(RUT_1, "Ana", "Pérez", "912345678", [])
        self.assertEqual(self.dao.listar_todos(), [])


# ======================================================================
# R: LEER
# ======================================================================
class TestLeer(BaseVeterinarioDAO):
    def test_listar_vacio(self) -> None:
        self.assertEqual(self.dao.listar_todos(), [])

    def test_listar_arma_a_cada_uno_con_lo_suyo(self) -> None:
        self.guardar(RUT_1, (GENERAL,), (PERRO, GATO))
        self.guardar(RUT_2, (GENERAL, EXOTICOS), (CONEJO,))
        carlos, luisa = self.dao.listar_todos()
        self.assertEqual(self.ids_especialidades(carlos), [GENERAL])
        self.assertEqual(self.ids_especies(carlos), [PERRO, GATO])
        self.assertEqual(self.ids_especialidades(luisa), [GENERAL, EXOTICOS])
        self.assertEqual(self.ids_especies(luisa), [CONEJO])

    def test_dentro_de_una_lectura_cada_especialidad_es_un_solo_objeto(self) -> None:
        # Los dos tienen MEDICINA GENERAL: deben apuntar a la MISMA hoja
        self.guardar(RUT_1, (GENERAL,), (PERRO,))
        self.guardar(RUT_2, (GENERAL, EXOTICOS), (PERRO,))
        carlos, luisa = self.dao.listar_todos()
        self.assertIs(carlos.especialidades[0], luisa.especialidades[0])
        self.assertIs(carlos.especies[0], luisa.especies[0])
        # Por eso aquí SÍ funciona (con copias distintas daría False)
        self.assertTrue(luisa.puede_atender_especie(carlos.especies[0]))

    def test_listar_usa_siempre_3_consultas(self) -> None:
        # Evita el "problema N+1": con 20 veterinarios, preguntar uno por uno
        # serían 41 consultas
        for numero in range(20):
            cuerpo = str(10000000 + numero)  # 10000000, 10000001, ...
            self.guardar(self.rut_valido(cuerpo), (GENERAL, CIRUGIA), (PERRO,))
        self.conexion.selects.clear()
        self.assertEqual(len(self.dao.listar_todos()), 20)
        self.assertEqual(len(self.conexion.selects), 3)

    def test_listar_por_ids_trae_solo_esos_con_lo_suyo(self) -> None:
        # Lo usa ConsultaDAO: solo los vets de las consultas que leyó
        carlos = self.guardar(RUT_1, (GENERAL,), (PERRO, GATO))
        self.guardar(RUT_2, (EXOTICOS,), (CONEJO,))
        luisa = self.guardar(RUT_3, (GENERAL, CIRUGIA), (PERRO,))
        self.conexion.selects.clear()
        ids = [self.id_de(luisa), self.id_de(carlos), self.id_de(luisa), 99]
        leidos = self.dao.listar_por_ids(ids)
        self.assertEqual(
            [self.id_de(v) for v in leidos],
            [carlos.id_veterinario, luisa.id_veterinario],
        )
        self.assertEqual(self.ids_especies(leidos[0]), [PERRO, GATO])
        self.assertEqual(self.ids_especialidades(leidos[1]), [GENERAL, CIRUGIA])
        # 3 SELECT y los 3 filtran en la BD (ninguno trae a todos)
        self.assertEqual(len(self.conexion.selects), 3)
        self.assertTodosFiltran()

    def test_listar_por_especie_lo_filtra_la_bd(self) -> None:
        carlos = self.guardar(RUT_1, (GENERAL,), (PERRO, GATO))
        luisa = self.guardar(RUT_2, (EXOTICOS, CIRUGIA), (CONEJO, PERRO))
        self.guardar(RUT_3, (GENERAL,), (GATO,))
        self.guardar(self.rut_valido("10000000"), (GENERAL,), ())  # sin especies
        self.conexion.selects.clear()
        perros = self.dao.listar_por_especie(PERRO)
        self.assertEqual(
            [self.id_de(v) for v in perros], [self.id_de(carlos), self.id_de(luisa)]
        )
        # Cada uno con TODO lo suyo, no solo la especie buscada
        self.assertEqual(self.ids_especies(perros[0]), [PERRO, GATO])
        self.assertEqual(self.ids_especies(perros[1]), [CONEJO, PERRO])
        self.assertEqual(self.ids_especialidades(perros[1]), [EXOTICOS, CIRUGIA])
        self.assertEqual(len(self.conexion.selects), 3)
        self.assertTodosFiltran()

    def test_listar_por_especie_sin_nadie_o_ids_raros(self) -> None:
        self.guardar(RUT_1, (GENERAL,), (PERRO,))
        self.assertEqual(self.dao.listar_por_especie(CONEJO), [])
        self.assertEqual(self.dao.listar_por_especie(99), [])
        self.conexion.selects.clear()
        for raro in ("1 OR 1=1", "' OR '1'='1", True, 1.0, None, 0, 10**20):
            with self.subTest(id=raro):
                self.assertEqual(self.dao.listar_por_especie(raro), [])
        self.assertEqual(self.conexion.selects, [])  # ni siquiera va a la BD

    def test_obtener_uno_no_lee_lo_de_los_demas(self) -> None:
        carlos = self.guardar(RUT_1, (GENERAL,), (PERRO,))
        self.guardar(RUT_2, (EXOTICOS,), (CONEJO,))
        self.conexion.selects.clear()
        self.assertEqual(self.ids_especies(self.leer(carlos)), [PERRO])
        self.assertTodosFiltran()

    def assertTodosFiltran(self) -> None:
        # El registro de SQLite muestra los valores: json_each(NULL) = sin filtro
        for sql in self.conexion.selects:
            with self.subTest(sql=sql):
                self.assertNotIn("json_each(NULL)", sql)
                # Las 2 tablas intermedias se leen con la lista de IDs
                if "FROM VETERINARIO_ESPECI" in sql:
                    self.assertIn("json_each('[", sql)

    def test_listar_por_ids_vacio_o_raros_no_trae_a_nadie(self) -> None:
        self.guardar(RUT_1)
        self.conexion.selects.clear()
        for ids in ([], ["1 OR 1=1", "' OR '1'='1", True, 1.0, None, 0, 10**20]):
            with self.subTest(ids=ids):
                self.assertEqual(self.dao.listar_por_ids(ids), [])
        # "[]" es un filtro que no deja pasar a nadie, nunca "sin filtro"
        self.assertTodosFiltran()

    @staticmethod
    def rut_valido(cuerpo: str) -> str:
        # Calcula el dígito verificador (módulo 11), igual que validaciones.py
        suma, factor = 0, 2
        for digito in reversed(cuerpo):
            suma += int(digito) * factor
            factor = 2 if factor == 7 else factor + 1
        resto = 11 - suma % 11
        dv = {11: "0", 10: "K"}.get(resto, str(resto))
        return f"{cuerpo}-{dv}"

    def test_obtener_por_rut(self) -> None:
        vet = self.guardar(RUT_2, (EXOTICOS,), (CONEJO,))
        leido = self.dao.obtener_por_rut_estricto(RUT_2)
        self.assertEqual(leido.id_veterinario, vet.id_veterinario)
        self.assertEqual(self.ids_especies(leido), [CONEJO])
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.obtener_por_rut_estricto(RUT_1)

    def test_obtener_por_id_inexistente(self) -> None:
        for id_inexistente in (99, 0, -1, 10**20):
            with self.subTest(id=id_inexistente):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_id_estricto(id_inexistente)

    def test_existe_rut(self) -> None:
        self.assertIs(self.dao.existe_rut(RUT_1), False)
        self.guardar(RUT_1)
        self.assertIs(self.dao.existe_rut(RUT_1), True)

    def test_veterinario_sin_especialidades_es_un_dato_danado(self) -> None:
        # Alguien insertó el veterinario a mano, sin especialidades
        self.ejecutar_sql(
            "INSERT INTO VETERINARIO (rut, nombre, apellido, telefono)"
            " VALUES (?, 'Ana', 'Pérez', '912345678')",
            (RUT_1,),
        )
        with self.assertRaises(PersistenciaError) as error:
            self.dao.listar_todos()
        self.assertIsInstance(error.exception.__cause__, ValueError)


# ======================================================================
# ESPECIALIDADES Y ESPECIES (tablas intermedias)
# ======================================================================
class TestTablasIntermedias(BaseVeterinarioDAO):
    def test_agregar_especialidad(self) -> None:
        vet = self.guardar(ids_especialidades=(GENERAL,))
        self.dao.agregar_especialidad(self.id_de(vet), EXOTICOS)
        self.assertEqual(self.ids_especialidades(self.leer(vet)), [GENERAL, EXOTICOS])

    def test_agregar_especialidad_repetida_o_inexistente(self) -> None:
        vet = self.guardar(ids_especialidades=(GENERAL,))
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.agregar_especialidad(self.id_de(vet), GENERAL)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.agregar_especialidad(self.id_de(vet), 99)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.agregar_especialidad(99, CIRUGIA)
        self.assertEqual(self.ids_especialidades(self.leer(vet)), [GENERAL])

    def test_quitar_especialidad(self) -> None:
        vet = self.guardar(ids_especialidades=(GENERAL, CIRUGIA))
        self.dao.quitar_especialidad(self.id_de(vet), GENERAL)
        self.assertEqual(self.ids_especialidades(self.leer(vet)), [CIRUGIA])

    def test_quitar_una_que_no_tiene(self) -> None:
        vet = self.guardar(ids_especialidades=(GENERAL,))
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.quitar_especialidad(self.id_de(vet), CIRUGIA)

    def test_quitar_la_ultima_se_deshace(self) -> None:
        # Defensa en profundidad: aunque alguien se salte el servicio
        vet = self.guardar(ids_especialidades=(GENERAL,))
        with self.assertRaises(PersistenciaError):
            self.dao.quitar_especialidad(self.id_de(vet), GENERAL)
        # El rollback devolvió la fila: sigue con su especialidad
        self.assertEqual(self.ids_especialidades(self.leer(vet)), [GENERAL])

    def test_asignar_especie(self) -> None:
        vet = self.guardar(ids_especialidades=(EXOTICOS,))
        self.dao.asignar_especie(self.id_de(vet), CONEJO)
        self.dao.asignar_especie(self.id_de(vet), PERRO)
        self.assertEqual(self.ids_especies(self.leer(vet)), [CONEJO, PERRO])

    def test_asignar_especie_repetida_o_inexistente(self) -> None:
        vet = self.guardar(ids_especies=(PERRO,))
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.asignar_especie(self.id_de(vet), PERRO)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.asignar_especie(self.id_de(vet), 99)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.asignar_especie(99, GATO)


# ======================================================================
# U y D
# ======================================================================
class TestActualizarYEliminar(BaseVeterinarioDAO):
    def test_actualiza_datos_incluido_el_rut_sin_tocar_especialidades(self) -> None:
        vet = self.guardar(RUT_1, (GENERAL, CIRUGIA), (PERRO,))
        vet.rut = RUT_3
        vet.nombre = "Ana"
        vet.telefono = "987654321"
        self.dao.actualizar(vet)
        leido = self.leer(vet)
        self.assertEqual(
            (leido.rut, leido.nombre, leido.telefono), (RUT_3, "Ana", "987654321")
        )
        self.assertEqual(self.ids_especialidades(leido), [GENERAL, CIRUGIA])
        self.assertEqual(self.ids_especies(leido), [PERRO])

    def test_no_puede_tomar_el_rut_de_otro(self) -> None:
        self.guardar(RUT_1)
        otro = self.guardar(RUT_2)
        otro.rut = RUT_1
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.actualizar(otro)
        self.assertEqual(self.leer(otro).rut, RUT_2)

    def test_actualizar_inexistente(self) -> None:
        general = self.especialidades.obtener_por_id_estricto(GENERAL)
        fantasma = Veterinario(99, RUT_1, "Ana", "Pérez", "912345678", [general])
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar(fantasma)

    def test_eliminar_borra_tambien_sus_filas_intermedias(self) -> None:
        vet = self.guardar(RUT_1, (GENERAL, EXOTICOS), (PERRO, CONEJO))
        self.guardar(RUT_2, (CIRUGIA,), (GATO,))
        self.dao.eliminar(self.id_de(vet))
        self.assertEqual([v.rut for v in self.dao.listar_todos()], [RUT_2])
        # ON DELETE CASCADE: solo quedan las filas del otro veterinario
        self.assertEqual(self.contar_filas("VETERINARIO_ESPECIALIDAD"), 1)
        self.assertEqual(self.contar_filas("VETERINARIO_ESPECIE"), 1)

    def test_eliminar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.eliminar(99)

    def test_no_se_elimina_si_tiene_consultas(self) -> None:
        # Tabla de prueba: la real (CONSULTA) llega con su propio DAO
        vet = self.guardar(RUT_1, (GENERAL,), (PERRO,))
        self.ejecutar_sql(
            "CREATE TABLE CONSULTA_PRUEBA (id INTEGER PRIMARY KEY, id_veterinario"
            " INTEGER NOT NULL REFERENCES VETERINARIO(id_veterinario))"
        )
        self.ejecutar_sql(
            "INSERT INTO CONSULTA_PRUEBA (id_veterinario) VALUES (?)",
            (vet.id_veterinario,),
        )
        with self.assertRaises(ReferenciaIntegridadError) as error:
            self.dao.eliminar(self.id_de(vet))
        self.assertIn("consultas", str(error.exception))
        # No se borró nada: ni él ni sus filas intermedias
        self.assertEqual(self.ids_especies(self.leer(vet)), [PERRO])

    def test_un_id_eliminado_no_se_reutiliza(self) -> None:
        self.guardar(RUT_1)
        dos = self.guardar(RUT_2)
        self.dao.eliminar(self.id_de(dos))
        self.assertEqual(self.guardar(RUT_3).id_veterinario, 3)


class TestSeguridad(BaseVeterinarioDAO):
    def test_inyeccion_en_busquedas_por_rut(self) -> None:
        self.guardar()
        for ataque in ("' OR '1'='1", "x'; DROP TABLE VETERINARIO; --"):
            with self.subTest(ataque=ataque):
                self.assertIs(self.dao.existe_rut(ataque), False)
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_rut_estricto(ataque)
        self.assertEqual(len(self.dao.listar_todos()), 1)


if __name__ == "__main__":
    unittest.main()
