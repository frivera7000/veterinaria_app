"""Especialidad: área médica del catálogo (cirugía, exóticos...)."""

from utils.validaciones import (
    validar_booleano,
    validar_id_nuevo,
    validar_nombre_en_mayusculas,
)


class Especialidad:
    """Área médica: si es quirúrgica y si habilita para atender exóticos."""

    def __init__(
        self,
        nombre_especialidad: str,
        es_quirurgica: bool,
        atiende_exoticos: bool = False,
        id_especialidad: int | None = None,
    ) -> None:
        """Crea la especialidad (el ID lo pasan el catálogo o el DAO)."""
        self.nombre_especialidad = nombre_especialidad
        self.es_quirurgica = es_quirurgica
        self.atiende_exoticos = atiende_exoticos
        self.__id_especialidad: int | None = None
        if id_especialidad is not None:
            self.asignar_id(id_especialidad)

    @property
    def id_especialidad(self) -> int | None:
        """ID del catálogo."""
        return self.__id_especialidad

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_especialidad = validar_id_nuevo(
            self.__id_especialidad, valor, "ID de la especialidad"
        )

    @property
    def nombre_especialidad(self) -> str:
        """Nombre en MAYÚSCULAS."""
        return self.__nombre_especialidad

    @nombre_especialidad.setter
    def nombre_especialidad(self, valor: str) -> None:
        """MAYÚSCULAS y sin tildes (misma regla que medicamentos)."""
        self.__nombre_especialidad = validar_nombre_en_mayusculas(
            valor, "nombre de la especialidad"
        )

    @property
    def es_quirurgica(self) -> bool:
        """¿Es una especialidad de cirugía?"""
        return self.__es_quirurgica

    @es_quirurgica.setter
    def es_quirurgica(self, valor: bool) -> None:
        """Solo True o False."""
        self.__es_quirurgica = validar_booleano(valor, "es quirúrgica")

    @property
    def atiende_exoticos(self) -> bool:
        """¿Habilita al veterinario para atender especies exóticas?"""
        return self.__atiende_exoticos

    @atiende_exoticos.setter
    def atiende_exoticos(self, valor: bool) -> None:
        """Solo True o False."""
        self.__atiende_exoticos = validar_booleano(valor, "atiende exóticos")
