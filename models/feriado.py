"""
Feriado: un día feriado oficial de Chile (llega de la API de feriados).

OBJETO DE VALOR inmutable, como Divisa y Clima: sin ID ni setters. Solo vive
en memoria (se pide a la API al iniciar el programa; no se guarda en la BD).
"""

from datetime import date

from models.validaciones import validar_booleano, validar_fecha, validar_nombre


class Feriado:
    """Fecha, nombre y si es irrenunciable (ej: 25-12, Navidad, sí)."""

    # Sobra: el más largo de la API tiene 47 ("Día de las Iglesias Evangélicas...")
    _LARGO_NOMBRE = 100

    def __init__(self, fecha: date, nombre: str, irrenunciable: bool) -> None:
        """Crea el feriado validando los 3 datos UNA vez (si uno falla, ValueError)."""
        # Sin "no futura": la API entrega los feriados de todo el año
        self.__fecha = validar_fecha(fecha, "fecha del feriado")
        self.__nombre = validar_nombre(
            nombre, "nombre del feriado", self._LARGO_NOMBRE
        )
        # Irrenunciable = por ley casi todo el comercio cierra (1-1, 1-5, 18-9...)
        self.__irrenunciable = validar_booleano(
            irrenunciable, "feriado irrenunciable"
        )

    @property
    def fecha(self) -> date:
        """Día del feriado."""
        return self.__fecha

    @property
    def nombre(self) -> str:
        """Nombre para mostrar (ej: 'Navidad')."""
        return self.__nombre

    @property
    def irrenunciable(self) -> bool:
        """True si es irrenunciable (ej: Navidad, 18 de septiembre)."""
        return self.__irrenunciable

    def dias_que_faltan(self, hoy: date) -> int:
        """Días desde 'hoy' hasta el feriado (0 = es hoy; negativo = ya pasó)."""
        desde = validar_fecha(hoy, "fecha de hoy")
        return (self.__fecha - desde).days
