"""
Pruebas de ClienteHTTP SIN internet: la conexión se reemplaza por una
simulada (Mock) que devuelve las respuestas o los errores que cada test
necesita, y las pausas se anotan en una lista en vez de esperar de verdad.

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_cliente_http -v
"""

import itertools
import unittest
from decimal import Decimal
from unittest import mock

import requests

from clientes import ClienteHTTP
from exceptions import (
    DatosExternosInvalidosError,
    ErrorDeRed,
    ErrorHTTP,
    ServicioExternoError,
    VetCareError,
)

# Un sitio de la lista blanca (la conexión es simulada: no se visita)
URL = "https://mindicador.cl/datos"


def respuesta(
    codigo: int, texto: str = '{"valor": 1034.97}', url_final: str = URL
) -> mock.Mock:
    """Una respuesta simulada con su código, su texto JSON (entregado en
    bytes por iter_content, como requests con stream=True) y la dirección
    final después de redirigir. La usan también los tests de los clientes."""
    simulada = mock.Mock(spec=requests.Response)
    simulada.status_code = codigo
    simulada.url = url_final
    simulada.history = []  # sin redirecciones intermedias
    contenido = texto.encode("utf-8")
    # Partes de 8 bytes: así se prueba que el texto se junta bien
    simulada.iter_content.side_effect = lambda chunk_size=1: (
        contenido[inicio : inicio + 8] for inicio in range(0, len(contenido), 8)
    )
    return simulada


def crear_cliente(
    *resultados: object, **opciones: int
) -> tuple[ClienteHTTP, mock.Mock, list[float]]:
    """Cliente con una conexión simulada: cada llamada a get() entrega el
    siguiente de 'resultados' (una respuesta, o un error que se lanza).
    Devuelve también la conexión (para contar llamadas) y las pausas."""
    sesion = mock.Mock(spec=requests.Session)
    sesion.get.side_effect = list(resultados)
    pausas: list[float] = []
    cliente = ClienteHTTP(sesion=sesion, esperar=pausas.append, **opciones)
    return cliente, sesion, pausas


class TestRespuestaCorrecta(unittest.TestCase):
    def test_devuelve_el_json_convertido(self) -> None:
        cliente, sesion, pausas = crear_cliente(respuesta(200))
        self.assertEqual(cliente.obtener_json(URL), {"valor": Decimal("1034.97")})
        self.assertEqual(sesion.get.call_count, 1)
        self.assertEqual(pausas, [])

    def test_los_decimales_llegan_como_decimal_exacto(self) -> None:
        cliente, _, _ = crear_cliente(respuesta(200, '{"valor": 0.1}'))
        valor = cliente.obtener_json(URL)["valor"]
        self.assertIsInstance(valor, Decimal)
        self.assertEqual(valor, Decimal("0.1"))

    def test_envia_parametros_aparte_y_siempre_con_timeout(self) -> None:
        cliente, sesion, _ = crear_cliente(respuesta(200), timeout_segundos=7)
        cliente.obtener_json(URL, {"q": "San Pedro & Ñuñoa"})
        sesion.get.assert_called_once_with(
            URL, params={"q": "San Pedro & Ñuñoa"}, timeout=7, stream=True
        )

    def test_cualquier_codigo_2xx_es_exito(self) -> None:
        cliente, _, _ = crear_cliente(respuesta(201))
        self.assertEqual(cliente.obtener_json(URL), {"valor": Decimal("1034.97")})


