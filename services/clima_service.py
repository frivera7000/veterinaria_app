"""
ClimaService: las reglas del clima y sus alertas zoosanitarias. Servicio APARTE
de los de la clínica (responsabilidad única), como DolarService.

    WeatherApiCliente (internet) -> Clima -> AlertasClima (qué mascotas avisar)

Caché: el clima de cada comuna queda en memoria 10 minutos, para no pedir lo
mismo en cada ficha. No hay respaldo como el del dólar: un clima viejo daría
alertas falsas. Si ya venció e internet falla, ServicioExternoError y la
pantalla dice "no disponible".
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

from clientes import WeatherApiCliente
from models import Clima, Mascota, Propietario
from utils.validaciones import validar_comuna


@dataclass(frozen=True)
class AlertasClima:
    """El clima de la comuna del dueño y qué mascotas están en riesgo.

    Tuplas (no listas): con frozen=True nadie puede cambiarlas después.
    """

    clima: Clima
    # Con calor: razas braquicéfalas y perros o gatos sin raza registrada
    riesgo_calor: tuple[Mascota, ...] = ()
    # Geriátricos (de cualquier especie) con frío o lluvia
    geriatricos: tuple[Mascota, ...] = ()

    def hay_alertas(self) -> bool:
        """True si hay al menos una mascota a la que avisarle."""
        return bool(self.riesgo_calor or self.geriatricos)


class ClimaService:
    """Pide el clima (sucursal o comuna de un dueño) y decide a quién alertar."""

    # Solo estas especies tienen razas braquicéfalas en el catálogo: a un
    # conejo sin raza registrada no se le avisa
    ESPECIES_CON_RAZAS_BRAQUICEFALAS = frozenset({"PERRO", "GATO"})

    # Cuánto sirve un clima guardado: poco, para que las alertas sean actuales
    SEGUNDOS_EN_MEMORIA = 600  # 10 minutos

    def __init__(
        self,
        cliente: WeatherApiCliente,
        comuna_sucursal: str,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        """Recibe el cliente y el reloj (inyectados: los tests los simulan) y
        la comuna de la sucursal que viene del .env."""
        self.__cliente = cliente
        self.__comuna_sucursal = validar_comuna(comuna_sucursal)
        # monotonic: no retrocede si se cambia la hora del equipo
        self.__reloj = reloj
        # Memoria: comuna -> (cuándo se pidió, su clima)
        self.__por_comuna: dict[str, tuple[float, Clima]] = {}

    @property
    def comuna_sucursal(self) -> str:
        """Comuna de la sucursal (para el encabezado del menú)."""
        return self.__comuna_sucursal

    def obtener_clima_sucursal(self) -> Clima:
        """Clima de la sucursal; si falla, ServicioExternoError."""
        return self._obtener_clima(self.__comuna_sucursal)

    def actualizar_clima_sucursal(self) -> Clima:
        """Como obtener_clima_sucursal, pero SIEMPRE va a internet (auditoría:
        lo guardado no dice si la API responde ahora)."""
        return self._pedir_clima(self.__comuna_sucursal)

    def _obtener_clima(self, comuna: str) -> Clima:
        """El clima guardado si aún sirve; si no, lo pide."""
        if comuna in self.__por_comuna:
            pedido, clima = self.__por_comuna[comuna]
            if self.__reloj() - pedido < self.SEGUNDOS_EN_MEMORIA:
                return clima
        return self._pedir_clima(comuna)

    def _pedir_clima(self, comuna: str) -> Clima:
        """Pide el clima y lo guarda. Si falla no guarda nada: la próxima vez
        se vuelve a intentar."""
        clima = self.__cliente.obtener_clima(comuna)
        self.__por_comuna[comuna] = (self.__reloj(), clima)
        return clima

    def revisar_clima_de(self, propietario: Propietario) -> AlertasClima:
        """Clima de la comuna del dueño + sus mascotas en riesgo.
        Si falla internet, ServicioExternoError."""
        clima = self._obtener_clima(propietario.comuna)
        mascotas = propietario.mascotas

        # Cada regla de temperatura la decide Clima; aquí solo a QUIÉN aplica
        riesgo_calor: tuple[Mascota, ...] = ()
        if clima.es_riesgoso_para_braquicefalos():
            riesgo_calor = tuple(m for m in mascotas if self._sufre_el_calor(m))
        geriatricos: tuple[Mascota, ...] = ()
        if clima.es_riesgoso_para_geriatricos():
            geriatricos = tuple(m for m in mascotas if m.es_paciente_geriatrico())

        return AlertasClima(clima, riesgo_calor, geriatricos)

    @classmethod
    def _sufre_el_calor(cls, mascota: Mascota) -> bool:
        """Lo dice su raza; si no está registrada, se avisa por si acaso."""
        if mascota.raza.esta_especificada():
            return mascota.raza.es_braquicefala
        return mascota.especie.nombre_especie in cls.ESPECIES_CON_RAZAS_BRAQUICEFALAS
