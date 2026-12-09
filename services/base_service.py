"""BaseService: ayudantes comunes de los servicios de la clínica."""

from collections.abc import Callable
from typing import TypeVar

from exceptions import DatosInvalidosError, ElementoNoEncontradoError
from models import Persona

# "Cualquier tipo": _buscar_o_none(dao.obtener_por_id_estricto, 1) -> Medicamento
T = TypeVar("T")


class BaseService:
    """Lo que TODOS los servicios repiten (DRY). Cada servicio hijo recibe
    solo los DAO de su tema (inyectados) y no guarda listas: la BD es la única
    fuente de verdad. Cada operación: LEER con el DAO -> REGLAS en memoria ->
    GUARDAR con el DAO; si una regla falla, no se guarda nada."""

    @staticmethod
    def _validar_datos(validar: Callable[..., T], *datos: object) -> T:
        """Limpia los datos de algo NUEVO con su modelo (validar_datos), antes
        de revisar reglas y guardar; ValueError -> DatosInvalidosError."""
        try:
            return validar(*datos)
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

    @staticmethod
    def _buscar_o_none(obtener: Callable[[int], T], id_buscado: object) -> T | None:
        """Lo busca con el DAO; si no existe (o el ID no es int) devuelve None."""
        if not isinstance(id_buscado, int) or isinstance(id_buscado, bool):
            return None
        try:
            return obtener(id_buscado)
        except ElementoNoEncontradoError:
            return None

    @classmethod
    def _obtener(
        cls, obtener: Callable[[int], T], id_buscado: object, mensaje: str
    ) -> T:
        """Lo busca con el DAO, o ElementoNoEncontradoError con ese mensaje."""
        encontrado = cls._buscar_o_none(obtener, id_buscado)
        if encontrado is None:
            raise ElementoNoEncontradoError(mensaje)
        return encontrado

    @staticmethod
    def _cambiar_datos_persona(
        persona: Persona, rut: str, nombre: str, apellido: str, telefono: str
    ) -> None:
        """Cambia los 4 datos de una persona (propietario o veterinario)."""
        try:
            persona.rut = rut
            persona.nombre = nombre
            persona.apellido = apellido
            persona.telefono = telefono
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
