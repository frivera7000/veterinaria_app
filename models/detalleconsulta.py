"""DetalleConsulta: datos clínicos de una consulta."""

from exceptions import DatosInvalidosError
from models.recetamedica import RecetaMedica
from utils.validaciones import LARGO_TEXTO_LARGO, validar_id, validar_texto


class DetalleConsulta:
    """Diagnóstico, tratamiento y las líneas de la receta. Sin reglas propias:
    las aplica la Consulta."""

    def __init__(
        self,
        id_detalle: int,
        diagnostico: str,
        tratamiento: str,
        recetas: tuple[RecetaMedica, ...] | list[RecetaMedica] = (),
    ) -> None:
        """Crea el detalle YA GUARDADO (lo arma el DAO): ID obligatorio.
        'recetas' solo viene al leer de la BD (las nuevas entran por
        Consulta.agregar_receta, que revisa el estado). Default () y no []: una
        lista como default se compartiría entre llamadas."""
        self.__id_detalle = validar_id(id_detalle, "ID del detalle")
        self.diagnostico = diagnostico
        self.tratamiento = tratamiento
        if not isinstance(recetas, (list, tuple)):
            raise DatosInvalidosError("Las recetas deben venir en una lista.")
        self.__recetas: list[RecetaMedica] = []
        for receta in recetas:
            self._agregar_receta_interna(receta)

    @staticmethod
    def validar_datos(diagnostico: str, tratamiento: str) -> tuple[str, str]:
        """Datos de un detalle NUEVO, limpios y validados ANTES de guardarlo."""
        return (
            DetalleConsulta._limpiar_diagnostico(diagnostico),
            DetalleConsulta._limpiar_tratamiento(tratamiento),
        )

    @property
    def id_detalle(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_detalle

    @property
    def diagnostico(self) -> str:
        """Qué tiene la mascota."""
        return self.__diagnostico

    @diagnostico.setter
    def diagnostico(self, valor: str) -> None:
        """Texto obligatorio (texto largo)."""
        self.__diagnostico = self._limpiar_diagnostico(valor)

    @property
    def tratamiento(self) -> str:
        """Qué se le indica."""
        return self.__tratamiento

    @tratamiento.setter
    def tratamiento(self, valor: str) -> None:
        """Texto obligatorio (texto largo)."""
        self.__tratamiento = self._limpiar_tratamiento(valor)

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_diagnostico(valor: object) -> str:
        return validar_texto(valor, "diagnóstico", LARGO_TEXTO_LARGO)

    @staticmethod
    def _limpiar_tratamiento(valor: object) -> str:
        return validar_texto(valor, "tratamiento", LARGO_TEXTO_LARGO)

    @property
    def recetas(self) -> list[RecetaMedica]:
        """Copia de las líneas de la receta."""
        return list(self.__recetas)

    def _receta_propia(self, receta: RecetaMedica) -> RecetaMedica:
        """SU línea con el mismo ID (no el objeto que llega, que puede ser otra
        lectura). DatosInvalidosError si no es de esta receta. La usa Consulta."""
        if not isinstance(receta, RecetaMedica):
            raise DatosInvalidosError("Debe proporcionarse una receta medica válida.")
        for propia in self.__recetas:
            if propia.id_receta_medica == receta.id_receta_medica:
                return propia
        raise DatosInvalidosError(
            "La receta especificada no pertenece a esta consulta."
        )

    def _agregar_receta_interna(self, receta: RecetaMedica) -> None:
        """Agrega una línea (la usa Consulta, que revisa las reglas)."""
        if not isinstance(receta, RecetaMedica):
            raise DatosInvalidosError("Debe proporcionarse una receta medica válida.")
        self.__recetas.append(receta)

    def _quitar_receta_interna(self, receta: RecetaMedica) -> None:
        """Quita una línea por su ID (la usa Consulta)."""
        self.__recetas = [
            r for r in self.__recetas if r.id_receta_medica != receta.id_receta_medica
        ]
