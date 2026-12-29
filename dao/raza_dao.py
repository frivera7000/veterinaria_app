"""
DAO del catálogo de razas (tabla RAZA). IDs fijos, como las especies. Solo
cargar y leer. La especie de cada raza se lee con un JOIN.
"""

import sqlite3

from dao.ayudantes import (
    ERRORES_BD,
    construir,
    es_id_posible,
    traducir_error,
)
from dao.especie_dao import EspecieDAO
from database import ConexionDB
from exceptions import ElementoNoEncontradoError
from models import Especie, Raza
from utils.mensajes import NO_EXISTE_CON_ID


class RazaDAO:
    """Carga y lee el catálogo de razas."""

    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión (la tabla la crea crear_tablas, en main.py)."""
        self.__conexion_db = conexion_db

    def crear_tabla(self) -> None:
        """Crea la tabla RAZA si no existe (después de ESPECIE)."""
        # ux_raza: la misma raza no se repite dentro de una especie (MESTIZO
        # sí existe en perro y en gato). ux_raza_especie: la necesita MASCOTA
        # para que su FK revise que raza y especie calcen
        ddl = """
            CREATE TABLE IF NOT EXISTS RAZA (
                id_raza         INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_raza     TEXT    NOT NULL,
                id_especie      INTEGER NOT NULL,
                es_braquicefala INTEGER NOT NULL,
                CONSTRAINT chk_nombre CHECK (
                    nombre_raza = upper(nombre_raza)
                    AND nombre_raza NOT GLOB '*[^ -~]*'
                    AND nombre_raza GLOB '*[A-Z]*'
                ),
                CONSTRAINT chk_braquicefala CHECK (es_braquicefala IN (0, 1)),
                CONSTRAINT ux_raza UNIQUE (id_especie, nombre_raza),
                CONSTRAINT ux_raza_especie UNIQUE (id_raza, id_especie),
                FOREIGN KEY (id_especie) REFERENCES ESPECIE (id_especie)
            ) STRICT;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar la tabla de razas") from error

    # ------------------------------------------------------------------
    # C: cargar el catálogo
    # ------------------------------------------------------------------
    def cargar_catalogo(self, razas: list[Raza]) -> None:
        """Inserta solo las razas que FALTAN (todas o ninguna). Sus especies ya
        deben estar cargadas."""
        # Solo (id_raza): un nombre repetido con otro ID sí debe avisar
        sql = """
            INSERT INTO RAZA (id_raza, nombre_raza, id_especie, es_braquicefala)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (id_raza) DO NOTHING;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                for raza in razas:
                    conn.execute(
                        sql,
                        (
                            raza.id_raza,
                            raza.nombre_raza,
                            raza.especie.id_especie,
                            int(raza.es_braquicefala),  # True -> 1, False -> 0
                        ),
                    )
        except ERRORES_BD as error:
            raise traducir_error(error, "cargar el catálogo de razas") from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_por_especie(self, id_especie: int) -> list[Raza]:
        """Las razas de esa especie, por ID ([] si la especie no existe)."""
        if not es_id_posible(id_especie):
            return []
        sql = """
            SELECT r.id_raza, r.nombre_raza, r.es_braquicefala,
                   e.id_especie, e.nombre_especie, e.es_exotica, e.edad_geriatrica
            FROM RAZA AS r
            JOIN ESPECIE AS e ON e.id_especie = r.id_especie
            WHERE r.id_especie = ?
            ORDER BY r.id_raza;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, (id_especie,)).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer las razas") from error
        return [
            self._fila_a_raza(fila, EspecieDAO._fila_a_especie(fila)) for fila in filas
        ]

    def obtener_por_id_estricto(self, id_raza: int) -> Raza:
        """La raza con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if es_id_posible(id_raza):
            sql = """
                SELECT r.id_raza, r.nombre_raza, r.es_braquicefala,
                       e.id_especie, e.nombre_especie, e.es_exotica,
                       e.edad_geriatrica
                FROM RAZA AS r
                JOIN ESPECIE AS e ON e.id_especie = r.id_especie
                WHERE r.id_raza = ?;
            """
            try:
                with self.__conexion_db.obtener_conexion() as conn:
                    fila = conn.execute(sql, (id_raza,)).fetchone()
            except ERRORES_BD as error:
                raise traducir_error(error, "leer la raza") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La raza", id=id_raza)
            )
        return self._fila_a_raza(fila, EspecieDAO._fila_a_especie(fila))

    # ------------------------------------------------------------------
    # AYUDANTE INTERNO
    # ------------------------------------------------------------------
    @staticmethod
    def _fila_a_raza(fila: sqlite3.Row, especie: Especie) -> Raza:
        """Fila + su especie ya armada -> Raza (estático: MascotaDAO lo usa)."""
        return construir(
            Raza,
            id_raza=fila["id_raza"],
            nombre_raza=fila["nombre_raza"],
            especie=especie,
            es_braquicefala=fila["es_braquicefala"] == 1,
        )
