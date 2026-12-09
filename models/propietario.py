"""Propietario: dueño de mascotas."""

from typing import TYPE_CHECKING
from exceptions import DatosInvalidosError
from models.persona import Persona
from models.estadoconsulta import EstadoConsulta
from utils.validaciones import (
    SIN_EMAIL,
    validar_comuna,
    validar_email,
    validar_id,
)

if TYPE_CHECKING:
    # Solo para las anotaciones (evita un import circular)
    from models.mascota import Mascota


class Propietario(Persona):
    """Persona dueña de mascotas; suma lo que se le ha cobrado."""

    def __init__(
        self,
        id_propietario: int,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: str = SIN_EMAIL,
    ) -> None:
        """Crea el propietario YA GUARDADO (lo arma el DAO): ID obligatorio."""
        self.__id_propietario = validar_id(id_propietario, "ID del propietario")
        super().__init__(rut, nombre, apellido, telefono)
        self.comuna = comuna
        self.email = email
        self.__mascotas: list["Mascota"] = []

    @staticmethod
    def validar_datos(
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: str = SIN_EMAIL,
    ) -> tuple[str, str, str, str, str, str]:
        """Datos de un propietario NUEVO, limpios y validados ANTES de guardarlo
        (mismas reglas que los setters). DatosInvalidosError si alguno no sirve."""
        return (
            *Persona._validar_datos_persona(rut, nombre, apellido, telefono),
            Propietario._limpiar_comuna(comuna),
            Propietario._limpiar_email(email),
        )

    @property
    def id_propietario(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_propietario

    @property
    def comuna(self) -> str:
        """Comuna donde vive (se usa para consultar su clima)."""
        return self.__comuna

    @comuna.setter
    def comuna(self, valor: str) -> None:
        """Obligatoria; se guarda normalizada ("los ángeles" -> "Los Ángeles")."""
        self.__comuna = self._limpiar_comuna(valor)

    @property
    def email(self) -> str:
        """Correo, o SIN_EMAIL ("") si no dejó uno."""
        return self.__email

    @email.setter
    def email(self, valor: str) -> None:
        """SIN_EMAIL ("") = sin correo. Si viene, se valida y queda en minúsculas;
        None u otro tipo -> DatosInvalidosError (validar_email exige texto)."""
        self.__email = self._limpiar_email(valor)

    @staticmethod
    def _limpiar_comuna(valor: object) -> str:
        return validar_comuna(valor)

    @staticmethod
    def _limpiar_email(valor: object) -> str:
        return SIN_EMAIL if valor == SIN_EMAIL else validar_email(valor)

    def tiene_email(self) -> bool:
        """True si dejó un correo."""
        return self.__email != SIN_EMAIL

    @property
    def mascotas(self) -> list["Mascota"]:
        """Copia de sus mascotas (la lista interna no se toca desde afuera)."""
        return list(self.__mascotas)

    def asociar_mascota(self, mascota: "Mascota") -> None:
        """Agrega una mascota a su lista (sin repetir)."""
        from models.mascota import Mascota  # aquí: arriba sería circular

        if not isinstance(mascota, Mascota):
            raise DatosInvalidosError("Debe proporcionarse una mascota válida.")
        if all(m.id_mascota != mascota.id_mascota for m in self.__mascotas):
            self.__mascotas.append(mascota)

    def obtener_historial_facturacion(self) -> int:
        """Total cobrado: suma las consultas COMPLETADAS de todas sus mascotas."""
        total = 0
        for mascota in self.__mascotas:
            for consulta in mascota.consultas:
                # Enum y no el texto "COMPLETADA": un error de tipeo lo marca Pylance
                if consulta.estado == EstadoConsulta.COMPLETADA:
                    total += consulta.calcular_costo_total_consulta()
        return total

    def obtener_rol(self) -> str:
        """Siempre 'Propietario'."""
        return "Propietario"
