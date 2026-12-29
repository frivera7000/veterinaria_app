"""
DAO de las mascotas (tabla MASCOTA). La Mascota no sabe quién es su dueño
(relación en un solo sentido): el ID del dueño se recibe aparte. La raza y
la especie se leen con JOIN.
"""

import sqlite3
from collections.abc import Iterable
from datetime import date

from dao.ayudantes import (
    ERRORES_BD,
    construir,
    es_id_posible,
    ids_en_json,
    texto_a_fecha,
    traducir_error,
)
from dao.especie_dao import EspecieDAO
from dao.raza_dao import RazaDAO
from database import ConexionDB
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Especie, Mascota, Raza
from utils.mensajes import ID_NO_ENTREGADO, MASCOTA_DUPLICADA, NO_EXISTE_CON_ID


class MascotaDAO:
    """CRUD de mascotas (siempre junto al ID de su dueño)."""

    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión (la tabla la crea crear_tablas, en main.py)."""
        self.__conexion_db = conexion_db

    def crear_tabla(self) -> None:
        """Crea la tabla MASCOTA y su índice único si no existen."""
        # "fecha IS date(fecha)": rechaza 2025-02-31 y formatos malos. "No
        # futura" no puede ir en un CHECK (SQLite prohíbe la fecha de hoy)
        # id_especie se puede deducir de la raza, pero el índice único la
        # necesita: la FK de 2 columnas asegura que ambas calcen
        ddl_tabla = """
            CREATE TABLE IF NOT EXISTS MASCOTA (
                id_mascota       INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre           TEXT    NOT NULL,
                fecha_nacimiento TEXT    NOT NULL,
                id_propietario   INTEGER NOT NULL,
                id_especie       INTEGER NOT NULL,
                id_raza          INTEGER NOT NULL,
                CONSTRAINT chk_nombre CHECK (
                    nombre <> '' AND nombre = trim(nombre)
                    AND instr(nombre, '  ') = 0
                ),
                CONSTRAINT chk_fecha CHECK (
                    fecha_nacimiento IS date(fecha_nacimiento)
                ),
                FOREIGN KEY (id_propietario)
                    REFERENCES PROPIETARIO (id_propietario),
                FOREIGN KEY (id_especie) REFERENCES ESPECIE (id_especie),
                FOREIGN KEY (id_raza, id_especie)
                    REFERENCES RAZA (id_raza, id_especie)
            ) STRICT;
        """
        # Mismo dueño + especie + nombre = duplicado (exacto: el modelo guarda
        # el nombre de una sola forma). Frena también a dos ventanas a la vez
        ddl_indice = """
            CREATE UNIQUE INDEX IF NOT EXISTS UX_MASCOTA_DUENO_ESPECIE_NOMBRE
            ON MASCOTA (id_propietario, id_especie, nombre);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl_tabla)
                conn.execute(ddl_indice)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar la tabla de mascotas") from error

    # ------------------------------------------------------------------
    # C
    # ------------------------------------------------------------------
    def insertar(
        self,
        id_propietario: int,
        nombre: str,
        fecha_nacimiento: date,
        raza: Raza,
    ) -> Mascota:
        """Guarda una mascota nueva de ese dueño y la DEVUELVE armada con el ID
        de la BD (nace ya guardada: nunca existe sin ID)."""
        nombre, fecha_nacimiento, raza = Mascota.validar_datos(
            nombre, fecha_nacimiento, raza
        )
        sql = """
            INSERT INTO MASCOTA
                (nombre, fecha_nacimiento, id_propietario, id_especie, id_raza)
            VALUES (?, ?, ?, ?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        nombre,
                        fecha_nacimiento.isoformat(),  # date -> '2015-03-15'
                        id_propietario,
                        raza.especie.id_especie,
                        raza.id_raza,
                    ),
                )
                id_nuevo = cursor.lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                # Dentro del with: si algo falla, el INSERT se deshace
                return construir(Mascota, id_nuevo, nombre, fecha_nacimiento, raza)
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "guardar la mascota",
                duplicado=MASCOTA_DUPLICADA,
                referencia="El propietario o la raza no existen.",
            ) from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_todas(self) -> list[Mascota]:
        """Todas, en orden de registro."""
        return self._leer_mascotas(id_propietario=None)

    def listar_por_propietario(self, id_propietario: int) -> list[Mascota]:
        """Las mascotas de un dueño ([] si no tiene o no existe)."""
        return self._leer_mascotas(id_propietario)

    def agrupar_por_propietario(self) -> dict[int, list[Mascota]]:
        """{id_propietario: [mascotas]} en UNA consulta (dueño por dueño sería
        el problema N+1). Un dueño sin mascotas no aparece: usar .get(id, [])."""
        grupos: dict[int, list[Mascota]] = {}
        for id_propietario, mascota in self._leer_con_dueno(id_propietario=None):
            grupos.setdefault(id_propietario, []).append(mascota)
        return grupos

    def agrupar_por_consulta(
        self, ids_consulta: Iterable[int]
    ) -> dict[int, tuple[int, Mascota]]:
        """{N° de consulta: (id del dueño, mascota)} SOLO de esas consultas, en
        una lectura (JOIN CONSULTA-MASCOTA-ESPECIE-RAZA). Para las tablas de consultas."""
        ids_json = ids_en_json(ids_consulta)
        sql = """
            SELECT c.id_consulta, m.id_mascota, m.id_propietario, m.nombre,
                   m.fecha_nacimiento, e.id_especie, e.nombre_especie,
                   e.es_exotica, e.edad_geriatrica,
                   r.id_raza, r.nombre_raza, r.es_braquicefala
            FROM CONSULTA AS c
            JOIN MASCOTA AS m ON m.id_mascota = c.id_mascota
            JOIN ESPECIE AS e ON e.id_especie = m.id_especie
            JOIN RAZA AS r ON r.id_raza = m.id_raza
            WHERE c.id_consulta IN (SELECT value FROM json_each(?))
            ORDER BY c.id_consulta;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (ids_json,)).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer las mascotas") from error

        # Mapa de identidad: 3 consultas de Firulais = un solo objeto Firulais
        especies_leidas: dict[int, Especie] = {}
        razas_leidas: dict[int, Raza] = {}
        mascotas_leidas: dict[int, Mascota] = {}
        resultado: dict[int, tuple[int, Mascota]] = {}
        for fila in filas:
            id_mascota = fila["id_mascota"]
            if id_mascota not in mascotas_leidas:
                mascotas_leidas[id_mascota] = self._fila_a_mascota(
                    fila, especies_leidas, razas_leidas
                )
            resultado[fila["id_consulta"]] = (
                fila["id_propietario"],
                mascotas_leidas[id_mascota],
            )
        return resultado

    def obtener_por_id_estricto(self, id_mascota: int) -> Mascota:
        """La mascota con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if es_id_posible(id_mascota):
            sql = """
                SELECT m.id_mascota, m.nombre, m.fecha_nacimiento,
                       e.id_especie, e.nombre_especie, e.es_exotica,
                       e.edad_geriatrica,
                       r.id_raza, r.nombre_raza, r.es_braquicefala
                FROM MASCOTA AS m
                JOIN ESPECIE AS e ON e.id_especie = m.id_especie
                JOIN RAZA AS r ON r.id_raza = m.id_raza
                WHERE m.id_mascota = ?;
            """
            try:
                with self.__conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_mascota,)).fetchone()
            except ERRORES_BD as error:
                raise traducir_error(error, "leer la mascota") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota)
            )
        return self._fila_a_mascota(fila, {}, {})

    def obtener_id_propietario(self, id_mascota: int) -> int:
        """ID del dueño de la mascota (la mascota no lo conoce: la relación vive
        en la columna id_propietario), o ElementoNoEncontradoError."""
        fila = None
        if es_id_posible(id_mascota):
            sql = "SELECT id_propietario FROM MASCOTA WHERE id_mascota = ?;"
            try:
                with self.__conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_mascota,)).fetchone()
            except ERRORES_BD as error:
                raise traducir_error(error, "buscar el dueño") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota)
            )
        return fila["id_propietario"]

    def existe_igual(self, id_propietario: int, nombre: str, id_especie: int) -> bool:
        """¿Ese dueño ya tiene una mascota con ese nombre (normalizado) y
        especie?"""
        sql = """
            SELECT EXISTS (
                SELECT 1 FROM MASCOTA
                WHERE id_propietario = ? AND id_especie = ? AND nombre = ?
            );
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                respuesta = conn.execute(
                    sql, (id_propietario, id_especie, nombre)
                ).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar la mascota") from error
        return respuesta == 1

    # ------------------------------------------------------------------
    # U
    # ------------------------------------------------------------------
    def actualizar(self, mascota: Mascota) -> None:
        """Guarda nombre, fecha y raza con su especie (qué se puede cambiar lo
        decide el servicio). El dueño no cambia."""
        sql = """
            UPDATE MASCOTA
            SET nombre = ?, fecha_nacimiento = ?, id_especie = ?, id_raza = ?
            WHERE id_mascota = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        mascota.nombre,
                        mascota.fecha_nacimiento.isoformat(),
                        mascota.especie.id_especie,
                        mascota.raza.id_raza,
                        mascota.id_mascota,
                    ),
                )
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "actualizar la mascota",
                duplicado=MASCOTA_DUPLICADA,
                referencia="La raza no existe.",
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=mascota.id_mascota)
            )

    # ------------------------------------------------------------------
    # D
    # ------------------------------------------------------------------
    def eliminar(self, id_mascota: int) -> None:
        """Borra una mascota sin consultas (con consultas, la FK lo impide)."""
        sql = "DELETE FROM MASCOTA WHERE id_mascota = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_mascota,))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "eliminar la mascota",
                referencia=(
                    "No se puede eliminar la mascota: tiene consultas registradas."
                ),
            ) from error
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota)
            )

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _leer_mascotas(self, id_propietario: int | None) -> list[Mascota]:
        """Las mascotas sin el ID del dueño (None = todas)."""
        return [mascota for _, mascota in self._leer_con_dueno(id_propietario)]

    def _leer_con_dueno(self, id_propietario: int | None) -> list[tuple[int, Mascota]]:
        """Pares (id del dueño, mascota) en una consulta con JOIN.
        id_propietario=None trae todas."""
        # "(? IS NULL OR ...)": con None no filtra; con un número, solo ese dueño
        sql = """
            SELECT m.id_mascota, m.id_propietario, m.nombre, m.fecha_nacimiento,
                   e.id_especie, e.nombre_especie, e.es_exotica, e.edad_geriatrica,
                   r.id_raza, r.nombre_raza, r.es_braquicefala
            FROM MASCOTA AS m
            JOIN ESPECIE AS e ON e.id_especie = m.id_especie
            JOIN RAZA AS r ON r.id_raza = m.id_raza
            WHERE (? IS NULL OR m.id_propietario = ?)
            ORDER BY m.id_mascota;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (id_propietario, id_propietario)).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer las mascotas") from error

        # Mapa de identidad: todas las mascotas PERRO comparten un solo objeto
        especies_leidas: dict[int, Especie] = {}
        razas_leidas: dict[int, Raza] = {}
        pares = []
        for fila in filas:
            mascota = self._fila_a_mascota(fila, especies_leidas, razas_leidas)
            pares.append((fila["id_propietario"], mascota))
        return pares

    def _fila_a_mascota(
        self,
        fila: sqlite3.Row,
        especies_leidas: dict[int, Especie],
        razas_leidas: dict[int, Raza],
    ) -> Mascota:
        """Fila -> Mascota (sin consultas). Reutiliza las especies y razas ya
        armadas en esta lectura y anota las nuevas (mapa de identidad)."""
        id_especie, id_raza = fila["id_especie"], fila["id_raza"]
        if id_especie not in especies_leidas:
            especies_leidas[id_especie] = EspecieDAO._fila_a_especie(fila)
        if id_raza not in razas_leidas:
            razas_leidas[id_raza] = RazaDAO._fila_a_raza(
                fila, especies_leidas[id_especie]
            )
        return construir(
            Mascota,
            nombre=fila["nombre"],
            fecha_nacimiento=texto_a_fecha(fila["fecha_nacimiento"]),
            raza=razas_leidas[id_raza],
            id_mascota=fila["id_mascota"],
        )