class TestReintentos(unittest.TestCase):
    def test_falla_pasajera_y_luego_responde(self) -> None:
        fallas = {
            "timeout": requests.Timeout(),
            "sin conexión": requests.ConnectionError(),
            "error 503": respuesta(503),
            "error 429": respuesta(429),
        }
        for nombre, falla in fallas.items():
            with self.subTest(falla=nombre):
                cliente, sesion, pausas = crear_cliente(falla, respuesta(200))
                self.assertEqual(
                    cliente.obtener_json(URL), {"valor": Decimal("1034.97")}
                )
                self.assertEqual(sesion.get.call_count, 2)
                self.assertEqual(pausas, [1])

    def test_siempre_timeout_se_rinde_tras_el_maximo(self) -> None:
        error = requests.Timeout()
        cliente, sesion, pausas = crear_cliente(error, error, error)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertEqual(sesion.get.call_count, 3)
        # Pausa ANTES de cada reintento, no después del último
        self.assertEqual(pausas, [1, 2])
        self.assertIn("no respondió a tiempo", str(contexto.exception))
        self.assertIn("3 veces", str(contexto.exception))

    def test_siempre_sin_conexion(self) -> None:
        error = requests.ConnectionError()
        cliente, _, _ = crear_cliente(error, error, error)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertIn("No hay conexión", str(contexto.exception))

    def test_timeout_al_conectar_se_informa_como_demora(self) -> None:
        # ConnectTimeout es Timeout Y ConnectionError: debe ganar "a tiempo"
        error = requests.ConnectTimeout()
        cliente, _, _ = crear_cliente(error, error, error)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertIn("no respondió a tiempo", str(contexto.exception))

    def test_siempre_error_del_servidor(self) -> None:
        cliente, sesion, _ = crear_cliente(
            respuesta(500), respuesta(502), respuesta(500)
        )
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertEqual(sesion.get.call_count, 3)
        self.assertIn("código 500", str(contexto.exception))

    def test_pausa_crece_al_doble(self) -> None:
        error = requests.Timeout()
        cliente, _, pausas = crear_cliente(
            error, error, error, error, max_intentos=4, pausa_segundos=2
        )
        with self.assertRaises(ServicioExternoError):
            cliente.obtener_json(URL)
        self.assertEqual(pausas, [2, 4, 8])

    def test_con_un_solo_intento_no_reintenta(self) -> None:
        cliente, sesion, pausas = crear_cliente(requests.Timeout(), max_intentos=1)
        with self.assertRaises(ServicioExternoError):
            cliente.obtener_json(URL)
        self.assertEqual(sesion.get.call_count, 1)
        self.assertEqual(pausas, [])


class TestErroresPermanentes(unittest.TestCase):
    def test_errores_4xx_no_se_reintentan(self) -> None:
        for codigo in (400, 401, 403, 404):
            with self.subTest(codigo=codigo):
                cliente, sesion, pausas = crear_cliente(respuesta(codigo))
                with self.assertRaises(ServicioExternoError) as contexto:
                    cliente.obtener_json(URL)
                self.assertEqual(sesion.get.call_count, 1)
                self.assertEqual(pausas, [])
                self.assertIn(f"código {codigo}", str(contexto.exception))

    def test_otra_falla_de_requests_no_se_reintenta(self) -> None:
        error = requests.TooManyRedirects()
        cliente, sesion, _ = crear_cliente(error)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertEqual(sesion.get.call_count, 1)
        self.assertIn("No se pudo consultar", str(contexto.exception))

    def test_json_ilegible_es_error_sin_reintentar(self) -> None:
        cliente, sesion, _ = crear_cliente(respuesta(200, "<html>caido</html>"))
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertEqual(sesion.get.call_count, 1)
        self.assertIsInstance(contexto.exception.__cause__, ValueError)

    def test_nan_e_infinito_se_rechazan(self) -> None:
        for constante in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constante=constante):
                cliente, _, _ = crear_cliente(
                    respuesta(200, f'{{"valor": {constante}}}')
                )
                with self.assertRaises(ServicioExternoError) as contexto:
                    cliente.obtener_json(URL)
                self.assertIn("no se pueden leer", str(contexto.exception))

    def test_texto_con_tildes_llega_bien(self) -> None:
        # Las partes de bytes cortan la "ó" (2 bytes) por la mitad
        texto = '{"nombre": "Dólar observado ñandú"}'
        cliente, _, _ = crear_cliente(respuesta(200, texto))
        self.assertEqual(cliente.obtener_json(URL)["nombre"], "Dólar observado ñandú")

    def test_el_error_es_de_vetcare(self) -> None:
        # Así las pantallas lo atrapan con el mismo except VetCareError
        self.assertTrue(issubclass(ServicioExternoError, VetCareError))


