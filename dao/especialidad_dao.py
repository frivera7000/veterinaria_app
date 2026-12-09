"""
DAO del catálogo de especialidades (tabla ESPECIALIDAD).

Solo se carga y se lee: cambiar 'atiende_exoticos' rompería la regla de
exóticos de los veterinarios ya asignados.
"""

import sqlite3

from dao.base_dao import ERRORES_BD, BaseDAO
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Especialidad
from utils.mensajes import NO_EXISTE_CON_ID


class EspecialidadDAO(BaseDAO):
    """Carga y lee el catálogo de especialidades."""

    def crear_tabla(self) -> None:
        """Crea la tabla ESPECIALIDAD si no existe."""
        ddl = """
            CREATE TABLE IF NOT EXISTS ESPECIALIDAD (
                id_especialidad     INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_especialidad TEXT    NOT NULL,
                es_quirurgica       INTEGER NOT NULL,
                atiende_exoticos    INTEGER NOT NULL,
                CONSTRAINT chk_nombre CHECK (
                    nombre_especialidad = upper(nombre_especialidad)
                    AND nombre_especialidad NOT GLOB '*[^ -~]*'
                    AND nombre_especialidad GLOB '*[A-Z]*'
                ),
                CONSTRAINT chk_quirurgica CHECK (es_quirurgica IN (0, 1)),
                CONSTRAINT chk_exoticos CHECK (atiende_exoticos IN (0, 1))
            ) STRICT;
        """
        try:
            with self._conexion_db.obtener_conexion() as conn:
                conn.execute(ddl)
        except ERRORES_BD as error:
            raise self._traducir_error(
                error, "preparar la tabla de especialidades"
            ) from error

    def cargar_catalogo(self, especialidades: list[Especialidad]) -> None:
        """Inserta solo las que FALTAN (como EspecieDAO.cargar_catalogo)."""
        for especialidad in especialidades:
            if especialidad.id_especialidad is None:
                raise PersistenciaError(
                    f"La especialidad '{especialidad.nombre_especialidad}' "
                    "del catálogo no tiene ID."
                )
        sql = """
            INSERT INTO ESPECIALIDAD
                (id_especialidad, nombre_especialidad, es_quirurgica,
                 atiende_exoticos)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (id_especialidad) DO NOTHING;
        """
        try:
            with self._conexion_db.obtener_conexion() as conn:
                for especialidad in especialidades:
                    conn.execute(
                        sql,
                        (
                            especialidad.id_especialidad,
                            especialidad.nombre_especialidad,
                            int(especialidad.es_quirurgica),
                            int(especialidad.atiende_exoticos),
                        ),
                    )
        except ERRORES_BD as error:
            raise self._traducir_error(
                error, "cargar el catálogo de especialidades"
            ) from error

    def listar_todas(self) -> list[Especialidad]:
        """Todas, ordenadas por ID."""
        sql = """
            SELECT id_especialidad, nombre_especialidad, es_quirurgica,
                   atiende_exoticos
            FROM ESPECIALIDAD
            ORDER BY id_especialidad;
        """
        try:
            with self._conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql).fetchall()
        except ERRORES_BD as error:
            raise self._traducir_error(error, "leer las especialidades") from error
        return [self._fila_a_especialidad(fila) for fila in filas]

    def obtener_por_id_estricto(self, id_especialidad: int) -> Especialidad:
        """La especialidad con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if self._es_id_posible(id_especialidad):
            sql = """
                SELECT id_especialidad, nombre_especialidad, es_quirurgica,
                       atiende_exoticos
                FROM ESPECIALIDAD
                WHERE id_especialidad = ?;
            """
            try:
                with self._conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_especialidad,)).fetchone()
            except ERRORES_BD as error:
                raise self._traducir_error(error, "leer la especialidad") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La especialidad", id=id_especialidad)
            )
        return self._fila_a_especialidad(fila)

    @staticmethod
    def _fila_a_especialidad(fila: sqlite3.Row) -> Especialidad:
        """Fila -> Especialidad (estático: VeterinarioDAO también lo usa)."""
        return BaseDAO._construir(
            Especialidad,
            nombre_especialidad=fila["nombre_especialidad"],
            es_quirurgica=fila["es_quirurgica"] == 1,
            atiende_exoticos=fila["atiende_exoticos"] == 1,
            id_especialidad=fila["id_especialidad"],
        )
