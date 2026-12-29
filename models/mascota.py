"""Mascota: el paciente de la clínica."""

from datetime import date
from typing import TYPE_CHECKING
from exceptions import DatosInvalidosError
from models.especie import Especie
from models.raza import Raza
from utils.validaciones import (
    validar_fecha_no_futura,
    validar_id,
    validar_nombre_mascota,
)

if TYPE_CHECKING:
    # Solo para las anotaciones (evita un import circular)
    from models.consulta import Consulta


class Mascota:
    """Paciente: nombre, nacimiento, raza (y con ella su especie) y sus
    consultas."""

    def __init__(
        self,
        id_mascota: int,
        nombre: str,
        fecha_nacimiento: date,
        raza: Raza,
    ) -> None:
        """Crea la mascota YA GUARDADA (la arma el DAO): ID obligatorio."""
        self.__id_mascota = validar_id(id_mascota, "ID de la mascota")
        self.nombre = nombre  # sin '__': pasa por el setter y se valida
        self.fecha_nacimiento = fecha_nacimiento
        self.raza = raza
        self.__consultas: list["Consulta"] = []

    @staticmethod
    def validar_datos(
        nombre: str, fecha_nacimiento: date, raza: Raza
    ) -> tuple[str, date, Raza]:
        """Datos de una mascota NUEVA, limpios y validados ANTES de guardarla
        (mismas reglas que los setters). DatosInvalidosError si alguno no sirve."""
        return (
            Mascota._limpiar_nombre(nombre),
            Mascota._limpiar_fecha(fecha_nacimiento),
            Mascota._limpiar_raza(raza),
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
    def raza(self) -> Raza:
        """Raza del catálogo (NO ESPECIFICADA si no se sabe)."""
        return self.__raza

    @raza.setter
    def raza(self, valor: Raza) -> None:
        """Debe ser un objeto Raza."""
        self.__raza = self._limpiar_raza(valor)

    @property
    def especie(self) -> Especie:
        """La especie de su raza. No se guarda aparte: así nunca se contradicen
        (un gato no puede ser PUG)."""
        return self.__raza.especie

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_nombre(valor: object) -> str:
        return validar_nombre_mascota(valor, "nombre de la mascota")

    @staticmethod
    def _limpiar_fecha(valor: object) -> date:
        return validar_fecha_no_futura(valor, "fecha de nacimiento")

    @staticmethod
    def _limpiar_raza(valor: object) -> Raza:
        if not isinstance(valor, Raza):
            raise DatosInvalidosError("Debe asignarse un objeto Raza válido.")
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
        return self.calcular_edad() >= self.especie.edad_geriatrica
