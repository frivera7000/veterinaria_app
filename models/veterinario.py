"""Veterinario: médico con especialidades y especies que atiende."""

from typing import List, Optional
from models.especie import Especie
from models.persona import Persona
from models.especialidad import Especialidad
from models.validaciones import validar_id_nuevo


class Veterinario(Persona):
    """Persona con una o más especialidades y la lista de especies que atiende."""

    def __init__(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        especialidades: List[Especialidad],
        id_veterinario: Optional[int] = None,
    ) -> None:
        """Crea el veterinario (al menos una especialidad, sin especies aún)."""
        super().__init__(rut, nombre, apellido, telefono)

        self.__especialidades: List[Especialidad] = self._validar_especialidades(
            especialidades
        )
        self.__especies: List[Especie] = []
        self.__id_veterinario: Optional[int] = None
        if id_veterinario is not None:
            self.asignar_id(id_veterinario)

    @property
    def id_veterinario(self) -> Optional[int]:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_veterinario

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
        return self.__id_veterinario

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_veterinario = validar_id_nuevo(
            self.__id_veterinario, valor, "ID del veterinario"
        )

    # ------------------------------------------------------------------
    # ESPECIALIDADES (una o más)
    # ------------------------------------------------------------------
    @property
    def especialidades(self) -> List[Especialidad]:
        """Copia de sus especialidades."""
        return list(self.__especialidades)

    def tiene_especialidad(self, especialidad: Especialidad) -> bool:
        """¿Tiene esa especialidad?"""
        return especialidad in self.__especialidades

    def atiende_exoticos(self) -> bool:
        """¿Alguna de sus especialidades lo habilita para exóticos? (basta UNA)"""
        return any(e.atiende_exoticos for e in self.__especialidades)

    def agregar_especialidad(self, especialidad: Especialidad) -> None:
        """Agrega una especialidad (sin repetir)."""
        if not isinstance(especialidad, Especialidad):
            raise ValueError("Debe proporcionarse un objeto Especialidad válido.")
        if especialidad not in self.__especialidades:
            self.__especialidades.append(especialidad)

    def quitar_especialidad(self, especialidad: Especialidad) -> None:
        """Quita una especialidad; nunca la última (lo de exóticos lo revisa el
        servicio)."""
        if especialidad not in self.__especialidades:
            raise ValueError("El veterinario no tiene esa especialidad.")
        if len(self.__especialidades) == 1:
            raise ValueError("El veterinario debe tener al menos una especialidad.")
        self.__especialidades.remove(especialidad)

    @staticmethod
    def _validar_especialidades(valor: object) -> List[Especialidad]:
        """Lista o tupla con al menos una Especialidad y sin repetidas."""
        if not isinstance(valor, (list, tuple)) or not valor:
            raise ValueError("El veterinario debe tener al menos una especialidad.")
        lista: List[Especialidad] = []
        for especialidad in valor:
            if not isinstance(especialidad, Especialidad):
                raise ValueError("Debe asignarse un objeto Especialidad válido.")
            if especialidad in lista:
                raise ValueError(
                    f"La especialidad '{especialidad.nombre_especialidad}' "
                    "está repetida."
                )
            lista.append(especialidad)
        return lista

    # ------------------------------------------------------------------
    # ESPECIES QUE ATIENDE
    # ------------------------------------------------------------------
    @property
    def especies(self) -> List[Especie]:
        """Copia de las especies que atiende."""
        return list(self.__especies)

    def agregar_especie_atendida(self, especie: Especie) -> None:
        """Agrega una especie (sin repetir; la regla de exóticos va en el
        servicio)."""
        if not isinstance(especie, Especie):
            raise ValueError("Debe proporcionarse un objeto Especie válido.")
        if especie not in self.__especies:
            self.__especies.append(especie)

    def puede_atender_especie(self, especie: Especie) -> bool:
        """¿Atiende esa especie?"""
        return especie in self.__especies

    def tiene_especies_exoticas(self) -> bool:
        """¿Atiende alguna especie exótica?"""
        return any(e.es_exotica for e in self.__especies)

    def obtener_rol(self) -> str:
        """Siempre 'Veterinario'."""
        return "Veterinario"
