"""
Tests de services/auditoria_service.py: la revisión de conectividad.

- Servicios SIMULADOS: dólar, clima y feriados son Mock (sin red, sin esperas).
- BD REAL: una ConexionDB con un archivo temporal.
- Reloj y hora inyectados: cada test elige los tiempos.

Cómo ejecutarlos (desde la carpeta del proyecto):
    py -m unittest tests.test_auditoria_service -v
"""

import itertools
import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock

from database import ConexionDB
from exceptions import PersistenciaError, ServicioExternoError
from models import Divisa
from services import (
    AuditoriaService,
    ClimaService,
    DolarObtenido,
    DolarService,
    FeriadoService,
    ResultadoAuditoria,
)

AHORA = datetime(2026, 12, 7, 15, 42, 10)
DOLAR = Divisa("dolar", "Dólar observado", Decimal("1031.93"), date(2026, 12, 7))
FALLA_INTERNET = ServicioExternoError("El servicio no respondió a tiempo.")


class BaseAuditoria(unittest.TestCase):
    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.conexion = ConexionDB(Path(carpeta.name) / "prueba.db")
        # spec: los Mock solo aceptan los métodos que tienen los reales
        self.dolar = mock.Mock(spec=DolarService)
        self.dolar.actualizar_dolar.return_value = DolarObtenido(DOLAR)
        self.clima = mock.Mock(spec=ClimaService)
        self.clima.actualizar_clima_sucursal.return_value = mock.sentinel.clima
        self.feriados = mock.Mock(spec=FeriadoService)
        self.feriados.actualizar_proximo_feriado.return_value = mock.sentinel.feriado
        # Reloj falso: avanza 1 segundo cada vez que se mira (= 1000 ms)
        self.reloj = itertools.count(0.0, 1.0)

    def revisar(self) -> ResultadoAuditoria:
        servicio = AuditoriaService(
            self.conexion,
            self.dolar,
            self.clima,
            self.feriados,
            reloj=lambda: next(self.reloj),
            ahora=lambda: AHORA,
        )
        return servicio.revisar_conectividad()


class TestTodoResponde(BaseAuditoria):
    def test_las_4_piezas_disponibles_con_sus_valores(self) -> None:
        resultado = self.revisar()
        self.assertEqual(resultado.cantidad_operativos(), 4)
        for estado in resultado.estados():
            with self.subTest(estado=estado):
                self.assertTrue(estado.disponible)
                self.assertIsNone(estado.motivo)
        self.assertEqual(resultado.valor_dolar, DolarObtenido(DOLAR))
        self.assertIs(resultado.valor_clima, mock.sentinel.clima)
        self.assertIs(resultado.proximo_feriado, mock.sentinel.feriado)
        self.assertEqual(resultado.revisado, AHORA)

    def test_mide_el_tiempo_de_cada_una(self) -> None:
        # Inicio y fin de cada revisión, en segundos
        self.reloj = iter([0.0, 0.012, 1.0, 1.48, 2.0, 2.3, 3.0, 3.35])
        resultado = self.revisar()
        tiempos = [estado.milisegundos for estado in resultado.estados()]
        self.assertEqual(tiempos, [12, 480, 300, 350])

    def test_estados_en_el_orden_de_la_pantalla(self) -> None:
        resultado = self.revisar()
        esperado = (
            resultado.base_datos,
            resultado.dolar,
            resultado.clima,
            resultado.feriados,
        )
        self.assertEqual(resultado.estados(), esperado)


class TestSiempreVaAInternet(BaseAuditoria):
    def test_usa_los_metodos_que_no_miran_la_memoria(self) -> None:
        self.revisar()
        self.revisar()
        # Dos revisiones = dos llamadas a cada API (nada de lo guardado)
        self.assertEqual(self.dolar.actualizar_dolar.call_count, 2)
        self.assertEqual(self.clima.actualizar_clima_sucursal.call_count, 2)
        self.assertEqual(self.feriados.actualizar_proximo_feriado.call_count, 2)
        self.dolar.obtener_dolar.assert_not_called()
        self.feriados.proximo_feriado.assert_not_called()


