"""
Pruebas del modelo Divisa (el dólar que llega de la API).

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_divisa -v
"""

import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from dao import MedicamentoDAO
from database import ConexionDB
from exceptions import DatosInvalidosError
from main import crear_tablas
from models import Divisa, Medicamento
from utils.validaciones import VALOR_DIVISA_MAXIMO

FECHA = date(2026, 12, 1)


def crear_divisa(**cambios: object) -> Divisa:
    """Un dólar válido; 'cambios' reemplaza el dato que se quiere probar."""
    datos: dict = {
        "codigo": "dolar",
        "nombre": "Dólar observado",
        "valor": Decimal("1034.97"),
        "fecha": FECHA,
    }
    datos.update(cambios)
    return Divisa(**datos)


class TestCrearDivisa(unittest.TestCase):
    def test_divisa_valida_guarda_sus_datos(self) -> None:
        divisa = crear_divisa()
        self.assertEqual(divisa.codigo, "dolar")
        self.assertEqual(divisa.nombre, "Dólar observado")
        self.assertEqual(divisa.valor, Decimal("1034.97"))
        self.assertIsInstance(divisa.valor, Decimal)
        self.assertEqual(divisa.fecha, FECHA)

    def test_codigo_se_guarda_en_minusculas_y_sin_espacios(self) -> None:
        self.assertEqual(crear_divisa(codigo="  DOLAR ").codigo, "dolar")

    def test_codigos_validos_de_la_api(self) -> None:
        for codigo in ("dolar", "uf", "euro", "dolar_intercambio"):
            with self.subTest(codigo=codigo):
                self.assertEqual(crear_divisa(codigo=codigo).codigo, codigo)

    def test_codigo_con_simbolos_se_rechaza(self) -> None:
        # Todo esto cambiaría la dirección de la API (.../api/<codigo>)
        for codigo in ("dólar", "dolar/../uf", "dolar?x=1", "dolar&a", "uf 2", "1"):
            with self.subTest(codigo=codigo):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa(codigo=codigo)

    def test_codigo_vacio_largo_o_que_no_es_texto_se_rechaza(self) -> None:
        for codigo in ("", "   ", "a" * 31, None, 5):
            with self.subTest(codigo=codigo):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa(codigo=codigo)

    def test_nombre_invalido_se_rechaza(self) -> None:
        for nombre in ("", "12345", "Dólar\x1b[2J", None):
            with self.subTest(nombre=nombre):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa(nombre=nombre)

    def test_valor_entero_se_acepta_como_decimal(self) -> None:
        divisa = crear_divisa(valor=1000)
        self.assertEqual(divisa.valor, Decimal("1000"))
        self.assertIsInstance(divisa.valor, Decimal)

    def test_valor_float_se_rechaza(self) -> None:
        # float no es exacto: hay que convertir con Decimal(str(...)) antes
        with self.assertRaises(DatosInvalidosError):
            crear_divisa(valor=1034.97)

    def test_valor_que_no_es_numero_se_rechaza(self) -> None:
        for valor in ("1034.97", True, None):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa(valor=valor)

    def test_valor_cero_negativo_o_no_real_se_rechaza(self) -> None:
        # NaN: sin el chequeo de is_finite() saldría InvalidOperation, no ValueError
        for texto in ("0", "-0", "-1034.97", "NaN", "sNaN", "Infinity"):
            with self.subTest(valor=texto):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa(valor=Decimal(texto))

    def test_valor_sobre_el_tope_se_rechaza(self) -> None:
        self.assertEqual(
            crear_divisa(valor=Decimal(VALOR_DIVISA_MAXIMO)).valor,
            VALOR_DIVISA_MAXIMO,
        )
        with self.assertRaises(DatosInvalidosError):
            crear_divisa(valor=Decimal(VALOR_DIVISA_MAXIMO) + Decimal("0.01"))

    def test_fecha_debe_ser_date(self) -> None:
        for fecha in ("2026-12-01", datetime(2026, 12, 1, 3, 0), None):
            with self.subTest(fecha=fecha):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa(fecha=fecha)

    def test_fecha_del_dia_habil_siguiente_se_acepta(self) -> None:
        # El dólar se publica con la fecha en que rige (puede ser mañana)
        manana = date.fromordinal(date.today().toordinal() + 1)
        self.assertEqual(crear_divisa(fecha=manana).fecha, manana)

    def test_es_inmutable(self) -> None:
        divisa = crear_divisa()
        for atributo in ("codigo", "nombre", "valor", "fecha"):
            with self.subTest(atributo=atributo):
                with self.assertRaises(AttributeError):
                    setattr(divisa, atributo, getattr(divisa, atributo))


