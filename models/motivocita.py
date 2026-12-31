"""MotivoCita: por qué se pide la hora (lista fija: se elige, no se escribe)."""

from enum import Enum


class MotivoCita(Enum):
    """OTRO exige un comentario que lo explique (lo revisa Cita)."""

    CONTROL = "CONTROL"
    VACUNA = "VACUNA"
    ENFERMO = "ENFERMO"  # enfermo o herido
    OTRO = "OTRO"

    @property
    def texto(self) -> str:
        """Como se muestra en pantalla."""
        return (
            "Enfermo o herido"
            if self is MotivoCita.ENFERMO
            else self.value.capitalize()
        )
