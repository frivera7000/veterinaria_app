"""Mascota: el paciente de la clínica."""

from datetime import date
from typing import TYPE_CHECKING, List, Optional
from models.especie import Especie
from models.entidad import Entidad
from models.validaciones import (
    validar_fecha_no_futura,
    validar_id_nuevo,
    validar_nombre_mascota,
)

if TYPE_CHECKING:
    # Solo para las anotaciones (evita un import circular)
    from models.consulta import Consulta


class Mascota(Entidad):
    """Paciente: nombre, nacimiento, especie y sus consultas."""

    def __init__(
        self,
        nombre: str,
        fecha_nacimiento: date,
        especie: Especie,
        id_mascota: Optional[int] = None,
    ) -> None:
        """Crea la mascota (el ID llega solo al leerla de la BD)."""
        self.nombre = nombre  # sin '__': pasa por el setter y se valida
        self.fecha_nacimiento = fecha_nacimiento
        self.especie = especie
        self.__consultas: List["Consulta"] = []
        self.__id_mascota: Optional[int] = None
        if id_mascota is not None:
            self.asignar_id(id_mascota)

    @property
    def id_mascota(self) -> Optional[int]:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_mascota

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
        return self.__id_mascota

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_mascota = validar_id_nuevo(
            self.__id_mascota, valor, "ID de la mascota"
        )

    @property
    def nombre(self) -> str:
        """Nombre normalizado ("Ñoño")."""
        return self.__nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        """Lo guarda de una sola forma: "ÑOÑO" -> "Ñoño"; rechaza "12345"."""
        self.__nombre = validar_nombre_mascota(valor, "nombre de la mascota")

    @property
    def fecha_nacimiento(self) -> date:
        """Fecha de nacimiento."""
        return self.__fecha_nacimiento

    @fecha_nacimiento.setter
    def fecha_nacimiento(self, valor: date) -> None:
        """Solo date (sin hora) y no futura."""
        self.__fecha_nacimiento = validar_fecha_no_futura(valor, "fecha de nacimiento")

    @property
    def especie(self) -> Especie:
        """Especie del catálogo."""
        return self.__especie

    @especie.setter
    def especie(self, valor: Especie) -> None:
        """Debe ser un objeto Especie."""
        if not isinstance(valor, Especie):
            raise ValueError("Debe asignarse un objeto Especie válido.")
        self.__especie = valor

    @property
    def consultas(self) -> List["Consulta"]:
        """Copia de sus consultas."""
        return list(self.__consultas)

    def agregar_consulta(self, consulta: "Consulta") -> None:
        """Agrega una consulta a su historial (sin repetir)."""
        if consulta not in self.__consultas:
            self.__consultas.append(consulta)

    def calcular_edad(self) -> int:
        """Años cumplidos (resta 1 si este año aún no llega el cumpleaños)."""
        hoy = date.today()
        edad = (
            hoy.year
            - self.__fecha_nacimiento.year
            - (
                (hoy.month, hoy.day)
                < (self.__fecha_nacimiento.month, self.__fecha_nacimiento.day)
            )
        )
        return edad

    def es_paciente_geriatrico(self) -> bool:
        """¿Ya llegó a la edad geriátrica de su especie?"""
        return self.calcular_edad() >= self.__especie.edad_geriatrica
