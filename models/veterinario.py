"""Veterinario: médico con especialidades y especies que atiende."""

from exceptions import DatosInvalidosError
from models.especie import Especie
from models.persona import Persona
from models.especialidad import Especialidad
from utils.mensajes import VETERINARIO_SIN_ESA_ESPECIALIDAD
from utils.validaciones import validar_id


class Veterinario(Persona):
    """Persona con una o más especialidades y la lista de especies que atiende."""

    def __init__(
        self,
        id_veterinario: int,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        especialidades: list[Especialidad],
    ) -> None:
        """Crea el veterinario YA GUARDADO (lo arma el DAO): ID obligatorio, al
        menos una especialidad y sin especies aún."""
        self.__id_veterinario = validar_id(id_veterinario, "ID del veterinario")
        super().__init__(rut, nombre, apellido, telefono)

        self.__especialidades: list[Especialidad] = self._validar_especialidades(
            especialidades
        )
        self.__especies: list[Especie] = []

    @staticmethod
    def validar_datos(
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        especialidades: list[Especialidad],
    ) -> tuple[str, str, str, str, list[Especialidad]]:
        """Datos de un veterinario NUEVO, limpios y validados ANTES de guardarlo
        (mismas reglas que el constructor). DatosInvalidosError si alguno no sirve."""
        return (
            *Persona._validar_datos_persona(rut, nombre, apellido, telefono),
            Veterinario._validar_especialidades(especialidades),
        )

    @property
    def id_veterinario(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_veterinario

    # ------------------------------------------------------------------
    # ESPECIALIDADES (una o más)
    # ------------------------------------------------------------------
    @property
    def especialidades(self) -> list[Especialidad]:
        """Copia de sus especialidades."""
        return list(self.__especialidades)

    def tiene_especialidad(self, especialidad: Especialidad) -> bool:
        """¿Tiene esa especialidad? (por ID: cada lectura de la BD es un
        objeto nuevo)"""
        if not isinstance(especialidad, Especialidad):
            raise DatosInvalidosError(
                "Debe proporcionarse un objeto Especialidad válido."
            )
        return any(
            e.id_especialidad == especialidad.id_especialidad
            for e in self.__especialidades
        )

    def atiende_exoticos(self) -> bool:
        """¿Alguna de sus especialidades lo habilita para exóticos? (basta UNA)"""
        return any(e.atiende_exoticos for e in self.__especialidades)

    def agregar_especialidad(self, especialidad: Especialidad) -> None:
        """Agrega una especialidad (sin repetir)."""
        if not isinstance(especialidad, Especialidad):
            raise DatosInvalidosError(
                "Debe proporcionarse un objeto Especialidad válido."
            )
        if not self.tiene_especialidad(especialidad):
            self.__especialidades.append(especialidad)

    def quitar_especialidad(self, especialidad: Especialidad) -> None:
        """Quita una especialidad; nunca la última (lo de exóticos lo revisa el
        servicio)."""
        if not self.tiene_especialidad(especialidad):
            raise DatosInvalidosError(VETERINARIO_SIN_ESA_ESPECIALIDAD)
        if len(self.__especialidades) == 1:
            raise DatosInvalidosError(
                "El veterinario debe tener al menos una especialidad."
            )
        self.__especialidades = [
            e
            for e in self.__especialidades
            if e.id_especialidad != especialidad.id_especialidad
        ]

    @staticmethod
    def _validar_especialidades(valor: object) -> list[Especialidad]:
        """Lista o tupla con al menos una Especialidad y sin repetidas."""
        if not isinstance(valor, (list, tuple)) or not valor:
            raise DatosInvalidosError(
                "El veterinario debe tener al menos una especialidad."
            )
        lista: list[Especialidad] = []
        for especialidad in valor:
            if not isinstance(especialidad, Especialidad):
                raise DatosInvalidosError(
                    "Debe asignarse un objeto Especialidad válido."
                )
            if any(e.id_especialidad == especialidad.id_especialidad for e in lista):
                raise DatosInvalidosError(
                    f"La especialidad '{especialidad.nombre_especialidad}' "
                    "está repetida."
                )
            lista.append(especialidad)
        return lista

    # ------------------------------------------------------------------
    # ESPECIES QUE ATIENDE
    # ------------------------------------------------------------------
    @property
    def especies(self) -> list[Especie]:
        """Copia de las especies que atiende."""
        return list(self.__especies)

    def agregar_especie_atendida(self, especie: Especie) -> None:
        """Agrega una especie (sin repetir; la regla de exóticos va en el
        servicio)."""
        if not isinstance(especie, Especie):
            raise DatosInvalidosError("Debe proporcionarse un objeto Especie válido.")
        if not self.puede_atender_especie(especie):
            self.__especies.append(especie)

    def puede_atender_especie(self, especie: Especie) -> bool:
        """¿Atiende esa especie? (por ID)"""
        if not isinstance(especie, Especie):
            raise DatosInvalidosError("Debe proporcionarse un objeto Especie válido.")
        return any(e.id_especie == especie.id_especie for e in self.__especies)

    def tiene_especies_exoticas(self) -> bool:
        """¿Atiende alguna especie exótica?"""
        return any(e.es_exotica for e in self.__especies)

    def obtener_rol(self) -> str:
        """Siempre 'Veterinario'."""
        return "Veterinario"
