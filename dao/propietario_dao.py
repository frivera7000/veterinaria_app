"""
DAO de los propietarios (tabla PROPIETARIO). Solo conoce su tabla: las
mascotas las junta el servicio con MascotaDAO.
"""

import sqlite3
from collections.abc import Iterable

from dao.ayudantes import (
    ERRORES_BD,
    construir,
    es_id_posible,
    ids_en_json,
    traducir_error,
)
from database import ConexionDB
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Propietario
from utils.validaciones import SIN_EMAIL
from utils.mensajes import ID_NO_ENTREGADO, NO_EXISTE_CON_ID, PROPIETARIO_RUT_DUPLICADO


class PropietarioDAO:
    """CRUD de propietarios (también por RUT)."""

    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión (la tabla la crea crear_tablas, en main.py)."""
        self.__conexion_db = conexion_db

    def crear_tabla(self) -> None:
        """Crea la tabla PROPIETARIO si no existe."""
        # rut y telefono TEXT: el RUT puede terminar en K y un número perdería
        # ceros a la izquierda. chk_rut revisa solo la FORMA (el DV, el modelo)
        ddl = """
            CREATE TABLE IF NOT EXISTS PROPIETARIO (
                id_propietario INTEGER PRIMARY KEY AUTOINCREMENT,
                rut            TEXT    NOT NULL UNIQUE,
                nombre         TEXT    NOT NULL,
                apellido       TEXT    NOT NULL,
                telefono       TEXT    NOT NULL,
                comuna         TEXT    NOT NULL,
                email          TEXT    NOT NULL DEFAULT '',
                CONSTRAINT chk_rut CHECK (
                    rut GLOB '[0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9K]'
                    OR rut GLOB '[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9K]'
                ),
                CONSTRAINT chk_nombre CHECK (
                    trim(nombre) <> '' AND nombre NOT GLOB '*[0-9]*'
                ),
                CONSTRAINT chk_apellido CHECK (
                    trim(apellido) <> '' AND apellido NOT GLOB '*[0-9]*'
                ),
                CONSTRAINT chk_telefono CHECK (
                    length(telefono) = 9 AND telefono NOT GLOB '*[^0-9]*'
                ),
                CONSTRAINT chk_comuna CHECK (
                    trim(comuna) <> '' AND comuna NOT GLOB '*[0-9]*'
                ),
                -- '' = no dejó correo (sin NULL); si viene, revisa la FORMA
                -- básica (el formato completo lo valida el modelo)
                CONSTRAINT chk_email CHECK (
                    email = '' OR (
                        email = lower(email)
                        AND email GLOB '?*@?*.?*'
                        AND email NOT GLOB '* *'
                    )
                )
            ) STRICT;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar la tabla de propietarios") from error

    # ------------------------------------------------------------------
    # C
    # ------------------------------------------------------------------
    def insertar(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: str = SIN_EMAIL,
    ) -> Propietario:
        """Guarda un propietario nuevo y lo DEVUELVE armado con el ID de la BD
        (el objeto nace ya guardado: nunca existe sin ID)."""
        datos = Propietario.validar_datos(
            rut, nombre, apellido, telefono, comuna, email
        )
        sql = """
            INSERT INTO PROPIETARIO (rut, nombre, apellido, telefono, comuna, email)
            VALUES (?, ?, ?, ?, ?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                id_nuevo = conn.execute(sql, datos).lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                # Dentro del with: si algo falla, el INSERT se deshace
                return construir(Propietario, id_nuevo, *datos)
        except ERRORES_BD as error:
            raise traducir_error(
                error, "guardar el propietario", duplicado=PROPIETARIO_RUT_DUPLICADO
            ) from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_todos(self) -> list[Propietario]:
        """Todos, por ID (por apellido, SQLite pondría "Ávila" tras "Zúñiga")."""
        sql = """
            SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
            FROM PROPIETARIO
            ORDER BY id_propietario;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los propietarios") from error
        return [self._fila_a_propietario(fila) for fila in filas]

    def listar_por_ids(self, ids: Iterable[int]) -> list[Propietario]:
        """Solo los propietarios con esos IDs (los que no existen no vienen)."""
        ids_json = ids_en_json(ids)
        if ids_json is None:
            return []
        sql = """
            SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
            FROM PROPIETARIO
            WHERE id_propietario IN (SELECT value FROM json_each(?))
            ORDER BY id_propietario;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (ids_json,)).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los propietarios") from error
        return [self._fila_a_propietario(fila) for fila in filas]

    def obtener_por_id_estricto(self, id_propietario: int) -> Propietario:
        """El propietario con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if es_id_posible(id_propietario):
            sql = """
                SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
                FROM PROPIETARIO
                WHERE id_propietario = ?;
            """
            try:
                with self.__conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_propietario,)).fetchone()
            except ERRORES_BD as error:
                raise traducir_error(error, "leer el propietario") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El propietario", id=id_propietario)
            )
        return self._fila_a_propietario(fila)

    def obtener_por_rut_estricto(self, rut: str) -> Propietario:
        """El propietario con ese RUT (normalizado), o ElementoNoEncontradoError."""
        sql = """
            SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
            FROM PROPIETARIO
            WHERE rut = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                fila = conn.execute(sql, (rut,)).fetchone()
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar el propietario") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                f"No se encontró un propietario con el RUT '{rut}'."
            )
        return self._fila_a_propietario(fila)

    def existe_rut(self, rut: str) -> bool:
        """¿Hay un propietario con ese RUT (normalizado)?"""
        sql = "SELECT EXISTS (SELECT 1 FROM PROPIETARIO WHERE rut = ?);"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                respuesta = conn.execute(sql, (rut,)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar el propietario") from error
        return respuesta == 1

    # ------------------------------------------------------------------
    # U
    # ------------------------------------------------------------------
    def actualizar(self, propietario: Propietario) -> None:
        """Guarda todos los datos, incluido el RUT (las mascotas siguen unidas
        por el ID)."""
        sql = """
            UPDATE PROPIETARIO
            SET rut = ?, nombre = ?, apellido = ?, telefono = ?, comuna = ?,
                email = ?
            WHERE id_propietario = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        propietario.rut,
                        propietario.nombre,
                        propietario.apellido,
                        propietario.telefono,
                        propietario.comuna,
                        propietario.email,
                        propietario.id_propietario,
                    ),
                )
        except ERRORES_BD as error:
            raise traducir_error(
                error, "actualizar el propietario", duplicado=PROPIETARIO_RUT_DUPLICADO
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(
                    elemento="El propietario", id=propietario.id_propietario
                )
            )

    # ------------------------------------------------------------------
    # D
    # ------------------------------------------------------------------
    def eliminar(self, id_propietario: int) -> None:
        """Borra un propietario sin mascotas (con mascotas, la FK lo impide)."""
        sql = "DELETE FROM PROPIETARIO WHERE id_propietario = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_propietario,))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "eliminar el propietario",
                referencia=(
                    "No se puede eliminar el propietario: tiene mascotas registradas."
                ),
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El propietario", id=id_propietario)
            )

    # ------------------------------------------------------------------
    # AYUDANTE INTERNO
    # ------------------------------------------------------------------
    def _fila_a_propietario(self, fila: sqlite3.Row) -> Propietario:
        """Fila -> Propietario (sin mascotas; el modelo revalida el RUT)."""
        return construir(
            Propietario,
            rut=fila["rut"],
            nombre=fila["nombre"],
            apellido=fila["apellido"],
            telefono=fila["telefono"],
            comuna=fila["comuna"],
            email=fila["email"],
            id_propietario=fila["id_propietario"],
        )
