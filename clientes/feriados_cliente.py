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

from clientes.cliente_http import ClienteHTTP
from exceptions import DatosExternosInvalidosError, ServicioExternoError
from models import Feriado
from utils.mensajes import DATOS_MALOS_DE_SERVICIO
from utils.validaciones import convertir_fecha_iso


class FeriadosCliente:
    """Traductor de la API de feriados: JSON -> lista de Feriado."""

    # El año va en la RUTA (el parámetro ?year= la API lo ignora, probado)
    URL_FERIADOS = "https://api.boostr.cl/holidays/{anio}.json"
    # El año es lo único variable de la URL: solo un entero en este rango
    ANIO_MINIMO = 2000
    ANIO_MAXIMO = 2100
    _MENSAJE_DATOS_MALOS = DATOS_MALOS_DE_SERVICIO.format(servicio="de feriados")

    def __init__(self, cliente_http: ClienteHTTP) -> None:
        """Recibe el ClienteHTTP (inyectado: los tests pasan uno simulado)."""
        self.__http = cliente_http

    def obtener_feriados(self, anio: int) -> list[Feriado]:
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
    def _convertir_a_feriados(cls, datos: object, anio: int) -> list[Feriado]:
        """JSON ya leído -> feriados del año, o ServicioExternoError."""
        # --- 1. ESTRUCTURA ---
        if not isinstance(datos, dict) or datos.get("status") != "success":
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        lista = datos.get("data")
        if not isinstance(lista, list):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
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
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        return sorted(feriados, key=lambda feriado: feriado.fecha)

    @classmethod
    def _convertir_uno(cls, elemento: object) -> Feriado:
        """Un elemento de "data" -> Feriado, o ServicioExternoError."""
        if not isinstance(elemento, dict):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        try:
            return Feriado(
                fecha=convertir_fecha_iso(elemento.get("date")),  # <- "date"
                nombre=elemento.get("title"),  # nuestro nombre <- "title"
                irrenunciable=elemento.get("inalienable"),  # <- "inalienable"
            )
        except ValueError as error:
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS) from error
