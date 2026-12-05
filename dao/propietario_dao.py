"""
DAO de los propietarios (tabla PROPIETARIO). Solo conoce su tabla: las
mascotas las junta el servicio con MascotaDAO.
"""

import sqlite3
from typing import List

from dao.base_dao import BaseDAO
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Propietario

_MENSAJE_RUT_DUPLICADO = "Ya existe un propietario con ese RUT."


class PropietarioDAO(BaseDAO):
    """CRUD de propietarios (también por RUT)."""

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
                email          TEXT,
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
                -- email opcional (NULL = no dejó uno); si viene, revisa la
                -- FORMA básica (el formato completo lo valida el modelo)
                CONSTRAINT chk_email CHECK (
                    email IS NULL OR (
                        email = lower(email)
                        AND email GLOB '?*@?*.?*'
                        AND email NOT GLOB '* *'
                    )
                )
            ) STRICT;
        """
        with self._abrir_sesion("preparar la tabla de propietarios") as conn:
            conn.execute(ddl)

    # ------------------------------------------------------------------
    # C
    # ------------------------------------------------------------------
    def insertar(self, propietario: Propietario) -> None:
        """Guarda un propietario nuevo y le asigna el ID de la BD."""
        if propietario.id_propietario is not None:
            raise PersistenciaError("El propietario ya está guardado.")
        sql = """
            INSERT INTO PROPIETARIO (rut, nombre, apellido, telefono, comuna, email)
            VALUES (?, ?, ?, ?, ?, ?);
        """
        with self._abrir_sesion(
            "guardar el propietario", duplicado=_MENSAJE_RUT_DUPLICADO
        ) as conn:
            cursor = conn.execute(
                sql,
                (
                    propietario.rut,
                    propietario.nombre,
                    propietario.apellido,
                    propietario.telefono,
                    propietario.comuna,
                    propietario.email,  # None se guarda como NULL
                ),
            )
            id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError("La base de datos no entregó el ID.")
        propietario.asignar_id(id_nuevo)

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_todos(self) -> List[Propietario]:
        """Todos, por ID (por apellido, SQLite pondría "Ávila" tras "Zúñiga")."""
        sql = """
            SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
            FROM PROPIETARIO
            ORDER BY id_propietario;
        """
        with self._abrir_sesion("leer los propietarios") as conn:
            filas = conn.execute(sql).fetchall()
        return [self._fila_a_propietario(fila) for fila in filas]

    def obtener_por_id_estricto(self, id_propietario: int) -> Propietario:
        """El propietario con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if self._es_id_posible(id_propietario):
            sql = """
                SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
                FROM PROPIETARIO
                WHERE id_propietario = ?;
            """
            with self._abrir_sesion("leer el propietario") as conn:
                fila = conn.execute(sql, (id_propietario,)).fetchone()
        if fila is None:
            raise ElementoNoEncontradoError(
                f"El propietario con ID {id_propietario} no existe."
            )
        return self._fila_a_propietario(fila)

    def obtener_por_rut_estricto(self, rut: str) -> Propietario:
        """El propietario con ese RUT (normalizado), o ElementoNoEncontradoError."""
        sql = """
            SELECT id_propietario, rut, nombre, apellido, telefono, comuna, email
            FROM PROPIETARIO
            WHERE rut = ?;
        """
        with self._abrir_sesion("buscar el propietario") as conn:
            fila = conn.execute(sql, (rut,)).fetchone()
        if fila is None:
            raise ElementoNoEncontradoError(
                f"No se encontró un propietario con el RUT '{rut}'."
            )
        return self._fila_a_propietario(fila)

    def existe_rut(self, rut: str) -> bool:
        """¿Hay un propietario con ese RUT (normalizado)?"""
        sql = "SELECT EXISTS (SELECT 1 FROM PROPIETARIO WHERE rut = ?);"
        with self._abrir_sesion("buscar el propietario") as conn:
            respuesta = conn.execute(sql, (rut,)).fetchone()[0]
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
        with self._abrir_sesion(
            "actualizar el propietario", duplicado=_MENSAJE_RUT_DUPLICADO
        ) as conn:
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
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"El propietario con ID {propietario.id_propietario} no existe."
            )

    # ------------------------------------------------------------------
    # D
    # ------------------------------------------------------------------
    def eliminar(self, id_propietario: int) -> None:
        """Borra un propietario sin mascotas (con mascotas, la FK lo impide)."""
        sql = "DELETE FROM PROPIETARIO WHERE id_propietario = ?;"
        with self._abrir_sesion(
            "eliminar el propietario",
            referencia=(
                "No se puede eliminar el propietario: tiene mascotas registradas."
            ),
        ) as conn:
            cursor = conn.execute(sql, (id_propietario,))
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"El propietario con ID {id_propietario} no existe."
            )

    # ------------------------------------------------------------------
    # AYUDANTE INTERNO
    # ------------------------------------------------------------------
    def _fila_a_propietario(self, fila: sqlite3.Row) -> Propietario:
        """Fila -> Propietario (sin mascotas; el modelo revalida el RUT)."""
        return self._construir(
            Propietario,
            rut=fila["rut"],
            nombre=fila["nombre"],
            apellido=fila["apellido"],
            telefono=fila["telefono"],
            comuna=fila["comuna"],
            email=fila["email"],
            id_propietario=fila["id_propietario"],
        )
