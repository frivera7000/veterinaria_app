"""
Tests de dao/propietario_dao.py con una BD temporal (nunca la real).
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from dao import PropietarioDAO
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    PersistenciaError,
    ReferenciaIntegridadError,
)
from main import crear_tablas
from models import Propietario

# RUTs con dígito verificador correcto
RUT_1, RUT_2, RUT_3 = "12345678-5", "11111111-1", "7654321-6"


class BasePropietarioDAO(unittest.TestCase):
    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.conexion = ConexionDB(Path(self.carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        self.dao = PropietarioDAO(self.conexion)

    def tearDown(self) -> None:
        self.carpeta.cleanup()

    def guardar(self, rut=RUT_1, nombre="María José", apellido="Núñez"):
        return self.dao.insertar(rut, nombre, apellido, "912345678", "Los Ángeles")

    def id_de(self, propietario: Propietario) -> int:
        assert propietario.id_propietario is not None
        return propietario.id_propietario

    def ejecutar_sql(self, sql: str, datos=()) -> None:
        """SQL directo: simula a alguien que escribe sin pasar por el programa."""
        with self.conexion.obtener_conexion() as conn:
            conn.execute(sql, datos)


class TestTabla(BasePropietarioDAO):
    def test_la_bd_rechaza_datos_invalidos(self) -> None:
        sql = (
            "INSERT INTO PROPIETARIO (rut, nombre, apellido, telefono, comuna, email)"
            " VALUES (?, ?, ?, ?, ?, ?)"
        )
        validos = [RUT_1, "Ana", "Pérez", "912345678", "Los Ángeles", "ana@x.cl"]
        invalidos = {
            "rut sin guion": ("rut", "123456785"),
            "rut con puntos": ("rut", "12.345.678-5"),
            "rut corto": ("rut", "1234-5"),
            "rut con letra": ("rut", "1234567A-5"),
            "rut k minúscula": ("rut", "10000013-k"),
            "rut dígitos árabes": ("rut", "١٢٣٤٥٦٧٨-5"),
            "teléfono 8 dígitos": ("telefono", "12345678"),
            "teléfono con letra": ("telefono", "91234567a"),
            # Un número SIN su cero inicial queda con 8 dígitos. (Un número de 9
            # dígitos sí entra: STRICT lo pasa a texto porque no pierde nada.)
            "teléfono número sin el cero": ("telefono", 12345678),
            "nombre vacío": ("nombre", "   "),
            "nombre con número": ("nombre", "Ana2"),
            "apellido nulo": ("apellido", None),
            "comuna nula": ("comuna", None),
            "comuna vacía": ("comuna", "  "),
            "comuna con número": ("comuna", "Comuna 1"),
            "email sin arroba": ("email", "ana.x.cl"),
            "email con mayúsculas": ("email", "Ana@x.cl"),
            "email con espacio": ("email", "ana pe@x.cl"),
            "email nulo": ("email", None),
        }
        columnas = ["rut", "nombre", "apellido", "telefono", "comuna", "email"]
        for caso, (columna, valor) in invalidos.items():
            datos = list(validos)
            datos[columnas.index(columna)] = valor
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)
        # Con los datos válidos sí entra (los casos fallaron por SU dato)
        self.ejecutar_sql(sql, validos)
        # Sin correo = '' (NULL ya no entra: el dominio no usa None)
        self.ejecutar_sql(sql, [RUT_2, "Pedro", "Díaz", "912345678", "Temuco", ""])


class TestInsertarYLeer(BasePropietarioDAO):
    def test_guarda_y_lee_igual_con_tildes(self) -> None:
        self.assertEqual(self.guardar().id_propietario, 1)
        leido = self.dao.obtener_por_id_estricto(1)
        self.assertIsInstance(leido, Propietario)
        self.assertEqual(
            (leido.rut, leido.nombre, leido.apellido, leido.telefono),
            (RUT_1, "María José", "Núñez", "912345678"),
        )
        # Nace sin mascotas: las carga el servicio con MascotaDAO
        self.assertEqual(leido.mascotas, [])

    def test_guarda_y_lee_comuna_y_email(self) -> None:
        con_email = self.dao.insertar(
            RUT_1, "Ana", "Pérez", "912345678", "san pedro de la paz", "ANA@Example.COM"
        )
        sin_email = self.dao.insertar(RUT_2, "Pedro", "Díaz", "912345678", "ñuñoa")
        uno = self.dao.obtener_por_id_estricto(self.id_de(con_email))
        dos = self.dao.obtener_por_id_estricto(self.id_de(sin_email))
        self.assertEqual(uno.comuna, "San Pedro de la Paz")
        self.assertEqual(uno.email, "ana@example.com")
        self.assertEqual((dos.comuna, dos.email), ("Ñuñoa", ""))  # sin correo

    def test_rut_duplicado(self) -> None:
        self.guardar(RUT_1)
        # El modelo normaliza "12.345.678-5" -> RUT_1 antes del INSERT
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.dao.insertar(
                "12.345.678-5", "Otro", "Distinto", "987654321", "Los Ángeles"
            )
        self.assertIn("RUT", str(error.exception))
        self.assertEqual(len(self.dao.listar_todos()), 1)

    def test_datos_invalidos_no_llegan_a_la_bd(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.dao.insertar(RUT_1, "Ana", "Pérez", "912345678", "Comuna Falsa")
        with self.assertRaises(DatosInvalidosError):  # sin ID no existe un propietario
            datos = (RUT_1, "Ana", "Pérez", "912345678", "Talca")
            Propietario(None, *datos)  # type: ignore[arg-type]
        self.assertEqual(self.dao.listar_todos(), [])

    def test_listar_en_orden_de_registro(self) -> None:
        self.guardar(RUT_1, apellido="Zúñiga")
        self.guardar(RUT_2, apellido="Ávila")
        self.assertEqual(
            [p.apellido for p in self.dao.listar_todos()], ["Zúñiga", "Ávila"]
        )

    def test_listar_por_ids(self) -> None:
        primero = self.guardar(RUT_1)
        self.guardar(RUT_2)
        tercero = self.guardar(RUT_3)
        ids = [self.id_de(tercero), self.id_de(primero), 99]
        self.assertEqual([p.rut for p in self.dao.listar_por_ids(ids)], [RUT_1, RUT_3])
        for raros in ([], ["1 OR 1=1", "' OR '1'='1", True, 1.0, None, 0]):
            with self.subTest(ids=raros):
                self.assertEqual(self.dao.listar_por_ids(raros), [])

    def test_obtener_por_rut(self) -> None:
        guardado = self.guardar(RUT_3)
        leido = self.dao.obtener_por_rut_estricto(RUT_3)
        self.assertEqual(leido.id_propietario, guardado.id_propietario)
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
        self.assertIs(self.dao.existe_rut(RUT_2), False)

    def test_fila_danada(self) -> None:
        # RUT con la FORMA correcta pero dígito verificador malo: la BD no lo
        # puede detectar, pero el modelo sí al leerlo
        self.ejecutar_sql(
            "INSERT INTO PROPIETARIO (rut, nombre, apellido, telefono, comuna)"
            " VALUES ('12345678-9', 'Ana', 'Pérez', '912345678', 'Temuco')"
        )
        with self.assertRaises(PersistenciaError) as error:
            self.dao.listar_todos()
        self.assertIsInstance(error.exception.__cause__, ValueError)


class TestActualizar(BasePropietarioDAO):
    def test_actualiza_todo_incluido_el_rut(self) -> None:
        propietario = self.guardar(RUT_1)
        propietario.rut = RUT_3
        propietario.nombre = "Ana"
        propietario.apellido = "González"
        propietario.telefono = "987654321"
        propietario.comuna = "Nacimiento"
        propietario.email = "ana@example.com"
        self.dao.actualizar(propietario)

        leido = self.dao.obtener_por_id_estricto(self.id_de(propietario))
        self.assertEqual(
            (leido.rut, leido.nombre, leido.apellido, leido.telefono),
            (RUT_3, "Ana", "González", "987654321"),
        )
        self.assertEqual((leido.comuna, leido.email), ("Nacimiento", "ana@example.com"))

        # Quitar el email también se guarda (queda '')
        propietario.email = ""
        self.dao.actualizar(propietario)
        leido = self.dao.obtener_por_id_estricto(self.id_de(propietario))
        self.assertEqual(leido.email, "")
        # El ID no cambió y el RUT viejo quedó libre
        self.assertIs(self.dao.existe_rut(RUT_1), False)

    def test_no_puede_tomar_el_rut_de_otro(self) -> None:
        self.guardar(RUT_1)
        otro = self.guardar(RUT_2)
        otro.rut = RUT_1
        with self.assertRaises(ElementoDuplicadoError):
            self.dao.actualizar(otro)
        self.assertEqual(self.dao.obtener_por_id_estricto(self.id_de(otro)).rut, RUT_2)

    def test_solo_cambia_el_indicado(self) -> None:
        uno, dos = self.guardar(RUT_1), self.guardar(RUT_2)
        uno.telefono = "987654321"
        self.dao.actualizar(uno)
        self.assertEqual(
            self.dao.obtener_por_id_estricto(self.id_de(dos)).telefono, "912345678"
        )

    def test_inexistente(self) -> None:
        fantasma = Propietario(99, RUT_1, "Ana", "Pérez", "912345678", "Temuco")
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar(fantasma)


class TestEliminar(BasePropietarioDAO):
    def test_elimina_si_no_tiene_mascotas(self) -> None:
        uno = self.guardar(RUT_1)
        self.guardar(RUT_2)
        self.dao.eliminar(self.id_de(uno))
        self.assertEqual([p.rut for p in self.dao.listar_todos()], [RUT_2])

    def test_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.eliminar(99)

    def test_un_id_eliminado_no_se_reutiliza(self) -> None:
        self.guardar(RUT_1)
        dos = self.guardar(RUT_2)
        self.dao.eliminar(self.id_de(dos))
        self.assertEqual(self.guardar(RUT_3).id_propietario, 3)

    def test_no_se_elimina_si_tiene_mascotas(self) -> None:
        # Tabla de prueba: la real (MASCOTA) llega con su propio DAO
        propietario = self.guardar()
        self.ejecutar_sql(
            "CREATE TABLE MASCOTA_PRUEBA (id INTEGER PRIMARY KEY, id_propietario"
            " INTEGER NOT NULL REFERENCES PROPIETARIO(id_propietario))"
        )
        self.ejecutar_sql(
            "INSERT INTO MASCOTA_PRUEBA (id_propietario) VALUES (?)",
            (propietario.id_propietario,),
        )
        with self.assertRaises(ReferenciaIntegridadError) as error:
            self.dao.eliminar(self.id_de(propietario))
        self.assertIn("mascotas", str(error.exception))
        self.assertEqual(len(self.dao.listar_todos()), 1)


class TestSeguridad(BasePropietarioDAO):
    def test_inyeccion_en_busquedas_por_rut(self) -> None:
        self.guardar()
        for ataque in ("' OR '1'='1", "x'; DROP TABLE PROPIETARIO; --"):
            with self.subTest(ataque=ataque):
                self.assertIs(self.dao.existe_rut(ataque), False)
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_rut_estricto(ataque)
        self.assertEqual(len(self.dao.listar_todos()), 1)


if __name__ == "__main__":
    unittest.main()
