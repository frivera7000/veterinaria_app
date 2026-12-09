"""Mascota: el paciente de la clínica."""

from datetime import date
from typing import TYPE_CHECKING
from exceptions import DatosInvalidosError
from models.especie import Especie
from utils.validaciones import (
    validar_fecha_no_futura,
    validar_id,
    validar_nombre_mascota,
)

if TYPE_CHECKING:
    # Solo para las anotaciones (evita un import circular)
    from models.consulta import Consulta


class Mascota:
    """Paciente: nombre, nacimiento, especie y sus consultas."""

    def __init__(
        self,
        id_mascota: int,
        nombre: str,
        fecha_nacimiento: date,
        especie: Especie,
    ) -> None:
        """Crea la mascota YA GUARDADA (la arma el DAO): ID obligatorio."""
        self.__id_mascota = validar_id(id_mascota, "ID de la mascota")
        self.nombre = nombre  # sin '__': pasa por el setter y se valida
        self.fecha_nacimiento = fecha_nacimiento
        self.especie = especie
        self.__consultas: list["Consulta"] = []

    @staticmethod
    def validar_datos(
        nombre: str, fecha_nacimiento: date, especie: Especie
    ) -> tuple[str, date, Especie]:
        """Datos de una mascota NUEVA, limpios y validados ANTES de guardarla
        (mismas reglas que los setters). DatosInvalidosError si alguno no sirve."""
        return (
            Mascota._limpiar_nombre(nombre),
            Mascota._limpiar_fecha(fecha_nacimiento),
            Mascota._limpiar_especie(especie),
        )

    @property
    def id_mascota(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_mascota

    @property
    def nombre(self) -> str:
        """Nombre normalizado ("Ñoño")."""
        return self.__nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        """Lo guarda de una sola forma: "ÑOÑO" -> "Ñoño"; rechaza "12345"."""
        self.__nombre = self._limpiar_nombre(valor)

    @property
    def fecha_nacimiento(self) -> date:
        """Fecha de nacimiento."""
        return self.__fecha_nacimiento

    @fecha_nacimiento.setter
    def fecha_nacimiento(self, valor: date) -> None:
        """Solo date (sin hora) y no futura."""
        self.__fecha_nacimiento = self._limpiar_fecha(valor)

    @property
    def especie(self) -> Especie:
        """Especie del catálogo."""
        return self.__especie

    @especie.setter
    def especie(self, valor: Especie) -> None:
        """Debe ser un objeto Especie."""
        self.__especie = self._limpiar_especie(valor)

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_nombre(valor: object) -> str:
        return validar_nombre_mascota(valor, "nombre de la mascota")

    @staticmethod
    def _limpiar_fecha(valor: object) -> date:
        return validar_fecha_no_futura(valor, "fecha de nacimiento")

    @staticmethod
    def _limpiar_especie(valor: object) -> Especie:
        if not isinstance(valor, Especie):
            raise DatosInvalidosError("Debe asignarse un objeto Especie válido.")
        return valor

    @property
    def consultas(self) -> list["Consulta"]:
        """Copia de sus consultas."""
        return list(self.__consultas)

    def agregar_consulta(self, consulta: "Consulta") -> None:
        """Agrega una consulta a su historial (sin repetir)."""
        from models.consulta import Consulta  # aquí: arriba sería circular

        if not isinstance(consulta, Consulta):
            raise DatosInvalidosError("Debe proporcionarse una consulta válida.")
        if all(c.id_consulta != consulta.id_consulta for c in self.__consultas):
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
