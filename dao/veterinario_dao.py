"""
DAO de los veterinarios: tabla VETERINARIO + 2 intermedias N:M
(VETERINARIO_ESPECIALIDAD y VETERINARIO_ESPECIE), que se borran con él
(ON DELETE CASCADE). Las reglas las revisan el modelo y el servicio antes.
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
from dao.especialidad_dao import EspecialidadDAO
from dao.especie_dao import EspecieDAO
from database import ConexionDB
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Especialidad, Especie, Veterinario
from utils.mensajes import (
    ID_NO_ENTREGADO,
    NO_EXISTE_CON_ID,
    VETERINARIO_RUT_DUPLICADO,
    VETERINARIO_SIN_ESA_ESPECIALIDAD,
)


class VeterinarioDAO:
    """CRUD de veterinarios con sus especialidades y especies."""

    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión (la tabla la crea crear_tablas, en main.py)."""
        self.__conexion_db = conexion_db

    def crear_tabla(self) -> None:
        """Crea VETERINARIO y sus 2 tablas intermedias si no existen."""
        # Mismos CHECK que PROPIETARIO
        ddl_veterinario = """
            CREATE TABLE IF NOT EXISTS VETERINARIO (
                id_veterinario INTEGER PRIMARY KEY AUTOINCREMENT,
                rut            TEXT    NOT NULL UNIQUE,
                nombre         TEXT    NOT NULL,
                apellido       TEXT    NOT NULL,
                telefono       TEXT    NOT NULL,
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
                )
            ) STRICT;
        """
        # PK compuesta: el mismo par no se repite. CASCADE: al borrar el vet
        # se borran sus filas (requiere PRAGMA foreign_keys = ON)
        ddl_especialidades = """
            CREATE TABLE IF NOT EXISTS VETERINARIO_ESPECIALIDAD (
                id_veterinario  INTEGER NOT NULL,
                id_especialidad INTEGER NOT NULL,
                PRIMARY KEY (id_veterinario, id_especialidad),
                FOREIGN KEY (id_veterinario)
                    REFERENCES VETERINARIO (id_veterinario) ON DELETE CASCADE,
                FOREIGN KEY (id_especialidad)
                    REFERENCES ESPECIALIDAD (id_especialidad)
            ) STRICT;
        """
        ddl_especies = """
            CREATE TABLE IF NOT EXISTS VETERINARIO_ESPECIE (
                id_veterinario INTEGER NOT NULL,
                id_especie     INTEGER NOT NULL,
                PRIMARY KEY (id_veterinario, id_especie),
                FOREIGN KEY (id_veterinario)
                    REFERENCES VETERINARIO (id_veterinario) ON DELETE CASCADE,
                FOREIGN KEY (id_especie) REFERENCES ESPECIE (id_especie)
            ) STRICT;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl_veterinario)
                conn.execute(ddl_especialidades)
                conn.execute(ddl_especies)
        except ERRORES_BD as error:
            raise traducir_error(
                error, "preparar las tablas de veterinarios"
            ) from error

    # ------------------------------------------------------------------
    # C
    # ------------------------------------------------------------------
    def insertar(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        especialidades: list[Especialidad],
    ) -> Veterinario:
        """Guarda el veterinario con sus especialidades en UNA transacción
        (nunca queda uno sin especialidades) y lo DEVUELVE armado con su ID.
        Nace sin especies: se asignan después (asignar_especie)."""
        rut, nombre, apellido, telefono, especialidades = Veterinario.validar_datos(
            rut, nombre, apellido, telefono, especialidades
        )
        sql_veterinario = """
            INSERT INTO VETERINARIO (rut, nombre, apellido, telefono)
            VALUES (?, ?, ?, ?);
        """
        sql_especialidad = """
            INSERT INTO VETERINARIO_ESPECIALIDAD (id_veterinario, id_especialidad)
            VALUES (?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                datos = (rut, nombre, apellido, telefono)
                id_nuevo = conn.execute(sql_veterinario, datos).lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                for especialidad in especialidades:
                    conn.execute(
                        sql_especialidad, (id_nuevo, especialidad.id_especialidad)
                    )
                # Dentro del with: si algo falla, se deshace TODO
                return construir(Veterinario, id_nuevo, *datos, especialidades)
        except ERRORES_BD as error:
            raise traducir_error(
                error, "guardar el veterinario", duplicado=VETERINARIO_RUT_DUPLICADO
            ) from error

    def agregar_especialidad(self, id_veterinario: int, id_especialidad: int) -> None:
        """Le agrega una especialidad (fila en VETERINARIO_ESPECIALIDAD)."""
        sql = """
            INSERT INTO VETERINARIO_ESPECIALIDAD (id_veterinario, id_especialidad)
            VALUES (?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(sql, (id_veterinario, id_especialidad))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "agregar la especialidad",
                duplicado="El veterinario ya tiene esa especialidad.",
                referencia="El veterinario o la especialidad no existen.",
            ) from error

    def asignar_especie(self, id_veterinario: int, id_especie: int) -> None:
        """Le asigna una especie (fila en VETERINARIO_ESPECIE)."""
        sql = """
            INSERT INTO VETERINARIO_ESPECIE (id_veterinario, id_especie)
            VALUES (?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(sql, (id_veterinario, id_especie))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "asignar la especie",
                duplicado="El veterinario ya atiende esa especie.",
                referencia="El veterinario o la especie no existen.",
            ) from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_todos(self) -> list[Veterinario]:
        """Todos, por ID. Siempre 3 consultas, haya los que haya."""
        sql = """
            SELECT id_veterinario, rut, nombre, apellido, telefono
            FROM VETERINARIO
            ORDER BY id_veterinario;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql).fetchall()
                return self._armar_veterinarios(conn, filas, ids_json=None)
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los veterinarios") from error

    def listar_por_ids(self, ids: Iterable[int]) -> list[Veterinario]:
        """Solo los veterinarios con esos IDs (los que no existen no vienen).
        Lo usa ConsultaDAO para no traer a TODOS. Siempre 3 consultas."""
        ids_json = ids_en_json(ids)
        if ids_json is None:
            return []
        sql = """
            SELECT id_veterinario, rut, nombre, apellido, telefono
            FROM VETERINARIO
            WHERE id_veterinario IN (SELECT value FROM json_each(?))
            ORDER BY id_veterinario;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (ids_json,)).fetchall()
                return self._armar_veterinarios(conn, filas, ids_json)
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los veterinarios") from error

    def listar_por_especie(self, id_especie: int) -> list[Veterinario]:
        """Los que atienden esa especie (JOIN con la intermedia): la BD filtra,
        no Python. Cada uno con TODAS sus especialidades y especies."""
        if not es_id_posible(id_especie):
            return []
        sql = """
            SELECT v.id_veterinario, v.rut, v.nombre, v.apellido, v.telefono
            FROM VETERINARIO AS v
            JOIN VETERINARIO_ESPECIE AS ve ON ve.id_veterinario = v.id_veterinario
            WHERE ve.id_especie = ?
            ORDER BY v.id_veterinario;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (id_especie,)).fetchall()
                if not filas:
                    return []
                # Sus especialidades y especies: solo las de ESTOS veterinarios
                ids_json = ids_en_json(f["id_veterinario"] for f in filas)
                return self._armar_veterinarios(conn, filas, ids_json)
        except ERRORES_BD as error:
            raise traducir_error(error, "leer los veterinarios") from error

    def obtener_por_id_estricto(self, id_veterinario: int) -> Veterinario:
        """El veterinario con ese ID, o ElementoNoEncontradoError."""
        veterinarios: list[Veterinario] = []
        if es_id_posible(id_veterinario):
            sql = """
                SELECT id_veterinario, rut, nombre, apellido, telefono
                FROM VETERINARIO
                WHERE id_veterinario = ?;
            """
            try:
                with self.__conexion_db.obtener_conexion() as conn:
                    filas = conn.execute(sql, (id_veterinario,)).fetchall()
                    veterinarios = self._armar_veterinarios(
                        conn, filas, ids_en_json([id_veterinario])
                    )
            except ERRORES_BD as error:
                raise traducir_error(error, "leer el veterinario") from error
        if not veterinarios:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El veterinario", id=id_veterinario)
            )
        return veterinarios[0]

    def obtener_por_rut_estricto(self, rut: str) -> Veterinario:
        """El veterinario con ese RUT (normalizado), o ElementoNoEncontradoError."""
        sql = "SELECT id_veterinario FROM VETERINARIO WHERE rut = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                fila = conn.execute(sql, (rut,)).fetchone()
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar el veterinario") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                f"No se encontró un veterinario con el RUT '{rut}'."
            )
        return self.obtener_por_id_estricto(fila["id_veterinario"])

    def existe_rut(self, rut: str) -> bool:
        """¿Hay un veterinario con ese RUT (normalizado)?"""
        sql = "SELECT EXISTS (SELECT 1 FROM VETERINARIO WHERE rut = ?);"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                respuesta = conn.execute(sql, (rut,)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar el veterinario") from error
        return respuesta == 1

    # ------------------------------------------------------------------
    # U
    # ------------------------------------------------------------------
    def actualizar(self, veterinario: Veterinario) -> None:
        """Guarda los datos personales, incluido el RUT (especialidades y
        especies tienen sus propios métodos)."""
        sql = """
            UPDATE VETERINARIO
            SET rut = ?, nombre = ?, apellido = ?, telefono = ?
            WHERE id_veterinario = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        veterinario.rut,
                        veterinario.nombre,
                        veterinario.apellido,
                        veterinario.telefono,
                        veterinario.id_veterinario,
                    ),
                )
        except ERRORES_BD as error:
            raise traducir_error(
                error, "actualizar el veterinario", duplicado=VETERINARIO_RUT_DUPLICADO
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(
                    elemento="El veterinario", id=veterinario.id_veterinario
                )
            )

    # ------------------------------------------------------------------
    # D
    # ------------------------------------------------------------------
    def quitar_especialidad(self, id_veterinario: int, id_especialidad: int) -> None:
        """Le quita una especialidad; si no le quedaría ninguna, rollback
        (se cuenta en la MISMA transacción)."""
        sql_borrar = """
            DELETE FROM VETERINARIO_ESPECIALIDAD
            WHERE id_veterinario = ? AND id_especialidad = ?;
        """
        sql_contar = """
            SELECT COUNT(*) FROM VETERINARIO_ESPECIALIDAD WHERE id_veterinario = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql_borrar, (id_veterinario, id_especialidad))
                if cursor.rowcount == 0:
                    raise ElementoNoEncontradoError(VETERINARIO_SIN_ESA_ESPECIALIDAD)
                if conn.execute(sql_contar, (id_veterinario,)).fetchone()[0] == 0:
                    # Lanzar DENTRO del with: rollback y la fila borrada vuelve
                    raise PersistenciaError(
                        "No se puede quitar la única especialidad del veterinario."
                    )
        except ERRORES_BD as error:
            raise traducir_error(error, "quitar la especialidad") from error

    def eliminar(self, id_veterinario: int) -> None:
        """Borra un veterinario sin consultas; sus filas intermedias se borran
        solas (ON DELETE CASCADE)."""
        sql = "DELETE FROM VETERINARIO WHERE id_veterinario = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_veterinario,))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "eliminar el veterinario",
                referencia=(
                    "No se puede eliminar el veterinario: tiene consultas registradas."
                ),
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El veterinario", id=id_veterinario)
            )

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _armar_veterinarios(
        self,
        conn: sqlite3.Connection,
        filas: list[sqlite3.Row],
        ids_json: str | None,
    ) -> list[Veterinario]:
        """Filas -> veterinarios con sus especialidades y especies.

        Siempre 2 consultas más (uno por uno sería el problema N+1: 50 vets =
        101 consultas). ids_json: '[2, 7]' (ver _ids_en_json); None = todos.
        """
        if not filas:
            return []
        # "(? IS NULL OR ...)": None no filtra. ORDER BY rowid: orden de ingreso
        sql_especialidades = """
            SELECT ve.id_veterinario, e.id_especialidad, e.nombre_especialidad,
                   e.es_quirurgica, e.atiende_exoticos
            FROM VETERINARIO_ESPECIALIDAD AS ve
            JOIN ESPECIALIDAD AS e ON e.id_especialidad = ve.id_especialidad
            WHERE (? IS NULL OR ve.id_veterinario IN (SELECT value FROM json_each(?)))
            ORDER BY ve.rowid;
        """
        sql_especies = """
            SELECT ve.id_veterinario, e.id_especie, e.nombre_especie,
                   e.es_exotica, e.edad_geriatrica
            FROM VETERINARIO_ESPECIE AS ve
            JOIN ESPECIE AS e ON e.id_especie = ve.id_especie
            WHERE (? IS NULL OR ve.id_veterinario IN (SELECT value FROM json_each(?)))
            ORDER BY ve.rowid;
        """
        datos = (ids_json, ids_json)

        # Mapa de identidad: dos vets con MEDICINA GENERAL comparten el objeto
        especialidades_leidas: dict[int, Especialidad] = {}
        especies_leidas: dict[int, Especie] = {}
        especialidades_de: dict[int, list[Especialidad]] = {}
        especies_de: dict[int, list[Especie]] = {}

        for fila in conn.execute(sql_especialidades, datos).fetchall():
            clave = fila["id_especialidad"]
            if clave not in especialidades_leidas:
                especialidades_leidas[clave] = EspecialidadDAO._fila_a_especialidad(
                    fila
                )
            especialidades_de.setdefault(fila["id_veterinario"], []).append(
                especialidades_leidas[clave]
            )
        for fila in conn.execute(sql_especies, datos).fetchall():
            clave = fila["id_especie"]
            if clave not in especies_leidas:
                especies_leidas[clave] = EspecieDAO._fila_a_especie(fila)
            especies_de.setdefault(fila["id_veterinario"], []).append(
                especies_leidas[clave]
            )

        veterinarios = []
        for fila in filas:
            id_vet = fila["id_veterinario"]
            # Sin especialidades el constructor falla: se informa como dato dañado
            veterinario = construir(
                Veterinario,
                rut=fila["rut"],
                nombre=fila["nombre"],
                apellido=fila["apellido"],
                telefono=fila["telefono"],
                especialidades=especialidades_de.get(id_vet, []),
                id_veterinario=id_vet,
            )
            for especie in especies_de.get(id_vet, []):
                veterinario.agregar_especie_atendida(especie)
            veterinarios.append(veterinario)
        return veterinarios
