"""Raza: raza del catálogo (pug, persa...), siempre de una especie."""

from exceptions import DatosInvalidosError
from models.especie import Especie
from utils.validaciones import (
    validar_booleano,
    validar_id,
    validar_nombre_en_mayusculas,
)


class Raza:
    """Raza de una especie: ¿es braquicéfala (nariz chata)? Sin setters:
    catálogo de solo lectura."""

    # Raza desconocida o fuera del catálogo. Es una raza más (cada especie
    # tiene la suya), así una mascota nunca queda con None
    NO_ESPECIFICADA = "NO ESPECIFICADA"

    def __init__(
        self,
        id_raza: int,
        nombre_raza: str,
        especie: Especie,
        es_braquicefala: bool,
    ) -> None:
        """Crea la raza; el ID (del catálogo o del DAO) es obligatorio."""
        self.__id_raza = validar_id(id_raza, "ID de la raza")
        self.__nombre_raza = validar_nombre_en_mayusculas(
            nombre_raza, "nombre de la raza"
        )
        if not isinstance(especie, Especie):
            raise DatosInvalidosError("La raza debe tener una especie del catálogo.")
        self.__especie = especie
        self.__es_braquicefala = validar_booleano(es_braquicefala, "es braquicéfala")
        # "No sé la raza" y "sé que es braquicéfala" se contradicen
        if self.__es_braquicefala and not self.esta_especificada():
            raise DatosInvalidosError(
                "Una raza no especificada no puede marcarse como braquicéfala."
            )

    @property
    def id_raza(self) -> int:
        """ID del catálogo."""
        return self.__id_raza

    @property
    def nombre_raza(self) -> str:
        """Nombre en MAYÚSCULAS y sin tildes."""
        return self.__nombre_raza

    @property
    def especie(self) -> Especie:
        """Especie a la que pertenece."""
        return self.__especie

    @property
    def es_braquicefala(self) -> bool:
        """¿Tiene la nariz chata? (sufre más con el calor). False en una NO
        ESPECIFICADA significa "no se sabe": ver esta_especificada()."""
        return self.__es_braquicefala

    def esta_especificada(self) -> bool:
        """False si no se sabe la raza."""
        return self.__nombre_raza != self.NO_ESPECIFICADA