class TestTipoDeError(unittest.TestCase):
    """Cada causa tiene su propia excepción, todas hijas de la misma."""

    def fallar(self, *resultados: object) -> ServicioExternoError:
        """Pide con esas fallas y devuelve el error que salió."""
        cliente, _, _ = crear_cliente(*resultados, max_intentos=len(resultados))
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        return contexto.exception

    def test_cada_falla_lanza_su_tipo_exacto(self) -> None:
        cortada = respuesta(200)
        cortada.iter_content.side_effect = requests.ConnectionError()
        enorme = respuesta(200, " " * (ClienteHTTP.TAMANO_MAXIMO_RESPUESTA + 1))
        casos = {
            "timeout": (requests.Timeout(), ErrorDeRed),
            "sin conexión": (requests.ConnectionError(), ErrorDeRed),
            "cortada a mitad": (cortada, ErrorDeRed),
            "404": (respuesta(404), ErrorHTTP),
            "503": (respuesta(503), ErrorHTTP),
            "json ilegible": (respuesta(200, "<html>"), DatosExternosInvalidosError),
            "enorme": (enorme, DatosExternosInvalidosError),
            "otra falla": (requests.TooManyRedirects(), ServicioExternoError),
            "redirige a http": (
                respuesta(200, url_final="http://mindicador.cl"),
                ServicioExternoError,
            ),
        }
        for nombre, (falla, esperado) in casos.items():
            with self.subTest(falla=nombre):
                # type(): el tipo EXACTO (assertRaises acepta también hijas)
                self.assertIs(type(self.fallar(falla)), esperado)

    def test_error_http_guarda_el_codigo(self) -> None:
        for codigo in (401, 404, 429, 503):  # permanentes y pasajeros
            with self.subTest(codigo=codigo):
                error = self.fallar(respuesta(codigo))
                assert isinstance(error, ErrorHTTP)
                self.assertEqual(error.codigo, codigo)
                self.assertIn(f"código {codigo}", str(error))

    def test_se_informa_la_ultima_falla(self) -> None:
        error = self.fallar(requests.Timeout(), respuesta(503))
        self.assertIs(type(error), ErrorHTTP)
        error = self.fallar(respuesta(503), requests.Timeout())
        self.assertIs(type(error), ErrorDeRed)


