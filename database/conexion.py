"""
Conexión a SQLite: abre, confirma, revierte y cierra. No conoce tablas ni
modelos (eso es de los DAO).
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Union

# Ruta ABSOLUTA: una relativa crearía otra BD vacía si se ejecuta desde otra
# carpeta
RUTA_DB_POR_DEFECTO = Path(__file__).resolve().parent / "clinica_vetcare.db"


class ConexionDB:
    """Entrega conexiones con transacción automática."""

    def __init__(self, ruta_db: Union[str, Path] = RUTA_DB_POR_DEFECTO) -> None:
        """Guarda la ruta (el programa usa la de por defecto; los tests, una
        temporal)."""
        self.__ruta_db = Path(ruta_db)

    @property
    def ruta_db(self) -> Path:
        """Ruta del archivo .db."""
        return self.__ruta_db

    @contextmanager
    def obtener_conexion(self) -> Iterator[sqlite3.Connection]:
        """Conexión para un 'with'; todo el bloque es UNA transacción:
        bien -> commit, error -> rollback, siempre -> close."""
        conn = sqlite3.connect(self.__ruta_db)
        try:
            # Columnas por nombre (fila["precio"])
            conn.row_factory = sqlite3.Row
            # SQLite trae las FOREIGN KEY apagadas: activarlas en CADA conexión
            conn.execute("PRAGMA foreign_keys = ON;")
            yield conn
            conn.commit()
        # BaseException y no Exception: Ctrl+C (KeyboardInterrupt) no es un
        # Exception y también debe deshacer la transacción
        except BaseException:
            conn.rollback()
            raise  # relanza el MISMO error, con su traza original
        finally:
            conn.close()
