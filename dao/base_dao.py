"""
Base de todos los DAO: guarda la conexión, crea la tabla, traduce los
errores de SQLite y arma objetos desde filas. Abstracta: cada hijo debe
escribir su crear_tabla().
"""

import json
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any, TypeVar

from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    PersistenciaError,
    ReferenciaIntegridadError,
    VetCareError,
)
from utils.mensajes import DATO_DANADO

# Errores de la BD que todo DAO atrapa y traduce con _traducir_error
ERRORES_BD = (sqlite3.Error, OverflowError)

# El número más grande que cabe en un INTEGER de SQLite (64 bits)
ID_MAXIMO = 2**63 - 1

# "Cualquier clase": _construir(Medicamento, ...) devuelve un Medicamento
T = TypeVar("T")


class BaseDAO(ABC):
    """Lo que todos los DAO necesitan, escrito una vez."""

    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión y crea la tabla si no existe."""
        self.__conexion_db = conexion_db
        self.crear_tabla()

    @abstractmethod
    def crear_tabla(self) -> None:
        """Crea la tabla del DAO (CREATE TABLE IF NOT EXISTS ... STRICT)."""

    # ------------------------------------------------------------------
    # AYUDANTES PARA LOS DAO HIJOS
    # ------------------------------------------------------------------
    @property
    def _conexion_db(self) -> ConexionDB:
        """La conexión, para que cada DAO hijo abra su 'with'."""
        return self.__conexion_db

    @staticmethod
    def _traducir_error(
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

    @staticmethod
    def _construir(clase: type[T], *valores: Any, **datos: Any) -> T:
        """Crea el objeto por su CONSTRUCTOR (vuelve a validar). Una fila dañada
        da PersistenciaError en vez de cerrar el programa."""
        try:
            return clase(*valores, **datos)
        except ValueError as error:
            raise PersistenciaError(DATO_DANADO) from error

    @staticmethod
    def _limpiar(validar: Callable[..., T], *datos: Any) -> T:
        """Datos de un registro NUEVO, limpios por el modelo (validar_datos)
        antes del INSERT; ValueError -> DatosInvalidosError."""
        try:
            return validar(*datos)
        except ValueError as error:
            raise DatosInvalidosError(str(error)) from error

    @staticmethod
    def _texto_a_fecha(texto: object) -> date:
        """'2015-03-15' -> date(2015, 3, 15) (SQLite guarda fechas como texto)."""
        try:
            return date.fromisoformat(str(texto))
        except ValueError as error:
            raise PersistenciaError(
                "Hay un registro con una fecha dañada en la base de datos."
            ) from error

    @staticmethod
    def _es_id_posible(id_buscado: object) -> bool:
        """Solo un int de 1 a ID_MAXIMO puede ser un ID. Sin revisar el tipo,
        "1 OR 1=1" cerraba el programa y True o 1.0 traían el registro 1."""
        if not isinstance(id_buscado, int) or isinstance(id_buscado, bool):
            return False
        return 0 < id_buscado <= ID_MAXIMO

    @classmethod
    def _ids_en_json(cls, ids: Iterable[object]) -> str | None:
        """IDs -> texto JSON '[2, 7]' para "IN (SELECT value FROM json_each(?))".
        La lista viaja como UN dato '?': el SQL no cambia con la cantidad.
        Descarta lo que no puede ser ID; None si no queda ninguno."""
        validos = sorted({i for i in ids if cls._es_id_posible(i)})
        return json.dumps(validos) if validos else None
