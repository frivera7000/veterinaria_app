"""
MindicadorCliente: trae el dólar de mindicador.cl (API pública, sin clave) y
lo DESERIALIZA (JSON -> Divisa). Es la única pieza que conoce las llaves del
JSON: si la API las cambia, solo se toca este archivo.

Revisa en 3 capas:
1. ESTRUCTURA: el JSON tiene la forma esperada.
2. MAPEO: llave por llave, solo los 4 datos que se usan (nunca Divisa(**datos):
   "asignación masiva", entraría cualquier campo que mande la API).
3. CONTENIDO: lo valida el modelo Divisa.
"""

from datetime import date, datetime

from clientes.cliente_http import ClienteHTTP
from exceptions import DatosExternosInvalidosError
from models import Divisa
from utils.mensajes import DATOS_MALOS_DE_SERVICIO


class MindicadorCliente:
    """Traductor de la API del dólar: JSON -> Divisa."""

    # Dirección FIJA (sin datos del usuario): nada que sanitizar en la ruta
    URL_DOLAR = "https://mindicador.cl/api/dolar"
    _CODIGO_DOLAR = "dolar"
    _MENSAJE_DATOS_MALOS = DATOS_MALOS_DE_SERVICIO.format(servicio="del dólar")

    def __init__(self, cliente_http: ClienteHTTP) -> None:
        """Recibe el ClienteHTTP (inyectado: los tests pasan uno simulado)."""
        self.__http = cliente_http

    def obtener_dolar(self) -> Divisa:
        """El dólar más reciente; si la API falla o miente, ServicioExternoError."""
        datos = self.__http.obtener_json(self.URL_DOLAR)
        return self._convertir_a_divisa(datos)

    @classmethod
    def _convertir_a_divisa(cls, datos: object) -> Divisa:
        """JSON ya leído -> Divisa, o ServicioExternoError si algo viene malo."""
        # --- 1. ESTRUCTURA: {"codigo", "nombre", "serie": [{...}, ...]} ---
        if not isinstance(datos, dict):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        serie = datos.get("serie")
        # La serie trae varios días, del más nuevo al más viejo
        if not isinstance(serie, list) or not serie:
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        ultima = serie[0]
        if not isinstance(ultima, dict):
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)

        # --- 2. MAPEO + 3. CONTENIDO ---
        # .get() da None si falta la llave, y Divisa rechaza None
        try:
            divisa = Divisa(
                codigo=datos.get("codigo"),  # nuestro codigo <- "codigo"
                nombre=datos.get("nombre"),  # nuestro nombre <- "nombre"
                valor=ultima.get("valor"),  # nuestro valor <- serie[0]["valor"]
                fecha=cls._texto_a_fecha(ultima.get("fecha")),
            )
        except ValueError as error:
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS) from error

        # Si devolvió otro indicador, no sirve
        if divisa.codigo != cls._CODIGO_DOLAR:
            raise DatosExternosInvalidosError(cls._MENSAJE_DATOS_MALOS)
        return divisa

    @staticmethod
    def _texto_a_fecha(texto: object) -> date:
        """"2026-12-01T03:00:00.000Z" -> date(2026, 12, 1).

        fromisoformat revisa el texto COMPLETO: rechaza "2026-12-01basura" y
        el 31-02 (probado).
        """
        if not isinstance(texto, str):
            raise ValueError("La fecha del dólar debe venir como texto.")
        return datetime.fromisoformat(texto).date()
