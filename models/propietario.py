"""Propietario: dueño de mascotas."""

from typing import TYPE_CHECKING
from models.persona import Persona
from models.estadoconsulta import EstadoConsulta
from utils.validaciones import validar_comuna, validar_email, validar_id_nuevo

if TYPE_CHECKING:
    # Solo para las anotaciones (evita un import circular)
    from models.mascota import Mascota


class Propietario(Persona):
    """Persona dueña de mascotas; suma lo que se le ha cobrado."""

    def __init__(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: str | None = None,
        id_propietario: int | None = None,
    ) -> None:
        """Crea el propietario; el ID llega solo al leerlo de la BD."""
        super().__init__(rut, nombre, apellido, telefono)
        self.comuna = comuna
        self.email = email
        self.__mascotas: list["Mascota"] = []
        self.__id_propietario: int | None = None
        if id_propietario is not None:
            self.asignar_id(id_propietario)

    @property
    def id_propietario(self) -> int | None:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_propietario

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez (sin setter a propósito)."""
        self.__id_propietario = validar_id_nuevo(
            self.__id_propietario, valor, "ID del propietario"
        )

    @property
    def comuna(self) -> str:
        """Comuna donde vive (se usa para consultar su clima)."""
        return self.__comuna

    @comuna.setter
    def comuna(self, valor: str) -> None:
        """Obligatoria; se guarda normalizada ("los ángeles" -> "Los Ángeles")."""
        self.__comuna = validar_comuna(valor)

    @property
    def email(self) -> str | None:
        """Correo, o None si no dejó uno."""
        return self.__email

    @email.setter
    def email(self, valor: str | None) -> None:
        """Opcional: None = sin email. Si viene, se valida y queda en minúsculas."""
        self.__email = None if valor is None else validar_email(valor)

    @property
    def mascotas(self) -> list["Mascota"]:
        """Copia de sus mascotas (la lista interna no se toca desde afuera)."""
        return list(self.__mascotas)

    def asociar_mascota(self, mascota: "Mascota") -> None:
        """Agrega una mascota a su lista (sin repetir)."""
        if mascota is None:
            raise ValueError("La mascota no puede ser nula.")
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
