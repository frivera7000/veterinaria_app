"""DetalleConsulta: datos clínicos de una consulta."""

from models.recetamedica import RecetaMedica
from utils.validaciones import LARGO_TEXTO_LARGO, validar_id_nuevo, validar_texto


class DetalleConsulta:
    """Diagnóstico, tratamiento y las líneas de la receta. Sin reglas propias:
    las aplica la Consulta."""

    def __init__(
        self,
        diagnostico: str,
        tratamiento: str,
        recetas: list[RecetaMedica] | None = None,
        id_detalle: int | None = None,
    ) -> None:
        """Crea el detalle. 'recetas' lo pasa SOLO el DAO (las nuevas entran
        por Consulta.agregar_receta, que revisa el estado)."""
        self.diagnostico = diagnostico
        self.tratamiento = tratamiento
        self.__recetas: list[RecetaMedica] = []
        # Default None y no []: una lista como default se comparte entre llamadas
        if recetas is not None:
            for receta in recetas:
                self._agregar_receta_interna(receta)
        self.__id_detalle: int | None = None
        if id_detalle is not None:
            self.asignar_id(id_detalle)

    @property
    def id_detalle(self) -> int | None:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_detalle

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_detalle = validar_id_nuevo(
            self.__id_detalle, valor, "ID del detalle"
        )

    @property
    def diagnostico(self) -> str:
        """Qué tiene la mascota."""
        return self.__diagnostico

    @diagnostico.setter
    def diagnostico(self, valor: str) -> None:
        """Texto obligatorio (texto largo)."""
        self.__diagnostico = validar_texto(valor, "diagnóstico", LARGO_TEXTO_LARGO)

    @property
    def tratamiento(self) -> str:
        """Qué se le indica."""
        return self.__tratamiento

    @tratamiento.setter
    def tratamiento(self, valor: str) -> None:
        """Texto obligatorio (texto largo)."""
        self.__tratamiento = validar_texto(valor, "tratamiento", LARGO_TEXTO_LARGO)

    @property
    def recetas(self) -> list[RecetaMedica]:
        """Copia de las líneas de la receta."""
        return list(self.__recetas)

    def _receta_propia(self, receta: RecetaMedica) -> RecetaMedica:
        """SU línea con el mismo ID (no el objeto que llega, que puede ser otra
        lectura). ValueError si no es de esta receta. La usa Consulta."""
        for propia in self.__recetas:
            if propia.id_receta_medica == receta.id_receta_medica:
                return propia
        raise ValueError("La receta especificada no pertenece a esta consulta.")

    def _agregar_receta_interna(self, receta: RecetaMedica) -> None:
        """Agrega una línea (la usa Consulta, que revisa las reglas)."""
        if not isinstance(receta, RecetaMedica):
            raise ValueError("Debe proporcionarse una receta medica válida.")
        self.__recetas.append(receta)

    def _quitar_receta_interna(self, receta: RecetaMedica) -> None:
        """Quita una línea por su ID (la usa Consulta)."""
        self.__recetas = [
            r for r in self.__recetas if r.id_receta_medica != receta.id_receta_medica
        ]