class TestFallas(BaseAuditoria):
    def test_dolar_con_respaldo_es_falla_pero_entrega_el_guardado(self) -> None:
        respaldo = DolarObtenido(DOLAR, es_respaldo=True, motivo="Sin respuesta.")
        self.dolar.actualizar_dolar.return_value = respaldo
        resultado = self.revisar()
        self.assertFalse(resultado.dolar.disponible)
        self.assertEqual(resultado.dolar.motivo, "Sin respuesta.")
        self.assertEqual(resultado.dolar.milisegundos, 1000)
        # El guardado sirve igual para el encabezado (con su aviso)
        self.assertIs(resultado.valor_dolar, respaldo)

    def test_dolar_sin_internet_ni_guardado(self) -> None:
        self.dolar.actualizar_dolar.side_effect = FALLA_INTERNET
        resultado = self.revisar()
        self.assertFalse(resultado.dolar.disponible)
        self.assertEqual(resultado.dolar.motivo, str(FALLA_INTERNET))
        self.assertIsNone(resultado.valor_dolar)

    def test_clima_caido(self) -> None:
        self.clima.actualizar_clima_sucursal.side_effect = FALLA_INTERNET
        resultado = self.revisar()
        self.assertFalse(resultado.clima.disponible)
        self.assertEqual(resultado.clima.motivo, str(FALLA_INTERNET))
        self.assertEqual(resultado.clima.milisegundos, 1000)  # se mide igual
        self.assertIsNone(resultado.valor_clima)

    def test_feriados_caidos(self) -> None:
        self.feriados.actualizar_proximo_feriado.side_effect = FALLA_INTERNET
        resultado = self.revisar()
        self.assertFalse(resultado.feriados.disponible)
        self.assertIsNone(resultado.proximo_feriado)

    def test_una_falla_no_detiene_las_demas(self) -> None:
        self.dolar.actualizar_dolar.side_effect = FALLA_INTERNET
        resultado = self.revisar()
        self.assertEqual(resultado.cantidad_operativos(), 3)
        self.assertTrue(resultado.clima.disponible)
        self.assertTrue(resultado.feriados.disponible)
        self.clima.actualizar_clima_sucursal.assert_called_once_with()
        self.feriados.actualizar_proximo_feriado.assert_called_once_with()

    def test_todas_las_apis_caidas(self) -> None:
        self.dolar.actualizar_dolar.side_effect = FALLA_INTERNET
        self.clima.actualizar_clima_sucursal.side_effect = FALLA_INTERNET
        self.feriados.actualizar_proximo_feriado.side_effect = FALLA_INTERNET
        resultado = self.revisar()
        # La BD es local: sigue disponible sin internet
        self.assertEqual(resultado.cantidad_operativos(), 1)
        self.assertTrue(resultado.base_datos.disponible)

    def test_un_bug_no_se_disfraza_de_sin_conexion(self) -> None:
        self.clima.actualizar_clima_sucursal.side_effect = TypeError("bug")
        with self.assertRaises(TypeError):
            self.revisar()


class TestBaseDeDatos(BaseAuditoria):
    def test_bd_con_problemas_de_integridad(self) -> None:
        self.conexion = mock.Mock(spec=ConexionDB)
        self.conexion.revisar_integridad.return_value = False
        resultado = self.revisar()
        self.assertFalse(resultado.base_datos.disponible)
        self.assertIn("integridad", resultado.base_datos.motivo or "")

    def test_bd_que_no_abre(self) -> None:
        self.conexion = mock.Mock(spec=ConexionDB)
        falla = PersistenciaError("No se pudo abrir la base de datos.")
        self.conexion.revisar_integridad.side_effect = falla
        resultado = self.revisar()
        self.assertFalse(resultado.base_datos.disponible)
        self.assertEqual(resultado.base_datos.motivo, str(falla))
        # Las APIs se revisan igual
        self.assertEqual(resultado.cantidad_operativos(), 3)


if __name__ == "__main__":
    unittest.main()
