"""
Pruebas del modelo Clima (el tiempo que llega de WeatherAPI) y sus alertas.

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_clima -v
"""

import unittest
from datetime import date, datetime
from decimal import Decimal

from exceptions import DatosInvalidosError
from models import Clima
from utils.validaciones import TEMPERATURA_MAXIMA, TEMPERATURA_MINIMA

ACTUALIZADO = datetime(2026, 12, 3, 18, 15)


def crear_clima(**cambios: object) -> Clima:
    """Un clima válido; 'cambios' reemplaza el dato que se quiere probar."""
    datos: dict = {
        "comuna": "Los Ángeles",
        "temperatura_c": Decimal("20"),
        "sensacion_termica_c": Decimal("19.5"),
        "humedad": 60,
        "condicion": "Parcialmente nublado",
        "llueve": False,
        "actualizado": ACTUALIZADO,
    }
    datos.update(cambios)
    return Clima(**datos)


class TestCrearClima(unittest.TestCase):
    def test_clima_valido_guarda_sus_datos(self) -> None:
        clima = crear_clima(temperatura_c=Decimal("32.5"))
        self.assertEqual(clima.comuna, "Los Ángeles")
        self.assertEqual(clima.temperatura_c, Decimal("32.5"))
        self.assertIsInstance(clima.temperatura_c, Decimal)
        self.assertEqual(clima.sensacion_termica_c, Decimal("19.5"))
        self.assertEqual(clima.humedad, 60)
        self.assertEqual(clima.condicion, "Parcialmente nublado")
        self.assertFalse(clima.llueve)
        self.assertEqual(clima.actualizado, ACTUALIZADO)

    def test_comuna_se_normaliza(self) -> None:
        self.assertEqual(crear_clima(comuna="  VIÑA DEL MAR ").comuna, "Viña del Mar")

    def test_comuna_invalida_se_rechaza(self) -> None:
        for comuna in ("", "Santiago&key=x", "Ñuñoa, Chile", "123", None):
            with self.subTest(comuna=comuna):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(comuna=comuna)

    def test_temperatura_entera_cero_y_negativa_se_aceptan(self) -> None:
        for valor in (0, -3, Decimal("-0.5"), 15):
            with self.subTest(valor=valor):
                clima = crear_clima(temperatura_c=valor)
                self.assertEqual(clima.temperatura_c, Decimal(valor))
                self.assertIsInstance(clima.temperatura_c, Decimal)

    def test_temperatura_en_los_bordes_del_rango(self) -> None:
        for borde in (TEMPERATURA_MINIMA, TEMPERATURA_MAXIMA):
            with self.subTest(borde=borde):
                self.assertEqual(crear_clima(temperatura_c=borde).temperatura_c, borde)
        for fuera in (
            Decimal(TEMPERATURA_MINIMA) - Decimal("0.1"),
            Decimal(TEMPERATURA_MAXIMA) + Decimal("0.1"),
        ):
            with self.subTest(fuera=fuera):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(temperatura_c=fuera)

    def test_temperatura_que_no_es_numero_exacto_se_rechaza(self) -> None:
        for valor in (20.5, "20", True, None, Decimal("NaN"), Decimal("Infinity")):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(temperatura_c=valor)

    def test_sensacion_termica_valida_e_invalida(self) -> None:
        for valor in (TEMPERATURA_MINIMA, TEMPERATURA_MAXIMA, Decimal("-2.5")):
            with self.subTest(valor=valor):
                clima = crear_clima(sensacion_termica_c=valor)
                self.assertEqual(clima.sensacion_termica_c, Decimal(valor))
        for valor in (Decimal(TEMPERATURA_MAXIMA) + 1, 20.5, "20", None, True):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(sensacion_termica_c=valor)

    def test_humedad_entre_0_y_100(self) -> None:
        for valor in (0, 100):
            with self.subTest(valor=valor):
                self.assertEqual(crear_clima(humedad=valor).humedad, valor)
        for valor in (-1, 101, 50.0, Decimal("50"), "50", None, True):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(humedad=valor)

    def test_alertas_usan_la_temperatura_real_no_la_sensacion(self) -> None:
        # Enunciado: "temperaturas sobre los 28°" (la sensación es solo informativa)
        calor_sentido = crear_clima(
            temperatura_c=Decimal("27"), sensacion_termica_c=Decimal("31")
        )
        self.assertFalse(calor_sentido.es_riesgoso_para_braquicefalos())
        frio_sentido = crear_clima(
            temperatura_c=Decimal("9"), sensacion_termica_c=Decimal("5")
        )
        self.assertFalse(frio_sentido.es_riesgoso_para_geriatricos())

    def test_condicion_invalida_se_rechaza(self) -> None:
        for condicion in ("", "   ", "Nublado\x1b[2J", "a" * 101, None, 1003):
            with self.subTest(condicion=condicion):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(condicion=condicion)

    def test_llueve_debe_ser_booleano(self) -> None:
        for llueve in (1, 0, "si", None):
            with self.subTest(llueve=llueve):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(llueve=llueve)

    def test_actualizado_debe_tener_hora(self) -> None:
        for valor in (date(2026, 12, 3), "2026-12-03 18:15", None):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    crear_clima(actualizado=valor)

    def test_es_inmutable(self) -> None:
        clima = crear_clima()
        atributos = (
            "comuna",
            "temperatura_c",
            "sensacion_termica_c",
            "humedad",
            "condicion",
            "llueve",
        )
        for atributo in atributos:
            with self.subTest(atributo=atributo):
                with self.assertRaises(AttributeError):
                    setattr(clima, atributo, getattr(clima, atributo))


class TestAlertas(unittest.TestCase):
    def test_braquicefalos_solo_sobre_28_grados(self) -> None:
        casos = {"28": False, "28.1": True, "32.5": True, "-5": False}
        for texto, esperado in casos.items():
            with self.subTest(temperatura=texto):
                clima = crear_clima(temperatura_c=Decimal(texto))
                self.assertIs(clima.es_riesgoso_para_braquicefalos(), esperado)

    def test_geriatricos_bajo_8_grados(self) -> None:
        casos = {"8": False, "7.9": True, "-2": True, "20": False}
        for texto, esperado in casos.items():
            with self.subTest(temperatura=texto):
                clima = crear_clima(temperatura_c=Decimal(texto))
                self.assertIs(clima.es_riesgoso_para_geriatricos(), esperado)

    def test_geriatricos_con_lluvia_aunque_no_haga_frio(self) -> None:
        clima = crear_clima(temperatura_c=Decimal("20"), llueve=True)
        self.assertTrue(clima.es_riesgoso_para_geriatricos())
        # La lluvia sola no es riesgo de golpe de calor
        self.assertFalse(clima.es_riesgoso_para_braquicefalos())


if __name__ == "__main__":
    unittest.main()
