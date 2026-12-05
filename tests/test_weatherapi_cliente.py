"""
Pruebas de WeatherApiCliente (deserialización JSON -> Clima) SIN internet.

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_weatherapi_cliente -v
"""

import copy
import json
import unittest
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict
from unittest import mock

import requests

from clientes import ClienteHTTP, WeatherApiCliente
from exceptions import ServicioExternoError

CLAVE = "clavedeprueba1234567890abcdef"

# Misma forma que la respuesta real de WeatherAPI para "Los Angeles, Chile"
# (03-12-2026, recortada), ya convertida por ClienteHTTP (decimales Decimal)
RESPUESTA_REAL: Dict[str, Any] = {
    "location": {
        "name": "Los Angeles",
        "region": "Bio-Bio",
        "country": "Chile",
        "lat": Decimal("-37.4667"),
        "lon": Decimal("-72.35"),
        "localtime": "2026-12-03 18:20",
    },
    "current": {
        "last_updated": "2026-12-03 18:15",
        "temp_c": Decimal("32.5"),
        "feelslike_c": Decimal("34.1"),
        "humidity": 38,
        "is_day": 1,
        "condition": {
            "text": "Parcialmente nublado",
            "icon": "//cdn.weatherapi.com/weather/64x64/day/116.png",
            "code": 1003,
        },
        "precip_mm": Decimal("0.0"),
    },
}

QUITAR = object()  # marca: "borrar esta llave"


def crear_cliente(respuesta: object) -> "tuple[WeatherApiCliente, mock.Mock]":
    """WeatherApiCliente con un ClienteHTTP simulado que devuelve 'respuesta'
    (o la lanza, si es un error)."""
    http = mock.Mock(spec=ClienteHTTP)
    if isinstance(respuesta, Exception):
        http.obtener_json.side_effect = respuesta
    else:
        http.obtener_json.return_value = respuesta
    return WeatherApiCliente(http, CLAVE), http


def respuesta_con(seccion: str, **cambios: object) -> Dict[str, Any]:
    """Copia de la respuesta real con llaves cambiadas dentro de 'seccion'
    ("location", "current" o "condition"). QUITAR borra la llave."""
    datos = copy.deepcopy(RESPUESTA_REAL)
    destino = (
        datos["current"]["condition"] if seccion == "condition" else datos[seccion]
    )
    for llave, valor in cambios.items():
        if valor is QUITAR:
            del destino[llave]
        else:
            destino[llave] = valor
    return datos


class TestClimaCorrecto(unittest.TestCase):
    def test_convierte_la_respuesta_real_en_clima(self) -> None:
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        clima = cliente.obtener_clima("Los Ángeles")
        self.assertEqual(clima.comuna, "Los Ángeles")  # la nuestra, con tilde
        self.assertEqual(clima.temperatura_c, Decimal("32.5"))
        self.assertEqual(clima.sensacion_termica_c, Decimal("34.1"))
        self.assertEqual(clima.humedad, 38)
        self.assertEqual(clima.condicion, "Parcialmente nublado")
        self.assertFalse(clima.llueve)
        self.assertEqual(clima.actualizado, datetime(2026, 12, 3, 18, 15))

    def test_envia_la_comuna_sin_tildes_con_el_pais_y_la_clave(self) -> None:
        # Probado con la API real: "Ñuñoa, Chile" daba Colombia
        cliente, http = crear_cliente(
            respuesta_con("location", name="Nunoa", region="Region Metropolitana")
        )
        cliente.obtener_clima("ñuñoa")
        http.obtener_json.assert_called_once_with(
            "https://api.weatherapi.com/v1/current.json",
            {"key": CLAVE, "q": "Nunoa, Chile", "lang": "es"},
        )

    def test_nombre_igual_sin_contar_tildes_ni_mayusculas(self) -> None:
        cliente, _ = crear_cliente(respuesta_con("location", name="Vina Del Mar"))
        self.assertEqual(cliente.obtener_clima("Viña del Mar").comuna, "Viña del Mar")

    def test_codigos_de_lluvia(self) -> None:
        casos = {1183: True, 1063: True, 1240: True, 1276: True, 1000: False}
        casos.update({1003: False, 1087: False, 1213: False})  # tormenta, nieve
        for codigo, esperado in casos.items():
            with self.subTest(codigo=codigo):
                cliente, _ = crear_cliente(respuesta_con("condition", code=codigo))
                self.assertIs(cliente.obtener_clima("Los Ángeles").llueve, esperado)

    def test_ignora_las_llaves_que_no_necesita(self) -> None:
        datos = respuesta_con("current", llueve=False, comuna="Otra", admin=True)
        datos["temperatura_c"] = Decimal("-50")
        cliente, _ = crear_cliente(datos)
        clima = cliente.obtener_clima("Los Ángeles")
        self.assertEqual(clima.temperatura_c, Decimal("32.5"))
        self.assertEqual(clima.comuna, "Los Ángeles")


