"""
DolarService: las reglas para obtener el dólar. Servicio APARTE de
los de la clínica (responsabilidad única: esos son las reglas de la
clínica; este, el dólar).

Junta las 3 piezas del dólar:
    MindicadorCliente (internet) + DivisaDAO (respaldo) -> DolarObtenido

Reglas:
1. Si el dólar guardado ya es de HOY (o posterior), se usa ese: el dólar
   cambia una vez al día, no hace falta gastar una llamada a internet.
2. Si no, se pide a internet y lo nuevo se guarda como respaldo.
3. Si internet falla, se usa el último guardado y se avisa (degradación
   elegante). Si tampoco hay uno guardado, ServicioExternoError.
4. La BD aquí es solo una copia: si falla al leer o guardar, el dólar que
   llegó de internet se muestra igual.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from clientes import MindicadorCliente
from dao import DivisaDAO
from exceptions import (
    ElementoNoEncontradoError,
    PersistenciaError,
    ServicioExternoError,
)
from models import Divisa


@dataclass(frozen=True)
class DolarObtenido:
    """Lo que entrega el servicio: el dólar y de dónde salió.

    @dataclass escribe solo el __init__ (y __eq__/__repr__) a partir de los
    campos; frozen=True lo deja inmutable, como Divisa.
    """

    divisa: Divisa
    # True = internet falló y es el último valor guardado
    es_respaldo: bool = False
    # Por qué falló internet (solo cuando es_respaldo es True)
    motivo: str | None = None


class DolarService:
    """Decide de dónde sale el dólar: guardado, internet o respaldo."""

    _CODIGO = "dolar"

    def __init__(
        self,
        cliente: MindicadorCliente,
        divisa_dao: DivisaDAO,
        hoy: Callable[[], date] = date.today,
    ) -> None:
        """Recibe sus piezas: el cliente (internet), el DAO (respaldo) y la
        función que dice qué día es hoy."""
        # Inyección de dependencias, como los servicios con sus DAO. 'hoy'
        # también se inyecta: los tests eligen qué día es "hoy"
        self.__cliente = cliente
        self.__divisa_dao = divisa_dao
        self.__hoy = hoy

    def obtener_dolar(self) -> DolarObtenido:
        """El dólar a mostrar: el guardado si ya es de hoy, si no el de
        internet, y si internet falla el guardado como respaldo."""
        # 1. El guardado ya está al día: sin llamada a internet (más rápido
        #    y no se le pide de más a la API, que puede responder 429)
        try:
            guardado = self._leer_guardado()
            if guardado.fecha >= self.__hoy():
                return DolarObtenido(guardado)
        except (ElementoNoEncontradoError, PersistenciaError):
            pass  # no hay ninguno (primera vez) o la BD falló: a internet
        return self.actualizar_dolar()

    def actualizar_dolar(self) -> DolarObtenido:
        """Reglas 2 y 3: SIEMPRE va a internet, aunque el guardado sea de hoy
        (la auditoría comprueba así que la API responde de verdad)."""
        # 2. Pedirlo a internet (ClienteHTTP ya reintenta con timeout)
        try:
            nuevo = self.__cliente.obtener_dolar()
        except ServicioExternoError as error:
            return self._usar_respaldo(error)
        # El DAO no deja que uno más viejo pise al guardado: lo que queda en la
        # BD es siempre el más reciente de los dos
        try:
            self.__divisa_dao.guardar(nuevo)
            return DolarObtenido(self._leer_guardado())
        except PersistenciaError:
            # Sin aviso: el valor es bueno, solo faltó la copia (si la BD está
            # mala, lo muestra la auditoría)
            return DolarObtenido(nuevo)

    def _usar_respaldo(self, falla: ServicioExternoError) -> DolarObtenido:
        """Regla 3: mejor un valor con fecha que nada; si no hay, el error."""
        try:
            guardado = self._leer_guardado()
        except ElementoNoEncontradoError:
            raise ServicioExternoError(
                f"{falla} Tampoco hay un valor guardado para mostrar."
            ) from falla
        except PersistenciaError:
            raise ServicioExternoError(
                f"{falla} Tampoco se pudo leer el valor guardado."
            ) from falla
        return DolarObtenido(guardado, es_respaldo=True, motivo=str(falla))

    def _leer_guardado(self) -> Divisa:
        """El dólar guardado, o ElementoNoEncontradoError si no hay ninguno."""
        return self.__divisa_dao.obtener_por_codigo_estricto(self._CODIGO)
