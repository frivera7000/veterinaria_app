"""
Tests de services/feriado_service.py: próximo feriado y "¿es feriado?".

- Internet SIMULADO: el FeriadosCliente es un Mock (sin red, sin esperas).
- "Hoy" inyectado: cada test elige qué día es.

Cómo ejecutarlos (desde la carpeta del proyecto):
    py -m unittest tests.test_feriado_service -v
"""

import unittest
from datetime import date, datetime
from typing import Dict, List
from unittest import mock

from clientes import FeriadosCliente
from exceptions import DatosInvalidosError, ServicioExternoError
from models import Feriado
from services import FeriadoService

FALLA_INTERNET = ServicioExternoError(
    "El servicio de feriados no respondió a tiempo."
)

# Unos pocos feriados reales de cada año (ya ordenados, como el cliente)
FERIADOS: Dict[int, List[Feriado]] = {
    2026: [
        Feriado(date(2026, 1, 1), "Año Nuevo", True),
        Feriado(date(2026, 5, 21), "Día de las Glorias Navales", False),
        Feriado(date(2026, 12, 8), "Inmaculada Concepción", False),
        Feriado(date(2026, 12, 25), "Navidad", True),
    ],
    2027: [
        Feriado(date(2027, 1, 1), "Año Nuevo", True),
        Feriado(date(2027, 3, 26), "Viernes Santo", False),
    ],
}


def responder_por_anio(anio: int) -> List[Feriado]:
    """Lo que haría la API: los feriados del año, o un error si no lo conoce."""
    if anio not in FERIADOS:
        raise ServicioExternoError(f"Aún no tiene los feriados del año {anio}.")
    return list(FERIADOS[anio])


def crear_feriado_service(*feriados: Feriado) -> FeriadoService:
    """FeriadoService SIN internet que solo conoce 'feriados' (sin ninguno =
    nunca es feriado). Lo usan también los tests de ClinicaService."""
    cliente = mock.Mock(spec=FeriadosCliente)
    cliente.obtener_feriados.side_effect = lambda anio: [
        feriado for feriado in feriados if feriado.fecha.year == anio
    ]
    return FeriadoService(cliente)


class BaseFeriadoService(unittest.TestCase):
    def setUp(self) -> None:
        # spec: el Mock solo acepta los métodos que tiene el cliente real
        self.cliente = mock.Mock(spec=FeriadosCliente)
        self.cliente.obtener_feriados.side_effect = responder_por_anio
        self.hoy = date(2026, 12, 6)
        self.servicio = FeriadoService(self.cliente, hoy=lambda: self.hoy)

    def anios_pedidos(self) -> List[int]:
        llamadas = self.cliente.obtener_feriados.call_args_list
        return [llamada.args[0] for llamada in llamadas]


class TestProximoFeriado(BaseFeriadoService):
    def test_el_siguiente_del_mismo_anio(self) -> None:
        proximo = self.servicio.proximo_feriado()
        self.assertEqual(proximo.nombre, "Inmaculada Concepción")
        self.assertEqual(proximo.dias_que_faltan(self.hoy), 2)

    def test_si_hoy_es_feriado_es_el_de_hoy(self) -> None:
        self.hoy = date(2026, 12, 8)
        self.assertEqual(self.servicio.proximo_feriado().fecha, self.hoy)

    def test_el_dia_despues_pasa_al_siguiente(self) -> None:
        self.hoy = date(2026, 12, 9)
        self.assertEqual(self.servicio.proximo_feriado().nombre, "Navidad")

    def test_despues_del_ultimo_pasa_al_anio_siguiente(self) -> None:
        self.hoy = date(2026, 12, 26)
        proximo = self.servicio.proximo_feriado()
        self.assertEqual(proximo.fecha, date(2027, 1, 1))
        self.assertEqual(self.anios_pedidos(), [2026, 2027])

    def test_en_el_medio_del_anio_no_pide_el_siguiente(self) -> None:
        self.servicio.proximo_feriado()
        self.assertEqual(self.anios_pedidos(), [2026])

    def test_sin_internet_lanza_error(self) -> None:
        self.cliente.obtener_feriados.side_effect = FALLA_INTERNET
        with self.assertRaises(ServicioExternoError):
            self.servicio.proximo_feriado()

    def test_sin_los_del_anio_siguiente_lanza_error(self) -> None:
        # Ya pasaron los de 2027 y 2028 no está en la "API"
        self.hoy = date(2027, 12, 31)
        with self.assertRaises(ServicioExternoError):
            self.servicio.proximo_feriado()


