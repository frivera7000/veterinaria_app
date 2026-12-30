"""
ClienteHTTP: la ÚNICA pieza que hace peticiones a internet (genérica: no sabe
del dólar). Resiliencia de red: timeout, reintentos con pausa creciente solo
ante fallas PASAJERAS, y sin insistir ante fallas permanentes (404, 401...).
No imprime: avisa con ServicioExternoError o una de sus hijas (ErrorDeRed,
ErrorHTTP, DatosExternosInvalidosError). El error NO guarda el de requests, que
trae la URL con la clave (?key=...): se lanza FUERA del except, porque
adentro Python lo dejaría en __context__ aunque se use "from None" (CWE-209).
"""

import json
import time
from collections.abc import Callable, Mapping
from decimal import Decimal
from types import TracebackType
from typing import Any, NoReturn, Self
from urllib.parse import urlsplit

import requests

from exceptions import (
    DatosExternosInvalidosError,
    ErrorDeRed,
    ErrorHTTP,
    ServicioExternoError,
)
from utils.validaciones import validar_entero_positivo


class ClienteHTTP:
    """Hace GET a una API con timeout y reintentos. Se usa con 'with', que
    cierra la sesión al salir: with ClienteHTTP() as cliente: ..."""

    # Lista blanca: los ÚNICOS sitios a los que sale el programa, también
    # después de redirigir. Una API nueva se agrega aquí
    SITIOS_PERMITIDOS = frozenset(
        {"mindicador.cl", "api.weatherapi.com", "api.boostr.cl"}
    )
    # 429 = "demasiadas peticiones" y 5xx = falla del servidor: suelen
    # arreglarse solos. Otros (400, 401, 404...) son permanentes
    _CODIGOS_PASAJEROS = frozenset({429, 500, 502, 503, 504})
    # Tope del cuerpo de la respuesta: las APIs reales responden ~2 KB
    # (auditoría #3: sin tope, una respuesta enorme agota la memoria)
    TAMANO_MAXIMO_RESPUESTA = 1_000_000  # 1 MB
    # Plazo para recibir el cuerpo COMPLETO: el timeout de requests vale
    # por cada lectura, no por toda la respuesta (auditoría #7). Se calcula
    # como timeout x 3: así nunca queda más corto que una sola espera
    FACTOR_PLAZO_TOTAL = 3

    def __init__(
        self,
        timeout_segundos: int = 5,
        max_intentos: int = 3,
        pausa_segundos: int = 1,
        sesion: requests.Session | None = None,
        esperar: Callable[[float], None] = time.sleep,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        """Guarda cuánto esperar, cuántas veces intentar y cuánto pausar."""
        self.__timeout = validar_entero_positivo(
            timeout_segundos, "timeout en segundos"
        )
        self.__plazo_total = self.__timeout * self.FACTOR_PLAZO_TOTAL
        self.__max_intentos = validar_entero_positivo(
            max_intentos, "máximo de intentos"
        )
        self.__pausa = validar_entero_positivo(pausa_segundos, "pausa en segundos")
        # Inyectados: los tests pasan una sesión simulada, un "esperar" que
        # no espera y un reloj fijo (sin internet ni segundos reales).
        # monotonic: no retrocede si se cambia la hora del equipo
        self.__sesion = sesion if sesion is not None else requests.Session()
        self.__esperar = esperar
        self.__reloj = reloj

    def __enter__(self) -> Self:
        """Al entrar al 'with': entrega el mismo cliente."""
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        error: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        """Al salir del 'with', también con un error o Ctrl+C: cierra la
        sesión. Devuelve None: el error sigue su camino, no se oculta."""
        self.cerrar()

    def cerrar(self) -> None:
        """Cierra la sesión y las conexiones que dejó abiertas."""
        self.__sesion.close()

    def obtener_json(
        self, url: str, parametros: Mapping[str, str] | None = None
    ) -> Any:
        """GET a 'url' y devuelve el JSON como dict/list.

        'parametros' los codifica requests (sanitización de URL):
        {"q": "San Pedro & Ñuñoa"} -> ?q=San+Pedro+%26+%C3%91u%C3%B1oa
        """
        # Solo https: con http los datos viajan sin cifrar (CWE-319).
        # ValueError: es un error de programación (la URL la escribe el código)
        if not url.startswith("https://"):
            raise ValueError("ClienteHTTP solo acepta direcciones https://")
        if not self._es_sitio_permitido(url):
            raise ValueError("ClienteHTTP: ese sitio no está en SITIOS_PERMITIDOS")

        veces = f"Se intentó {self.__max_intentos} veces."
        # La ÚLTIMA falla: se crea aquí o en el ciclo, pero se lanza al final
        falla: ServicioExternoError = ErrorDeRed("No se hizo ningún intento.")
        for intento in range(1, self.__max_intentos + 1):
            if intento > 1:
                # Pausa creciente: 1 s, 2 s, 4 s...
                self.__esperar(self.__pausa * 2 ** (intento - 2))
            respuesta = None
            try:
                # stream=True: el cuerpo se lee después, por partes y con tope
                respuesta = self.__sesion.get(
                    url, params=parametros, timeout=self.__timeout, stream=True
                )
            # Timeout PRIMERO: ConnectTimeout es Timeout y ConnectionError a la
            # vez (probado), y el mensaje correcto es "no respondió a tiempo"
            except requests.Timeout:
                falla = ErrorDeRed(
                    f"El servicio externo no respondió a tiempo. {veces}"
                )
                continue
            except requests.ConnectionError:
                falla = ErrorDeRed(f"No hay conexión con el servicio externo. {veces}")
                continue
            except requests.RequestException:
                pass  # el error se lanza abajo, ya fuera del except
            if respuesta is None:
                # URL mal formada, demasiadas redirecciones...: no se reintenta
                raise ServicioExternoError("No se pudo consultar el servicio externo.")

            try:
                codigo = respuesta.status_code
                if 200 <= codigo < 300:
                    self._revisar_redirecciones(respuesta)
                    return self._leer_json(respuesta)
                if codigo not in self._CODIGOS_PASAJEROS:
                    raise ErrorHTTP(
                        f"El servicio externo rechazó la consulta (código {codigo}).",
                        codigo,
                    )
                falla = ErrorHTTP(
                    f"El servicio externo tiene problemas (código {codigo}). {veces}",
                    codigo,
                )
            finally:
                # Con stream=True la conexión queda abierta hasta cerrarla
                respuesta.close()

        raise falla  # se agotaron los intentos

    @classmethod
    def _es_sitio_permitido(cls, url: str) -> bool:
        """El nombre EXACTO del sitio está en la lista. Con startswith pasarían
        "https://mindicador.cl.malo.com" y "https://mindicador.cl@malo.com"."""
        return urlsplit(url).hostname in cls.SITIOS_PERMITIDOS

    @classmethod
    def _revisar_redirecciones(cls, respuesta: requests.Response) -> None:
        """requests sigue las redirecciones solo: cada paso (history) y la
        dirección FINAL deben ser https (auditoría #4) y de la lista blanca."""
        for paso in (*respuesta.history, respuesta):
            if not paso.url.startswith("https://"):
                raise ServicioExternoError(
                    "El servicio externo redirigió a una dirección no segura."
                )
            if not cls._es_sitio_permitido(paso.url):
                raise ServicioExternoError(
                    "El servicio externo redirigió a un sitio no permitido."
                )

    @staticmethod
    def _rechazar_constante(texto: str) -> NoReturn:
        """NaN, Infinity y -Infinity no son JSON válido, pero Python los acepta."""
        raise ValueError(f"{texto} no es un número JSON válido")

    def _leer_json(self, respuesta: requests.Response) -> Any:
        """Texto JSON -> dict/list, con decimales EXACTOS (Decimal, no float).
        Se lee por partes y se corta al pasar el tope de tamaño (auditoría
        #3) o el plazo total (auditoría #7)."""
        contenido = bytearray()
        inicio = self.__reloj()
        se_corto = False
        try:
            # iter_content ya descomprime: el tope vale también para gzip
            for parte in respuesta.iter_content(chunk_size=8192):
                contenido.extend(parte)
                if len(contenido) > self.TAMANO_MAXIMO_RESPUESTA:
                    raise DatosExternosInvalidosError(
                        "El servicio externo respondió con datos demasiado grandes."
                    )
                # Un servidor que envía de a poco nunca pasa el timeout
                # de cada lectura: este plazo pone el límite total
                if self.__reloj() - inicio > self.__plazo_total:
                    raise ErrorDeRed(
                        "El servicio externo tardó demasiado en enviar los datos."
                    )
        except requests.RequestException:
            se_corto = True
        if se_corto:
            raise ErrorDeRed(
                "Se cortó la conexión al recibir los datos del servicio externo."
            )
        try:
            return json.loads(
                contenido,
                parse_float=Decimal,
                parse_constant=self._rechazar_constante,
            )
        # Aquí sí "from error": este error trae el texto recibido, no la URL
        except ValueError as error:  # JSONDecodeError y UnicodeDecodeError lo son
            raise DatosExternosInvalidosError(
                "El servicio externo respondió con datos que no se pueden leer."
            ) from error
