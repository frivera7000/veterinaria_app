"""
WeatherApiCliente: trae el clima actual de una comuna desde WeatherAPI.com
(con clave) y lo DESERIALIZA (JSON -> Clima). Es la única pieza que conoce las
llaves del JSON y las mañas de esta API.

Mañas probadas con la API real (03-12):
- No entiende tildes ni ñ: "Ñuñoa, Chile" daba Colombia -> se envía "Nunoa".
- Si no encuentra el lugar, NO da error: devuelve otro parecido ("Hualpen,
  Chile" daba Honduras; "Los Ángeles" a secas, Ecuador). Por eso se revisa que
  la respuesta sea de Chile Y que el nombre coincida con la comuna pedida.

Revisa en 3 capas, como MindicadorCliente: ESTRUCTURA -> LUGAR + MAPEO a mano
-> CONTENIDO (lo valida Clima).
"""

import unicodedata
from datetime import datetime

from clientes.cliente_http import ClienteHTTP
from exceptions import DatosExternosInvalidosError, ServicioExternoError
from models import Clima
from utils.validaciones import validar_comuna, validar_texto
from utils.mensajes import DATOS_MALOS_DE_SERVICIO


class WeatherApiCliente:
    """Traductor de la API del clima: JSON -> Clima."""

    URL_CLIMA_ACTUAL = "https://api.weatherapi.com/v1/current.json"
    _PAIS = "Chile"
    _LARGO_CLAVE = 64
    # Códigos de WeatherAPI que son lluvia o llovizna (lista oficial:
    # weatherapi.com/docs/weather_conditions.json). Nieve no: ya alerta por frío
    # fmt: off
    _CODIGOS_LLUVIA = frozenset({
        1063, 1072, 1150, 1153, 1168, 1171, 1180, 1183, 1186, 1189,
        1192, 1195, 1198, 1201, 1240, 1243, 1246, 1273, 1276,
    })
    # fmt: on
    _MENSAJE_DATOS_MALOS = DATOS_MALOS_DE_SERVICIO.format(servicio="del clima")

    def __init__(self, cliente_http: ClienteHTTP, clave_api: str) -> None:
        """Recibe el ClienteHTTP (inyectado) y la clave que viene del .env."""
        self.__http = cliente_http
        # El mensaje de error nunca incluye la clave
        self.__clave = validar_texto(
            clave_api, "clave de la API del clima", self._LARGO_CLAVE
        )

    def obtener_clima(self, comuna: str) -> Clima:
        """Clima actual de una comuna de Chile; si falla, ServicioExternoError.
        Una comuna mal escrita es error de programación (ValueError): llegan
        ya validadas desde la BD o el .env."""
        comuna = validar_comuna(comuna)
        # params: requests codifica la comuna (sanitización de URL)
        datos = self.__http.obtener_json(
            self.URL_CLIMA_ACTUAL,
            {
                "key": self.__clave,
                "q": f"{self._sin_tildes(comuna)}, {self._PAIS}",
                "lang": "es",  # condición en español ("Parcialmente nublado")
            },
        )
        return self._convertir_a_clima(datos, comuna)

    @classmethod
    def _convertir_a_clima(cls, datos: object, comuna: str) -> Clima:
        """JSON ya leído -> Clima, o ServicioExternoError si algo viene malo."""
        # --- 1. ESTRUCTURA: {"location": {...}, "current": {"condition": {...}}}
        if not isinstance(datos, dict):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        lugar = datos.get("location")
        actual = datos.get("current")
        if not isinstance(lugar, dict) or not isinstance(actual, dict):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        condicion = actual.get("condition")
        if not isinstance(condicion, dict):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)

        # --- 2a. LUGAR: ¿respondió por la comuna que pedimos? ---
        if not cls._es_la_comuna_pedida(lugar, comuna):
            raise ServicioExternoError(
                f"El servicio del clima no encontró la comuna '{comuna}'."
            )

        # --- 2b. MAPEO + 3. CONTENIDO ---
        try:
            return Clima(
                comuna=comuna,  # la nuestra, con tildes
                temperatura_c=actual.get("temp_c"),
                sensacion_termica_c=actual.get("feelslike_c"),
                humedad=actual.get("humidity"),
                condicion=condicion.get("text"),
                llueve=cls._es_lluvia(condicion.get("code")),
                actualizado=cls._texto_a_fecha_hora(actual.get("last_updated")),
            )
        except ValueError as error:
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS) from error

    @classmethod
    def _es_la_comuna_pedida(cls, lugar: dict, comuna: str) -> bool:
        """País Chile y mismo nombre, sin contar tildes ni mayúsculas
        ("Vina Del Mar" = "Viña del Mar")."""
        nombre = lugar.get("name")
        if lugar.get("country") != cls._PAIS or not isinstance(nombre, str):
            return False
        return cls._sin_tildes(nombre).lower() == cls._sin_tildes(comuna).lower()

    @classmethod
    def _es_lluvia(cls, codigo: object) -> bool:
        """Código de condición -> True si es lluvia. Un código que no es
        entero es un dato malo (ValueError)."""
        if not isinstance(codigo, int) or isinstance(codigo, bool):
            raise ValueError("El código de condición debe ser un entero.")
        return codigo in cls._CODIGOS_LLUVIA

    @staticmethod
    def _texto_a_fecha_hora(texto: object) -> datetime:
        """"2026-12-03 18:15" -> datetime(2026, 12, 3, 18, 15). strptime exige
        ESE formato exacto (fromisoformat aceptaría "2026-12-03" sin hora)."""
        if not isinstance(texto, str):
            raise ValueError("La fecha del clima debe venir como texto.")
        return datetime.strptime(texto, "%Y-%m-%d %H:%M")

    @staticmethod
    def _sin_tildes(texto: str) -> str:
        """"Ñuñoa" -> "Nunoa": separa cada letra de su tilde (NFKD) y bota
        las tildes."""
        separado = unicodedata.normalize("NFKD", texto)
        return "".join(c for c in separado if not unicodedata.combining(c))
