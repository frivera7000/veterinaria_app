"""
FeriadosCliente: trae los feriados de Chile de un año desde api.boostr.cl
(API pública, sin clave) y los DESERIALIZA (JSON -> lista de Feriado). Es la
única pieza que conoce las llaves del JSON.

Revisa en 3 capas, como MindicadorCliente:
1. ESTRUCTURA: {"status": "success", "data": [{...}, ...]}.
2. MAPEO: llave por llave, solo los 3 datos que se usan (nunca Feriado(**x)).
3. CONTENIDO: lo valida el modelo Feriado.

Mañas de la API (probadas el 06-12-2026):
- Un año que no conoce (1990, 2030) responde "success" con la lista VACÍA:
  eso NO significa "sin feriados", significa "no sé".
- Un año inválido ("abc") devuelve los del año actual SIN avisar: por eso se
  revisa que cada feriado sea del año pedido.
"""

import re
from datetime import date
from typing import List

from clientes.cliente_http import ClienteHTTP
from exceptions import ServicioExternoError
from models import Feriado


class FeriadosCliente:
    """Traductor de la API de feriados: JSON -> lista de Feriado."""

    # El año va en la RUTA (el parámetro ?year= la API lo ignora, probado)
    URL_FERIADOS = "https://api.boostr.cl/holidays/{anio}.json"
    # El año es lo único variable de la URL: solo un entero en este rango
    ANIO_MINIMO = 2000
    ANIO_MAXIMO = 2100
    # Formato exacto de la API; fromisoformat solo también acepta
    # "20261225" o "2026-W52-5" (probado)
    _FORMATO_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
    _MENSAJE_DATOS_MALOS = (
        "El servicio de feriados respondió con datos incompletos o no válidos."
    )

    def __init__(self, cliente_http: ClienteHTTP) -> None:
        """Recibe el ClienteHTTP (inyectado: los tests pasan uno simulado)."""
        self.__http = cliente_http

    def obtener_feriados(self, anio: int) -> List[Feriado]:
        """Feriados del año, ordenados por fecha; si la API falla o miente,
        ServicioExternoError."""
        url = self.URL_FERIADOS.format(anio=self._validar_anio(anio))
        datos = self.__http.obtener_json(url)
        return self._convertir_a_feriados(datos, anio)

    @classmethod
    def _validar_anio(cls, anio: object) -> int:
        """Solo un entero entre 2000 y 2100 (nada de texto en la URL)."""
        # bool es un int en Python: True sería el año 1
        if isinstance(anio, bool) or not isinstance(anio, int):
            raise ValueError("El año de los feriados debe ser un número entero.")
        if not cls.ANIO_MINIMO <= anio <= cls.ANIO_MAXIMO:
            raise ValueError(
                f"El año de los feriados debe estar entre {cls.ANIO_MINIMO} "
                f"y {cls.ANIO_MAXIMO}."
            )
        return anio

    @classmethod
    def _convertir_a_feriados(cls, datos: object, anio: int) -> List[Feriado]:
        """JSON ya leído -> feriados del año, o ServicioExternoError."""
        # --- 1. ESTRUCTURA ---
        if not isinstance(datos, dict) or datos.get("status") != "success":
            raise ServicioExternoError(cls._MENSAJE_DATOS_MALOS)
        lista = datos.get("data")
        if not isinstance(lista, list):
            raise ServicioExternoError(cls._MENSAJE_DATOS_MALOS)
        # Vacía = la API no conoce ese año (todo año en Chile tiene feriados)
        if not lista:
            raise ServicioExternoError(
                f"El servicio de feriados aún no tiene los del año {anio}."
            )

        # --- 2. MAPEO + 3. CONTENIDO ---
        # Si UNO viene malo se rechaza todo: un calendario a medias engaña
        feriados = [cls._convertir_uno(elemento) for elemento in lista]

        # Otro año = la API respondió otra cosa de lo que se pidió
        if any(feriado.fecha.year != anio for feriado in feriados):
            raise ServicioExternoError(cls._MENSAJE_DATOS_MALOS)
        return sorted(feriados, key=lambda feriado: feriado.fecha)

    @classmethod
    def _convertir_uno(cls, elemento: object) -> Feriado:
        """Un elemento de "data" -> Feriado, o ServicioExternoError."""
        if not isinstance(elemento, dict):
            raise ServicioExternoError(cls._MENSAJE_DATOS_MALOS)
        try:
            return Feriado(
                fecha=cls._texto_a_fecha(elemento.get("date")),  # <- "date"
                nombre=elemento.get("title"),  # nuestro nombre <- "title"
                irrenunciable=elemento.get("inalienable"),  # <- "inalienable"
            )
        except ValueError as error:
            raise ServicioExternoError(cls._MENSAJE_DATOS_MALOS) from error

    @classmethod
    def _texto_a_fecha(cls, texto: object) -> date:
        """"2026-12-25" -> date(2026, 12, 25). Rechaza el 31-02 y la basura."""
        if not isinstance(texto, str) or not cls._FORMATO_FECHA.fullmatch(texto):
            raise ValueError("La fecha del feriado debe venir como AAAA-MM-DD.")
        return date.fromisoformat(texto)  # el 31-02 da ValueError
