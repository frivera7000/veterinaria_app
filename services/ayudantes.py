"""Ayudantes comunes de los servicios: funciones y no una clase base, porque
no guardan datos. Cada servicio importa solo las que usa."""

from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

from exceptions import DatosInvalidosError, ElementoNoEncontradoError

if TYPE_CHECKING:
    # Solo para el tipo: no todos los servicios trabajan con personas
    from models import Persona

# "Cualquier tipo": obtener(dao.obtener_por_id_estricto, 1, "...") -> Medicamento
T = TypeVar("T")


def obtener(leer: Callable[[int], T], id_buscado: int, mensaje: str) -> T:
    """Lo lee con el DAO; si no existe, ElementoNoEncontradoError con ese
    mensaje. Es la que usan las reglas. (Un ID que no es int lo rechaza el
    DAO: es_id_posible.)"""
    try:
        return leer(id_buscado)
    except ElementoNoEncontradoError as error:
        raise ElementoNoEncontradoError(mensaje) from error


def buscar_o_none(leer: Callable[[int], T], id_buscado: int) -> T | None:
    """Como obtener, pero None si no existe. SOLO para los buscar_* que llaman
    las pantallas: ahí "no está" es una respuesta normal."""
    try:
        return obtener(leer, id_buscado, "")
    except ElementoNoEncontradoError:
        return None


def cambiar_datos_persona(
    persona: "Persona", rut: str, nombre: str, apellido: str, telefono: str
) -> None:
    """Cambia los 4 datos de una persona (propietario o veterinario)."""
    try:
        persona.rut = rut
        persona.nombre = nombre
        persona.apellido = apellido
        persona.telefono = telefono
    except ValueError as e:
        raise DatosInvalidosError(str(e)) from e
