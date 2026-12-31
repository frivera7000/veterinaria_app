"""
DAO de las citas (tabla CITA): horas reservadas con el RUT del dueño. No
apunta a PROPIETARIO: quien reserva puede no estar registrado todavía.
"""

import sqlite3
from datetime import date, time

from dao.ayudantes import (
    ERRORES_BD,
    construir,
    es_id_posible,
    texto_a_fecha,
    texto_a_hora,
    traducir_error,
)
from dao.especie_dao import EspecieDAO
from dao.veterinario_dao import VeterinarioDAO
from database import ConexionDB
from exceptions import (
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    PersistenciaError,
)
from models import Cita, Especie, EstadoCita, MotivoCita, Veterinario
from utils.mensajes import (
    CITA_CAMBIO_EN_OTRA_VENTANA,
    DATO_DANADO,
    HORA_NO_DISPONIBLE,
    ID_NO_ENTREGADO,
    NO_EXISTE_CON_ID,
)

# Horas de un día (?1) en que no queda cupo para una especie (?2). El plantel
# son los que la atienden; ocupan un cupo las citas ya asignadas a uno de ellos
# y las por asignar de cualquier animal que alguno de ellos atienda. Una sola
# consulta para mostrar el gris y para guardar: no pueden contradecirse
SQL_HORAS_LLENAS = """
    WITH PLANTEL AS (
        SELECT id_veterinario FROM VETERINARIO_ESPECIE WHERE id_especie = ?2
    )
    SELECT c.hora
    FROM CITA AS c
    WHERE c.fecha = ?1 AND c.estado <> 'CANCELADA'
      AND (
          c.id_veterinario IN (SELECT id_veterinario FROM PLANTEL)
          OR (c.id_veterinario IS NULL AND c.id_especie IN (
              SELECT ve.id_especie FROM VETERINARIO_ESPECIE AS ve
              WHERE ve.id_veterinario IN (SELECT id_veterinario FROM PLANTEL)
          ))
      )
    GROUP BY c.hora
    HAVING COUNT(*) >= (SELECT COUNT(*) FROM PLANTEL)
    ORDER BY c.hora;
"""


