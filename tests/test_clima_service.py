"""
Pruebas de ClimaService (clima + a qué mascotas alertar) SIN internet: el
cliente de WeatherAPI es simulado y el dueño se arma en memoria (sin BD).

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_clima_service -v
"""

import dataclasses
import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest import mock

from clientes import WeatherApiCliente
from exceptions import ServicioExternoError
from models import Clima, Especie, Mascota, Propietario
from services import AlertasClima, ClimaService

PERRO = Especie("PERRO", False, 7, id_especie=1)
GATO = Especie("GATO", False, 10, id_especie=2)
CONEJO = Especie("CONEJO", True, 5, id_especie=3)
CANARIO = Especie("CANARIO", True, 7, id_especie=10)


def hace_anios(anios: int) -> date:
    """Fecha de nacimiento para que hoy tenga 'anios' cumplidos."""
    hoy = date.today()
    try:
        return hoy.replace(year=hoy.year - anios)
    except ValueError:  # 29-02 en un año que no es bisiesto
        return hoy.replace(year=hoy.year - anios, day=28)


def crear_clima(temperatura: str, llueve: bool = False) -> Clima:
    return Clima(
        comuna="Concepción",
        temperatura_c=Decimal(temperatura),
        sensacion_termica_c=Decimal(temperatura),
        humedad=50,
        condicion="Lluvia moderada" if llueve else "Soleado",
        llueve=llueve,
        actualizado=datetime(2026, 12, 4, 15, 30),
    )


def crear_propietario(*mascotas: Mascota) -> Propietario:
    dueno = Propietario(
        "12345678-5", "Ana", "Pérez", "912345678", "Concepción", id_propietario=1
    )
    for mascota in mascotas:
        dueno.asociar_mascota(mascota)
    return dueno


def crear_servicio(clima_o_error: object) -> "tuple[ClimaService, mock.Mock]":
    """ClimaService con un cliente simulado que devuelve (o lanza) lo indicado."""
    cliente = mock.Mock(spec=WeatherApiCliente)
    if isinstance(clima_o_error, Exception):
        cliente.obtener_clima.side_effect = clima_o_error
    else:
        cliente.obtener_clima.return_value = clima_o_error
    return ClimaService(cliente, "Los Ángeles"), cliente


class BaseClimaService(unittest.TestCase):
    """Dueña Ana: perro viejo, gato joven, conejo viejo y canario joven."""

    def setUp(self) -> None:
        self.firulais = Mascota("Firulais", hace_anios(12), PERRO, id_mascota=1)
        self.michi = Mascota("Michi", hace_anios(3), GATO, id_mascota=2)
        self.tambor = Mascota("Tambor", hace_anios(6), CONEJO, id_mascota=3)
        self.piolin = Mascota("Piolin", hace_anios(1), CANARIO, id_mascota=4)
        self.ana = crear_propietario(
            self.firulais, self.michi, self.tambor, self.piolin
        )

    def revisar(self, clima: Clima) -> AlertasClima:
        servicio, _ = crear_servicio(clima)
        return servicio.revisar_clima_de(self.ana)


class TestClimaSucursal(BaseClimaService):
    def test_pide_el_clima_de_la_comuna_de_la_sucursal(self) -> None:
        clima = crear_clima("20")
        servicio, cliente = crear_servicio(clima)
        self.assertIs(servicio.obtener_clima_sucursal(), clima)
        cliente.obtener_clima.assert_called_once_with("Los Ángeles")
        self.assertEqual(servicio.comuna_sucursal, "Los Ángeles")

    def test_comuna_de_sucursal_invalida_se_rechaza(self) -> None:
        cliente = mock.Mock(spec=WeatherApiCliente)
        for comuna in ("", "Santiago&key=x", None):
            with self.subTest(comuna=comuna):
                with self.assertRaises(ValueError):
                    ClimaService(cliente, comuna)  # type: ignore[arg-type]

    def test_si_internet_falla_avisa_con_servicio_externo_error(self) -> None:
        servicio, _ = crear_servicio(ServicioExternoError("sin conexión"))
        with self.assertRaises(ServicioExternoError):
            servicio.obtener_clima_sucursal()


