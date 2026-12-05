"""
Pruebas de MindicadorCliente (deserialización JSON -> Divisa) SIN internet.

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_mindicador_cliente -v
"""

import copy
import json
import unittest
from datetime import date
from decimal import Decimal
from typing import Any, Dict
from unittest import mock

import requests

from clientes import ClienteHTTP, MindicadorCliente
from exceptions import ServicioExternoError
from models.validaciones import VALOR_DIVISA_MAXIMO

# Misma forma que la respuesta real de https://mindicador.cl/api/dolar
# (01-12-2026), ya convertida por ClienteHTTP (decimales como Decimal)
RESPUESTA_REAL: Dict[str, Any] = {
    "version": "1.7.0",
    "autor": "mindicador.cl",
    "codigo": "dolar",
    "nombre": "Dólar observado",
    "unidad_medida": "Pesos",
    "serie": [
        {"fecha": "2026-12-01T03:00:00.000Z", "valor": Decimal("1034.97")},
        {"fecha": "2026-11-30T03:00:00.000Z", "valor": Decimal("1033.62")},
    ],
}

QUITAR = object()  # marca para respuesta_con/ultima_con: "borrar esta llave"


def crear_cliente(respuesta: object) -> "tuple[MindicadorCliente, mock.Mock]":
    """MindicadorCliente con un ClienteHTTP simulado que devuelve 'respuesta'
    (o la lanza, si es un error)."""
    http = mock.Mock(spec=ClienteHTTP)
    if isinstance(respuesta, Exception):
        http.obtener_json.side_effect = respuesta
    else:
        http.obtener_json.return_value = respuesta
    return MindicadorCliente(http), http


def respuesta_con(**cambios: object) -> Dict[str, Any]:
    """Copia de la respuesta real con algunas llaves cambiadas. Un cambio
    con valor QUITAR borra la llave."""
    datos = copy.deepcopy(RESPUESTA_REAL)
    for llave, valor in cambios.items():
        if valor is QUITAR:
            del datos[llave]
        else:
            datos[llave] = valor
    return datos


def ultima_con(**cambios: object) -> Dict[str, Any]:
    """Igual que respuesta_con, pero cambia el primer dato de la serie."""
    datos = copy.deepcopy(RESPUESTA_REAL)
    for llave, valor in cambios.items():
        if valor is QUITAR:
            del datos["serie"][0][llave]
        else:
            datos["serie"][0][llave] = valor
    return datos


class TestDolarCorrecto(unittest.TestCase):
    def test_convierte_la_respuesta_real_en_divisa(self) -> None:
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        dolar = cliente.obtener_dolar()
        self.assertEqual(dolar.codigo, "dolar")
        self.assertEqual(dolar.nombre, "Dólar observado")
        self.assertEqual(dolar.valor, Decimal("1034.97"))
        self.assertIsInstance(dolar.valor, Decimal)
        self.assertEqual(dolar.fecha, date(2026, 12, 1))

    def test_pide_la_direccion_fija_del_dolar(self) -> None:
        cliente, http = crear_cliente(RESPUESTA_REAL)
        cliente.obtener_dolar()
        http.obtener_json.assert_called_once_with("https://mindicador.cl/api/dolar")

    def test_toma_el_dato_mas_reciente_de_la_serie(self) -> None:
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        self.assertEqual(cliente.obtener_dolar().fecha, date(2026, 12, 1))

    def test_ignora_las_llaves_que_no_necesita(self) -> None:
        # Llaves extra (incluso con nombres de las nuestras, fuera de lugar)
        # no cambian nada: solo se leen las 4 que se mapean a mano
        cliente, _ = crear_cliente(
            respuesta_con(valor=Decimal("1"), admin=True, autor="otro")
        )
        self.assertEqual(cliente.obtener_dolar().valor, Decimal("1034.97"))

    def test_hora_de_invierno_da_el_mismo_dia(self) -> None:
        # En invierno Chile es UTC-4: la medianoche llega como 04:00Z
        cliente, _ = crear_cliente(ultima_con(fecha="2026-07-01T04:00:00.000Z"))
        self.assertEqual(cliente.obtener_dolar().fecha, date(2026, 7, 1))