class CitaDAO:
    """Guarda y lee las horas reservadas."""

    def __init__(
        self, conexion_db: ConexionDB, veterinario_dao: VeterinarioDAO
    ) -> None:
        """Recibe el DAO que arma los veterinarios (no copia su código)."""
        self.__conexion_db = conexion_db
        self.__veterinarios = veterinario_dao

    def crear_tabla(self) -> None:
        """Crea la tabla CITA y su índice único si no existen."""
        # id_veterinario NULL = por asignar (un 0 no sirve: la FK lo rechaza).
        # Al leer, el modelo recibe una tupla vacía, nunca None
        ddl_tabla = """
            CREATE TABLE IF NOT EXISTS CITA (
                id_cita        INTEGER PRIMARY KEY AUTOINCREMENT,
                rut            TEXT    NOT NULL,
                telefono       TEXT    NOT NULL,
                id_especie     INTEGER NOT NULL,
                motivo         TEXT    NOT NULL,
                comentario     TEXT    NOT NULL DEFAULT '',
                fecha          TEXT    NOT NULL,
                hora           TEXT    NOT NULL,
                id_veterinario INTEGER,
                estado         TEXT    NOT NULL DEFAULT 'POR_ASIGNAR',
                CONSTRAINT chk_rut CHECK (
                    rut GLOB '[0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9K]'
                    OR rut GLOB '[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9K]'
                ),
                CONSTRAINT chk_telefono CHECK (
                    length(telefono) = 9 AND telefono NOT GLOB '*[^0-9]*'
                ),
                CONSTRAINT chk_motivo CHECK (
                    motivo IN ('CONTROL', 'VACUNA', 'ENFERMO', 'OTRO')
                ),
                CONSTRAINT chk_comentario CHECK (
                    comentario = trim(comentario)
                    AND (motivo <> 'OTRO' OR comentario <> '')
                ),
                CONSTRAINT chk_fecha CHECK (fecha IS date(fecha)),
                CONSTRAINT chk_hora CHECK (
                    hora GLOB '[0-2][0-9]:[0-5][0-9]' AND hora < '24:00'
                ),
                CONSTRAINT chk_estado CHECK (
                    (estado = 'POR_ASIGNAR' AND id_veterinario IS NULL)
                    OR (estado IN ('ASIGNADA', 'RECIBIDA')
                        AND id_veterinario IS NOT NULL)
                    OR estado = 'CANCELADA'
                ),
                FOREIGN KEY (id_especie) REFERENCES ESPECIE (id_especie),
                FOREIGN KEY (id_veterinario) REFERENCES VETERINARIO (id_veterinario)
            ) STRICT;
        """
        # Un veterinario no puede tener dos citas a la misma hora, ni con dos
        # ventanas a la vez. Una cancelada libera su hora
        ddl_indice = """
            CREATE UNIQUE INDEX IF NOT EXISTS UX_CITA_VETERINARIO_HORA
            ON CITA (id_veterinario, fecha, hora)
            WHERE estado <> 'CANCELADA';
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl_tabla)
                conn.execute(ddl_indice)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar la tabla de citas") from error

    # ------------------------------------------------------------------
    # C
    # ------------------------------------------------------------------
    def insertar(
        self,
        rut: str,
        telefono: str,
        especie: Especie,
        motivo: MotivoCita,
        comentario: str,
        fecha: date,
        hora: time,
        hoy: date,
    ) -> Cita:
        """Guarda una cita nueva (POR_ASIGNAR) y la DEVUELVE con su ID, si ese
        RUT no tiene otra activa (de 'hoy' en adelante) y queda cupo."""
        datos = Cita.validar_datos(
            rut, telefono, especie, motivo, comentario, fecha, hora
        )
        rut, telefono, especie, motivo, comentario, fecha, hora = datos
        sql_activa = """
            SELECT EXISTS (
                SELECT 1 FROM CITA
                WHERE rut = ? AND fecha >= ?
                  AND estado IN ('POR_ASIGNAR', 'ASIGNADA')
            );
        """
        sql = """
            INSERT INTO CITA
                (rut, telefono, id_especie, motivo, comentario, fecha, hora)
            VALUES (?, ?, ?, ?, ?, ?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                # IMMEDIATE toma el turno de escritura ANTES de revisar: otra
                # ventana espera, y no se cuelan dos en el último cupo
                conn.execute("BEGIN IMMEDIATE;")
                if conn.execute(sql_activa, (rut, hoy.isoformat())).fetchone()[0]:
                    raise ElementoDuplicadoError("Este RUT ya tiene una cita activa.")
                if hora in self._leer_horas_llenas(conn, fecha, especie.id_especie):
                    raise OperacionInvalidaError(HORA_NO_DISPONIBLE.format(hora=hora))
                cursor = conn.execute(
                    sql,
                    (
                        rut,
                        telefono,
                        especie.id_especie,
                        motivo.value,
                        comentario,
                        fecha.isoformat(),
                        hora.strftime("%H:%M"),  # time -> '09:30'
                    ),
                )
                id_nuevo = cursor.lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                # Dentro del with: si algo falla, el INSERT se deshace
                return construir(Cita, id_nuevo, *datos)
        except ERRORES_BD as error:
            raise traducir_error(
                error, "guardar la cita", referencia="La especie no existe."
            ) from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def listar_por_fecha(self, fecha: date) -> list[Cita]:
        """Las citas de un día por hora, también las canceladas ([] si no hay)."""
        return self._leer_citas(fecha=fecha.isoformat())

    def listar_por_asignar(self, desde: date) -> list[Cita]:
        """Las que esperan veterinario, desde ese día, por fecha y hora."""
        return self._leer_citas(por_asignar_desde=desde.isoformat())

    def listar_activas_por_rut(self, rut: str, desde: date) -> list[Cita]:
        """Las pendientes de ese RUT (ya normalizado) desde ese día."""
        return self._leer_citas(rut=rut, activas_desde=desde.isoformat())

    def listar_activas_desde(self, desde: date) -> list[Cita]:
        """Las pendientes (con o sin veterinario) desde ese día, en orden."""
        return self._leer_citas(activas_desde=desde.isoformat())

    def obtener_por_id_estricto(self, id_cita: int) -> Cita:
        """La cita con ese ID, o ElementoNoEncontradoError."""
        citas = self._leer_citas(id_cita=id_cita) if es_id_posible(id_cita) else []
        if not citas:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La cita", id=id_cita)
            )
        return citas[0]

    def listar_horas_llenas(self, fecha: date, id_especie: int) -> list[time]:
        """Horas de ese día sin cupo para esa especie."""
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                return self._leer_horas_llenas(conn, fecha, id_especie)
        except ERRORES_BD as error:
            raise traducir_error(error, "leer las horas ocupadas") from error

    def listar_veterinarios_libres(self, cita: Cita) -> list[Veterinario]:
        """Los que atienden ese animal y no tienen cita a esa hora."""
        sql = """
            SELECT ve.id_veterinario
            FROM VETERINARIO_ESPECIE AS ve
            WHERE ve.id_especie = ? AND NOT EXISTS (
                SELECT 1 FROM CITA AS c
                WHERE c.id_veterinario = ve.id_veterinario
                  AND c.fecha = ? AND c.hora = ? AND c.estado <> 'CANCELADA'
            );
        """
        datos = (
            cita.especie.id_especie,
            cita.fecha.isoformat(),
            cita.hora.strftime("%H:%M"),
        )
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, datos).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "buscar veterinarios libres") from error
        return self.__veterinarios.listar_por_ids(f["id_veterinario"] for f in filas)

    def contar_por_asignar(self, desde: date) -> int:
        """Cuántas esperan veterinario desde ese día (cuenta la BD)."""
        sql = """
            SELECT COUNT(*) FROM CITA
            WHERE estado = 'POR_ASIGNAR' AND fecha >= ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                return conn.execute(sql, (desde.isoformat(),)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "contar las citas") from error

    def contar_por_veterinario(self, id_veterinario: int) -> int:
        """Cuántas citas tiene (también canceladas)."""
        sql = "SELECT COUNT(*) FROM CITA WHERE id_veterinario = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                return conn.execute(sql, (id_veterinario,)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "contar las citas") from error

    # ------------------------------------------------------------------
    # U
    # ------------------------------------------------------------------
    def asignar_veterinario(self, id_cita: int, id_veterinario: int) -> None:
        """Pone (o cambia) el veterinario y deja la cita ASIGNADA."""
        # El estado se repite en el WHERE: otra ventana pudo cancelarla
        sql = """
            UPDATE CITA SET id_veterinario = ?, estado = 'ASIGNADA'
            WHERE id_cita = ? AND estado IN ('POR_ASIGNAR', 'ASIGNADA');
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_veterinario, id_cita))
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "asignar el veterinario",
                duplicado="Ese veterinario ya tiene otra cita a esa hora.",
                referencia="El veterinario no existe.",
            ) from error
        if cursor.rowcount == 0:
            raise OperacionInvalidaError(CITA_CAMBIO_EN_OTRA_VENTANA)

    def cambiar_hora(self, id_cita: int, fecha: date, hora: time) -> None:
        """Mueve una cita pendiente, si queda cupo. Mantiene a su veterinario si
        está libre a la nueva hora; si no, vuelve a POR_ASIGNAR."""
        sql_cita = """
            SELECT c.id_especie, c.id_veterinario, EXISTS (
                SELECT 1 FROM CITA AS otra
                WHERE otra.id_veterinario = c.id_veterinario
                  AND otra.fecha = ? AND otra.hora = ? AND otra.estado <> 'CANCELADA'
            ) AS ocupado
            FROM CITA AS c
            WHERE c.id_cita = ? AND c.estado IN ('POR_ASIGNAR', 'ASIGNADA');
        """
        sql = """
            UPDATE CITA SET fecha = ?, hora = ?, id_veterinario = ?, estado = ?
            WHERE id_cita = ?;
        """
        dia, hora_texto = fecha.isoformat(), hora.strftime("%H:%M")
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                # Igual que insertar: nadie toma el cupo entre revisar y guardar
                conn.execute("BEGIN IMMEDIATE;")
                fila = conn.execute(sql_cita, (dia, hora_texto, id_cita)).fetchone()
                if fila is None:
                    raise OperacionInvalidaError(CITA_CAMBIO_EN_OTRA_VENTANA)
                if hora in self._leer_horas_llenas(conn, fecha, fila["id_especie"]):
                    raise OperacionInvalidaError(HORA_NO_DISPONIBLE.format(hora=hora))
                id_veterinario = None if fila["ocupado"] else fila["id_veterinario"]
                estado = (
                    EstadoCita.POR_ASIGNAR
                    if id_veterinario is None
                    else EstadoCita.ASIGNADA
                )
                conn.execute(
                    sql, (dia, hora_texto, id_veterinario, estado.value, id_cita)
                )
        except ERRORES_BD as error:
            raise traducir_error(error, "cambiar la hora") from error

    def cancelar(self, id_cita: int) -> None:
        """Cancela una cita pendiente: su hora queda libre. No se borra."""
        sql = """
            UPDATE CITA SET estado = 'CANCELADA'
            WHERE id_cita = ? AND estado IN ('POR_ASIGNAR', 'ASIGNADA');
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_cita,))
        except ERRORES_BD as error:
            raise traducir_error(error, "cancelar la cita") from error
        if cursor.rowcount == 0:
            raise OperacionInvalidaError(CITA_CAMBIO_EN_OTRA_VENTANA)

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _leer_horas_llenas(
        self, conn: sqlite3.Connection, fecha: date, id_especie: int
    ) -> list[time]:
        """Con la conexión ya abierta: insertar la usa dentro de SU transacción."""
        filas = conn.execute(SQL_HORAS_LLENAS, (fecha.isoformat(), id_especie))
        return [texto_a_hora(fila["hora"]) for fila in filas]

    def _leer_citas(
        self,
        id_cita: int | None = None,
        fecha: str | None = None,
        por_asignar_desde: str | None = None,
        rut: str | None = None,
        activas_desde: str | None = None,
    ) -> list[Cita]:
        """Las citas que cumplen los filtros (None = no filtra), en orden."""
        sql = """
            SELECT c.id_cita, c.rut, c.telefono, c.motivo, c.comentario,
                   c.fecha, c.hora, c.id_veterinario, c.estado,
                   e.id_especie, e.nombre_especie, e.es_exotica, e.edad_geriatrica
            FROM CITA AS c
            JOIN ESPECIE AS e ON e.id_especie = c.id_especie
            WHERE (?1 IS NULL OR c.id_cita = ?1)
              AND (?2 IS NULL OR c.fecha = ?2)
              AND (?3 IS NULL OR (c.estado = 'POR_ASIGNAR' AND c.fecha >= ?3))
              AND (?4 IS NULL OR c.rut = ?4)
              AND (?5 IS NULL OR (
                  c.estado IN ('POR_ASIGNAR', 'ASIGNADA') AND c.fecha >= ?5
              ))
            ORDER BY c.fecha, c.hora, c.id_cita;
        """
        filtros = (id_cita, fecha, por_asignar_desde, rut, activas_desde)
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas = conn.execute(sql, filtros).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer las citas") from error
        return self._armar_citas(filas)

    def _armar_citas(self, filas: list[sqlite3.Row]) -> list[Cita]:
        """Filas -> citas. Los veterinarios se piden UNA vez para todas (cita
        por cita sería el problema N+1)."""
        # listar_por_ids descarta los NULL (citas por asignar)
        veterinarios = {
            v.id_veterinario: v
            for v in self.__veterinarios.listar_por_ids(
                fila["id_veterinario"] for fila in filas
            )
        }
        return [self._fila_a_cita(fila, veterinarios) for fila in filas]

    def _fila_a_cita(
        self, fila: sqlite3.Row, veterinarios: dict[int, Veterinario]
    ) -> Cita:
        """Fila -> Cita (vuelve a validar: segunda barrera)."""
        id_veterinario = fila["id_veterinario"]
        asignados = (
            (veterinarios[id_veterinario],) if id_veterinario in veterinarios else ()
        )
        try:
            motivo = MotivoCita(fila["motivo"])
            estado = EstadoCita(fila["estado"])
        except ValueError as error:
            raise PersistenciaError(DATO_DANADO) from error
        return construir(
            Cita,
            id_cita=fila["id_cita"],
            rut=fila["rut"],
            telefono=fila["telefono"],
            especie=EspecieDAO._fila_a_especie(fila),
            motivo=motivo,
            comentario=fila["comentario"],
            fecha=texto_a_fecha(fila["fecha"]),
            hora=texto_a_hora(fila["hora"]),
            veterinarios=asignados,
            estado=estado,
        )
