"""
DAO del catálogo de especies (tabla ESPECIE). IDs fijos (PERRO = 1) porque
mascotas y veterinarios apuntan a ellos. Sin eliminar.
"""

import sqlite3

from dao.base_dao import ERRORES_BD, BaseDAO
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Especie
from utils.mensajes import NO_EXISTE_CON_ID


class EspecieDAO(BaseDAO):
    """Carga, lee y actualiza el catálogo de especies."""

    def crear_tabla(self) -> None:
        """Crea la tabla ESPECIE si no existe."""
        # SQLite no tiene booleano: 1 o 0 con CHECK
        ddl = """
            CREATE TABLE IF NOT EXISTS ESPECIE (
                id_especie      INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_especie  TEXT    NOT NULL,
                es_exotica      INTEGER NOT NULL,
                edad_geriatrica INTEGER NOT NULL,
                CONSTRAINT chk_nombre CHECK (
                    nombre_especie = upper(nombre_especie)
                    AND nombre_especie NOT GLOB '*[^ -~]*'
                    AND nombre_especie GLOB '*[A-Z]*'
                ),
                CONSTRAINT chk_exotica CHECK (es_exotica IN (0, 1)),
                CONSTRAINT chk_edad CHECK (edad_geriatrica > 0)
            ) STRICT;
        """
        try:
            with self._conexion_db.obtener_conexion() as conn:
                conn.execute(ddl)
        except ERRORES_BD as error:
            raise self._traducir_error(
                error, "preparar la tabla de especies"
            ) from error

    # ------------------------------------------------------------------
    # C: cargar el catálogo
    # ------------------------------------------------------------------
    def cargar_catalogo(self, especies: list[Especie]) -> None:
        """Inserta solo las especies que FALTAN (no pisa cambios: si la edad
        de PERRO se cambió a 8, sigue en 8).

        ON CONFLICT DO NOTHING y no INSERT OR IGNORE: este último también se
        salta en silencio un CHECK roto.
        """
        # Todas con ID, revisado ANTES de abrir la sesión (sin cargas a medias)
        for especie in especies:
            if especie.id_especie is None:
                raise PersistenciaError(
                    f"La especie '{especie.nombre_especie}' del catálogo no tiene ID."
                )
        sql = """
            INSERT INTO ESPECIE
                (id_especie, nombre_especie, es_exotica, edad_geriatrica)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (id_especie) DO NOTHING;
        """
        # Una sesión = una transacción: entran todas o ninguna
        try:
            with self._conexion_db.obtener_conexion() as conn:
                for especie in especies:
                    conn.execute(
                        sql,
                        (
                            especie.id_especie,
                            especie.nombre_especie,
                            int(especie.es_exotica),  # True -> 1, False -> 0
                            especie.edad_geriatrica,
                        ),
                    )
        except ERRORES_BD as error:
            raise self._traducir_error(
                error, "cargar el catálogo de especies"
            ) from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_todas(self) -> list[Especie]:
        """Todas, ordenadas por ID."""
        sql = """
            SELECT id_especie, nombre_especie, es_exotica, edad_geriatrica
            FROM ESPECIE
            ORDER BY id_especie;
        """
        try:
            with self._conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql).fetchall()
        except ERRORES_BD as error:
            raise self._traducir_error(error, "leer las especies") from error
        return [self._fila_a_especie(fila) for fila in filas]

    def obtener_por_id_estricto(self, id_especie: int) -> Especie:
        """La especie con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if self._es_id_posible(id_especie):
            sql = """
                SELECT id_especie, nombre_especie, es_exotica, edad_geriatrica
                FROM ESPECIE
                WHERE id_especie = ?;
            """
            try:
                with self._conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_especie,)).fetchone()
            except ERRORES_BD as error:
                raise self._traducir_error(error, "leer la especie") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La especie", id=id_especie)
            )
        return self._fila_a_especie(fila)

    # ------------------------------------------------------------------
    # U
    # ------------------------------------------------------------------
    def actualizar(self, especie: Especie) -> None:
        """Guarda todos los campos. Qué se puede cambiar (solo la edad
        geriátrica) lo decide el servicio."""
        sql = """
            UPDATE ESPECIE
            SET nombre_especie = ?, es_exotica = ?, edad_geriatrica = ?
            WHERE id_especie = ?;
        """
        try:
            with self._conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        especie.nombre_especie,
                        int(especie.es_exotica),
                        especie.edad_geriatrica,
                        especie.id_especie,
                    ),
                )
        except ERRORES_BD as error:
            raise self._traducir_error(error, "actualizar la especie") from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La especie", id=especie.id_especie)
            )

    # ------------------------------------------------------------------
    # AYUDANTE INTERNO
    # ------------------------------------------------------------------
    @staticmethod
    def _fila_a_especie(fila: sqlite3.Row) -> Especie:
        """Fila -> Especie (estático: VeterinarioDAO también lo usa)."""
        # "== 1" y no bool(): bool(5) también daría True
        return BaseDAO._construir(
            Especie,
            nombre_especie=fila["nombre_especie"],
            es_exotica=fila["es_exotica"] == 1,
            edad_geriatrica=fila["edad_geriatrica"],
            id_especie=fila["id_especie"],
        )
