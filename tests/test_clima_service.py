"""
Pruebas de ClimaService (clima + a qué mascotas alertar) SIN internet: el
cliente de WeatherAPI es simulado y el dueño se arma en memoria (sin BD).

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_clima_service -v
"""

import contextlib
import dataclasses
import io
import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest import mock

from clientes import WeatherApiCliente
from exceptions import DatosInvalidosError, ServicioExternoError
from models import Clima, Especie, Mascota, Propietario, Raza
from screens.clima_screen import mostrar_alertas
from services import AlertasClima, ClimaService

PERRO = Especie(1, "PERRO", False, 7)
GATO = Especie(2, "GATO", False, 10)
CONEJO = Especie(3, "CONEJO", True, 5)
CANARIO = Especie(10, "CANARIO", True, 7)


def sin_raza(especie: Especie) -> Raza:
    """La raza NO ESPECIFICADA de esa especie (mismo ID)."""
    return Raza(especie.id_especie, Raza.NO_ESPECIFICADA, especie, False)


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
    dueno = Propietario(1, "12345678-5", "Ana", "Pérez", "912345678", "Concepción")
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
        self.firulais = Mascota(1, "Firulais", hace_anios(12), sin_raza(PERRO))
        self.michi = Mascota(2, "Michi", hace_anios(3), sin_raza(GATO))
        self.tambor = Mascota(3, "Tambor", hace_anios(6), sin_raza(CONEJO))
        self.piolin = Mascota(4, "Piolin", hace_anios(1), sin_raza(CANARIO))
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
                with self.assertRaises(DatosInvalidosError):
                    ClimaService(cliente, comuna)  # type: ignore[arg-type]

    def test_si_internet_falla_avisa_con_servicio_externo_error(self) -> None:
        servicio, _ = crear_servicio(ServicioExternoError("sin conexión"))
        with self.assertRaises(ServicioExternoError):
            servicio.obtener_clima_sucursal()


class TestCacheDelClima(BaseClimaService):
    """El clima de cada comuna sirve 10 minutos (reloj simulado)."""

    def setUp(self) -> None:
        super().setUp()
        self.ahora = 1000.0
        self.cliente = mock.Mock(spec=WeatherApiCliente)
        # Un clima nuevo en cada petición: así se sabe cuál se entregó
        self.cliente.obtener_clima.side_effect = lambda comuna: crear_clima("20")
        self.servicio = ClimaService(
            self.cliente, "Los Ángeles", reloj=lambda: self.ahora
        )

    def test_dentro_de_los_10_minutos_no_vuelve_a_internet(self) -> None:
        primero = self.servicio.revisar_clima_de(self.ana).clima
        self.ahora += 599
        self.assertIs(self.servicio.revisar_clima_de(self.ana).clima, primero)
        self.cliente.obtener_clima.assert_called_once_with("Concepción")

    def test_a_los_10_minutos_lo_pide_de_nuevo(self) -> None:
        primero = self.servicio.obtener_clima_sucursal()
        self.ahora += 600
        segundo = self.servicio.obtener_clima_sucursal()
        self.assertIsNot(segundo, primero)
        # El nuevo parte con sus propios 10 minutos
        self.ahora += 599
        self.assertIs(self.servicio.obtener_clima_sucursal(), segundo)
        self.assertEqual(self.cliente.obtener_clima.call_count, 2)

    def test_cada_comuna_tiene_su_propio_clima(self) -> None:
        self.servicio.obtener_clima_sucursal()
        self.servicio.revisar_clima_de(self.ana)
        self.assertEqual(
            self.cliente.obtener_clima.call_args_list,
            [mock.call("Los Ángeles"), mock.call("Concepción")],
        )

    def test_las_mascotas_no_quedan_guardadas(self) -> None:
        # Se guarda el clima, no la alerta: otro dueño de la misma comuna
        self.cliente.obtener_clima.side_effect = lambda comuna: crear_clima("6")
        self.assertTrue(self.servicio.revisar_clima_de(self.ana).hay_alertas())
        otro = crear_propietario(self.michi)
        self.assertFalse(self.servicio.revisar_clima_de(otro).hay_alertas())
        self.cliente.obtener_clima.assert_called_once()

    def test_una_falla_no_se_guarda(self) -> None:
        clima = crear_clima("20")
        self.cliente.obtener_clima.side_effect = [ServicioExternoError("x"), clima]
        with self.assertRaises(ServicioExternoError):
            self.servicio.obtener_clima_sucursal()
        self.assertIs(self.servicio.obtener_clima_sucursal(), clima)

    def test_vencido_y_sin_internet_no_entrega_el_viejo(self) -> None:
        self.servicio.obtener_clima_sucursal()
        self.ahora += 600
        self.cliente.obtener_clima.side_effect = ServicioExternoError("x")
        with self.assertRaises(ServicioExternoError):
            self.servicio.obtener_clima_sucursal()

    def test_actualizar_siempre_va_a_internet_y_deja_el_nuevo(self) -> None:
        primero = self.servicio.obtener_clima_sucursal()
        nuevo = self.servicio.actualizar_clima_sucursal()
        self.assertIsNot(nuevo, primero)
        self.assertIs(self.servicio.obtener_clima_sucursal(), nuevo)
        self.assertEqual(self.cliente.obtener_clima.call_count, 2)


