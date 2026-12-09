"""Persona: datos comunes de propietarios y veterinarios."""

from abc import ABC, abstractmethod
from utils.validaciones import (
    validar_nombre_persona,
    validar_rut,
    validar_telefono,
)


class Persona(ABC):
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
        self.__rut = self._limpiar_rut(valor)

    @property
    def nombre(self) -> str:
        """Nombre(s) de pila."""
        return self.__nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        """Solo letras, espacios, - y ' (María Paz sí; Juan3 no)."""
        self.__nombre = self._limpiar_nombre(valor)

    @property
    def apellido(self) -> str:
        """Apellido(s)."""
        return self.__apellido

    @apellido.setter
    def apellido(self, valor: str) -> None:
        """Mismas reglas que el nombre."""
        self.__apellido = self._limpiar_apellido(valor)

    @property
    def telefono(self) -> str:
        """Teléfono de 9 dígitos."""
        return self.__telefono

    @telefono.setter
    def telefono(self, valor: str) -> None:
        """Exactamente 9 dígitos (ej: 912345678)."""
        self.__telefono = self._limpiar_telefono(valor)

    @staticmethod
    def _validar_datos_persona(
        rut: str, nombre: str, apellido: str, telefono: str
    ) -> tuple[str, str, str, str]:
        """Los 4 datos comunes, limpios (para validar_datos de las hijas)."""
        return (
            Persona._limpiar_rut(rut),
            Persona._limpiar_nombre(nombre),
            Persona._limpiar_apellido(apellido),
            Persona._limpiar_telefono(telefono),
        )

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_rut(valor: object) -> str:
        return validar_rut(valor)

    @staticmethod
    def _limpiar_nombre(valor: object) -> str:
        return validar_nombre_persona(valor, "nombre")

    @staticmethod
    def _limpiar_apellido(valor: object) -> str:
        return validar_nombre_persona(valor, "apellido")

    @staticmethod
    def _limpiar_telefono(valor: object) -> str:
        return validar_telefono(valor)

    @property
    def nombre_completo(self) -> str:
        """Nombre + apellido."""
        return f"{self.nombre} {self.apellido}"

    @abstractmethod
    def obtener_rol(self) -> str:
        """'Propietario' o 'Veterinario' (cada hija lo define)."""
        pass