class TestHallazgosAuditoria(unittest.TestCase):
    """Correcciones de audit/informe_auditoria_ia.md (#3, #4 y #7)."""

    def test_h04_redireccion_a_http_se_rechaza(self) -> None:
        simulada = respuesta(200, url_final="http://mindicador.cl/datos")
        cliente, sesion, _ = crear_cliente(simulada)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertIn("no segura", str(contexto.exception))
        simulada.iter_content.assert_not_called()  # ni siquiera se lee
        self.assertEqual(sesion.get.call_count, 1)  # no se reintenta

    def test_redireccion_a_un_sitio_fuera_de_la_lista_se_rechaza(self) -> None:
        # Los 2 últimos parecen mindicador.cl, pero el sitio es malo.com
        for url_final in (
            "https://malo.com/datos",
            "https://mindicador.cl.malo.com/datos",
            "https://mindicador.cl@malo.com/datos",
        ):
            with self.subTest(url_final=url_final):
                simulada = respuesta(200, url_final=url_final)
                cliente, sesion, _ = crear_cliente(simulada)
                with self.assertRaises(ServicioExternoError) as contexto:
                    cliente.obtener_json(URL)
                self.assertIn("sitio no permitido", str(contexto.exception))
                simulada.iter_content.assert_not_called()
                self.assertEqual(sesion.get.call_count, 1)

    def test_se_revisa_cada_paso_de_la_redireccion(self) -> None:
        # Pasa por un sitio malo y vuelve: la dirección final parece buena
        for paso in ("https://malo.com/x", "http://mindicador.cl/x"):
            with self.subTest(paso=paso):
                simulada = respuesta(200)
                simulada.history = [respuesta(302, url_final=paso)]
                cliente, _, _ = crear_cliente(simulada)
                with self.assertRaises(ServicioExternoError):
                    cliente.obtener_json(URL)

    def test_h04_redireccion_dentro_de_la_lista_se_acepta(self) -> None:
        simulada = respuesta(200, url_final="https://MINDICADOR.cl/nuevo/datos")
        cliente, _, _ = crear_cliente(simulada)
        self.assertEqual(cliente.obtener_json(URL), {"valor": Decimal("1034.97")})

    def test_h03_respuesta_demasiado_grande_se_corta(self) -> None:
        tope = ClienteHTTP.TAMANO_MAXIMO_RESPUESTA
        simulada = mock.Mock(spec=requests.Response)
        simulada.status_code = 200
        simulada.url = URL
        simulada.history = []
        # Algo más de 1 MB en partes de 8 KB (sin tope llegaría a leerlo todo)
        partes = tope // 8192 + 10
        simulada.iter_content.return_value = itertools.repeat(b" " * 8192, partes)
        cliente, _, _ = crear_cliente(simulada)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertIn("demasiado grandes", str(contexto.exception))
        self.assertGreater(tope, 100_000)  # holgado para las APIs reales (~2 KB)

    def test_h03_justo_en_el_tope_se_acepta(self) -> None:
        relleno = " " * (ClienteHTTP.TAMANO_MAXIMO_RESPUESTA - len('{"a": 1}'))
        cliente, _, _ = crear_cliente(respuesta(200, '{"a": 1}' + relleno))
        self.assertEqual(cliente.obtener_json(URL), {"a": 1})

    def test_h07_respuesta_que_llega_de_a_poco_se_corta(self) -> None:
        # Reloj falso: cada lectura "tarda" 3 s (justo el timeout por
        # lectura, que requests no reclama). Sin plazo leería todo
        tiempos = itertools.count(start=1000, step=3)
        simulada = respuesta(200, '{"valor": "' + "x" * 200 + '"}')
        sesion = mock.Mock(spec=requests.Session)
        sesion.get.side_effect = [simulada]
        cliente = ClienteHTTP(
            sesion=sesion, esperar=lambda _: None, reloj=lambda: next(tiempos)
        )
        with self.assertRaises(ErrorDeRed) as contexto:
            cliente.obtener_json(URL)
        self.assertIn("tardó demasiado", str(contexto.exception))
        self.assertEqual(sesion.get.call_count, 1)  # no se reintenta
        simulada.close.assert_called_once_with()

    def test_h07_el_plazo_es_tres_veces_el_timeout(self) -> None:
        for timeout, plazo in ((3, 9), (20, 60)):
            with self.subTest(timeout=timeout):
                # Justo en el plazo se acepta; un segundo más, se corta
                self.assertEqual(
                    self._leer_tardando(plazo, timeout), {"valor": Decimal("1034.97")}
                )
                with self.assertRaises(ServicioExternoError) as contexto:
                    self._leer_tardando(plazo + 1, timeout)
                self.assertIn("tardó demasiado", str(contexto.exception))

    def _leer_tardando(self, segundos: int, timeout: int) -> object:
        """Pide con un reloj falso donde la lectura tarda 'segundos'."""
        # El reloj no parte en 0 (monotonic tampoco)
        tiempos = itertools.chain([1000], itertools.repeat(1000 + segundos))
        sesion = mock.Mock(spec=requests.Session)
        sesion.get.side_effect = [respuesta(200)]
        cliente = ClienteHTTP(
            timeout_segundos=timeout, sesion=sesion, reloj=lambda: next(tiempos)
        )
        return cliente.obtener_json(URL)

    def test_conexion_cortada_a_mitad_de_la_respuesta(self) -> None:
        simulada = respuesta(200)
        falla = requests.exceptions.ChunkedEncodingError("cortado")
        simulada.iter_content.side_effect = falla
        cliente, _, _ = crear_cliente(simulada)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_json(URL)
        self.assertIn("Se cortó la conexión", str(contexto.exception))

    def test_la_clave_no_queda_guardada_en_el_error(self) -> None:
        # requests pone la URL con ?key=... en sus errores: el nuestro no
        # debe conservarlos en __cause__ ni en __context__
        texto = f"Falla en {URL}?key=CLAVE_FALSA"
        cortada = respuesta(200)
        cortada.iter_content.side_effect = requests.ConnectionError(texto)
        casos = {
            "timeout": requests.Timeout(texto),
            "sin conexión": requests.ConnectionError(texto),
            "otra falla": requests.TooManyRedirects(texto),
            "cortada a mitad": cortada,
        }
        for nombre, falla in casos.items():
            with self.subTest(falla=nombre):
                cliente, _, _ = crear_cliente(falla, max_intentos=1)
                with self.assertRaises(ServicioExternoError) as contexto:
                    cliente.obtener_json(URL, {"key": "CLAVE_FALSA"})
                error = contexto.exception
                self.assertNotIn("CLAVE_FALSA", str(error))
                self.assertIsNone(error.__cause__)
                self.assertIsNone(error.__context__)

    def test_la_conexion_se_cierra_siempre(self) -> None:
        casos = {
            "éxito": respuesta(200),
            "error 404": respuesta(404),
            "error 503": respuesta(503),
            "json ilegible": respuesta(200, "<html>"),
            "redirige a http": respuesta(200, url_final="http://x.cl"),
        }
        for nombre, simulada in casos.items():
            with self.subTest(caso=nombre):
                cliente, _, _ = crear_cliente(simulada, max_intentos=1)
                try:
                    cliente.obtener_json(URL)
                except ServicioExternoError:
                    pass  # aquí solo importa que se cerró
                simulada.close.assert_called_once_with()


