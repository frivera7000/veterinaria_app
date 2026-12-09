"""
Pruebas del catálogo de comunas (utils/comunas.py), de validar_comuna y
de las ayudas del servicio para escribirla bien.

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -X utf8 -m unittest tests.test_comunas -v
"""

import unittest

from exceptions import DatosInvalidosError
from utils.comunas import (
    COMUNAS_DE_CHILE,
    buscar_nombre_oficial,
    clave_comuna,
    comunas_parecidas,
)
from utils.validaciones import LARGO_COMUNA, validar_comuna
from services import PropietarioService

class TestCatalogoDeComunas(unittest.TestCase):
    def test_son_las_346_comunas_de_chile(self) -> None:
        self.assertEqual(len(COMUNAS_DE_CHILE), 346)

    def test_no_hay_dos_comunas_con_la_misma_clave(self) -> None:
        # Si dos chocaran, una nunca se podría elegir
        claves = [clave_comuna(c) for c in COMUNAS_DE_CHILE]
        self.assertEqual(len(set(claves)), 346)

    def test_cada_comuna_oficial_se_acepta_tal_cual(self) -> None:
        # Pasa la lista blanca, cabe en el tope y no cambia al validarla
        for comuna in COMUNAS_DE_CHILE:
            with self.subTest(comuna=comuna):
                self.assertLessEqual(len(comuna), LARGO_COMUNA)
                self.assertEqual(validar_comuna(comuna), comuna)

    def test_estan_las_de_la_zona_de_la_clinica(self) -> None:
        for comuna in ("Los Ángeles", "Nacimiento", "Hualpén", "Alto Biobío"):
            with self.subTest(comuna=comuna):
                self.assertIn(comuna, COMUNAS_DE_CHILE)


class TestValidarComuna(unittest.TestCase):
    def test_devuelve_el_nombre_oficial(self) -> None:
        casos = [
            ("los angeles", "Los Ángeles"),  # sin tilde
            ("  LOS ÁNGELES  ", "Los Ángeles"),
            ("nunoa", "Ñuñoa"),  # sin ñ
            ("SAN PEDRO DE LA PAZ", "San Pedro de la Paz"),
            ("torres   del  paine", "Torres del Paine"),  # espacios de más
            ("o'higgins", "O'Higgins"),
            ("tiltil", "Til Til"),  # se compara sin espacios
            ("llay llay", "Llay-Llay"),  # ni guiones
        ]
        for escrita, oficial in casos:
            with self.subTest(escrita=escrita):
                self.assertEqual(validar_comuna(escrita), oficial)

    def test_rechaza_lo_que_no_es_una_comuna_de_chile(self) -> None:
        for comuna in ("Gotham", "Concepsion", "Santiago Centro", "Los", "Chile"):
            with self.subTest(comuna=comuna):
                with self.assertRaises(DatosInvalidosError) as contexto:
                    validar_comuna(comuna)
                self.assertIn("no es una comuna de Chile", str(contexto.exception))

    def test_la_lista_blanca_va_antes_que_el_catalogo(self) -> None:
        # Sin quitar los símbolos, "Los/Angeles" sería "losangeles" = Los Ángeles
        for comuna in ("Los/Angeles", "Temuco&key=x", "Los Ángeles, Chile", "Temuco1"):
            with self.subTest(comuna=comuna):
                with self.assertRaises(DatosInvalidosError):
                    validar_comuna(comuna)

    def test_buscar_nombre_oficial(self) -> None:
        self.assertEqual(buscar_nombre_oficial("NACIMIENTO"), "Nacimiento")
        self.assertIsNone(buscar_nombre_oficial("Gotham"))


class TestComunasParecidas(unittest.TestCase):
    def test_sugiere_la_comuna_mal_escrita(self) -> None:
        casos = [
            ("Concepsion", "Concepción"),
            ("Los Anjeles", "Los Ángeles"),
            ("Nacimento", "Nacimiento"),
            ("Coihaique", "Coyhaique"),
            ("Pta Arenas", "Punta Arenas"),
        ]
        for escrita, esperada in casos:
            with self.subTest(escrita=escrita):
                # La más parecida va primero
                self.assertEqual(comunas_parecidas(escrita)[0], esperada)

    def test_como_maximo_tres(self) -> None:
        parecidas = comunas_parecidas("San Pedro de la")
        self.assertEqual(len(parecidas), 3)
        self.assertEqual(parecidas[0], "San Pedro de la Paz")
        self.assertEqual(len(comunas_parecidas("San Pedro de la", cantidad=1)), 1)

    def test_nada_parecido_no_sugiere(self) -> None:
        for texto in ("Gotham", "", "zzz"):
            with self.subTest(texto=texto):
                self.assertEqual(comunas_parecidas(texto), [])


class TestAyudasDelServicio(unittest.TestCase):
    def test_revisar_comuna_devuelve_el_nombre_oficial(self) -> None:
        self.assertEqual(PropietarioService.revisar_comuna("nunoa"), "Ñuñoa")

    def test_revisar_comuna_invalida_es_datos_invalidos(self) -> None:
        for comuna in ("Concepsion", "", None, 123):
            with self.subTest(comuna=comuna):
                with self.assertRaises(DatosInvalidosError) as contexto:
                    PropietarioService.revisar_comuna(comuna)  # type: ignore[arg-type]
                self.assertIsInstance(contexto.exception.__cause__, ValueError)

    def test_buscar_comunas_parecidas(self) -> None:
        self.assertEqual(
            PropietarioService.buscar_comunas_parecidas("Concepsion")[0], "Concepción"
        )
        sin_texto = PropietarioService.buscar_comunas_parecidas(None)  # type: ignore
        self.assertEqual(sin_texto, [])


if __name__ == "__main__":
    unittest.main()
