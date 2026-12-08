"""
FeriadoService: las reglas para saber qué días son feriado. Servicio APARTE
de ClinicaService (responsabilidad única), como DolarService y ClimaService.

    FeriadosCliente (internet) -> FeriadoService -> menú y ClinicaService

Reglas:
1. Los feriados se piden por AÑO y quedan en memoria mientras el programa
   está abierto (sin BD: decidido con Fer). Cada año se pide una sola vez.
2. Si internet falla NO se guarda nada: la próxima pregunta vuelve a
   intentar (la API puede haber vuelto).
3. "Próximo feriado" mira desde hoy (incluido); después del último del año
   pasa al año siguiente.
"""

from datetime import date
from typing import Callable, Dict, List, Optional, Tuple

from clientes import FeriadosCliente
from exceptions import DatosInvalidosError, ServicioExternoError
from models import Feriado
from models.validaciones import validar_fecha


class FeriadoService:
    """Responde "¿cuál es el próximo feriado?" y "¿esta fecha es feriado?"."""

    def __init__(
        self,
        cliente: FeriadosCliente,
        hoy: Callable[[], date] = date.today,
    ) -> None:
        """Recibe el cliente (internet) y la función que dice qué día es hoy
        (inyectada: los tests eligen el día)."""
        self.__cliente = cliente
        self.__hoy = hoy
        # Memoria: año -> feriados de ese año (tupla: nadie la modifica)
        self.__por_anio: Dict[int, Tuple[Feriado, ...]] = {}

    def feriados_del_anio(self, anio: int) -> List[Feriado]:
        """Feriados del año ordenados por fecha (de memoria o de internet).
        Si no se pueden obtener, ServicioExternoError."""
        self._revisar_anio(anio)
        if anio not in self.__por_anio:
            # Si falla, el error sube y NO queda nada guardado (regla 2)
            self.__por_anio[anio] = tuple(self.__cliente.obtener_feriados(anio))
        return list(self.__por_anio[anio])  # copia

    def proximo_feriado(self) -> Feriado:
        """El próximo feriado desde hoy (si hoy es feriado, el de hoy)."""
        hoy = self.__hoy()
        for feriado in self.feriados_del_anio(hoy.year):
            if feriado.fecha >= hoy:
                return feriado
        # Ya pasaron todos los de este año (ej: 26-12): el primero del próximo
        siguientes = self.feriados_del_anio(hoy.year + 1)
        if not siguientes:  # el cliente real no lo permite; por si acaso
            raise ServicioExternoError("No hay información del próximo feriado.")
        return siguientes[0]

    def actualizar_proximo_feriado(self) -> Feriado:
        """Vuelve a pedir a internet los feriados de este año aunque estén en
        memoria (auditoría) y da el próximo. Si falla, la memoria no cambia."""
        anio = self.__hoy().year
        self._revisar_anio(anio)
        # Se reemplaza SOLO si internet respondió (si no, el error sube antes)
        self.__por_anio[anio] = tuple(self.__cliente.obtener_feriados(anio))
        return self.proximo_feriado()

    @staticmethod
    def _revisar_anio(anio: int) -> None:
        """Año fuera del rango del cliente: se responde sin ir a internet."""
        if not FeriadosCliente.ANIO_MINIMO <= anio <= FeriadosCliente.ANIO_MAXIMO:
            raise ServicioExternoError(
                f"No hay información de feriados para el año {anio}."
            )

    def buscar_feriado(self, fecha: date) -> Optional[Feriado]:
        """El feriado de esa fecha, o None si es un día normal. Si no se puede
        saber (sin internet), ServicioExternoError: NO es lo mismo que None."""
        try:
            dia = validar_fecha(fecha, "fecha")
        except ValueError as error:
            raise DatosInvalidosError(str(error)) from error
        for feriado in self.feriados_del_anio(dia.year):
            if feriado.fecha == dia:
                return feriado
        return None
