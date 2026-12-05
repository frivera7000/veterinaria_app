"""Especie: tipo de animal del catálogo (perro, conejo...)."""

from typing import Optional
from models.entidad import Entidad
from models.validaciones import (
    EDAD_GERIATRICA_MAXIMA,
    validar_booleano,
    validar_entero_positivo,
    validar_id_nuevo,
    validar_nombre_en_mayusculas,
)


class Especie(Entidad):
    """Tipo de animal: si es exótico y desde qué edad es geriátrico."""

    def __init__(
        self,
        nombre_especie: str,
        es_exotica: bool,
        edad_geriatrica: int,
        id_especie: Optional[int] = None,
    ) -> None:
        """Crea la especie (el ID lo pasan el catálogo o el DAO)."""
        self.nombre_especie = nombre_especie
        self.es_exotica = es_exotica
        self.edad_geriatrica = edad_geriatrica
        self.__id_especie: Optional[int] = None
        if id_especie is not None:
            self.asignar_id(id_especie)

    @property
    def id_especie(self) -> Optional[int]:
        """ID del catálogo."""
        return self.__id_especie

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
        return self.__id_especie

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_especie = validar_id_nuevo(
            self.__id_especie, valor, "ID de la especie"
        )

    @property
    def nombre_especie(self) -> str:
        """Nombre en MAYÚSCULAS."""
        return self.__nombre_especie

    @nombre_especie.setter
    def nombre_especie(self, valor: str) -> None:
        """MAYÚSCULAS y sin tildes: "hamster" -> "HAMSTER"; "Hámster" no."""
        self.__nombre_especie = validar_nombre_en_mayusculas(
            valor, "nombre de la especie"
        )

    @property
    def es_exotica(self) -> bool:
        """¿Es exótica? (solo la atienden vets habilitados)"""
        return self.__es_exotica

    @es_exotica.setter
    def es_exotica(self, valor: bool) -> None:
        """Solo True o False."""
        self.__es_exotica = validar_booleano(valor, "es exótica")

    @property
    def edad_geriatrica(self) -> int:
        """Años desde los que se considera adulto mayor."""
        return self.__edad_geriatrica

    @edad_geriatrica.setter
    def edad_geriatrica(self, valor: int) -> None:
        """Mayor a 0 (con 0 todos serían geriátricos) y con tope."""
        self.__edad_geriatrica = validar_entero_positivo(
            valor, "edad geriátrica", EDAD_GERIATRICA_MAXIMA
        )
