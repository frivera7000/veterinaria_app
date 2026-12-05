"""
Base de todos los DAO: guarda la conexión, crea la tabla, traduce los
errores de SQLite y arma objetos desde filas. Abstracta: cada hijo debe
escribir su crear_tabla().
"""

import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import date
from typing import Any, Iterator, Optional, Type, TypeVar

from database import ConexionDB
from exceptions import (
    ElementoDuplicadoError,
    PersistenciaError,
    ReferenciaIntegridadError,
)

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
    @contextmanager
    def _abrir_sesion(
        self,
        accion: str,
        duplicado: Optional[str] = None,
        referencia: Optional[str] = None,
    ) -> Iterator[sqlite3.Connection]:
        """Conexión que traduce los errores de SQLite a los nuestros.

        accion: qué se intentaba (para el mensaje); duplicado / referencia:
        mensajes para UNIQUE / FOREIGN KEY. El mensaje no muestra detalles de
        la BD (pistas para un atacante); el original queda en __cause__.
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                yield conn
        except sqlite3.IntegrityError as error:
            # UNIQUE, o PK compuesta de una tabla intermedia (mismo par dos veces)
            if error.sqlite_errorname in (
                "SQLITE_CONSTRAINT_UNIQUE",
                "SQLITE_CONSTRAINT_PRIMARYKEY",
            ):
                raise ElementoDuplicadoError(
                    duplicado or f"No se pudo {accion}: ese dato ya existe."
                ) from error
            if error.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY":
                raise ReferenciaIntegridadError(
                    referencia
                    or f"No se pudo {accion}: hay datos relacionados que lo impiden."
                ) from error
            # CHECK, NOT NULL o tipo equivocado (STRICT)
            raise PersistenciaError(
                f"No se pudo {accion}: la base de datos rechazó los datos."
            ) from error
        except (sqlite3.Error, OverflowError) as error:
            # Archivo bloqueado o dañado, o un número que no cabe en 64 bits
            raise PersistenciaError(
                f"No se pudo {accion} por un problema con la base de datos."
            ) from error

    @staticmethod
    def _construir(clase: Type[T], **datos: Any) -> T:
        """Crea el objeto por su CONSTRUCTOR (vuelve a validar). Una fila dañada
        da PersistenciaError en vez de cerrar el programa."""
        try:
            return clase(**datos)
        except ValueError as error:
            raise PersistenciaError(
                "Hay un registro con datos dañados en la base de datos."
            ) from error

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