class TestAlertasDelPropietario(BaseClimaService):
    def test_pide_el_clima_de_la_comuna_del_dueno(self) -> None:
        servicio, cliente = crear_servicio(crear_clima("20"))
        alertas = servicio.revisar_clima_de(self.ana)
        cliente.obtener_clima.assert_called_once_with("Concepción")
        self.assertIs(alertas.clima, cliente.obtener_clima.return_value)

    def test_calor_solo_alerta_perros_y_gatos(self) -> None:
        # Michi es joven, igual se nombra: la raza no depende de la edad
        alertas = self.revisar(crear_clima("31.2"))
        self.assertEqual(alertas.posibles_braquicefalos, (self.firulais, self.michi))
        self.assertEqual(alertas.geriatricos, ())
        self.assertTrue(alertas.hay_alertas())

    def test_calor_sin_perros_ni_gatos_no_alerta(self) -> None:
        self.ana = crear_propietario(self.tambor, self.piolin)
        alertas = self.revisar(crear_clima("31.2"))
        self.assertEqual(alertas.posibles_braquicefalos, ())
        self.assertFalse(alertas.hay_alertas())

    def test_frio_alerta_geriatricos_de_cualquier_especie(self) -> None:
        # Perro de 12 (geriátrico desde 7) y conejo de 6 (desde 5); no el gato
        # de 3 ni el canario de 1
        alertas = self.revisar(crear_clima("6"))
        self.assertEqual(alertas.geriatricos, (self.firulais, self.tambor))
        self.assertEqual(alertas.posibles_braquicefalos, ())
        self.assertTrue(alertas.hay_alertas())  # basta con los geriátricos

    def test_lluvia_sin_frio_tambien_alerta_geriatricos(self) -> None:
        alertas = self.revisar(crear_clima("20", llueve=True))
        self.assertEqual(alertas.geriatricos, (self.firulais, self.tambor))

    def test_frio_sin_geriatricos_no_alerta(self) -> None:
        self.ana = crear_propietario(self.michi, self.piolin)
        self.assertFalse(self.revisar(crear_clima("6")).hay_alertas())

    def test_clima_normal_no_alerta(self) -> None:
        # Bordes del enunciado: 28 justo y 8 justo no alertan
        for temperatura in ("20", "28", "8"):
            with self.subTest(temperatura=temperatura):
                alertas = self.revisar(crear_clima(temperatura))
                self.assertEqual(alertas.posibles_braquicefalos, ())
                self.assertEqual(alertas.geriatricos, ())
                self.assertFalse(alertas.hay_alertas())

    def test_calor_con_lluvia_da_las_dos_alertas(self) -> None:
        alertas = self.revisar(crear_clima("30", llueve=True))
        self.assertEqual(alertas.posibles_braquicefalos, (self.firulais, self.michi))
        self.assertEqual(alertas.geriatricos, (self.firulais, self.tambor))

    def test_dueno_sin_mascotas(self) -> None:
        self.ana = crear_propietario()
        for temperatura in ("35", "2"):
            with self.subTest(temperatura=temperatura):
                self.assertFalse(self.revisar(crear_clima(temperatura)).hay_alertas())

    def test_si_internet_falla_avisa_con_servicio_externo_error(self) -> None:
        servicio, _ = crear_servicio(ServicioExternoError("sin conexión"))
        with self.assertRaises(ServicioExternoError):
            servicio.revisar_clima_de(self.ana)

    def test_el_resultado_no_se_puede_modificar(self) -> None:
        alertas = self.revisar(crear_clima("31.2"))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            alertas.geriatricos = (self.firulais,)  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
