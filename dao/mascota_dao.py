"""
DAO de las mascotas (tabla MASCOTA). La Mascota no sabe quién es su dueño
(relación en un solo sentido): el ID del dueño se recibe aparte. La especie
se lee con un JOIN.
"""

import sqlite3
from typing import Dict, List, Optional, Tuple

from dao.base_dao import BaseDAO
from dao.especie_dao import EspecieDAO
from exceptions import ElementoNoEncontradoError, PersistenciaError
from models import Especie, Mascota

_MENSAJE_DUPLICADO = "El propietario ya tiene una mascota con ese nombre y especie."


class MascotaDAO(BaseDAO):
    """CRUD de mascotas (siempre junto al ID de su dueño)."""

    def crear_tabla(self) -> None:
        """Crea la tabla MASCOTA y su índice único si no existen."""
        # "fecha IS date(fecha)": rechaza 2025-02-31 y formatos malos. "No
        # futura" no puede ir en un CHECK (SQLite prohíbe la fecha de hoy)
        ddl_tabla = """
            CREATE TABLE IF NOT EXISTS MASCOTA (
                id_mascota       INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre           TEXT    NOT NULL,
                fecha_nacimiento TEXT    NOT NULL,
                id_propietario   INTEGER NOT NULL,
                id_especie       INTEGER NOT NULL,
                CONSTRAINT chk_nombre CHECK (
                    nombre <> '' AND nombre = trim(nombre)
                    AND instr(nombre, '  ') = 0
                ),
                CONSTRAINT chk_fecha CHECK (
                    fecha_nacimiento IS date(fecha_nacimiento)
                ),
                FOREIGN KEY (id_propietario)
                    REFERENCES PROPIETARIO (id_propietario),
                FOREIGN KEY (id_especie) REFERENCES ESPECIE (id_especie)
            ) STRICT;
        """
        # Mismo dueño + especie + nombre = duplicado (exacto: el modelo guarda
        # el nombre de una sola forma). Frena también a dos ventanas a la vez
        ddl_indice = """
            CREATE UNIQUE INDEX IF NOT EXISTS UX_MASCOTA_DUENO_ESPECIE_NOMBRE
            ON MASCOTA (id_propietario, id_especie, nombre);
        """
        with self._abrir_sesion("preparar la tabla de mascotas") as conn:
            conn.execute(ddl_tabla)
            conn.execute(ddl_indice)

    # ------------------------------------------------------------------
    # C
    # ------------------------------------------------------------------
    def insertar(self, mascota: Mascota, id_propietario: int) -> None:
        """Guarda una mascota nueva de ese dueño y le asigna el ID de la BD."""
        if mascota.id_mascota is not None:
            raise PersistenciaError("La mascota ya está guardada.")
        sql = """
            INSERT INTO MASCOTA
                (nombre, fecha_nacimiento, id_propietario, id_especie)
            VALUES (?, ?, ?, ?);
        """
        with self._abrir_sesion(
            "guardar la mascota",
            duplicado=_MENSAJE_DUPLICADO,
            referencia="El propietario o la especie no existen.",
        ) as conn:
            cursor = conn.execute(
                sql,
                (
                    mascota.nombre,
                    mascota.fecha_nacimiento.isoformat(),  # date -> '2015-03-15'
                    id_propietario,
                    mascota.especie.id_especie,
                ),
            )
            id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError("La base de datos no entregó el ID.")
        mascota.asignar_id(id_nuevo)

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_todas(self) -> List[Mascota]:
        """Todas, en orden de registro."""
        return self._leer_mascotas(id_propietario=None)

    def listar_por_propietario(self, id_propietario: int) -> List[Mascota]:
        """Las mascotas de un dueño ([] si no tiene o no existe)."""
        return self._leer_mascotas(id_propietario)

    def agrupar_por_propietario(self) -> Dict[int, List[Mascota]]:
        """{id_propietario: [mascotas]} en UNA consulta (dueño por dueño sería
        el problema N+1). Un dueño sin mascotas no aparece: usar .get(id, [])."""
        grupos: Dict[int, List[Mascota]] = {}
        for id_propietario, mascota in self._leer_con_dueno(id_propietario=None):
            grupos.setdefault(id_propietario, []).append(mascota)
        return grupos

    def obtener_por_id_estricto(self, id_mascota: int) -> Mascota:
        """La mascota con ese ID, o ElementoNoEncontradoError."""
        fila = None
        if self._es_id_posible(id_mascota):
            sql = """
                SELECT m.id_mascota, m.nombre, m.fecha_nacimiento,
                       e.id_especie, e.nombre_especie, e.es_exotica,
                       e.edad_geriatrica
                FROM MASCOTA AS m
                JOIN ESPECIE AS e ON e.id_especie = m.id_especie
                WHERE m.id_mascota = ?;
            """
            with self._abrir_sesion("leer la mascota") as conn:
                fila = conn.execute(sql, (id_mascota,)).fetchone()
        if fila is None:
            raise ElementoNoEncontradoError(
                f"La mascota con ID {id_mascota} no existe."
            )
        return self._fila_a_mascota(fila, EspecieDAO._fila_a_especie(fila))

    def existe_igual(self, id_propietario: int, nombre: str, id_especie: int) -> bool:
        """¿Ese dueño ya tiene una mascota con ese nombre (normalizado) y
        especie?"""
        sql = """
            SELECT EXISTS (
                SELECT 1 FROM MASCOTA
                WHERE id_propietario = ? AND id_especie = ? AND nombre = ?
            );
        """
        with self._abrir_sesion("buscar la mascota") as conn:
            respuesta = conn.execute(
                sql, (id_propietario, id_especie, nombre)
            ).fetchone()[0]
        return respuesta == 1

    # ------------------------------------------------------------------
    # U
    # ------------------------------------------------------------------
    def actualizar(self, mascota: Mascota) -> None:
        """Guarda nombre, fecha y especie (qué se puede cambiar lo decide el
        servicio). El dueño no cambia."""
        sql = """
            UPDATE MASCOTA
            SET nombre = ?, fecha_nacimiento = ?, id_especie = ?
            WHERE id_mascota = ?;
        """
        with self._abrir_sesion(
            "actualizar la mascota",
            duplicado=_MENSAJE_DUPLICADO,
            referencia="La especie no existe.",
        ) as conn:
            cursor = conn.execute(
                sql,
                (
                    mascota.nombre,
                    mascota.fecha_nacimiento.isoformat(),
                    mascota.especie.id_especie,
                    mascota.id_mascota,
                ),
            )
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"La mascota con ID {mascota.id_mascota} no existe."
            )

    # ------------------------------------------------------------------
    # D
    # ------------------------------------------------------------------
    def eliminar(self, id_mascota: int) -> None:
        """Borra una mascota sin consultas (con consultas, la FK lo impide)."""
        sql = "DELETE FROM MASCOTA WHERE id_mascota = ?;"
        with self._abrir_sesion(
            "eliminar la mascota",
            referencia="No se puede eliminar la mascota: tiene consultas registradas.",
        ) as conn:
            cursor = conn.execute(sql, (id_mascota,))
        if cursor.rowcount == 0:
            raise ElementoNoEncontradoError(
                f"La mascota con ID {id_mascota} no existe."
            )

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _leer_mascotas(self, id_propietario: Optional[int]) -> List[Mascota]:
        """Las mascotas sin el ID del dueño (None = todas)."""
        return [mascota for _, mascota in self._leer_con_dueno(id_propietario)]

    def _leer_con_dueno(
        self, id_propietario: Optional[int]
    ) -> List[Tuple[int, Mascota]]:
        """Pares (id del dueño, mascota) en una consulta con JOIN.
        id_propietario=None trae todas."""
        # "(? IS NULL OR ...)": con None no filtra; con un número, solo ese dueño
        sql = """
            SELECT m.id_mascota, m.id_propietario, m.nombre, m.fecha_nacimiento,
                   e.id_especie, e.nombre_especie, e.es_exotica, e.edad_geriatrica
            FROM MASCOTA AS m
            JOIN ESPECIE AS e ON e.id_especie = m.id_especie
            WHERE (? IS NULL OR m.id_propietario = ?)
            ORDER BY m.id_mascota;
        """
        with self._abrir_sesion("leer las mascotas") as conn:
            filas = conn.execute(sql, (id_propietario, id_propietario)).fetchall()

        # Mapa de identidad: todas las mascotas PERRO comparten un solo objeto
        especies_leidas: Dict[int, Especie] = {}
        pares = []
        for fila in filas:
            clave = fila["id_especie"]
            if clave not in especies_leidas:
                especies_leidas[clave] = EspecieDAO._fila_a_especie(fila)
            mascota = self._fila_a_mascota(fila, especies_leidas[clave])
            pares.append((fila["id_propietario"], mascota))
        return pares

    def _fila_a_mascota(self, fila: sqlite3.Row, especie: Especie) -> Mascota:
        """Fila -> Mascota (sin consultas)."""
        return self._construir(
            Mascota,
            nombre=fila["nombre"],
            fecha_nacimiento=self._texto_a_fecha(fila["fecha_nacimiento"]),
            especie=especie,
            id_mascota=fila["id_mascota"],
        )
