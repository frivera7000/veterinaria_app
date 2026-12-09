"""
Pruebas del modelo Feriado (los feriados que llegan de la API 3).

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_feriado -v
"""

import unittest
from datetime import date, datetime

from exceptions import DatosInvalidosError
from models import Feriado

NAVIDAD = date(2026, 12, 25)


def crear_feriado(**cambios: object) -> Feriado:
    """Navidad válida; 'cambios' reemplaza el dato que se quiere probar."""
    datos: dict = {"fecha": NAVIDAD, "nombre": "Navidad", "irrenunciable": True}
    datos.update(cambios)
    return Feriado(**datos)


class TestCrearFeriado(unittest.TestCase):
    def test_feriado_valido_guarda_sus_datos(self) -> None:
        feriado = crear_feriado()
        self.assertEqual(feriado.fecha, NAVIDAD)
        self.assertEqual(feriado.nombre, "Navidad")
        self.assertIs(feriado.irrenunciable, True)

    def test_feriado_normal_no_es_irrenunciable(self) -> None:
        feriado = crear_feriado(
            nombre="Día de la Virgen del Carmen", irrenunciable=False
        )
        self.assertIs(feriado.irrenunciable, False)

    def test_nombre_se_guarda_sin_espacios_en_los_bordes(self) -> None:
        self.assertEqual(crear_feriado(nombre="  Navidad ").nombre, "Navidad")

    def test_nombre_largo_de_la_api_se_acepta(self) -> None:
        nombre = "Día de las Iglesias Evangélicas y Protestantes"
        self.assertEqual(crear_feriado(nombre=nombre).nombre, nombre)

    def test_nombre_invalido_se_rechaza(self) -> None:
        # Vacío, sin letras, de control (CWE-150), muy largo o que no es texto
        for nombre in ("", "   ", "12345", "Navidad\x1b[2J", "a" * 101, None, 5):
            with self.subTest(nombre=nombre):
                with self.assertRaises(DatosInvalidosError):
                    crear_feriado(nombre=nombre)

    def test_fecha_que_no_es_date_se_rechaza(self) -> None:
        # Texto como lo manda la API, fecha con hora, número o nada
        for fecha in ("2026-12-25", datetime(2026, 12, 25, 10, 0), 20261225, None):
            with self.subTest(fecha=fecha):
                with self.assertRaises(DatosInvalidosError):
                    crear_feriado(fecha=fecha)

    def test_irrenunciable_que_no_es_booleano_se_rechaza(self) -> None:
        # La API manda true/false: un 1 o "true" sería un dato raro
        for valor in (1, 0, "true", "Civil e Irrenunciable", None):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    crear_feriado(irrenunciable=valor)

    def test_no_tiene_setters(self) -> None:
        feriado = crear_feriado()
        for atributo, valor in (
            ("fecha", date(2026, 1, 1)),
            ("nombre", "Otro"),
            ("irrenunciable", False),
        ):
            with self.subTest(atributo=atributo):
                with self.assertRaises(AttributeError):
                    setattr(feriado, atributo, valor)


class TestDiasQueFaltan(unittest.TestCase):
    def test_cuenta_los_dias_hasta_el_feriado(self) -> None:
        self.assertEqual(crear_feriado().dias_que_faltan(date(2026, 12, 6)), 19)

    def test_hoy_es_cero(self) -> None:
        self.assertEqual(crear_feriado().dias_que_faltan(NAVIDAD), 0)

    def test_feriado_pasado_da_negativo(self) -> None:
        self.assertEqual(crear_feriado().dias_que_faltan(date(2026, 12, 26)), -1)

    def test_cruza_el_cambio_de_anio(self) -> None:
        anio_nuevo = crear_feriado(fecha=date(2027, 1, 1), nombre="Año Nuevo")
        self.assertEqual(anio_nuevo.dias_que_faltan(date(2026, 12, 26)), 6)

    def test_hoy_invalido_se_rechaza(self) -> None:
        for hoy in ("2026-12-06", datetime(2026, 12, 6, 9, 0), None):
            with self.subTest(hoy=hoy):
                with self.assertRaises(DatosInvalidosError):
                    crear_feriado().dias_que_faltan(hoy)


if __name__ == "__main__":
    unittest.main()
