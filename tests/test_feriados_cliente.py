"""
Pruebas de FeriadosCliente (deserialización JSON -> Feriado) SIN internet.

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest tests.test_feriados_cliente -v
"""

import copy
import json
import unittest
from datetime import date
from typing import Any, Dict, List
from unittest import mock

import requests

from clientes import ClienteHTTP, FeriadosCliente
from exceptions import ServicioExternoError

# Misma forma que https://api.boostr.cl/holidays/2026.json (06-12-2026),
# recortada a 4 feriados y A PROPÓSITO desordenada
RESPUESTA_REAL: Dict[str, Any] = {
    "status": "success",
    "data": [
        {
            "date": "2026-12-25",
            "title": "Navidad",
            "type": "Civil",
            "inalienable": True,
            "extra": "Civil e Irrenunciable",
        },
        {
            "date": "2026-01-01",
            "title": "Año Nuevo",
            "type": "Civil",
            "inalienable": True,
            "extra": "Civil e Irrenunciable",
        },
        {
            "date": "2026-05-21",
            "title": "Día de las Glorias Navales",
            "type": "Civil",
            "inalienable": False,
            "extra": "Civil",
        },
        {
            "date": "2026-12-08",
            "title": "Inmaculada Concepción",
            "type": "Civil",
            "inalienable": False,
            "extra": "Civil",
        },
    ],
}

QUITAR = object()  # marca para feriado_con: "borrar esta llave"


def crear_cliente(respuesta: object) -> "tuple[FeriadosCliente, mock.Mock]":
    """FeriadosCliente con un ClienteHTTP simulado que devuelve 'respuesta'
    (o la lanza, si es un error)."""
    http = mock.Mock(spec=ClienteHTTP)
    if isinstance(respuesta, Exception):
        http.obtener_json.side_effect = respuesta
    else:
        http.obtener_json.return_value = respuesta
    return FeriadosCliente(http), http


def feriado_con(**cambios: object) -> Dict[str, Any]:
    """Copia de la respuesta real con el PRIMER feriado cambiado. Un cambio
    con valor QUITAR borra la llave."""
    datos = copy.deepcopy(RESPUESTA_REAL)
    for llave, valor in cambios.items():
        if valor is QUITAR:
            del datos["data"][0][llave]
        else:
            datos["data"][0][llave] = valor
    return datos


def con_data(data: object) -> Dict[str, Any]:
    """Respuesta "success" con la lista 'data' que se quiera probar."""
    return {"status": "success", "data": data}


def solo_anio_nuevo(anio: int) -> Dict[str, Any]:
    """Respuesta con un único feriado: el 1 de enero de 'anio'."""
    return con_data(
        [{"date": f"{anio}-01-01", "title": "Año Nuevo", "inalienable": True}]
    )


class TestFeriadosCorrectos(unittest.TestCase):
    def test_convierte_la_respuesta_real_en_feriados(self) -> None:
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        feriados = cliente.obtener_feriados(2026)
        self.assertEqual(len(feriados), 4)
        navidad = feriados[-1]
        self.assertEqual(navidad.fecha, date(2026, 12, 25))
        self.assertEqual(navidad.nombre, "Navidad")
        self.assertIs(navidad.irrenunciable, True)

    def test_los_devuelve_ordenados_por_fecha(self) -> None:
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        fechas = [feriado.fecha for feriado in cliente.obtener_feriados(2026)]
        self.assertEqual(fechas, sorted(fechas))
        self.assertEqual(fechas[0], date(2026, 1, 1))

    def test_respeta_irrenunciable_falso(self) -> None:
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        glorias = cliente.obtener_feriados(2026)[1]
        self.assertEqual(glorias.nombre, "Día de las Glorias Navales")
        self.assertIs(glorias.irrenunciable, False)

    def test_pide_el_anio_en_la_ruta(self) -> None:
        cliente, http = crear_cliente(solo_anio_nuevo(2027))
        cliente.obtener_feriados(2027)
        http.obtener_json.assert_called_once_with(
            "https://api.boostr.cl/holidays/2027.json"
        )

    def test_ignora_las_llaves_que_no_necesita(self) -> None:
        # "type", "extra" y cualquier llave nueva no se leen
        cliente, _ = crear_cliente(feriado_con(admin=True, nombre="Otro"))
        self.assertEqual(cliente.obtener_feriados(2026)[-1].nombre, "Navidad")


class TestAnioPedido(unittest.TestCase):
    def test_anio_fuera_de_rango_o_que_no_es_entero_no_sale_a_internet(
        self,
    ) -> None:
        # Todo esto iría dentro de la URL: "abc" la API lo cambia por 2026
        for anio in (1999, 2101, -1, "2026", "abc", "2026/../x", 2026.0, True, None):
            with self.subTest(anio=anio):
                cliente, http = crear_cliente(RESPUESTA_REAL)
                with self.assertRaises(ValueError):
                    cliente.obtener_feriados(anio)  # type: ignore[arg-type]
                http.obtener_json.assert_not_called()

    def test_bordes_del_rango_se_aceptan(self) -> None:
        for anio in (2000, 2100):
            with self.subTest(anio=anio):
                cliente, _ = crear_cliente(solo_anio_nuevo(anio))
                self.assertEqual(len(cliente.obtener_feriados(anio)), 1)

    def test_feriado_de_otro_anio_se_rechaza(self) -> None:
        # La API ignora un año que no entiende y responde el actual
        cliente, _ = crear_cliente(RESPUESTA_REAL)
        with self.assertRaises(ServicioExternoError):
            cliente.obtener_feriados(2027)

    def test_uno_solo_de_otro_anio_tambien_se_rechaza(self) -> None:
        cliente, _ = crear_cliente(feriado_con(date="2027-12-25"))
        with self.assertRaises(ServicioExternoError):
            cliente.obtener_feriados(2026)

    def test_lista_vacia_significa_que_no_conoce_el_anio(self) -> None:
        # Así responde la API para 1990 o 2030: "success" sin feriados
        cliente, _ = crear_cliente(con_data([]))
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_feriados(2030)
        self.assertIn("aún no tiene los del año 2030", str(contexto.exception))


