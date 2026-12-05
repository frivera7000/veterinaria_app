"""DetalleConsulta: datos clínicos de una consulta."""

from typing import List, Optional
from models.recetamedica import RecetaMedica
from models.entidad import Entidad
from models.validaciones import LARGO_TEXTO_LARGO, validar_id_nuevo, validar_texto


class DetalleConsulta(Entidad):
    """Diagnóstico, tratamiento y las líneas de la receta. Sin reglas propias:
    las aplica la Consulta."""

    def __init__(
        self,
        diagnostico: str,
        tratamiento: str,
        recetas: Optional[List[RecetaMedica]] = None,
        id_detalle: Optional[int] = None,
    ) -> None:
        """Crea el detalle. 'recetas' lo pasa SOLO el DAO (las nuevas entran
        por Consulta.agregar_receta, que revisa el estado)."""
        self.diagnostico = diagnostico
        self.tratamiento = tratamiento
        self.__recetas: List[RecetaMedica] = []
        # Default None y no []: una lista como default se comparte entre llamadas
        if recetas is not None:
            for receta in recetas:
                self._agregar_receta_interna(receta)
        self.__id_detalle: Optional[int] = None
        if id_detalle is not None:
            self.asignar_id(id_detalle)

    @property
    def id_detalle(self) -> Optional[int]:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_detalle

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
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
    def recetas(self) -> List[RecetaMedica]:
        """Copia de las líneas de la receta."""
        return list(self.__recetas)

    def _agregar_receta_interna(self, receta: RecetaMedica) -> None:
        """Agrega una línea (la usa Consulta, que revisa las reglas)."""
        if not isinstance(receta, RecetaMedica):
            raise ValueError("Debe proporcionarse una receta medica válida.")
        self.__recetas.append(receta)

    def _quitar_receta_interna(self, receta: RecetaMedica) -> None:
        """Quita una línea (la usa Consulta)."""
        self.__recetas.remove(receta)