class TestEstructuraMala(unittest.TestCase):
    def assertDatosMalos(self, respuesta: object) -> ServicioExternoError:
        cliente, _ = crear_cliente(respuesta)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_dolar()
        self.assertIn("datos incompletos o no válidos", str(contexto.exception))
        return contexto.exception

    def test_respuesta_que_no_es_diccionario(self) -> None:
        for respuesta in (None, [], "dolar", Decimal("1034.97"), [RESPUESTA_REAL]):
            with self.subTest(respuesta=respuesta):
                self.assertDatosMalos(respuesta)

    def test_serie_ausente_vacia_o_de_otro_tipo(self) -> None:
        for serie in (QUITAR, [], None, {}, "2026-12-01", {"0": {}}):
            with self.subTest(serie=serie):
                self.assertDatosMalos(respuesta_con(serie=serie))

    def test_dato_de_la_serie_que_no_es_diccionario(self) -> None:
        for dato in (None, "1034.97", Decimal("1034.97"), []):
            with self.subTest(dato=dato):
                self.assertDatosMalos(respuesta_con(serie=[dato]))

    def test_falta_una_llave(self) -> None:
        for llave in ("codigo", "nombre"):
            with self.subTest(llave=llave):
                error = self.assertDatosMalos(respuesta_con(**{llave: QUITAR}))
                self.assertIsInstance(error.__cause__, ValueError)
        for llave in ("valor", "fecha"):
            with self.subTest(llave=llave):
                error = self.assertDatosMalos(ultima_con(**{llave: QUITAR}))
                self.assertIsInstance(error.__cause__, ValueError)


class TestContenidoMalo(unittest.TestCase):
    def assertDatosMalos(self, respuesta: object) -> None:
        cliente, _ = crear_cliente(respuesta)
        with self.assertRaises(ServicioExternoError):
            cliente.obtener_dolar()

    def test_valor_invalido(self) -> None:
        malos = (
            1034.97,  # float: no es exacto
            "1034.97",  # texto
            Decimal("0"),
            Decimal("-1034.97"),
            Decimal("NaN"),
            Decimal(VALOR_DIVISA_MAXIMO + 1),
            True,
            None,
        )
        for valor in malos:
            with self.subTest(valor=valor):
                self.assertDatosMalos(ultima_con(valor=valor))

    def test_fecha_invalida(self) -> None:
        malas = (
            "01-12-2026",
            "2026-12-01basura",
            "2026-02-31T03:00:00.000Z",
            "",
            20261201,
            None,
        )
        for fecha in malas:
            with self.subTest(fecha=fecha):
                self.assertDatosMalos(ultima_con(fecha=fecha))

    def test_otro_indicador_no_sirve(self) -> None:
        # Pedimos el dólar: si llega la UF (aunque sea válida), se rechaza
        self.assertDatosMalos(respuesta_con(codigo="uf", nombre="Unidad de fomento"))

    def test_codigo_o_nombre_peligrosos(self) -> None:
        for cambios in ({"codigo": "dolar/../uf"}, {"nombre": "Dólar\x1b[2J"}):
            with self.subTest(cambios=cambios):
                self.assertDatosMalos(respuesta_con(**cambios))


class TestFallasDeRed(unittest.TestCase):
    def test_el_error_de_red_sube_tal_cual(self) -> None:
        error = ServicioExternoError("No hay conexión con el servicio externo.")
        cliente, _ = crear_cliente(error)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_dolar()
        self.assertIs(contexto.exception, error)


class TestConClienteHTTPReal(unittest.TestCase):
    """De punta a punta: TEXTO JSON (como llega por internet) -> ClienteHTTP
    real (con conexión simulada) -> MindicadorCliente -> Divisa."""

    def test_texto_json_hasta_divisa_sin_pasar_por_float(self) -> None:
        # Texto tal como viaja por internet: el 1034.97 todavía es texto
        texto = (
            '{"codigo": "dolar", "nombre": "Dólar observado", "serie": '
            '[{"fecha": "2026-12-01T03:00:00.000Z", "valor": 1034.97}]}'
        )
        simulada = mock.Mock(spec=requests.Response)
        simulada.status_code = 200
        simulada.json.side_effect = lambda **opciones: json.loads(texto, **opciones)
        sesion = mock.Mock(spec=requests.Session)
        sesion.get.return_value = simulada

        cliente = MindicadorCliente(ClienteHTTP(sesion=sesion))
        dolar = cliente.obtener_dolar()
        self.assertEqual(dolar.valor, Decimal("1034.97"))
        self.assertIsInstance(dolar.valor, Decimal)


if __name__ == "__main__":
    unittest.main()