class TestConvertirDesdePesos(unittest.TestCase):
    def test_convierte_pesos_a_dolares_con_dos_decimales(self) -> None:
        # 45000 / 1034.97 = 43.4795... -> 43.48
        self.assertEqual(crear_divisa().convertir_desde_pesos(45000), Decimal("43.48"))

    def test_devuelve_decimal_exacto(self) -> None:
        resultado = crear_divisa(valor=1000).convertir_desde_pesos(45000)
        self.assertIsInstance(resultado, Decimal)
        self.assertEqual(str(resultado), "45.00")

    def test_redondea_hacia_arriba_desde_la_mitad(self) -> None:
        # 1 / 200 = 0.005: redondeo del colegio -> 0.01 (el "al par" daría 0.00)
        divisa = crear_divisa(valor=200)
        self.assertEqual(divisa.convertir_desde_pesos(1), Decimal("0.01"))

    def test_cero_pesos_da_cero(self) -> None:
        self.assertEqual(crear_divisa().convertir_desde_pesos(0), Decimal("0.00"))

    def test_monto_invalido_se_rechaza(self) -> None:
        for monto in (-1, 450.5, "45000", True, None):
            with self.subTest(monto=monto):
                with self.assertRaises(DatosInvalidosError):
                    crear_divisa().convertir_desde_pesos(monto)  # type: ignore


class TestArancelUSD(unittest.TestCase):
    """medicamento.calcular_arancel_usd(dolar): USD solo en memoria."""

    def test_precio_en_dolares_exacto(self) -> None:
        # $14.200 a $946,80 -> 14,9979... -> US$ 15,00
        meloxicam = Medicamento(1, "MELOXICAM 0.5%", 14200, 35)
        dolar = crear_divisa(valor=Decimal("946.80"))
        self.assertEqual(meloxicam.calcular_arancel_usd(dolar), Decimal("15.00"))

    def test_no_cambia_el_precio_en_pesos(self) -> None:
        medicamento = Medicamento(1, "AMOXICILINA 500MG", 5000, 10)
        medicamento.calcular_arancel_usd(crear_divisa())
        self.assertEqual(medicamento.precio, 5000)

    def test_rechaza_lo_que_no_es_el_dolar(self) -> None:
        medicamento = Medicamento(1, "AMOXICILINA 500MG", 5000, 10)
        for dolar in (crear_divisa(codigo="euro"), Decimal("946.80"), 946.8, None):
            with self.subTest(dolar=dolar):
                with self.assertRaises(DatosInvalidosError):
                    medicamento.calcular_arancel_usd(dolar)  # type: ignore

    def test_camino_completo_sqlite_objeto_usd(self) -> None:
        # 1. Se guarda en pesos; 2. se HIDRATA desde SQLite; 3. se calcula en RAM
        with tempfile.TemporaryDirectory() as carpeta:
            conexion = ConexionDB(Path(carpeta) / "prueba.db")
            crear_tablas(conexion)
            dao = MedicamentoDAO(conexion)
            dao.insertar("MELOXICAM 0.5%", 14200, 35)
            hidratado = dao.obtener_por_id_estricto(1)
            usd = hidratado.calcular_arancel_usd(crear_divisa(valor=Decimal("946.80")))
            self.assertEqual(usd, Decimal("15.00"))
            # La BD sigue igual: sin columna en dólares y con el precio en pesos
            with conexion.obtener_conexion() as conn:
                columnas = [
                    fila["name"]
                    for fila in conn.execute("PRAGMA table_info(MEDICAMENTO)")
                ]
                precio = conn.execute("SELECT precio FROM MEDICAMENTO").fetchone()[0]
            self.assertFalse([c for c in columnas if "usd" in c.lower()])
            self.assertEqual(precio, 14200)


if __name__ == "__main__":
    unittest.main()
