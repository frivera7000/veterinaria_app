"""
Pruebas de config/configuracion.py (lectura del .env con fail-fast).

Cada test usa un .env TEMPORAL y un os.environ vacío (patch.dict): nunca
lee el .env real ni deja variables puestas para otros tests.
"""

import dataclasses
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from dotenv import dotenv_values

from config import Configuracion
from exceptions import ConfiguracionError, VetCareError

CLAVE_VALIDA = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d"  # 31 caracteres, como WeatherAPI
RAIZ_PROYECTO = Path(__file__).resolve().parent.parent


class BaseConfiguracion(unittest.TestCase):
    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta_env = Path(carpeta.name) / ".env"
        # Entorno vacío; al terminar el test se restaura el original
        entorno = patch.dict(os.environ, {}, clear=True)
        entorno.start()
        self.addCleanup(entorno.stop)

    def cargar(self, contenido: str) -> Configuracion:
        self.ruta_env.write_text(contenido, encoding="utf-8")
        return Configuracion.cargar(self.ruta_env)

    def assertFallaCon(self, contenido: str, *textos: str) -> ConfiguracionError:
        with self.assertRaises(ConfiguracionError) as error:
            self.cargar(contenido)
        for texto in textos:
            self.assertIn(texto, str(error.exception))
        return error.exception


class TestCargarBien(BaseConfiguracion):
    def test_lee_y_normaliza(self) -> None:
        config = self.cargar(
            f"WEATHER_API_KEY={CLAVE_VALIDA}\nVETCARE_COMUNA_SUCURSAL=los ángeles\n"
        )
        self.assertEqual(config.clave_api_clima, CLAVE_VALIDA)
        self.assertEqual(config.comuna_sucursal, "Los Ángeles")

    def test_ignora_espacios_y_comentarios(self) -> None:
        config = self.cargar(
            "# comentario\n"
            f"WEATHER_API_KEY =  {CLAVE_VALIDA}  \n"
            "VETCARE_COMUNA_SUCURSAL=Nacimiento\n"
        )
        self.assertEqual(config.clave_api_clima, CLAVE_VALIDA)

    def test_variable_del_sistema_gana_al_archivo(self) -> None:
        os.environ["VETCARE_COMUNA_SUCURSAL"] = "Temuco"
        config = self.cargar(
            f"WEATHER_API_KEY={CLAVE_VALIDA}\nVETCARE_COMUNA_SUCURSAL=Nacimiento\n"
        )
        self.assertEqual(config.comuna_sucursal, "Temuco")


class TestFailFast(BaseConfiguracion):
    def test_sin_archivo_env(self) -> None:
        with self.assertRaises(ConfiguracionError) as error:
            Configuracion.cargar(self.ruta_env)  # el archivo no existe
        self.assertIn("WEATHER_API_KEY", str(error.exception))
        self.assertIn(".env.example", str(error.exception))  # dice cómo arreglarlo

    def test_falta_o_vacia_cada_variable(self) -> None:
        casos = {
            "sin clave": "VETCARE_COMUNA_SUCURSAL=Nacimiento\n",
            "clave vacía": "WEATHER_API_KEY=\nVETCARE_COMUNA_SUCURSAL=Nacimiento\n",
            "sin comuna": f"WEATHER_API_KEY={CLAVE_VALIDA}\n",
            "comuna vacía": (
                f"WEATHER_API_KEY={CLAVE_VALIDA}\nVETCARE_COMUNA_SUCURSAL= \n"
            ),
        }
        for caso, contenido in casos.items():
            with self.subTest(caso=caso):
                self.assertFallaCon(contenido, "Falta")

    def test_clave_invalida_no_se_muestra_en_el_mensaje(self) -> None:
        for clave in (
            "tu_clave_aqui",  # el ejemplo sin reemplazar
            "corta123",  # menos de 16
            CLAVE_VALIDA + "&q=Santiago",  # intento de agregar parámetros a la URL
            "a" * 65,  # más de 64
        ):
            with self.subTest(clave=clave):
                error = self.assertFallaCon(
                    f"WEATHER_API_KEY={clave}\nVETCARE_COMUNA_SUCURSAL=Nacimiento\n",
                    "WEATHER_API_KEY",
                    "no es válida",
                )
                self.assertNotIn(clave, str(error))

    def test_comuna_invalida(self) -> None:
        error = self.assertFallaCon(
            f"WEATHER_API_KEY={CLAVE_VALIDA}\nVETCARE_COMUNA_SUCURSAL=Temuco&key=x\n",
            "VETCARE_COMUNA_SUCURSAL",
        )
        self.assertIsInstance(error.__cause__, ValueError)  # se encadena con from

    def test_es_un_error_de_vetcare(self) -> None:
        # main() atrapa VetCareError y muestra el mensaje sin traceback
        self.assertTrue(issubclass(ConfiguracionError, VetCareError))


