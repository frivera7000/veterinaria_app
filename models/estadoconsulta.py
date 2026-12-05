"""EstadoConsulta: los 4 estados posibles de una consulta."""

from enum import Enum


class EstadoConsulta(Enum):
    """AGENDADA -> EN_ATENCION -> COMPLETADA, o CANCELADA."""

    AGENDADA = "AGENDADA"
    EN_ATENCION = "EN_ATENCION"
    COMPLETADA = "COMPLETADA"
    CANCELADA = "CANCELADA"
