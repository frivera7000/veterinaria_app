"""
DolarService: las reglas para obtener el dólar. Servicio APARTE de
ClinicaService (responsabilidad única: ClinicaService son las reglas de la
clínica; este, el dólar).

Junta las 3 piezas del dólar:
    MindicadorCliente (internet) + DivisaDAO (respaldo) -> DolarObtenido

Reglas:
1. Si el dólar guardado ya es de HOY (o posterior), se usa ese: el dólar
   cambia una vez al día, no hace falta gastar una llamada a internet.
2. Si no, se pide a internet y lo nuevo se guarda como respaldo.
3. Si internet falla, se usa el último guardado y se avisa (degradación
   elegante). Si tampoco hay uno guardado, ServicioExternoError.
"""

from dataclasses import dataclass
from datetime import date
from typing import Callable, Optional

from clientes import MindicadorCliente
from dao import DivisaDAO
from exceptions import ElementoNoEncontradoError, ServicioExternoError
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
    motivo: Optional[str] = None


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
        # Inyección de dependencias, como ClinicaService con sus DAO. 'hoy'
        # también se inyecta: los tests eligen qué día es "hoy"
        self.__cliente = cliente
        self.__divisa_dao = divisa_dao
        self.__hoy = hoy

    def obtener_dolar(self) -> DolarObtenido:
        """El dólar a mostrar: el guardado si ya es de hoy, si no el de
        internet, y si internet falla el guardado como respaldo."""
        guardado = self._leer_guardado()

        # 1. El guardado ya está al día: sin llamada a internet (más rápido
        #    y no se le pide de más a la API, que puede responder 429)
        if guardado is not None and guardado.fecha >= self.__hoy():
            return DolarObtenido(guardado)
        return self._pedir_a_internet(guardado)

    def actualizar_dolar(self) -> DolarObtenido:
        """Como obtener_dolar, pero SIEMPRE va a internet aunque el guardado
        sea de hoy (auditoría: comprueba que la API responde de verdad)."""
        return self._pedir_a_internet(self._leer_guardado())

    def _pedir_a_internet(self, guardado: Optional[Divisa]) -> DolarObtenido:
        """Reglas 2 y 3: pide a internet y guarda; si falla, el respaldo."""
        # 2. Pedirlo a internet (ClienteHTTP ya reintenta con timeout)
        try:
            nuevo = self.__cliente.obtener_dolar()
        except ServicioExternoError as error:
            # 3. Respaldo: mejor un valor con fecha que nada
            if guardado is None:
                raise ServicioExternoError(
                    f"{error} Tampoco hay un valor guardado para mostrar."
                ) from error
            return DolarObtenido(guardado, es_respaldo=True, motivo=str(error))

        # El DAO no deja que uno más viejo pise al guardado
        self.__divisa_dao.guardar(nuevo)
        # Si la API entregó uno ATRASADO, sigue valiendo el guardado
        if guardado is not None and guardado.fecha > nuevo.fecha:
            return DolarObtenido(guardado)
        return DolarObtenido(nuevo)

    def _leer_guardado(self) -> Optional[Divisa]:
        """El dólar guardado, o None si todavía no hay ninguno. Aquí SÍ se
        usa None (como los buscar_* de ClinicaService): "no hay" es un caso
        normal la primera vez, no un error."""
        try:
            return self.__divisa_dao.obtener_por_codigo_estricto(self._CODIGO)
        except ElementoNoEncontradoError:
            return None