class TestTiemposDeEspera(BaseConfiguracion):
    """Timeout e intentos: opcionales, pero si están deben ser válidos."""

    BASE = f"WEATHER_API_KEY={CLAVE_VALIDA}\nVETCARE_COMUNA_SUCURSAL=Nacimiento\n"

    def test_si_faltan_o_estan_vacios_usa_los_de_siempre(self) -> None:
        vacios = "VETCARE_TIMEOUT_SEGUNDOS=\nVETCARE_MAX_INTENTOS= \n"
        for extra in ("", vacios):
            with self.subTest(extra=extra):
                config = self.cargar(self.BASE + extra)
                self.assertEqual((config.timeout_segundos, config.max_intentos), (3, 2))

    def test_lee_los_del_archivo_hasta_el_maximo(self) -> None:
        config = self.cargar(
            self.BASE + "VETCARE_TIMEOUT_SEGUNDOS=30\nVETCARE_MAX_INTENTOS=5\n"
        )
        self.assertEqual((config.timeout_segundos, config.max_intentos), (30, 5))

    def test_mal_escritos_no_parte_y_dice_cual(self) -> None:
        for variable, pasado in (
            ("VETCARE_TIMEOUT_SEGUNDOS", "31"),
            ("VETCARE_MAX_INTENTOS", "6"),
        ):
            for valor in ("abc", "0", "-3", "2.5", "1_0", "٣", "9" * 5000, pasado):
                with self.subTest(variable=variable, valor=valor[:10]):
                    # load_dotenv deja puestas las variables de la vuelta anterior
                    os.environ.clear()
                    self.assertFallaCon(f"{self.BASE}{variable}={valor}\n", variable)

    def test_crearla_directo_tambien_valida(self) -> None:
        casos: tuple[tuple[Any, Any], ...] = (
            (31, 2),
            (3, 6),
            (0, 2),
            (3, True),
            ("3", 2),
        )
        for timeout, intentos in casos:
            with self.subTest(timeout=timeout, intentos=intentos):
                with self.assertRaises(ConfiguracionError):
                    Configuracion(CLAVE_VALIDA, "Nacimiento", timeout, intentos)


class TestProteccionDeLaClave(BaseConfiguracion):
    def test_la_clave_no_aparece_al_imprimir(self) -> None:
        config = Configuracion(CLAVE_VALIDA, "Nacimiento")
        self.assertNotIn(CLAVE_VALIDA, repr(config))
        self.assertNotIn(CLAVE_VALIDA, str(config))
        self.assertIn("Nacimiento", repr(config))

    def test_no_se_puede_cambiar_despues(self) -> None:
        config = Configuracion(CLAVE_VALIDA, "Nacimiento")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            config.clave_api_clima = "otra"  # type: ignore[misc]

    def test_crearla_directo_tambien_valida(self) -> None:
        with self.assertRaises(ConfiguracionError):
            Configuracion("corta", "Nacimiento")
        with self.assertRaises(ConfiguracionError):
            Configuracion(CLAVE_VALIDA, "Comuna 1")


class TestPlantillaEnvExample(unittest.TestCase):
    """La plantilla que se entrega tiene las variables y NINGUNA clave."""

    def test_tiene_las_variables_y_la_clave_vacia(self) -> None:
        valores = dotenv_values(RAIZ_PROYECTO / ".env.example", encoding="utf-8")
        self.assertEqual(
            valores,
            {
                "WEATHER_API_KEY": "",
                "VETCARE_COMUNA_SUCURSAL": "Los Ángeles",
                # Los mismos valores por defecto del programa
                "VETCARE_TIMEOUT_SEGUNDOS": "3",
                "VETCARE_MAX_INTENTOS": "2",
            },
        )

    def test_gitignore_excluye_el_env(self) -> None:
        lineas = (RAIZ_PROYECTO / ".gitignore").read_text(encoding="utf-8").split()
        self.assertIn(".env", lineas)


if __name__ == "__main__":
    unittest.main()
