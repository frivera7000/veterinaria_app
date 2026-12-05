"""
ClienteHTTP: la ÚNICA pieza que hace peticiones a internet (genérica: no sabe
del dólar). Resiliencia de red: timeout, reintentos con pausa creciente solo
ante fallas PASAJERAS, y sin insistir ante fallas permanentes (404, 401...).
No imprime: avisa con ServicioExternoError.
"""

import time
from decimal import Decimal
from typing import Any, Callable, Mapping, Optional

import requests

from exceptions import ServicioExternoError
from models.validaciones import validar_entero_positivo


class ClienteHTTP:
    """Hace GET a una API con timeout y reintentos."""

    # 429 = "demasiadas peticiones" y 5xx = falla del servidor: suelen
    # arreglarse solos. Otros (400, 401, 404...) son permanentes
    _CODIGOS_PASAJEROS = frozenset({429, 500, 502, 503, 504})

    def __init__(
        self,
        timeout_segundos: int = 5,
        max_intentos: int = 3,
        pausa_segundos: int = 1,
        sesion: Optional[requests.Session] = None,
        esperar: Callable[[float], None] = time.sleep,
    ) -> None:
        """Guarda cuánto esperar, cuántas veces intentar y cuánto pausar."""
        self.__timeout = validar_entero_positivo(
            timeout_segundos, "timeout en segundos"
        )
        self.__max_intentos = validar_entero_positivo(
            max_intentos, "máximo de intentos"
        )
        self.__pausa = validar_entero_positivo(pausa_segundos, "pausa en segundos")
        # Inyectados: los tests pasan una sesión simulada y un "esperar" que
        # no espera (sin internet ni segundos reales)
        self.__sesion = sesion if sesion is not None else requests.Session()
        self.__esperar = esperar

    def obtener_json(
        self, url: str, parametros: Optional[Mapping[str, str]] = None
    ) -> Any:
        """GET a 'url' y devuelve el JSON como dict/list.

        'parametros' los codifica requests (sanitización de URL):
        {"q": "San Pedro & Ñuñoa"} -> ?q=San+Pedro+%26+%C3%91u%C3%B1oa
        """
        # Solo https: con http los datos viajan sin cifrar (CWE-319).
        # ValueError: es un error de programación (la URL la escribe el código)
        if not url.startswith("https://"):
            raise ValueError("ClienteHTTP solo acepta direcciones https://")

        mensaje = ""
        causa: Optional[Exception] = None
        for intento in range(1, self.__max_intentos + 1):
            if intento > 1:
                # Pausa creciente: 1 s, 2 s, 4 s...
                self.__esperar(self.__pausa * 2 ** (intento - 2))
            try:
                respuesta = self.__sesion.get(
                    url, params=parametros, timeout=self.__timeout
                )
            # Timeout PRIMERO: ConnectTimeout es Timeout y ConnectionError a la
            # vez (probado), y el mensaje correcto es "no respondió a tiempo"
            except requests.Timeout as error:
                mensaje, causa = "El servicio externo no respondió a tiempo.", error
                continue
            except requests.ConnectionError as error:
                mensaje, causa = "No hay conexión con el servicio externo.", error
                continue
            except requests.RequestException as error:
                # URL mal formada, demasiadas redirecciones...: no se reintenta
                raise ServicioExternoError(
                    "No se pudo consultar el servicio externo."
                ) from error

            codigo = respuesta.status_code
            if 200 <= codigo < 300:
                return self._leer_json(respuesta)
            if codigo not in self._CODIGOS_PASAJEROS:
                raise ServicioExternoError(
                    f"El servicio externo rechazó la consulta (código {codigo})."
                )
            mensaje = f"El servicio externo tiene problemas (código {codigo})."
            causa = None

        # Se agotaron los intentos: se informa la ÚLTIMA falla
        raise ServicioExternoError(
            f"{mensaje} Se intentó {self.__max_intentos} veces."
        ) from causa

    @staticmethod
    def _leer_json(respuesta: requests.Response) -> Any:
        """Texto JSON -> dict/list, con decimales EXACTOS (Decimal, no float)."""
        try:
            return respuesta.json(parse_float=Decimal)
        except ValueError as error:  # JSONDecodeError es ValueError (probado)
            raise ServicioExternoError(
                "El servicio externo respondió con datos que no se pueden leer."
            ) from error
