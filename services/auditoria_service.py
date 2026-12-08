"""
AuditoriaService: revisa EN EL MOMENTO si la base de datos y las 3 APIs
responden, y cuánto se demoran (opción 4 del menú principal). Servicio APARTE
(responsabilidad única), como DolarService, ClimaService y FeriadoService.

    ConexionDB + DolarService + ClimaService + FeriadoService -> ResultadoAuditoria

Reglas:
1. Cada revisión va SIEMPRE a internet (nada de memoria ni de lo guardado):
   un "[OK]" sacado de la memoria sería mentir sobre la conexión.
2. Una falla no detiene la revisión: se revisan todos y se informa cada uno.
3. Junto con el estado devuelve los valores obtenidos, para que el menú
   actualice su encabezado sin volver a preguntar a internet.
"""

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional, Tuple, TypeVar

from database import ConexionDB
from exceptions import PersistenciaError, VetCareError
from models import Clima, Feriado
from services.clima_service import ClimaService
from services.dolar_service import DolarObtenido, DolarService
from services.feriado_service import FeriadoService

T = TypeVar("T")  # el tipo de lo que devuelve cada revisión


@dataclass(frozen=True)
class EstadoServicio:
    """Resultado de revisar UNA pieza: si responde y en cuánto tiempo."""

    disponible: bool
    milisegundos: int
    # Por qué falló (None si respondió bien)
    motivo: Optional[str] = None


@dataclass(frozen=True)
class ResultadoAuditoria:
    """La revisión completa: el estado de cada pieza y lo que se obtuvo."""

    revisado: datetime
    base_datos: EstadoServicio
    dolar: EstadoServicio
    clima: EstadoServicio
    feriados: EstadoServicio
    # Lo obtenido (None si falló), para el encabezado del menú
    valor_dolar: Optional[DolarObtenido] = None
    valor_clima: Optional[Clima] = None
    proximo_feriado: Optional[Feriado] = None

    def estados(self) -> Tuple[EstadoServicio, ...]:
        """Los 4 estados, en el orden en que se muestran."""
        return (self.base_datos, self.dolar, self.clima, self.feriados)

    def cantidad_operativos(self) -> int:
        """Cuántas piezas respondieron bien (de 4)."""
        return sum(1 for estado in self.estados() if estado.disponible)


class AuditoriaService:
    """Revisa la BD y las 3 APIs, midiendo el tiempo de cada una."""

    def __init__(
        self,
        conexion: ConexionDB,
        servicio_dolar: DolarService,
        servicio_clima: ClimaService,
        servicio_feriados: FeriadoService,
        reloj: Callable[[], float] = time.perf_counter,
        ahora: Callable[[], datetime] = datetime.now,
    ) -> None:
        """Recibe las piezas a revisar (inyectadas). 'reloj' mide duraciones y
        'ahora' da la hora de la revisión: los tests los fijan."""
        self.__conexion = conexion
        self.__dolar = servicio_dolar
        self.__clima = servicio_clima
        self.__feriados = servicio_feriados
        # perf_counter y no time.time: no salta si cambian la hora del equipo
        self.__reloj = reloj
        self.__ahora = ahora

    def revisar_conectividad(self) -> ResultadoAuditoria:
        """Revisa las 4 piezas (todas, aunque alguna falle)."""
        revisado = self.__ahora()
        estado_bd, _ = self._medir(self._revisar_base_datos)
        estado_dolar, dolar = self._medir(self.__dolar.actualizar_dolar)
        if dolar is not None and dolar.es_respaldo:
            # Hay valor (el guardado) pero internet NO respondió: es una falla
            estado_dolar = EstadoServicio(
                False, estado_dolar.milisegundos, dolar.motivo
            )
        estado_clima, clima = self._medir(self.__clima.obtener_clima_sucursal)
        estado_feriados, feriado = self._medir(
            self.__feriados.actualizar_proximo_feriado
        )
        return ResultadoAuditoria(
            revisado=revisado,
            base_datos=estado_bd,
            dolar=estado_dolar,
            clima=estado_clima,
            feriados=estado_feriados,
            valor_dolar=dolar,
            valor_clima=clima,
            proximo_feriado=feriado,
        )

    def _revisar_base_datos(self) -> None:
        """La BD se abre Y su archivo está sano; si no, PersistenciaError."""
        if not self.__conexion.revisar_integridad():
            raise PersistenciaError(
                "La revisión de integridad encontró problemas en el archivo."
            )

    def _medir(self, revision: Callable[[], T]) -> Tuple[EstadoServicio, Optional[T]]:
        """Ejecuta una revisión y mide cuánto tardó. Solo atrapa errores de
        VetCare (red, BD): un bug sube, no se disfraza de "sin conexión"."""
        inicio = self.__reloj()
        try:
            valor = revision()
        except VetCareError as error:
            return EstadoServicio(False, self._milisegundos(inicio), str(error)), None
        return EstadoServicio(True, self._milisegundos(inicio)), valor

    def _milisegundos(self, inicio: float) -> int:
        """Milisegundos desde 'inicio' (redondeados)."""
        return round((self.__reloj() - inicio) * 1000)