class TestLugarEquivocado(unittest.TestCase):
    """La API no avisa cuando no encuentra el lugar: devuelve otro."""

    def assertNoEncontro(self, respuesta: object, comuna: str = "Los Ángeles") -> None:
        cliente, _ = crear_cliente(respuesta)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_clima(comuna)
        self.assertIn("no encontró la comuna", str(contexto.exception))

    def test_otro_pais_se_rechaza(self) -> None:
        # Casos reales: "Hualpen, Chile" -> Honduras; "Los Ángeles" -> Ecuador
        for pais in ("Honduras", "Ecuador", "chile", "", None, QUITAR):
            with self.subTest(pais=pais):
                self.assertNoEncontro(respuesta_con("location", country=pais))

    def test_otro_lugar_de_chile_se_rechaza(self) -> None:
        # Caso real: "Los Ángeles, Chile" (con tilde) -> Los Ladrillos
        for nombre in ("Los Ladrillos", "Los Angeles Norte", "", None, QUITAR, 5):
            with self.subTest(nombre=nombre):
                self.assertNoEncontro(respuesta_con("location", name=nombre))


class TestEstructuraMala(unittest.TestCase):
    def assertDatosMalos(self, respuesta: object) -> ServicioExternoError:
        cliente, _ = crear_cliente(respuesta)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_clima("Los Ángeles")
        self.assertIn("datos incompletos o no válidos", str(contexto.exception))
        return contexto.exception

    def test_respuesta_que_no_es_diccionario(self) -> None:
        for respuesta in (None, [], "clima", [RESPUESTA_REAL]):
            with self.subTest(respuesta=respuesta):
                self.assertDatosMalos(respuesta)

    def test_secciones_ausentes_o_de_otro_tipo(self) -> None:
        for seccion in ("location", "current"):
            for valor in (QUITAR, None, [], "x"):
                with self.subTest(seccion=seccion, valor=valor):
                    datos = copy.deepcopy(RESPUESTA_REAL)
                    if valor is QUITAR:
                        del datos[seccion]
                    else:
                        datos[seccion] = valor
                    self.assertDatosMalos(datos)
        for valor in (QUITAR, None, "Nublado"):
            with self.subTest(condition=valor):
                self.assertDatosMalos(respuesta_con("current", condition=valor))

    def test_falta_un_dato(self) -> None:
        for llave in ("temp_c", "feelslike_c", "humidity", "last_updated"):
            with self.subTest(llave=llave):
                error = self.assertDatosMalos(
                    respuesta_con("current", **{llave: QUITAR})
                )
                self.assertIsInstance(error.__cause__, ValueError)
        for llave in ("text", "code"):
            with self.subTest(llave=llave):
                error = self.assertDatosMalos(
                    respuesta_con("condition", **{llave: QUITAR})
                )
                self.assertIsInstance(error.__cause__, ValueError)


class TestContenidoMalo(unittest.TestCase):
    def assertDatosMalos(self, respuesta: object) -> None:
        cliente, _ = crear_cliente(respuesta)
        with self.assertRaises(ServicioExternoError):
            cliente.obtener_clima("Los Ángeles")

    def test_temperatura_invalida(self) -> None:
        for valor in (32.5, "32.5", Decimal("NaN"), Decimal("999"), True):
            with self.subTest(valor=valor):
                self.assertDatosMalos(respuesta_con("current", temp_c=valor))

    def test_sensacion_termica_invalida(self) -> None:
        for valor in (34.1, "34.1", Decimal("NaN"), Decimal("-999"), False):
            with self.subTest(valor=valor):
                self.assertDatosMalos(respuesta_con("current", feelslike_c=valor))

    def test_humedad_invalida(self) -> None:
        for valor in (-1, 101, Decimal("38.5"), "38", True):
            with self.subTest(valor=valor):
                self.assertDatosMalos(respuesta_con("current", humidity=valor))

    def test_condicion_invalida(self) -> None:
        for texto in ("", "Nublado\x1b[2J", 1003):
            with self.subTest(texto=texto):
                self.assertDatosMalos(respuesta_con("condition", text=texto))

    def test_codigo_de_condicion_invalido(self) -> None:
        for codigo in ("1183", Decimal("1183"), True):
            with self.subTest(codigo=codigo):
                self.assertDatosMalos(respuesta_con("condition", code=codigo))

    def test_fecha_hora_invalida(self) -> None:
        malas = (
            "2026-12-03",  # sin hora
            "03-12-2026 18:15",
            "2026-02-31 18:15",
            "2026-12-03 18:15basura",
            20261203,
        )
        for texto in malas:
            with self.subTest(texto=texto):
                self.assertDatosMalos(respuesta_con("current", last_updated=texto))


