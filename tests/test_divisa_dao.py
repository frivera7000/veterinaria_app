"""
Tests de dao/divisa_dao.py (respaldo del dólar) con una BD temporal.

Cómo ejecutarlos (desde la carpeta del proyecto):
    py -m unittest tests.test_divisa_dao -v
"""

import sqlite3
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from dao import DivisaDAO
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoNoEncontradoError,
    PersistenciaError,
)
from main import crear_tablas
from models import Divisa


def dolar(valor: str = "1034.97", dia: int = 1) -> Divisa:
    """Un dólar válido de diciembre de 2026 (día y valor a elección)."""
    return Divisa("dolar", "Dólar observado", Decimal(valor), date(2026, 12, dia))


class BaseDivisaDAO(unittest.TestCase):
    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "prueba.db"
        self.conexion = ConexionDB(self.ruta)
        crear_tablas(self.conexion)
        self.dao = DivisaDAO(self.conexion)

    def ejecutar_sql(self, sql: str, datos: tuple = ()) -> list:
        """SQL directo: simula a alguien que escribe sin pasar por el programa."""
        with self.conexion.obtener_conexion() as conn:
            return conn.execute(sql, datos).fetchall()

    def leer(self) -> Divisa:
        return self.dao.obtener_por_codigo_estricto("dolar")