class TestAlertasDelPropietario(BaseClimaService):
    def test_pide_el_clima_de_la_comuna_del_dueno(self) -> None:
        servicio, cliente = crear_servicio(crear_clima("20"))
        alertas = servicio.revisar_clima_de(self.ana)
        cliente.obtener_clima.assert_called_once_with("Concepción")
        self.assertIs(alertas.clima, cliente.obtener_clima.return_value)

    def test_calor_segun_la_raza_registrada(self) -> None:
        pug = Mascota(5, "Pancho", hace_anios(2), Raza(104, "PUG", PERRO, True))
        labrador = Mascota(
            6, "Rocky", hace_anios(2), Raza(110, "LABRADOR", PERRO, False)
        )
        persa = Mascota(7, "Pelusa", hace_anios(2), Raza(202, "PERSA", GATO, True))
        self.ana = crear_propietario(pug, labrador, persa, self.michi)
        alertas = self.revisar(crear_clima("31.2"))
        # El labrador no: se sabe que no es braquicéfalo
        self.assertEqual(alertas.riesgo_calor, (pug, persa, self.michi))

        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            mostrar_alertas(alertas)
        texto = salida.getvalue()
        self.assertIn("- Pancho: raza braquicéfala (PUG).", texto)
        self.assertIn("- Pelusa: raza braquicéfala (PERSA).", texto)
        self.assertIn("- Michi: raza no registrada.", texto)
        self.assertNotIn("Rocky", texto)
        self.assertEqual(texto.count("ALERTA PREVENTIVA"), 1)
        self.assertLessEqual(max(map(len, texto.splitlines())), 80)

    def test_calor_solo_con_razas_no_braquicefalas_no_alerta(self) -> None:
        labrador = Mascota(
            6, "Rocky", hace_anios(2), Raza(110, "LABRADOR", PERRO, False)
        )
        self.ana = crear_propietario(labrador)
        self.assertFalse(self.revisar(crear_clima("31.2")).hay_alertas())

    def test_calor_sin_raza_solo_alerta_perros_y_gatos(self) -> None:
        # Michi es joven, igual se nombra: la raza no depende de la edad
        alertas = self.revisar(crear_clima("31.2"))
        self.assertEqual(alertas.riesgo_calor, (self.firulais, self.michi))
        self.assertEqual(alertas.geriatricos, ())
        self.assertTrue(alertas.hay_alertas())

    def test_calor_sin_perros_ni_gatos_no_alerta(self) -> None:
        self.ana = crear_propietario(self.tambor, self.piolin)
        alertas = self.revisar(crear_clima("31.2"))
        self.assertEqual(alertas.riesgo_calor, ())
        self.assertFalse(alertas.hay_alertas())

    def test_frio_alerta_geriatricos_de_cualquier_especie(self) -> None:
        # Perro de 12 (geriátrico desde 7) y conejo de 6 (desde 5); no el gato
        # de 3 ni el canario de 1
        alertas = self.revisar(crear_clima("6"))
        self.assertEqual(alertas.geriatricos, (self.firulais, self.tambor))
        self.assertEqual(alertas.riesgo_calor, ())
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
                self.assertEqual(alertas.riesgo_calor, ())
                self.assertEqual(alertas.geriatricos, ())
                self.assertFalse(alertas.hay_alertas())

    def test_calor_con_lluvia_da_las_dos_alertas(self) -> None:
        alertas = self.revisar(crear_clima("30", llueve=True))
        self.assertEqual(alertas.riesgo_calor, (self.firulais, self.michi))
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