class TestEntradas(unittest.TestCase):
    def test_comuna_invalida_es_error_de_programacion(self) -> None:
        # Llegan validadas desde la BD o el .env: si no, es un bug (ValueError)
        cliente, http = crear_cliente(RESPUESTA_REAL)
        for comuna in ("Santiago&key=otra", "", None):
            with self.subTest(comuna=comuna):
                with self.assertRaises(ValueError):
                    cliente.obtener_clima(comuna)  # type: ignore[arg-type]
        http.obtener_json.assert_not_called()

    def test_clave_vacia_o_que_no_es_texto_se_rechaza(self) -> None:
        http = mock.Mock(spec=ClienteHTTP)
        for clave in ("", "   ", None, 123):
            with self.subTest(clave=clave):
                with self.assertRaises(ValueError):
                    WeatherApiCliente(http, clave)  # type: ignore[arg-type]


class TestConClienteHTTPReal(unittest.TestCase):
    """De punta a punta: ClienteHTTP real (con conexión simulada) ->
    WeatherApiCliente -> Clima."""

    @staticmethod
    def sesion_que_responde(texto: str, codigo: int = 200) -> mock.Mock:
        simulada = mock.Mock(spec=requests.Response)
        simulada.status_code = codigo
        simulada.json.side_effect = lambda **opciones: json.loads(texto, **opciones)
        sesion = mock.Mock(spec=requests.Session)
        sesion.get.return_value = simulada
        return sesion

    def test_texto_json_hasta_clima_sin_pasar_por_float(self) -> None:
        texto = (
            '{"location": {"name": "Los Angeles", "country": "Chile"}, '
            '"current": {"last_updated": "2026-12-03 18:15", "temp_c": 32.5, '
            '"feelslike_c": 34.1, "humidity": 38, '
            '"condition": {"text": "Lluvia ligera", "code": 1183}}}'
        )
        sesion = self.sesion_que_responde(texto)
        clima = WeatherApiCliente(ClienteHTTP(sesion=sesion), CLAVE).obtener_clima(
            "Los Ángeles"
        )
        self.assertEqual(clima.temperatura_c, Decimal("32.5"))
        self.assertIsInstance(clima.temperatura_c, Decimal)
        self.assertIsInstance(clima.sensacion_termica_c, Decimal)
        self.assertEqual(clima.humedad, 38)
        self.assertTrue(clima.llueve)
        # La clave viaja en params (requests la codifica), no pegada en la URL
        _, opciones = sesion.get.call_args
        self.assertEqual(opciones["params"]["key"], CLAVE)

    def test_la_clave_no_aparece_en_los_mensajes_de_error(self) -> None:
        # requests pone la URL completa (con ?key=...) en sus errores
        url_con_clave = f"https://api.weatherapi.com/v1/current.json?key={CLAVE}"
        fallas = (
            requests.ConnectionError(f"Max retries exceeded with url: {url_con_clave}"),
            requests.Timeout(f"Read timed out. (url: {url_con_clave})"),
            requests.TooManyRedirects(f"Exceeded redirects: {url_con_clave}"),
        )
        for falla in fallas:
            with self.subTest(falla=type(falla).__name__):
                sesion = mock.Mock(spec=requests.Session)
                sesion.get.side_effect = falla
                http = ClienteHTTP(max_intentos=1, sesion=sesion)
                with self.assertRaises(ServicioExternoError) as contexto:
                    WeatherApiCliente(http, CLAVE).obtener_clima("Los Ángeles")
                self.assertNotIn(CLAVE, str(contexto.exception))

    def test_clave_rechazada_401(self) -> None:
        sesion = self.sesion_que_responde('{"error": {"code": 2006}}', codigo=401)
        cliente = WeatherApiCliente(ClienteHTTP(sesion=sesion), CLAVE)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_clima("Los Ángeles")
        self.assertIn("código 401", str(contexto.exception))
        self.assertNotIn(CLAVE, str(contexto.exception))
        sesion.get.assert_called_once()  # 401 es permanente: no reintenta


if __name__ == "__main__":
    unittest.main()