class TestGuardarYLeer(BaseDivisaDAO):
    def test_guarda_y_lee_los_mismos_datos(self) -> None:
        self.dao.guardar(dolar())
        leida = self.leer()
        self.assertEqual(leida.codigo, "dolar")
        self.assertEqual(leida.nombre, "Dólar observado")
        self.assertEqual(leida.valor, Decimal("1034.97"))
        self.assertIsInstance(leida.valor, Decimal)
        self.assertEqual(leida.fecha, date(2026, 12, 1))

    def test_el_valor_se_guarda_como_texto_exacto(self) -> None:
        self.dao.guardar(dolar("0.1"))
        fila = self.ejecutar_sql("SELECT valor, typeof(valor), fecha FROM DIVISA")
        # Texto "0.1" (no un float binario) y fecha ISO
        self.assertEqual(tuple(fila[0]), ("0.1", "text", "2026-12-01"))
        self.assertEqual(self.leer().valor, Decimal("0.1"))

    def test_no_se_pierde_ningun_decimal(self) -> None:
        # Pasando por float quedaría 1034.1234567890124 (se pierden cifras)
        exacto = "1034.12345678901234567"
        self.dao.guardar(dolar(exacto))
        self.assertEqual(self.leer().valor, Decimal(exacto))

    def test_un_valor_en_notacion_cientifica_se_guarda_normal(self) -> None:
        # str(Decimal("1.03E+3")) es "1.03E+3" y la tabla lo rechazaría
        self.dao.guardar(dolar("1.03E+3"))
        self.assertEqual(
            self.ejecutar_sql("SELECT valor FROM DIVISA")[0]["valor"], "1030"
        )
        self.assertEqual(self.leer().valor, Decimal("1030"))

    def test_sin_nada_guardado_avisa(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.leer()

    def test_sobrevive_al_cerrar_y_abrir(self) -> None:
        self.dao.guardar(dolar())
        otra_vez = DivisaDAO(ConexionDB(self.ruta))
        self.assertEqual(
            otra_vez.obtener_por_codigo_estricto("dolar").valor, Decimal("1034.97")
        )

    def test_el_codigo_se_busca_sin_importar_mayusculas_ni_espacios(self) -> None:
        self.dao.guardar(dolar())
        self.assertEqual(
            self.dao.obtener_por_codigo_estricto("  DOLAR ").codigo, "dolar"
        )


class TestSoloElUltimo(BaseDivisaDAO):
    def cantidad_de_filas(self) -> int:
        return self.ejecutar_sql("SELECT count(*) FROM DIVISA")[0][0]

    def test_un_dolar_mas_nuevo_reemplaza_al_anterior(self) -> None:
        self.dao.guardar(dolar("1034.97", dia=1))
        self.dao.guardar(dolar("1031.93", dia=2))
        self.assertEqual(self.leer().valor, Decimal("1031.93"))
        self.assertEqual(self.leer().fecha, date(2026, 12, 2))
        # Opción A: una sola fila, sin historial
        self.assertEqual(self.cantidad_de_filas(), 1)

    def test_un_dolar_mas_viejo_no_pisa_al_nuevo(self) -> None:
        self.dao.guardar(dolar("1031.93", dia=2))
        self.dao.guardar(dolar("1034.97", dia=1))
        self.assertEqual(self.leer().valor, Decimal("1031.93"))
        self.assertEqual(self.cantidad_de_filas(), 1)

    def test_el_mismo_dia_se_puede_corregir(self) -> None:
        self.dao.guardar(dolar("1034.97", dia=1))
        self.dao.guardar(dolar("1035.00", dia=1))
        self.assertEqual(self.leer().valor, Decimal("1035.00"))


class TestSeguridadYDatosDanados(BaseDivisaDAO):
    def test_codigos_raros_o_ataques_no_traen_nada(self) -> None:
        self.dao.guardar(dolar())
        raros = ("' OR '1'='1", "dolar' --", "%", "")
        for raro in raros:
            with self.subTest(codigo=raro):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_codigo_estricto(raro)

    def test_un_codigo_que_no_es_texto_dice_cual_es_el_problema(self) -> None:
        self.dao.guardar(dolar())
        for raro in (None, 1, True, ["dolar"], b"dolar"):
            with self.subTest(codigo=raro):
                with self.assertRaises(DatosInvalidosError) as error:
                    self.dao.obtener_por_codigo_estricto(raro)  # type: ignore
                self.assertIn("debe ser texto", str(error.exception))

    def test_la_tabla_rechaza_datos_malos_escritos_a_mano(self) -> None:
        # 2a barrera: aunque alguien se salte el programa, la BD no los acepta
        malos = [
            ("DOLAR", "1034.97", "2026-12-01"),  # mayúsculas
            ("dolar/uf", "1034.97", "2026-12-01"),  # símbolo
            ("", "1034.97", "2026-12-01"),  # vacío
            ("dolar", "abc", "2026-12-01"),  # no es número
            ("dolar", "1034,97", "2026-12-01"),  # coma: CAST da 1034
            ("dolar", "100abc", "2026-12-01"),  # CAST da 100
            ("dolar", "1.034.97", "2026-12-01"),  # dos puntos
            ("dolar", "1e3", "2026-12-01"),
            ("dolar", "", "2026-12-01"),
            ("dolar", "0", "2026-12-01"),
            ("dolar", "-5", "2026-12-01"),
            ("dolar", "1034.97", "2026-02-31"),  # fecha imposible
            ("dolar", "1034.97", "01-12-2026"),  # otro formato
        ]
        for codigo, valor, fecha in malos:
            with self.subTest(codigo=codigo, valor=valor, fecha=fecha):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(
                        "INSERT INTO DIVISA VALUES (?, 'Dólar', ?, ?)",
                        (codigo, valor, fecha),
                    )

    def test_dato_danado_que_pasa_la_tabla_se_detecta_al_leer(self) -> None:
        # Pasan los CHECK pero el modelo los rechaza al leer: PersistenciaError
        # (mensaje claro), nunca un error que cierre el programa
        danados = [
            ("5\0abc", "Dólar"),  # GLOB y CAST paran en el carácter nulo
            ("1000000000", "Dólar"),  # sobre el tope
            ("1034.97", "12345"),  # nombre sin letras
        ]
        for valor, nombre in danados:
            with self.subTest(valor=valor, nombre=nombre):
                self.ejecutar_sql("DELETE FROM DIVISA")
                self.ejecutar_sql(
                    "INSERT INTO DIVISA VALUES ('dolar', ?, ?, '2026-12-01')",
                    (nombre, valor),
                )
                with self.assertRaises(PersistenciaError):
                    self.leer()


if __name__ == "__main__":
    unittest.main()