class TestEstructuraMala(unittest.TestCase):
    def assertDatosMalos(self, respuesta: object) -> ServicioExternoError:
        cliente, _ = crear_cliente(respuesta)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_feriados(2026)
        self.assertIn("datos incompletos o no válidos", str(contexto.exception))
        return contexto.exception

    def test_respuesta_que_no_es_diccionario(self) -> None:
        for respuesta in (None, [], "Navidad", RESPUESTA_REAL["data"]):
            with self.subTest(respuesta=respuesta):
                self.assertDatosMalos(respuesta)

    def test_status_distinto_de_success(self) -> None:
        for status in ("error", "SUCCESS", None, True, QUITAR):
            with self.subTest(status=status):
                datos = copy.deepcopy(RESPUESTA_REAL)
                if status is QUITAR:
                    del datos["status"]
                else:
                    datos["status"] = status
                self.assertDatosMalos(datos)

    def test_data_ausente_o_de_otro_tipo(self) -> None:
        for data in (None, {}, "2026-12-25", {"0": RESPUESTA_REAL["data"][0]}):
            with self.subTest(data=data):
                self.assertDatosMalos(con_data(data))
        sin_data = {"status": "success"}
        self.assertDatosMalos(sin_data)

    def test_elemento_que_no_es_diccionario(self) -> None:
        for elemento in (None, "Navidad", ["2026-12-25", "Navidad"], 25):
            with self.subTest(elemento=elemento):
                datos: List[Any] = copy.deepcopy(RESPUESTA_REAL["data"])
                datos.append(elemento)
                self.assertDatosMalos(con_data(datos))

    def test_falta_una_llave(self) -> None:
        for llave in ("date", "title", "inalienable"):
            with self.subTest(llave=llave):
                error = self.assertDatosMalos(feriado_con(**{llave: QUITAR}))
                self.assertIsInstance(error.__cause__, ValueError)


class TestContenidoMalo(unittest.TestCase):
    def assertDatosMalos(self, **cambios: object) -> None:
        cliente, _ = crear_cliente(feriado_con(**cambios))
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_feriados(2026)
        # El error original queda guardado para quien investigue (from)
        self.assertIsInstance(contexto.exception.__cause__, ValueError)

    def test_fecha_con_otro_formato_o_imposible(self) -> None:
        for fecha in (
            "2026-02-31",  # no existe
            "25-12-2026",  # al revés
            "20261225",  # fromisoformat solo lo aceptaría
            "2026-W52-5",  # idem (semana ISO)
            "2026-12-25T00:00:00",
            " 2026-12-25",
            "2026-12-25basura",
            "２０２６-１２-２５",  # dígitos de ancho completo
            20261225,
            None,
        ):
            with self.subTest(fecha=fecha):
                self.assertDatosMalos(date=fecha)

    def test_nombre_invalido(self) -> None:
        for nombre in ("", "12345", "Navidad\x1b[2J", "a" * 101, None, 7):
            with self.subTest(nombre=nombre):
                self.assertDatosMalos(title=nombre)

    def test_irrenunciable_que_no_es_booleano(self) -> None:
        for valor in ("true", 1, 0, "Civil e Irrenunciable", None):
            with self.subTest(valor=valor):
                self.assertDatosMalos(inalienable=valor)


class TestFallasDeRed(unittest.TestCase):
    def test_el_error_de_red_sube_tal_cual(self) -> None:
        error = ServicioExternoError("No hay conexión con el servicio externo.")
        cliente, _ = crear_cliente(error)
        with self.assertRaises(ServicioExternoError) as contexto:
            cliente.obtener_feriados(2026)
        self.assertIs(contexto.exception, error)


class TestConClienteHTTPReal(unittest.TestCase):
    """De punta a punta: TEXTO JSON (como llega por internet) -> ClienteHTTP
    real (con conexión simulada) -> FeriadosCliente -> Feriado."""

    def test_texto_json_hasta_feriados(self) -> None:
        texto = json.dumps(RESPUESTA_REAL)  # true/false y tildes como en la API
        simulada = mock.Mock(spec=requests.Response)
        simulada.status_code = 200
        simulada.json.side_effect = lambda **opciones: json.loads(texto, **opciones)
        sesion = mock.Mock(spec=requests.Session)
        sesion.get.return_value = simulada

        cliente = FeriadosCliente(ClienteHTTP(sesion=sesion))
        feriados = cliente.obtener_feriados(2026)
        self.assertEqual(
            [feriado.nombre for feriado in feriados],
            [
                "Año Nuevo",
                "Día de las Glorias Navales",
                "Inmaculada Concepción",
                "Navidad",
            ],
        )
        self.assertIn("holidays/2026.json", sesion.get.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
