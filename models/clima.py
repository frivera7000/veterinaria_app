"""
Clima: el tiempo que hace en una comuna en un momento.

OBJETO DE VALOR inmutable, como Divisa: sin ID ni setters. Solo vive en
memoria (no se guarda en la BD: un clima viejo daría alertas falsas).
Las reglas de alerta del enunciado viven AQUÍ, no en la pantalla.
"""

from datetime import datetime
from decimal import Decimal

from exceptions import DatosInvalidosError
from utils.validaciones import (
    HUMEDAD_MAXIMA,
    TEMPERATURA_MAXIMA,
    TEMPERATURA_MINIMA,
    validar_booleano,
    validar_comuna,
    validar_decimal_en_rango,
    validar_entero_no_negativo,
    validar_texto,
)


class Clima:
    """Temperatura, sensación térmica, humedad, condición y lluvia de una comuna."""

    # Umbrales del enunciado (estrictos: 28 °C justo no alerta)
    UMBRAL_CALOR = Decimal(28)  # braquicéfalos (bulldog, pug...): les cuesta respirar
    UMBRAL_FRIO = Decimal(8)  # geriátricos
    _LARGO_CONDICION = 100

    def __init__(
        self,
        comuna: str,
        temperatura_c: Decimal,
        sensacion_termica_c: Decimal,
        humedad: int,
        condicion: str,
        llueve: bool,
        actualizado: datetime,
    ) -> None:
        """Crea el clima validando los 7 datos UNA vez (si uno falla, lanza
        DatosInvalidosError)."""

        self.__comuna = validar_comuna(comuna)
        self.__temperatura_c = validar_decimal_en_rango(
            temperatura_c, "temperatura", TEMPERATURA_MINIMA, TEMPERATURA_MAXIMA
        )
        self.__sensacion_termica_c = validar_decimal_en_rango(
            sensacion_termica_c,
            "sensación térmica",
            TEMPERATURA_MINIMA,
            TEMPERATURA_MAXIMA,
        )
        self.__humedad = validar_entero_no_negativo(humedad, "humedad", HUMEDAD_MAXIMA)
        self.__condicion = validar_texto(
            condicion, "condición del clima", self._LARGO_CONDICION
        )
        self.__llueve = validar_booleano(llueve, "llueve")
        # Fecha CON hora (el clima cambia durante el día)
        if not isinstance(actualizado, datetime):
            raise DatosInvalidosError(
                "El campo 'actualizado' debe ser una fecha con hora."
            )
        self.__actualizado = actualizado

    @property
    def comuna(self) -> str:
        """Comuna consultada (ej: 'Los Ángeles')."""
        return self.__comuna

    @property
    def temperatura_c(self) -> Decimal:
        """Grados Celsius (ej: Decimal('32.5'))."""
        return self.__temperatura_c

    @property
    def sensacion_termica_c(self) -> Decimal:
        """Lo que se siente con viento y humedad (solo para mostrar: las
        alertas usan la temperatura real, como dice el enunciado)."""
        return self.__sensacion_termica_c

    @property
    def humedad(self) -> int:
        """Humedad relativa en porcentaje (0 a 100)."""
        return self.__humedad

    @property
    def condicion(self) -> str:
        """Descripción para mostrar (ej: 'Parcialmente nublado')."""
        return self.__condicion

    @property
    def llueve(self) -> bool:
        """True si hay lluvia o llovizna."""
        return self.__llueve

    @property
    def actualizado(self) -> datetime:
        """Cuándo midió la estación meteorológica."""
        return self.__actualizado

    def es_riesgoso_para_braquicefalos(self) -> bool:
        """Más de 28 °C: riesgo de golpe de calor."""
        return self.__temperatura_c > self.UMBRAL_CALOR

    def es_riesgoso_para_geriatricos(self) -> bool:
        """Menos de 8 °C o lluvia: riesgo para articulaciones y defensas."""
        return self.__temperatura_c < self.UMBRAL_FRIO or self.__llueve
