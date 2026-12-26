"""Ayudantes comunes de los servicios: funciones y no una clase base, porque
no guardan datos. Cada servicio importa solo las que usa."""

from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

from exceptions import DatosInvalidosError, ElementoNoEncontradoError

if TYPE_CHECKING:
    # Solo para el tipo: no todos los servicios trabajan con personas
    from models import Persona

# "Cualquier tipo": buscar_o_none(dao.obtener_por_id_estricto, 1) -> Medicamento
T = TypeVar("T")


def buscar_o_none(leer: Callable[[int], T], id_buscado: object) -> T | None:
    """Lo lee con el DAO; si no existe (o el ID no es int) devuelve None."""
    if not isinstance(id_buscado, int) or isinstance(id_buscado, bool):
        return None
    try:
        return leer(id_buscado)
    except ElementoNoEncontradoError:
        return None


def obtener(leer: Callable[[int], T], id_buscado: object, mensaje: str) -> T:
    """Lo lee con el DAO, o ElementoNoEncontradoError con ese mensaje."""
    encontrado = buscar_o_none(leer, id_buscado)
    if encontrado is None:
        raise ElementoNoEncontradoError(mensaje)
    return encontrado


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
