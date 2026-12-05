"""Persona: datos comunes de propietarios y veterinarios."""

from abc import abstractmethod
from models.entidad import Entidad
from models.validaciones import (
    validar_nombre_persona,
    validar_rut,
    validar_telefono,
)


class Persona(Entidad):
    """Abstracta: siempre es un Propietario o un Veterinario (cada rol tiene
    su propio ID y su tabla)."""

    def __init__(self, rut: str, nombre: str, apellido: str, telefono: str) -> None:
        """Asigna los datos pasando por los setters (que validan)."""
        self.rut = rut
        self.nombre = nombre
        self.apellido = apellido
        self.telefono = telefono

    @property
    def rut(self) -> str:
        """RUT normalizado ('12345678-5')."""
        return self.__rut

    @rut.setter
    def rut(self, valor: str) -> None:
        """Valida el dígito verificador y lo guarda normalizado."""
        self.__rut = validar_rut(valor)

    @property
    def nombre(self) -> str:
        """Nombre(s) de pila."""
        return self.__nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        """Solo letras, espacios, - y ' (María Paz sí; Juan3 no)."""
        self.__nombre = validar_nombre_persona(valor, "nombre")

    @property
    def apellido(self) -> str:
        """Apellido(s)."""
        return self.__apellido

    @apellido.setter
    def apellido(self, valor: str) -> None:
        """Mismas reglas que el nombre."""
        self.__apellido = validar_nombre_persona(valor, "apellido")

    @property
    def telefono(self) -> str:
        """Teléfono de 9 dígitos."""
        return self.__telefono

    @telefono.setter
    def telefono(self, valor: str) -> None:
        """Exactamente 9 dígitos (ej: 912345678)."""
        self.__telefono = validar_telefono(valor)

    @property
    def nombre_completo(self) -> str:
        """Nombre + apellido."""
        return f"{self.nombre} {self.apellido}"

    @abstractmethod
    def obtener_rol(self) -> str:
        """'Propietario' o 'Veterinario' (cada hija lo define)."""
        pass
