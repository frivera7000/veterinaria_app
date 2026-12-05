"""
DAO de los medicamentos (tabla MEDICAMENTO). Todos los datos viajan con '?'
(inyección SQL, OWASP A03). Nunca devuelve None: lo que no existe lanza
ElementoNoEncontradoError, las búsquedas dan lista y las preguntas bool.
"""

import sqlite3
from typing import List

from dao.base_dao import BaseDAO
from exceptions import (
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    PersistenciaError,
)
from models import Medicamento
from models.validaciones import STOCK_MAXIMO

_MENSAJE_DUPLICADO = "Ya existe un medicamento con ese nombre."


class MedicamentoDAO(BaseDAO):
    """CRUD de medicamentos."""

    # ------------------------------------------------------------------
    # TABLA
    # ------------------------------------------------------------------
    def crear_tabla(self) -> None:
        """Crea la tabla y su índice si no existen."""
        # AUTOINCREMENT: un ID eliminado no se reutiliza.
        # STRICT: sin esto la BD acepta "abc" como precio.
        ddl_tabla = """
            CREATE TABLE IF NOT EXISTS MEDICAMENTO (
                id_medicamento   INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_comercial TEXT    NOT NULL,
                precio           INTEGER NOT NULL,
                stock            INTEGER NOT NULL,
                CONSTRAINT chk_nombre CHECK (
                    nombre_comercial = upper(nombre_comercial)
                    AND nombre_comercial NOT GLOB '*[^ -~]*'
                    AND nombre_comercial GLOB '*[A-Z]*'
                ),
                CONSTRAINT chk_precio CHECK (precio > 0),
                CONSTRAINT chk_stock CHECK (stock >= 0)
            ) STRICT;
        """
        # Nombre único SIN contar espacios: "500MG" = "500 MG"
        ddl_indice = """
            CREATE UNIQUE INDEX IF NOT EXISTS UX_MEDICAMENTO_NOMBRE
            ON MEDICAMENTO (replace(nombre_comercial, ' ', ''));
        """
        with self._abrir_sesion("preparar la tabla de medicamentos") as conn:
            conn.execute(ddl_tabla)
            conn.execute(ddl_indice)

    # ------------------------------------------------------------------
    # C: CREATE
    # ------------------------------------------------------------------
    def insertar(self, medicamento: Medicamento) -> None:
        """Guarda un medicamento nuevo y le asigna el ID de la BD."""
        if medicamento.id_medicamento is not None:
            raise PersistenciaError("El medicamento ya está guardado.")
        sql = """
            INSERT INTO MEDICAMENTO (nombre_comercial, precio, stock)
            VALUES (?, ?, ?);
        """
        with self._abrir_sesion(
            "guardar el medicamento", duplicado=_MENSAJE_DUPLICADO
        ) as conn:
            cursor = conn.execute(
                sql,
                (medicamento.nombre_comercial, medicamento.precio, medicamento.stock),
            )
            id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError("La base de datos no entregó el ID.")
        # Después del with (ya hubo commit): nunca un ID que no está en la BD
        medicamento.asignar_id(id_nuevo)

    # ------------------------------------------------------------------
    # R: READ
    # ------------------------------------------------------------------
    def listar_todos(self) -> List[Medicamento]:
        """Todos, en orden alfabético."""
        sql = """
            SELECT id_medicamento, nombre_comercial, precio, stock
            FROM MEDICAMENTO
            ORDER BY nombre_comercial;
        """
        with self._abrir_sesion("leer los medicamentos") as conn:
            filas = conn.execute(sql).fetchall()
        return [self._fila_a_medicamento(fila) for fila in filas]

    def obtener_por_id_estricto(self, id_medicamento: int) -> Medicamento:
        """El medicamento con ese ID, o ElementoNoEncontradoError (nunca None)."""
        fila = None
        if self._es_id_posible(id_medicamento):
            sql = """
                SELECT id_medicamento, nombre_comercial, precio, stock
                FROM MEDICAMENTO
                WHERE id_medicamento = ?;
            """
            with self._abrir_sesion("leer el medicamento") as conn:
                fila = conn.execute(sql, (id_medicamento,)).fetchone()
        if fila is None:
            raise ElementoNoEncontradoError(
                f"El medicamento con ID {id_medicamento} no existe."
            )
        return self._fila_a_medicamento(fila)

    def existe_nombre(self, nombre: str) -> bool:
        """¿Hay un medicamento con ese nombre? Sin contar mayúsculas ni espacios."""
        sql = """
            SELECT EXISTS (
                SELECT 1 FROM MEDICAMENTO
                WHERE replace(nombre_comercial, ' ', '') = ?
            );
        """
        clave = "".join(nombre.split()).upper()
        with self._abrir_sesion("buscar el medicamento") as conn:
            respuesta = conn.execute(sql, (clave,)).fetchone()[0]
        return respuesta == 1

    def buscar_por_termino(self, termino: str) -> List[Medicamento]:
        """Los que CONTIENEN el texto: "amoxi" encuentra "AMOXICILINA 500MG"."""
        sql = r"""
            SELECT id_medicamento, nombre_comercial, precio, stock
            FROM MEDICAMENTO
            WHERE nombre_comercial LIKE ? ESCAPE '\'
            ORDER BY nombre_comercial;
        """
        # Los '%' van en el DATO, no en el SQL: todo viaja por el '?'
        patron = f"%{self._escapar_comodines(termino.strip())}%"
        with self._abrir_sesion("buscar medicamentos") as conn:
            filas = conn.execute(sql, (patron,)).fetchall()
        return [self._fila_a_medicamento(fila) for fila in filas]

    # ------------------------------------------------------------------
    # U: UPDATE
    # ------------------------------------------------------------------
    def actualizar(self, medicamento: Medicamento) -> None:
        """Guarda todos los datos de un medicamento existente."""
        sql = """
            UPDATE MEDICAMENTO
            SET nombre_comercial = ?, precio = ?, stock = ?
            WHERE id_medicamento = ?;
        """
        with self._abrir_sesion(
            "actualizar el medicamento", duplicado=_MENSAJE_DUPLICADO
        ) as conn:
            cursor = conn.execute(
                sql,
                (
                    medicamento.nombre_comercial,
                    medicamento.precio,
                    medicamento.stock,
                    medicamento.id_medicamento,
                ),
            )
        # rowcount 0 = ese ID no existe (si no, parecería que se guardó)
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"El medicamento con ID {medicamento.id_medicamento} no existe."
            )

    def actualizar_precio(self, id_medicamento: int, precio: int) -> None:
        """Cambia SOLO el precio (actualizar() pisaría el stock que otra ventana
        acaba de cambiar: "actualización perdida")."""
        sql = "UPDATE MEDICAMENTO SET precio = ? WHERE id_medicamento = ?;"
        with self._abrir_sesion("actualizar el precio") as conn:
            cursor = conn.execute(sql, (precio, id_medicamento))
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"El medicamento con ID {id_medicamento} no existe."
            )

    def actualizar_nombre(self, id_medicamento: int, nombre: str) -> None:
        """Cambia SOLO el nombre (misma razón que actualizar_precio)."""
        sql = "UPDATE MEDICAMENTO SET nombre_comercial = ? WHERE id_medicamento = ?;"
        with self._abrir_sesion(
            "corregir el nombre", duplicado=_MENSAJE_DUPLICADO
        ) as conn:
            cursor = conn.execute(sql, (nombre, id_medicamento))
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"El medicamento con ID {id_medicamento} no existe."
            )

    def reponer_stock(self, id_medicamento: int, cantidad: int) -> None:
        """Suma stock EN la BD (stock + ?: dos ventanas a la vez suman las dos),
        sin pasar STOCK_MAXIMO."""
        sql = """
            UPDATE MEDICAMENTO SET stock = stock + ?
            WHERE id_medicamento = ? AND stock + ? <= ?;
        """
        with self._abrir_sesion("reponer el stock") as conn:
            cursor = conn.execute(
                sql, (cantidad, id_medicamento, cantidad, STOCK_MAXIMO)
            )
        if cursor.rowcount == 0:
            # 0 filas: no existe (obtener lanza el error) o pasaría el máximo
            self.obtener_por_id_estricto(id_medicamento)
            raise OperacionInvalidaError(
                f"No se puede reponer {cantidad}: el stock pasaría el máximo "
                f"de {STOCK_MAXIMO}."
            )

    # ------------------------------------------------------------------
    # D: DELETE
    # ------------------------------------------------------------------
    def eliminar(self, id_medicamento: int) -> None:
        """Borra un medicamento. Si está en una receta, la FK lo impide."""
        sql = "DELETE FROM MEDICAMENTO WHERE id_medicamento = ?;"
        with self._abrir_sesion(
            "eliminar el medicamento",
            referencia=(
                "No se puede eliminar el medicamento: está en recetas de consultas."
            ),
        ) as conn:
            cursor = conn.execute(sql, (id_medicamento,))
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"El medicamento con ID {id_medicamento} no existe."
            )

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _fila_a_medicamento(self, fila: sqlite3.Row) -> Medicamento:
        """Fila -> Medicamento."""
        return self._construir(
            Medicamento,
            nombre_comercial=fila["nombre_comercial"],
            precio=fila["precio"],
            stock=fila["stock"],
            id_medicamento=fila["id_medicamento"],
        )

    @staticmethod
    def _escapar_comodines(texto: str) -> str:
        r"""Pone '\' antes de % y _ (comodines de LIKE): si no, buscar "%"
        traería todos. La '\' va primero para no escaparla dos veces."""
        for caracter in ("\\", "%", "_"):
            texto = texto.replace(caracter, "\\" + caracter)
        return texto