class TestConfiguracion(unittest.TestCase):
    def test_solo_acepta_https(self) -> None:
        for url in ("http://mindicador.cl", "ftp://mindicador.cl", "mindicador.cl"):
            with self.subTest(url=url):
                cliente, sesion, _ = crear_cliente(respuesta(200))
                with self.assertRaises(ValueError):
                    cliente.obtener_json(url)
                sesion.get.assert_not_called()

    def test_solo_acepta_sitios_de_la_lista(self) -> None:
        for url in ("https://malo.com", "https://mindicador.cl.malo.com"):
            with self.subTest(url=url):
                cliente, sesion, _ = crear_cliente(respuesta(200))
                with self.assertRaises(ValueError):
                    cliente.obtener_json(url)
                sesion.get.assert_not_called()  # ni siquiera se visita

    def test_numeros_de_configuracion_invalidos(self) -> None:
        for campo in ("timeout_segundos", "max_intentos", "pausa_segundos"):
            for valor in (0, -1, 1.5, True):
                with self.subTest(campo=campo, valor=valor):
                    with self.assertRaises(ValueError):
                        ClienteHTTP(**{campo: valor})  # type: ignore[arg-type]

    def test_with_cierra_la_sesion_al_salir(self) -> None:
        cliente, sesion, _ = crear_cliente(respuesta(200))
        with cliente as abierto:
            self.assertIs(abierto, cliente)
            abierto.obtener_json(URL)
            sesion.close.assert_not_called()  # abierta mientras se usa
        sesion.close.assert_called_once_with()

    def test_with_cierra_la_sesion_y_no_oculta_el_error(self) -> None:
        for error in (RuntimeError(), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                cliente, sesion, _ = crear_cliente()
                with self.assertRaises(type(error)):
                    with cliente:
                        raise error
                sesion.close.assert_called_once_with()

    def test_sin_sesion_crea_una_real(self) -> None:
        # El programa no le pasa sesión: debe poder crearse igual
        with ClienteHTTP():
            pass


if __name__ == "__main__":
    unittest.main()