class TestBuscarFeriado(BaseFeriadoService):
    def test_fecha_feriado_lo_devuelve(self) -> None:
        feriado = self.servicio.buscar_feriado(date(2026, 12, 25))
        assert feriado is not None
        self.assertEqual(feriado.nombre, "Navidad")
        self.assertIs(feriado.irrenunciable, True)

    def test_feriado_no_irrenunciable(self) -> None:
        feriado = self.servicio.buscar_feriado(date(2026, 5, 21))
        assert feriado is not None
        self.assertIs(feriado.irrenunciable, False)

    def test_dia_normal_devuelve_none(self) -> None:
        self.assertIsNone(self.servicio.buscar_feriado(date(2026, 12, 24)))

    def test_busca_en_el_anio_de_la_fecha(self) -> None:
        feriado = self.servicio.buscar_feriado(date(2027, 3, 26))
        assert feriado is not None
        self.assertEqual(feriado.nombre, "Viernes Santo")
        self.assertEqual(self.anios_pedidos(), [2027])

    def test_sin_internet_lanza_error_y_no_dice_que_no_es_feriado(self) -> None:
        # "No sé" no es lo mismo que "no es feriado"
        self.cliente.obtener_feriados.side_effect = FALLA_INTERNET
        with self.assertRaises(ServicioExternoError):
            self.servicio.buscar_feriado(date(2026, 12, 25))

    def test_anio_que_la_api_no_conoce_lanza_error(self) -> None:
        with self.assertRaises(ServicioExternoError):
            self.servicio.buscar_feriado(date(2030, 1, 1))

    def test_anio_fuera_de_rango_no_sale_a_internet(self) -> None:
        for fecha in (date(1999, 12, 31), date(2101, 1, 1), date(9999, 1, 1)):
            with self.subTest(fecha=fecha):
                with self.assertRaises(ServicioExternoError) as contexto:
                    self.servicio.buscar_feriado(fecha)
                self.assertIn(str(fecha.year), str(contexto.exception))
        self.cliente.obtener_feriados.assert_not_called()

    def test_fecha_invalida_se_rechaza(self) -> None:
        for fecha in ("2026-12-25", datetime(2026, 12, 25, 10, 0), None, 25):
            with self.subTest(fecha=fecha):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.buscar_feriado(fecha)  # type: ignore[arg-type]
        self.cliente.obtener_feriados.assert_not_called()


class TestMemoria(BaseFeriadoService):
    def test_cada_anio_se_pide_una_sola_vez(self) -> None:
        self.servicio.proximo_feriado()
        self.servicio.buscar_feriado(date(2026, 12, 25))
        self.servicio.buscar_feriado(date(2026, 1, 2))
        self.servicio.feriados_del_anio(2026)
        self.assertEqual(self.anios_pedidos(), [2026])

    def test_si_internet_falla_vuelve_a_intentar_la_proxima_vez(self) -> None:
        self.cliente.obtener_feriados.side_effect = FALLA_INTERNET
        with self.assertRaises(ServicioExternoError):
            self.servicio.buscar_feriado(date(2026, 12, 25))
        # La API vuelve: la siguiente pregunta sí responde
        self.cliente.obtener_feriados.side_effect = responder_por_anio
        self.assertIsNotNone(self.servicio.buscar_feriado(date(2026, 12, 25)))
        self.assertEqual(self.anios_pedidos(), [2026, 2026])

    def test_devuelve_una_copia(self) -> None:
        feriados = self.servicio.feriados_del_anio(2026)
        feriados.clear()
        self.assertEqual(len(self.servicio.feriados_del_anio(2026)), 4)


class TestActualizarProximoFeriado(BaseFeriadoService):
    """actualizar_proximo_feriado (auditoría): SIEMPRE va a internet."""

    def test_pide_de_nuevo_aunque_este_en_memoria(self) -> None:
        self.servicio.proximo_feriado()
        feriado = self.servicio.actualizar_proximo_feriado()
        self.assertEqual(feriado.nombre, "Inmaculada Concepción")
        self.assertEqual(self.anios_pedidos(), [2026, 2026])

    def test_usa_lo_que_responde_internet_ahora(self) -> None:
        self.servicio.proximo_feriado()
        nuevo = Feriado(date(2026, 12, 7), "Feriado nuevo", False)
        self.cliente.obtener_feriados.side_effect = lambda anio: [nuevo]
        self.assertIs(self.servicio.actualizar_proximo_feriado(), nuevo)
        # Y quedó en memoria para las demás preguntas
        self.assertIs(self.servicio.buscar_feriado(date(2026, 12, 7)), nuevo)

    def test_si_falla_la_memoria_se_mantiene(self) -> None:
        self.servicio.proximo_feriado()
        self.cliente.obtener_feriados.side_effect = FALLA_INTERNET
        with self.assertRaises(ServicioExternoError):
            self.servicio.actualizar_proximo_feriado()
        # Sin internet, lo que ya sabía sigue sirviendo (sin volver a pedirlo)
        navidad = self.servicio.buscar_feriado(date(2026, 12, 25))
        self.assertIsNotNone(navidad)
        self.assertEqual(self.anios_pedidos(), [2026, 2026])

    def test_anio_fuera_de_rango_no_sale_a_internet(self) -> None:
        self.hoy = date(2101, 1, 1)
        with self.assertRaises(ServicioExternoError):
            self.servicio.actualizar_proximo_feriado()
        self.cliente.obtener_feriados.assert_not_called()


if __name__ == "__main__":
    unittest.main()
