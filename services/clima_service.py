"""
ClimaService: las reglas del clima y sus alertas zoosanitarias. Servicio APARTE
de ClinicaService (responsabilidad única), como DolarService.

    WeatherApiCliente (internet) -> Clima -> AlertasClima (qué mascotas avisar)

A diferencia del dólar, no hay respaldo en la BD: un clima viejo daría alertas
falsas. Si internet falla, ServicioExternoError y la pantalla dice "no
disponible".
"""

from dataclasses import dataclass
from typing import Tuple

from clientes import WeatherApiCliente
from models import Clima, Mascota, Propietario
from models.validaciones import validar_comuna


@dataclass(frozen=True)
class AlertasClima:
    """El clima de la comuna del dueño y qué mascotas están en riesgo.

    Tuplas (no listas): con frozen=True nadie puede cambiarlas después.
    """

    clima: Clima
    # Perros y gatos con calor: se nombran como "posibles" (aún no hay raza)
    posibles_braquicefalos: Tuple[Mascota, ...] = ()
    # Geriátricos (de cualquier especie) con frío o lluvia
    geriatricos: Tuple[Mascota, ...] = ()

    def hay_alertas(self) -> bool:
        """True si hay al menos una mascota a la que avisarle."""
        return bool(self.posibles_braquicefalos or self.geriatricos)


class ClimaService:
    """Pide el clima (sucursal o comuna de un dueño) y decide a quién alertar."""

    # Las razas braquicéfalas (bulldog, pug, persa...) solo existen en estas
    # especies del catálogo
    ESPECIES_CON_RAZAS_BRAQUICEFALAS = frozenset({"PERRO", "GATO"})

    def __init__(self, cliente: WeatherApiCliente, comuna_sucursal: str) -> None:
        """Recibe el cliente (inyectado: los tests lo simulan) y la comuna de
        la sucursal que viene del .env."""
        self.__cliente = cliente
        self.__comuna_sucursal = validar_comuna(comuna_sucursal)

    @property
    def comuna_sucursal(self) -> str:
        """Comuna de la sucursal (para el encabezado del menú)."""
        return self.__comuna_sucursal

    def obtener_clima_sucursal(self) -> Clima:
        """Clima de la sucursal; si falla, ServicioExternoError."""
        return self.__cliente.obtener_clima(self.__comuna_sucursal)

    def revisar_clima_de(self, propietario: Propietario) -> AlertasClima:
        """Clima de la comuna del dueño + sus mascotas en riesgo.
        Si falla internet, ServicioExternoError."""
        clima = self.__cliente.obtener_clima(propietario.comuna)
        mascotas = propietario.mascotas

        # Cada regla de temperatura la decide Clima; aquí solo a QUIÉN aplica
        braquicefalos: Tuple[Mascota, ...] = ()
        if clima.es_riesgoso_para_braquicefalos():
            braquicefalos = tuple(
                m for m in mascotas if self._puede_ser_braquicefalo(m)
            )
        geriatricos: Tuple[Mascota, ...] = ()
        if clima.es_riesgoso_para_geriatricos():
            geriatricos = tuple(m for m in mascotas if m.es_paciente_geriatrico())

        return AlertasClima(clima, braquicefalos, geriatricos)

    @classmethod
    def _puede_ser_braquicefalo(cls, mascota: Mascota) -> bool:
        """Perro o gato: podría ser de raza braquicéfala (no sabemos la raza)."""
        return mascota.especie.nombre_especie in cls.ESPECIES_CON_RAZAS_BRAQUICEFALAS
