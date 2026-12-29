"""
Tests de services/dolar_service.py: las reglas para obtener el dólar.

- Internet SIMULADO: el MindicadorCliente es un Mock (sin red, sin esperas).
- Respaldo REAL: DivisaDAO con una BD temporal (prueba también el upsert).
- "Hoy" inyectado: cada test elige qué día es.

Cómo ejecutarlos (desde la carpeta del proyecto):
    py -m unittest tests.test_dolar_service -v
"""

import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest import mock

from clientes import MindicadorCliente
from dao import DivisaDAO
from database import ConexionDB
from exceptions import PersistenciaError, ServicioExternoError, VetCareError
from main import crear_tablas
from models import Divisa
from services import DolarObtenido, DolarService

HOY = date(2026, 12, 3)
FALLA_INTERNET = ServicioExternoError("El servicio del dólar no respondió a tiempo.")
FALLA_BD = PersistenciaError("Problema con la base de datos.")


def dolar(valor: str = "1034.97", fecha: date = HOY) -> Divisa:
    return Divisa("dolar", "Dólar observado", Decimal(valor), fecha)


class BaseDolarService(unittest.TestCase):
    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        conexion = ConexionDB(Path(carpeta.name) / "prueba.db")
        crear_tablas(conexion)
        self.dao = DivisaDAO(conexion)
        # spec: el Mock solo acepta los métodos que tiene el cliente real
        self.cliente = mock.Mock(spec=MindicadorCliente)
        self.servicio = DolarService(self.cliente, self.dao, hoy=lambda: HOY)

    def internet_responde(self, divisa: Divisa) -> None:
        self.cliente.obtener_dolar.return_value = divisa

    def internet_falla(self) -> None:
        self.cliente.obtener_dolar.side_effect = FALLA_INTERNET

    def guardado(self) -> Divisa:
        return self.dao.obtener_por_codigo_estricto("dolar")


class TestPrimeraVez(BaseDolarService):
    def test_lo_pide_a_internet_y_lo_guarda(self) -> None:
        self.internet_responde(dolar("1034.97"))
        resultado = self.servicio.obtener_dolar()
        self.assertIsInstance(resultado, DolarObtenido)
        self.assertEqual(resultado.divisa.valor, Decimal("1034.97"))
        self.assertEqual(resultado.divisa.fecha, HOY)
        self.assertFalse(resultado.es_respaldo)
        self.assertIsNone(resultado.motivo)
        # Quedó guardado como respaldo para la próxima vez
        self.assertEqual(self.guardado().valor, Decimal("1034.97"))
        self.cliente.obtener_dolar.assert_called_once_with()

    def test_sin_internet_y_sin_respaldo_lanza_error_con_causa(self) -> None:
        self.internet_falla()
        with self.assertRaises(ServicioExternoError) as contexto:
            self.servicio.obtener_dolar()
        mensaje = str(contexto.exception)
        self.assertIn("no respondió a tiempo", mensaje)
        self.assertIn("Tampoco hay un valor guardado", mensaje)
        # 'from error': la causa original no se pierde
        self.assertIs(contexto.exception.__cause__, FALLA_INTERNET)
        # Es un VetCareError: las pantallas ya saben atraparlo
        self.assertIsInstance(contexto.exception, VetCareError)


class TestYaHayUnoGuardado(BaseDolarService):
    def test_si_el_guardado_es_de_hoy_no_va_a_internet(self) -> None:
        self.dao.guardar(dolar("1000", HOY))
        resultado = self.servicio.obtener_dolar()
        self.assertEqual(resultado.divisa.valor, Decimal("1000"))
        self.assertFalse(resultado.es_respaldo)
        self.cliente.obtener_dolar.assert_not_called()

    def test_si_el_guardado_es_de_ayer_lo_actualiza(self) -> None:
        self.dao.guardar(dolar("1000", date(2026, 12, 2)))
        self.internet_responde(dolar("1050", HOY))
        resultado = self.servicio.obtener_dolar()
        self.assertEqual(resultado.divisa.valor, Decimal("1050"))
        self.assertEqual(self.guardado().valor, Decimal("1050"))
        self.assertEqual(self.guardado().fecha, HOY)

    def test_sin_internet_usa_el_guardado_y_avisa(self) -> None:
        self.dao.guardar(dolar("1000", date(2026, 12, 1)))
        self.internet_falla()
        resultado = self.servicio.obtener_dolar()
        self.assertTrue(resultado.es_respaldo)
        self.assertEqual(resultado.motivo, str(FALLA_INTERNET))
        self.assertEqual(resultado.divisa.valor, Decimal("1000"))
        self.assertEqual(resultado.divisa.fecha, date(2026, 12, 1))

    def test_fin_de_semana_la_api_repite_el_del_viernes(self) -> None:
        # Sábado: la API entrega el del viernes, que es el mismo guardado
        viernes = date(2026, 12, 4)
        self.dao.guardar(dolar("1000", viernes))
        servicio = DolarService(self.cliente, self.dao, hoy=lambda: date(2026, 12, 5))
        self.internet_responde(dolar("1000", viernes))
        resultado = servicio.obtener_dolar()
        self.assertEqual(resultado.divisa.fecha, viernes)
        self.assertFalse(resultado.es_respaldo)

    def test_un_valor_atrasado_de_la_api_no_reemplaza_al_guardado(self) -> None:
        # Raro pero posible (caché de la API): llega uno MÁS VIEJO
        self.dao.guardar(dolar("1000", date(2026, 12, 2)))
        self.internet_responde(dolar("900", date(2026, 11, 30)))
        resultado = self.servicio.obtener_dolar()
        self.assertEqual(resultado.divisa.valor, Decimal("1000"))
        self.assertEqual(resultado.divisa.fecha, date(2026, 12, 2))
        self.assertFalse(resultado.es_respaldo)
        # Tampoco lo pisó en la BD
        self.assertEqual(self.guardado().valor, Decimal("1000"))


