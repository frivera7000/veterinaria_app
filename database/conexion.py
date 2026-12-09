"""
Conexión a SQLite: abre, confirma, revierte y cierra. No conoce tablas ni
modelos (eso es de los DAO).
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from exceptions import PersistenciaError

# Ruta ABSOLUTA: una relativa crearía otra BD vacía si se ejecuta desde otra
# carpeta
RUTA_DB_POR_DEFECTO = Path(__file__).resolve().parent / "clinica_vetcare.db"


class ConexionDB:
    """Entrega conexiones con transacción automática."""

    def __init__(self, ruta_db: str | Path = RUTA_DB_POR_DEFECTO) -> None:
        """Guarda la ruta (el programa usa la de por defecto; los tests, una
        temporal)."""
        self.__ruta_db = Path(ruta_db)

    @property
    def ruta_db(self) -> Path:
        """Ruta del archivo .db."""
        return self.__ruta_db

    @contextmanager
    def obtener_conexion(self):
        """Conexión para un 'with'; todo el bloque es UNA transacción:
        bien -> commit, error -> rollback, siempre -> close. Sin tipo de
        retorno, como en el ejemplo de clases: @contextmanager ya lo define."""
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

    def revisar_integridad(self) -> bool:
        """True si el archivo .db está sano (para la auditoría). quick_check
        revisa la estructura del archivo sin leer cada fila (rápido).
        Si ni siquiera se puede abrir, PersistenciaError."""
        try:
            with self.obtener_conexion() as conn:
                fila = conn.execute("PRAGMA quick_check;").fetchone()
        except sqlite3.Error as error:
            # Sin detalles técnicos para el usuario (CWE-209)
            raise PersistenciaError(
                "No se pudo abrir la base de datos (archivo dañado o bloqueado)."
            ) from error
        # Responde una fila 'ok' si está sana; si no, la lista de problemas
        return fila is not None and fila[0] == "ok"
