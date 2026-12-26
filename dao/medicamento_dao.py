"""
DAO de los medicamentos (tabla MEDICAMENTO). Todos los datos viajan con '?'
(inyección SQL, OWASP A03). Nunca devuelve None: lo que no existe lanza
ElementoNoEncontradoError, las búsquedas dan lista y las preguntas bool.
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
from exceptions import (
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    PersistenciaError,
)
from models import Medicamento
from utils.validaciones import STOCK_MAXIMO
from utils.mensajes import ID_NO_ENTREGADO, MEDICAMENTO_DUPLICADO, NO_EXISTE_CON_ID


class MedicamentoDAO:
    """CRUD de medicamentos."""

    # ------------------------------------------------------------------
    # TABLA
    # ------------------------------------------------------------------
    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión (la tabla la crea crear_tablas, en main.py)."""
        self.__conexion_db = conexion_db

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
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl_tabla)
                conn.execute(ddl_indice)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar la tabla de medicamentos") from error

    # ------------------------------------------------------------------
    # C: CREATE
    # ------------------------------------------------------------------
    def insertar(self, nombre_comercial: str, precio: int, stock: int) -> Medicamento:
        """Guarda un medicamento nuevo y lo DEVUELVE armado con el ID de la BD
        (el objeto nace ya guardado: nunca existe sin ID)."""
        datos = Medicamento.validar_datos(nombre_comercial, precio, stock)
        sql = """
            INSERT INTO MEDICAMENTO (nombre_comercial, precio, stock)
            VALUES (?, ?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                id_nuevo = conn.execute(sql, datos).lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                # Dentro del with: si algo falla, el INSERT se deshace
                return construir(Medicamento, id_nuevo, *datos)
        except ERRORES_BD as error:
            raise traducir_error(
                error, "guardar el medicamento", duplicado=MEDICAMENTO_DUPLICADO
            ) from error

    # ------------------------------------------------------------------
    # R: READ
    # ------------------------------------------------------------------
    def listar_todos(self) -> list[Medicamento]:
        """Todos, en orden alfabético."""
        sql = """
            SELECT id_medicamento, nombre_comercial, precio, stock
            FROM MEDICAMENTO
            ORDER BY nombre_comercial;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los medicamentos") from error
        return [self._fila_a_medicamento(fila) for fila in filas]

    def listar_por_ids(self, ids: Iterable[int]) -> list[Medicamento]:
        """Solo los medicamentos con esos IDs (los que no existen no vienen).
        Lo usa ConsultaDAO para no traer TODO el catálogo."""
        ids_json = ids_en_json(ids)
        if ids_json is None:
            return []
        sql = """
            SELECT id_medicamento, nombre_comercial, precio, stock
            FROM MEDICAMENTO
            WHERE id_medicamento IN (SELECT value FROM json_each(?))
            ORDER BY id_medicamento;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (ids_json,)).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los medicamentos") from error
        return [self._fila_a_medicamento(fila) for fila in filas]

    def obtener_por_id_estricto(self, id_medicamento: int) -> Medicamento:
        """El medicamento con ese ID, o ElementoNoEncontradoError (nunca None)."""
        fila = None
        if es_id_posible(id_medicamento):
            sql = """
                SELECT id_medicamento, nombre_comercial, precio, stock
                FROM MEDICAMENTO
                WHERE id_medicamento = ?;
            """
            try:
                with self.__conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_medicamento,)).fetchone()
            except ERRORES_BD as error:
                raise traducir_error(error, "leer el medicamento") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento)
            )
        return self._fila_a_medicamento(fila)

    def obtener_por_nombre_estricto(self, nombre: str) -> Medicamento:
        """El medicamento con ese nombre, sin contar mayúsculas ni espacios
        ("amoxicilina 500mg" = "AMOXICILINA 500 MG"), o ElementoNoEncontradoError.
        Usa el mismo índice UNIQUE que impide los duplicados."""
        sql = """
            SELECT id_medicamento, nombre_comercial, precio, stock
            FROM MEDICAMENTO
            WHERE replace(nombre_comercial, ' ', '') = ?;
        """
        clave = "".join(nombre.split()).upper()
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                fila = conn.execute(sql, (clave,)).fetchone()
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar el medicamento") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                f"No existe un medicamento llamado '{nombre.strip()}'."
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
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                respuesta = conn.execute(sql, (clave,)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar el medicamento") from error
        return respuesta == 1

    def buscar_por_termino(self, termino: str) -> list[Medicamento]:
        """Los que CONTIENEN el texto: "amoxi" encuentra "AMOXICILINA 500MG"."""
        sql = r"""
            SELECT id_medicamento, nombre_comercial, precio, stock
            FROM MEDICAMENTO
            WHERE nombre_comercial LIKE ? ESCAPE '\'
            ORDER BY nombre_comercial;
        """
        # Los '%' van en el DATO, no en el SQL: todo viaja por el '?'
        patron = f"%{self._escapar_comodines(termino.strip())}%"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (patron,)).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar medicamentos") from error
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
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        medicamento.nombre_comercial,
                        medicamento.precio,
                        medicamento.stock,
                        medicamento.id_medicamento,
                    ),
                )
        except ERRORES_BD as error:
            raise traducir_error(
                error, "actualizar el medicamento", duplicado=MEDICAMENTO_DUPLICADO
            ) from error
        # rowcount 0 = ese ID no existe (si no, parecería que se guardó)
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(
                    elemento="El medicamento", id=medicamento.id_medicamento
                )
            )

    def actualizar_precio(self, id_medicamento: int, precio: int) -> None:
        """Cambia SOLO el precio (actualizar() pisaría el stock que otra ventana
        acaba de cambiar: "actualización perdida")."""
        sql = "UPDATE MEDICAMENTO SET precio = ? WHERE id_medicamento = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (precio, id_medicamento))
        except ERRORES_BD as error:
            raise traducir_error(error, "actualizar el precio") from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento)
            )

    def actualizar_nombre(self, id_medicamento: int, nombre: str) -> None:
        """Cambia SOLO el nombre (misma razón que actualizar_precio)."""
        sql = "UPDATE MEDICAMENTO SET nombre_comercial = ? WHERE id_medicamento = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (nombre, id_medicamento))
        except ERRORES_BD as error:
            raise traducir_error(
                error, "corregir el nombre", duplicado=MEDICAMENTO_DUPLICADO
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento)
            )

    def reponer_stock(self, id_medicamento: int, cantidad: int) -> None:
        """Suma stock EN la BD (stock + ?: dos ventanas a la vez suman las dos),
        sin pasar STOCK_MAXIMO."""
        sql = """
            UPDATE MEDICAMENTO SET stock = stock + ?
            WHERE id_medicamento = ? AND stock + ? <= ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql, (cantidad, id_medicamento, cantidad, STOCK_MAXIMO)
                )
        except ERRORES_BD as error:
            raise traducir_error(error, "reponer el stock") from error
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
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_medicamento,))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "eliminar el medicamento",
                referencia=(
                    "No se puede eliminar el medicamento: "
                    "está en recetas de consultas."
                ),
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento)
            )

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _fila_a_medicamento(self, fila: sqlite3.Row) -> Medicamento:
        """Fila -> Medicamento."""
        return construir(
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