class TestFallaLaBaseDeDatos(BaseDolarService):
    """La BD solo guarda una copia: si falla, no se pierde el valor bueno."""

    def test_si_no_se_puede_guardar_muestra_el_de_internet(self) -> None:
        self.internet_responde(dolar("1034.97"))
        with mock.patch.object(self.dao, "guardar", side_effect=FALLA_BD):
            for pedir in (self.servicio.obtener_dolar, self.servicio.actualizar_dolar):
                with self.subTest(metodo=pedir.__name__):
                    resultado = pedir()
                    self.assertEqual(resultado.divisa.valor, Decimal("1034.97"))
                    self.assertFalse(resultado.es_respaldo)

    def test_si_no_se_puede_leer_va_a_internet(self) -> None:
        self.internet_responde(dolar("1034.97"))
        with mock.patch.object(
            self.dao, "obtener_por_codigo_estricto", side_effect=FALLA_BD
        ):
            resultado = self.servicio.obtener_dolar()
        self.assertEqual(resultado.divisa.valor, Decimal("1034.97"))
        self.cliente.obtener_dolar.assert_called_once_with()
        # Guardar sí funcionó: queda para la próxima vez
        self.assertEqual(self.guardado().valor, Decimal("1034.97"))

    def test_sin_bd_ni_internet_el_error_nombra_las_dos_fallas(self) -> None:
        self.internet_falla()
        with mock.patch.object(
            self.dao, "obtener_por_codigo_estricto", side_effect=FALLA_BD
        ):
            with self.assertRaises(ServicioExternoError) as contexto:
                self.servicio.obtener_dolar()
        mensaje = str(contexto.exception)
        self.assertIn("no respondió a tiempo", mensaje)
        self.assertIn("Tampoco se pudo leer el valor guardado", mensaje)
        self.assertIs(contexto.exception.__cause__, FALLA_INTERNET)


class TestOtrosErroresNoSeEsconden(BaseDolarService):
    def test_un_error_que_no_es_de_internet_no_usa_el_respaldo(self) -> None:
        # Un bug (no una falla de red) no debe disfrazarse de "sin internet"
        self.dao.guardar(dolar("1000", date(2026, 12, 1)))
        self.cliente.obtener_dolar.side_effect = RuntimeError("bug")
        with self.assertRaises(RuntimeError):
            self.servicio.obtener_dolar()


class TestActualizarDolar(BaseDolarService):
    """actualizar_dolar (auditoría): SIEMPRE va a internet."""

    def test_va_a_internet_aunque_el_guardado_sea_de_hoy(self) -> None:
        self.dao.guardar(dolar("1000.00"))
        self.internet_responde(dolar("1034.97"))
        resultado = self.servicio.actualizar_dolar()
        self.cliente.obtener_dolar.assert_called_once_with()
        self.assertEqual(resultado.divisa.valor, Decimal("1034.97"))
        self.assertFalse(resultado.es_respaldo)
        # Mismo día: el valor nuevo corrige al guardado
        self.assertEqual(self.guardado().valor, Decimal("1034.97"))

    def test_sin_internet_entrega_el_guardado_como_respaldo(self) -> None:
        self.dao.guardar(dolar("1000.00"))
        self.internet_falla()
        resultado = self.servicio.actualizar_dolar()
        self.assertTrue(resultado.es_respaldo)
        self.assertEqual(resultado.motivo, str(FALLA_INTERNET))
        self.assertEqual(resultado.divisa.valor, Decimal("1000.00"))

    def test_sin_internet_ni_guardado_lanza_error(self) -> None:
        self.internet_falla()
        with self.assertRaises(ServicioExternoError):
            self.servicio.actualizar_dolar()


if __name__ == "__main__":
    unittest.main()
