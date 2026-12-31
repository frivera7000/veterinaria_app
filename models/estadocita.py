"""EstadoCita: los 4 estados posibles de una cita (reserva de hora)."""

from enum import Enum


class EstadoCita(Enum):
    """POR_ASIGNAR -> ASIGNADA -> RECIBIDA (llegó el paciente), o CANCELADA."""

    POR_ASIGNAR = "POR_ASIGNAR"
    ASIGNADA = "ASIGNADA"
    RECIBIDA = "RECIBIDA"
    CANCELADA = "CANCELADA"
