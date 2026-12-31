"""Ayudantes comunes de los DAO: traducen los errores de SQLite y convierten
filas en objetos. Funciones y no una clase base, porque no guardan datos."""

import json
import sqlite3
from collections.abc import Iterable
from datetime import date, time
from typing import Any, TypeVar

from exceptions import (
    ElementoDuplicadoError,
    PersistenciaError,
    ReferenciaIntegridadError,
    VetCareError,
)
from utils.mensajes import DATO_DANADO
from utils.validaciones import convertir_fecha_iso, convertir_hora

# Errores de la BD que todo DAO atrapa y traduce con traducir_error
ERRORES_BD = (sqlite3.Error, OverflowError)

# El número más grande que cabe en un INTEGER de SQLite (64 bits)
ID_MAXIMO = 2**63 - 1

# "Cualquier clase": construir(Medicamento, ...) devuelve un Medicamento
T = TypeVar("T")


def traducir_error(
    error: Exception,
    accion: str,
    duplicado: str | None = None,
    referencia: str | None = None,
) -> VetCareError:
    """Convierte un error de SQLite en uno nuestro (el DAO hace el raise).

    accion: qué se intentaba (para el mensaje); duplicado / referencia:
    mensajes para UNIQUE / FOREIGN KEY. El mensaje no muestra detalles de
    la BD (pistas para un atacante); el original queda en __cause__.
    """
    if isinstance(error, sqlite3.IntegrityError):
        # UNIQUE, o PK compuesta de una tabla intermedia (mismo par dos veces)
        if error.sqlite_errorname in (
            "SQLITE_CONSTRAINT_UNIQUE",
            "SQLITE_CONSTRAINT_PRIMARYKEY",
        ):
            return ElementoDuplicadoError(
                duplicado or f"No se pudo {accion}: ese dato ya existe."
            )
        if error.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY":
            return ReferenciaIntegridadError(
                referencia
                or f"No se pudo {accion}: hay datos relacionados que lo impiden."
            )
        # CHECK, NOT NULL o tipo equivocado (STRICT)
        return PersistenciaError(
            f"No se pudo {accion}: la base de datos rechazó los datos."
        )
    # Archivo bloqueado o dañado, o un número que no cabe en 64 bits
    return PersistenciaError(
        f"No se pudo {accion} por un problema con la base de datos."
    )


def construir(clase: type[T], *valores: Any, **datos: Any) -> T:
    """Crea el objeto por su CONSTRUCTOR (vuelve a validar). Una fila dañada
    da PersistenciaError en vez de cerrar el programa."""
    try:
        return clase(*valores, **datos)
    # TypeError: al constructor le falta o le sobra un dato, o no pudo operar
    # con su tipo. La causa real queda en __cause__
    except (ValueError, TypeError) as error:
        raise PersistenciaError(DATO_DANADO) from error


def texto_a_fecha(texto: object) -> date:
    """'2015-03-15' -> date(2015, 3, 15) (SQLite guarda fechas como texto)."""
    try:
        return convertir_fecha_iso(texto)
    except ValueError as error:
        raise PersistenciaError(
            "Hay un registro con una fecha dañada en la base de datos."
        ) from error


def texto_a_hora(texto: object) -> time:
    """'09:30' -> time(9, 30) (SQLite guarda horas como texto)."""
    try:
        return convertir_hora(texto)
    except ValueError as error:
        raise PersistenciaError(
            "Hay un registro con una hora dañada en la base de datos."
        ) from error


def es_id_posible(id_buscado: object) -> bool:
    """Solo un int de 1 a ID_MAXIMO puede ser un ID. Sin revisar el tipo,
    "1 OR 1=1" cerraba el programa y True o 1.0 traían el registro 1."""
    if not isinstance(id_buscado, int) or isinstance(id_buscado, bool):
        return False
    return 0 < id_buscado <= ID_MAXIMO


def ids_en_json(ids: Iterable[object]) -> str:
    """IDs -> texto JSON '[2, 7]' para "IN (SELECT value FROM json_each(?))".
    La lista viaja como UN dato '?': el SQL no cambia con la cantidad.
    Descarta lo que no puede ser ID; si no queda ninguno, '[]' (no trae nada)."""
    return json.dumps(sorted({i for i in ids if es_id_posible(i)}))
