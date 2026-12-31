"""
DAO de las consultas: CONSULTA + sus tablas HIJAS DETALLE_CONSULTA (0 o 1
diagnóstico) y RECETA_MEDICA (líneas). Un solo DAO porque la Consulta es la
raíz del agregado.

Entre que el servicio LEE y GUARDA, otra ventana pudo cambiar la consulta:
cada escritura repite la condición en el WHERE y rowcount = 0 avisa.
"""

import json
import sqlite3
from collections.abc import Iterable
from datetime import date
from typing import TypeVar

from dao.ayudantes import (
    ERRORES_BD,
    construir,
    es_id_posible,
    texto_a_fecha,
    traducir_error,
)
from dao.medicamento_dao import MedicamentoDAO
from dao.veterinario_dao import VeterinarioDAO
from database import ConexionDB
from exceptions import (
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    PersistenciaError,
    StockInsuficienteError,
)
from models import (
    Cita,
    Consulta,
    DetalleConsulta,
    EstadoConsulta,
    Medicamento,
    RecetaMedica,
    Veterinario,
)
from utils.mensajes import (
    CITA_CAMBIO_EN_OTRA_VENTANA,
    CONSULTA_CAMBIO_EN_OTRA_VENTANA,
    DATO_DANADO,
    ID_NO_ENTREGADO,
    NO_EXISTE_CON_ID,
)

# "Cualquier tipo": _buscar(veterinarios, 1) devuelve un Veterinario
T = TypeVar("T")


class ConsultaDAO:
    """Guarda y lee consultas con su diagnóstico y receta."""

    def __init__(
        self,
        conexion_db: ConexionDB,
        veterinario_dao: VeterinarioDAO,
        medicamento_dao: MedicamentoDAO,
    ) -> None:
        """Recibe los DAO que arman veterinarios y medicamentos (no copia su
        código)."""
        self.__conexion_db = conexion_db
        self.__veterinarios = veterinario_dao
        self.__medicamentos = medicamento_dao

    # ------------------------------------------------------------------
    # TABLAS
    # ------------------------------------------------------------------
    def crear_tabla(self) -> None:
        """Crea CONSULTA, DETALLE_CONSULTA y RECETA_MEDICA si no existen."""
        # Sin ON DELETE CASCADE: las consultas no se borran (historial
        # clínico; para eso existe CANCELADA)
        ddl_consulta = """
            CREATE TABLE IF NOT EXISTS CONSULTA (
                id_consulta    INTEGER PRIMARY KEY AUTOINCREMENT,
                id_mascota     INTEGER NOT NULL,
                id_veterinario INTEGER NOT NULL,
                fecha_consulta TEXT    NOT NULL,
                motivo         TEXT    NOT NULL,
                valor_base     INTEGER NOT NULL,
                estado         TEXT    NOT NULL,
                CONSTRAINT chk_fecha CHECK (fecha_consulta IS date(fecha_consulta)),
                CONSTRAINT chk_motivo CHECK (motivo <> '' AND motivo = trim(motivo)),
                CONSTRAINT chk_valor CHECK (valor_base >= 0),
                CONSTRAINT chk_estado CHECK (
                    estado IN ('AGENDADA', 'EN_ATENCION', 'COMPLETADA', 'CANCELADA')
                ),
                FOREIGN KEY (id_mascota) REFERENCES MASCOTA (id_mascota),
                FOREIGN KEY (id_veterinario) REFERENCES VETERINARIO (id_veterinario)
            ) STRICT;
        """
        # id_consulta UNIQUE: 0 o 1 diagnóstico por consulta
        ddl_detalle = """
            CREATE TABLE IF NOT EXISTS DETALLE_CONSULTA (
                id_detalle  INTEGER PRIMARY KEY AUTOINCREMENT,
                id_consulta INTEGER NOT NULL UNIQUE,
                diagnostico TEXT    NOT NULL,
                tratamiento TEXT    NOT NULL,
                CONSTRAINT chk_diagnostico CHECK (
                    diagnostico <> '' AND diagnostico = trim(diagnostico)
                ),
                CONSTRAINT chk_tratamiento CHECK (
                    tratamiento <> '' AND tratamiento = trim(tratamiento)
                ),
                FOREIGN KEY (id_consulta) REFERENCES CONSULTA (id_consulta)
            ) STRICT;
        """
        # precio_cobrado 0 = aún no se cobra (sin NULL). La FK a MEDICAMENTO impide
        # eliminar un medicamento recetado
        ddl_receta = """
            CREATE TABLE IF NOT EXISTS RECETA_MEDICA (
                id_receta_medica INTEGER PRIMARY KEY AUTOINCREMENT,
                id_detalle       INTEGER NOT NULL,
                id_medicamento   INTEGER NOT NULL,
                cantidad         INTEGER NOT NULL,
                instrucciones    TEXT    NOT NULL,
                precio_cobrado   INTEGER NOT NULL DEFAULT 0,
                CONSTRAINT chk_cantidad CHECK (cantidad > 0),
                CONSTRAINT chk_instrucciones CHECK (
                    instrucciones <> '' AND instrucciones = trim(instrucciones)
                ),
                CONSTRAINT chk_precio CHECK (
                    precio_cobrado >= 0
                ),
                FOREIGN KEY (id_detalle) REFERENCES DETALLE_CONSULTA (id_detalle),
                FOREIGN KEY (id_medicamento) REFERENCES MEDICAMENTO (id_medicamento)
            ) STRICT;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl_consulta)
                conn.execute(ddl_detalle)
                conn.execute(ddl_receta)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar las tablas de consultas") from error

    # ------------------------------------------------------------------
    # C: CONSULTA NUEVA
    # ------------------------------------------------------------------
    def insertar(
        self,
        id_mascota: int,
        fecha_consulta: date,
        motivo: str,
        valor_base: int,
        veterinario: Veterinario,
    ) -> Consulta:
        """Guarda una consulta nueva (AGENDADA, sin detalle) de esa mascota y
        la DEVUELVE armada con el ID de la BD (la consulta no sabe de qué
        mascota es: llega aparte)."""
        datos = Consulta.validar_datos(fecha_consulta, motivo, valor_base, veterinario)
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                return self._insertar_fila(conn, id_mascota, *datos)
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "guardar la consulta",
                referencia="La mascota o el veterinario no existen.",
            ) from error

    def insertar_de_cita(
        self, cita: Cita, id_mascota: int, valor_base: int
    ) -> Consulta:
        """Llegó el paciente: la cita queda RECIBIDA y nace su consulta, en UNA
        transacción (nunca una cita recibida sin consulta, ni al revés)."""
        datos = Consulta.validar_datos(
            cita.fecha, cita.describir_motivo(), valor_base, cita.veterinario
        )
        # Veterinario, día y hora van en el WHERE: otra ventana pudo cambiarlos
        sql = """
            UPDATE CITA SET estado = 'RECIBIDA'
            WHERE id_cita = ? AND estado = 'ASIGNADA' AND id_veterinario = ?
              AND fecha = ? AND hora = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (
                        cita.id_cita,
                        cita.veterinario.id_veterinario,
                        cita.fecha.isoformat(),
                        cita.hora.strftime("%H:%M"),
                    ),
                )
                if cursor.rowcount == 0:
                    raise OperacionInvalidaError(CITA_CAMBIO_EN_OTRA_VENTANA)
                return self._insertar_fila(conn, id_mascota, *datos)
        except ERRORES_BD as error:
            raise traducir_error(
                error, "recibir al paciente", referencia="La mascota no existe."
            ) from error

    @staticmethod
    def _insertar_fila(
        conn: sqlite3.Connection,
        id_mascota: int,
        fecha_consulta: date,
        motivo: str,
        valor_base: int,
        veterinario: Veterinario,
    ) -> Consulta:
        """El INSERT, con la conexión ya abierta (dentro de la transacción de
        quien llama: si algo falla, se deshace todo)."""
        sql = """
            INSERT INTO CONSULTA (id_mascota, id_veterinario, fecha_consulta,
                                  motivo, valor_base, estado)
            VALUES (?, ?, ?, ?, ?, ?);
        """
        cursor = conn.execute(
            sql,
            (
                id_mascota,
                veterinario.id_veterinario,
                fecha_consulta.isoformat(),
                motivo,
                valor_base,
                EstadoConsulta.AGENDADA.value,  # Enum -> 'AGENDADA'
            ),
        )
        id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError(ID_NO_ENTREGADO)
        return construir(
            Consulta, id_nuevo, fecha_consulta, motivo, valor_base, veterinario
        )

    # ------------------------------------------------------------------
    # R: LEER
    # ------------------------------------------------------------------
    def listar_todas(self) -> list[Consulta]:
        """Todas, en orden de registro."""
        return self._solo_consultas(self._leer_con_mascota())

    def listar_por_mascota(self, id_mascota: int) -> list[Consulta]:
        """Las consultas de una mascota ([] si no tiene o no existe)."""
        return self._solo_consultas(self._leer_con_mascota(id_mascota=id_mascota))

    def listar_por_estados(self, estados: Iterable[EstadoConsulta]) -> list[Consulta]:
        """Solo las de esos estados (filtra la BD con WHERE). Sin estados válidos
        devuelve []."""
        validos = sorted({e.value for e in estados if isinstance(e, EstadoConsulta)})
        if not validos:
            return []
        return self._solo_consultas(self._leer_con_mascota(estados=validos))

    def agrupar_por_mascota(self) -> dict[int, list[Consulta]]:
        """{id_mascota: [consultas]} en una lectura (sin N+1). Una mascota sin
        consultas no aparece: usar .get(id, [])."""
        return self._agrupar(self._leer_con_mascota())

    def agrupar_por_mascota_del_propietario(
        self, id_propietario: int
    ) -> dict[int, list[Consulta]]:
        """Igual, pero solo las mascotas de ese dueño (JOIN con MASCOTA): para
        armar UNA ficha no se leen las consultas de toda la clínica."""
        return self._agrupar(self._leer_con_mascota(id_propietario=id_propietario))

    def obtener_por_id_estricto(self, id_consulta: int) -> Consulta:
        """La consulta con ese ID, o ElementoNoEncontradoError."""
        consultas: list[Consulta] = []
        if es_id_posible(id_consulta):
            consultas = self._solo_consultas(
                self._leer_con_mascota(id_consulta=id_consulta)
            )
        if not consultas:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La consulta", id=id_consulta)
            )
        return consultas[0]

    def contar_por_veterinario(self, id_veterinario: int) -> int:
        """Cuántas consultas tiene ese veterinario (todas, también canceladas).
        Cuenta la BD: no se traen las consultas a Python para compararlas."""
        sql = "SELECT COUNT(*) FROM CONSULTA WHERE id_veterinario = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                return conn.execute(sql, (id_veterinario,)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "contar las consultas") from error

    def contar_recetas_con_medicamento(self, id_medicamento: int) -> int:
        """Cuántas líneas de receta usan ese medicamento (cobradas o no)."""
        sql = "SELECT COUNT(*) FROM RECETA_MEDICA WHERE id_medicamento = ?;"
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                return conn.execute(sql, (id_medicamento,)).fetchone()[0]
        except ERRORES_BD as error:
            raise traducir_error(error, "contar las recetas") from error

    # ------------------------------------------------------------------
    # U: AVANZAR LA CONSULTA
    # ------------------------------------------------------------------
    def registrar_detalle(
        self, id_consulta: int, diagnostico: str, tratamiento: str
    ) -> DetalleConsulta:
        """Guarda el diagnóstico y pasa a EN_ATENCION, juntos (solo si sigue
        AGENDADA: otra ventana pudo atenderla o cancelarla). Devuelve el
        detalle armado con el ID de la BD."""
        diagnostico, tratamiento = DetalleConsulta.validar_datos(
            diagnostico, tratamiento
        )
        sql_estado = """
            UPDATE CONSULTA SET estado = 'EN_ATENCION'
            WHERE id_consulta = ? AND estado = 'AGENDADA';
        """
        sql_detalle = """
            INSERT INTO DETALLE_CONSULTA (id_consulta, diagnostico, tratamiento)
            VALUES (?, ?, ?);
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql_estado, (id_consulta,))
                self._revisar_cambio(conn, cursor, id_consulta)
                cursor = conn.execute(
                    sql_detalle, (id_consulta, diagnostico, tratamiento)
                )
                id_nuevo = cursor.lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                return construir(DetalleConsulta, id_nuevo, diagnostico, tratamiento)
        except ERRORES_BD as error:
            raise traducir_error(
                error,
                "guardar el diagnóstico",
                duplicado="La consulta ya tiene un diagnóstico.",
            ) from error

    def cancelar(self, id_consulta: int) -> None:
        """Pasa a CANCELADA si todavía no terminó. No toca el stock."""
        sql = """
            UPDATE CONSULTA SET estado = 'CANCELADA'
            WHERE id_consulta = ? AND estado IN ('AGENDADA', 'EN_ATENCION');
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_consulta,))
                self._revisar_cambio(conn, cursor, id_consulta)
        except ERRORES_BD as error:
            raise traducir_error(error, "cancelar la consulta") from error

    def completar(self, consulta: Consulta) -> None:
        """Guarda estado, stock y precios congelados en UNA transacción (todo
        o nada). En memoria el servicio ya completó la consulta."""
        if consulta.estado != EstadoConsulta.COMPLETADA or not consulta.tiene_detalle():
            raise PersistenciaError("Solo se guarda una consulta ya COMPLETADA.")
        detalle = consulta.detalle
        sql_estado = """
            UPDATE CONSULTA SET estado = 'COMPLETADA'
            WHERE id_consulta = ? AND estado = 'EN_ATENCION';
        """
        # La BD resta con el valor REAL: si dos ventanas leen stock 10 y
        # despachan 6, la segunda no encuentra "stock >= 6" y falla
        sql_stock = """
            UPDATE MEDICAMENTO SET stock = stock - ?
            WHERE id_medicamento = ? AND stock >= ?;
        """
        sql_precio = """
            UPDATE RECETA_MEDICA SET precio_cobrado = ?
            WHERE id_receta_medica = ? AND id_detalle = ?
              AND precio_cobrado = 0;
        """
        sql_sin_cobrar = """
            SELECT COUNT(*) FROM RECETA_MEDICA
            WHERE id_detalle = ? AND precio_cobrado = 0;
        """
        # Suma por ID de medicamento: dos líneas de 3 Meloxicam descuentan 6
        medicamentos: dict[int, Medicamento] = {}
        pedidos: dict[int, int] = {}
        for receta in detalle.recetas:
            id_med = receta.medicamento.id_medicamento
            medicamentos[id_med] = receta.medicamento
            pedidos[id_med] = pedidos.get(id_med, 0) + receta.cantidad

        try:
            with self.__conexion_db.obtener_conexion() as conn:
                # 1. Estado (si otra ventana la completó o canceló, se detiene)
                cursor = conn.execute(sql_estado, (consulta.id_consulta,))
                self._revisar_cambio(conn, cursor, consulta.id_consulta)
                # 2. Stock
                for id_med, cantidad in pedidos.items():
                    datos = (cantidad, id_med, cantidad)
                    if conn.execute(sql_stock, datos).rowcount == 0:
                        raise StockInsuficienteError(
                            self._mensaje_sin_stock(
                                conn, medicamentos[id_med], cantidad
                            )
                        )
                # 3. Precios congelados
                for receta in detalle.recetas:
                    datos_precio = (
                        receta.precio_cobrado,
                        receta.id_receta_medica,
                        detalle.id_detalle,
                    )
                    if conn.execute(sql_precio, datos_precio).rowcount == 0:
                        # otra ventana borró esa línea de la receta
                        raise OperacionInvalidaError(CONSULTA_CAMBIO_EN_OTRA_VENTANA)
                # 4. Ninguna línea sin cobrar (otra ventana pudo agregar una)
                if conn.execute(sql_sin_cobrar, (detalle.id_detalle,)).fetchone()[0]:
                    raise OperacionInvalidaError(CONSULTA_CAMBIO_EN_OTRA_VENTANA)
        except ERRORES_BD as error:
            raise traducir_error(error, "completar la consulta") from error

    # ------------------------------------------------------------------
    # RECETAS (solo mientras la consulta está EN_ATENCION)
    # ------------------------------------------------------------------
    def insertar_receta(
        self,
        id_detalle: int,
        cantidad: int,
        instrucciones: str,
        medicamento: Medicamento,
    ) -> RecetaMedica:
        """Guarda una línea nueva y la DEVUELVE con el ID de la BD.
        INSERT ... SELECT: solo si la consulta sigue EN_ATENCION."""
        cantidad, instrucciones, medicamento = RecetaMedica.validar_datos(
            cantidad, instrucciones, medicamento
        )
        sql = """
            INSERT INTO RECETA_MEDICA
                (id_detalle, id_medicamento, cantidad, instrucciones)
            SELECT d.id_detalle, ?, ?, ?
            FROM DETALLE_CONSULTA AS d
            JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
            WHERE d.id_detalle = ? AND c.estado = 'EN_ATENCION';
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (medicamento.id_medicamento, cantidad, instrucciones, id_detalle),
                )
                if cursor.rowcount == 0:
                    raise OperacionInvalidaError(
                        "Solo se agregan recetas a una consulta EN_ATENCION."
                    )
                id_nuevo = cursor.lastrowid
                if id_nuevo is None:
                    raise PersistenciaError(ID_NO_ENTREGADO)
                return construir(
                    RecetaMedica, id_nuevo, cantidad, instrucciones, medicamento
                )
        except ERRORES_BD as error:
            raise traducir_error(
                error, "guardar la receta", referencia="El medicamento no existe."
            ) from error

    def actualizar_receta(self, receta: RecetaMedica) -> None:
        """Guarda cantidad e instrucciones (cambiar el medicamento = anular y
        agregar otra). Solo si la consulta sigue EN_ATENCION."""
        sql = """
            UPDATE RECETA_MEDICA SET cantidad = ?, instrucciones = ?
            WHERE id_receta_medica = ? AND id_detalle IN (
                SELECT d.id_detalle
                FROM DETALLE_CONSULTA AS d
                JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
                WHERE c.estado = 'EN_ATENCION'
            );
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(
                    sql,
                    (receta.cantidad, receta.instrucciones, receta.id_receta_medica),
                )
                self._revisar_receta(conn, cursor, receta.id_receta_medica)
        except ERRORES_BD as error:
            raise traducir_error(error, "actualizar la receta") from error

    def eliminar_receta(self, id_receta_medica: int) -> None:
        """Anula una línea borrando la fila (aún no se cobró nada)."""
        sql = """
            DELETE FROM RECETA_MEDICA
            WHERE id_receta_medica = ? AND id_detalle IN (
                SELECT d.id_detalle
                FROM DETALLE_CONSULTA AS d
                JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
                WHERE c.estado = 'EN_ATENCION'
            );
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                cursor = conn.execute(sql, (id_receta_medica,))
                self._revisar_receta(conn, cursor, id_receta_medica)
        except ERRORES_BD as error:
            raise traducir_error(error, "anular la receta") from error

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    @staticmethod
    def _revisar_cambio(
        conn: sqlite3.Connection, cursor: sqlite3.Cursor, id_consulta: int
    ) -> None:
        """Si el UPDATE no cambió nada, lanza el error que corresponde (no
        existe / cambió en otra ventana); dentro del with = rollback."""
        if cursor.rowcount > 0:
            return
        sql = "SELECT EXISTS (SELECT 1 FROM CONSULTA WHERE id_consulta = ?);"
        if conn.execute(sql, (id_consulta,)).fetchone()[0] == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La consulta", id=id_consulta)
            )
        raise OperacionInvalidaError(CONSULTA_CAMBIO_EN_OTRA_VENTANA)

    @staticmethod
    def _revisar_receta(
        conn: sqlite3.Connection, cursor: sqlite3.Cursor, id_receta: int
    ) -> None:
        """Como _revisar_cambio, para una receta."""
        if cursor.rowcount > 0:
            return
        sql = "SELECT EXISTS (SELECT 1 FROM RECETA_MEDICA WHERE id_receta_medica = ?);"
        if conn.execute(sql, (id_receta,)).fetchone()[0] == 0:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La receta", id=id_receta)
            )
        raise OperacionInvalidaError(
            "Solo se cambian recetas de una consulta EN_ATENCION."
        )

    @staticmethod
    def _mensaje_sin_stock(
        conn: sqlite3.Connection, medicamento: Medicamento, cantidad: int
    ) -> str:
        """Mismo mensaje que el servicio, con el stock REAL de la BD."""
        sql = "SELECT stock FROM MEDICAMENTO WHERE id_medicamento = ?;"
        fila = conn.execute(sql, (medicamento.id_medicamento,)).fetchone()
        hay = fila["stock"] if fila is not None else 0
        return (
            f"Falta stock de: {medicamento.nombre_comercial} "
            f"(se piden {cantidad}, hay {hay})"
        )

    @staticmethod
    def _agrupar(pares: list[tuple[int, Consulta]]) -> dict[int, list[Consulta]]:
        """Pares (id_mascota, consulta) -> {id_mascota: [consultas]}."""
        grupos: dict[int, list[Consulta]] = {}
        for id_mascota, consulta in pares:
            grupos.setdefault(id_mascota, []).append(consulta)
        return grupos

    @staticmethod
    def _solo_consultas(pares: list[tuple[int, Consulta]]) -> list[Consulta]:
        """Pares (id_mascota, consulta) -> solo las consultas."""
        return [consulta for _, consulta in pares]

    def _leer_con_mascota(
        self,
        id_mascota: int | None = None,
        id_consulta: int | None = None,
        id_propietario: int | None = None,
        estados: list[str] | None = None,
    ) -> list[tuple[int, Consulta]]:
        """Pares (id de la mascota, consulta) con detalle y recetas. Siempre 3
        SELECT con el mismo filtro (sin N+1); cada filtro en None = no filtrar.
        El JOIN con MASCOTA da el dueño de cada consulta."""
        sql_consultas = """
            SELECT c.id_consulta, c.id_mascota, c.id_veterinario, c.fecha_consulta,
                   c.motivo, c.valor_base, c.estado
            FROM CONSULTA AS c
            JOIN MASCOTA AS m ON m.id_mascota = c.id_mascota
            WHERE (? IS NULL OR c.id_mascota = ?)
              AND (? IS NULL OR c.id_consulta = ?)
              AND (? IS NULL OR m.id_propietario = ?)
              AND (? IS NULL OR c.estado IN (SELECT value FROM json_each(?)))
            ORDER BY c.id_consulta;
        """
        sql_detalles = """
            SELECT d.id_detalle, d.id_consulta, d.diagnostico, d.tratamiento
            FROM DETALLE_CONSULTA AS d
            JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
            JOIN MASCOTA AS m ON m.id_mascota = c.id_mascota
            WHERE (? IS NULL OR c.id_mascota = ?)
              AND (? IS NULL OR c.id_consulta = ?)
              AND (? IS NULL OR m.id_propietario = ?)
              AND (? IS NULL OR c.estado IN (SELECT value FROM json_each(?)));
        """
        sql_recetas = """
            SELECT r.id_receta_medica, r.id_detalle, r.id_medicamento,
                   r.cantidad, r.instrucciones, r.precio_cobrado
            FROM RECETA_MEDICA AS r
            JOIN DETALLE_CONSULTA AS d ON d.id_detalle = r.id_detalle
            JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
            JOIN MASCOTA AS m ON m.id_mascota = c.id_mascota
            WHERE (? IS NULL OR c.id_mascota = ?)
              AND (? IS NULL OR c.id_consulta = ?)
              AND (? IS NULL OR m.id_propietario = ?)
              AND (? IS NULL OR c.estado IN (SELECT value FROM json_each(?)))
            ORDER BY r.id_receta_medica;
        """
        # Los estados viajan como UN dato JSON '["AGENDADA", ...]' (json_each)
        estados_json = json.dumps(estados) if estados else None
        datos = (
            id_mascota,
            id_mascota,
            id_consulta,
            id_consulta,
            id_propietario,
            id_propietario,
            estados_json,
            estados_json,
        )
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                filas_c = conn.execute(sql_consultas, datos).fetchall()
                filas_d = conn.execute(sql_detalles, datos).fetchall()
                filas_r = conn.execute(sql_recetas, datos).fetchall()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer las consultas") from error
        if not filas_c:
            return []

        # Veterinarios y medicamentos: SOLO los que aparecen en estas filas, una
        # vez por lectura, a SUS DAO. Mapa de identidad (vive solo en esta
        # función): dos líneas de AMOXICILINA comparten el objeto
        veterinarios: dict[int, Veterinario] = {
            v.id_veterinario: v
            for v in self.__veterinarios.listar_por_ids(
                {fila["id_veterinario"] for fila in filas_c}
            )
        }
        medicamentos: dict[int, Medicamento] = {
            m.id_medicamento: m
            for m in self.__medicamentos.listar_por_ids(
                {fila["id_medicamento"] for fila in filas_r}
            )
        }

        # De adentro hacia afuera: recetas -> detalle -> consulta
        recetas_de: dict[int, list[RecetaMedica]] = {}
        for fila in filas_r:
            receta = construir(
                RecetaMedica,
                cantidad=fila["cantidad"],
                instrucciones=fila["instrucciones"],
                medicamento=self._buscar(medicamentos, fila["id_medicamento"]),
                precio_cobrado=fila["precio_cobrado"],  # 0 o el congelado
                id_receta_medica=fila["id_receta_medica"],
            )
            recetas_de.setdefault(fila["id_detalle"], []).append(receta)

        # Tupla de 0 o 1 detalle por consulta (el modelo no recibe None)
        detalle_de: dict[int, tuple[DetalleConsulta, ...]] = {}
        for fila in filas_d:
            detalle_de[fila["id_consulta"]] = (
                construir(
                    DetalleConsulta,
                    diagnostico=fila["diagnostico"],
                    tratamiento=fila["tratamiento"],
                    recetas=recetas_de.get(fila["id_detalle"], []),
                    id_detalle=fila["id_detalle"],
                ),
            )

        # Por el constructor, SIN cambiar_estado(): se copia lo guardado (no
        # descuenta stock de nuevo)
        return [
            (
                fila["id_mascota"],
                construir(
                    Consulta,
                    fecha_consulta=texto_a_fecha(fila["fecha_consulta"]),
                    motivo=fila["motivo"],
                    valor_base=fila["valor_base"],
                    veterinario=self._buscar(veterinarios, fila["id_veterinario"]),
                    detalles=detalle_de.get(fila["id_consulta"], ()),
                    estado=self._texto_a_estado(fila["estado"]),
                    id_consulta=fila["id_consulta"],
                ),
            )
            for fila in filas_c
        ]

    @staticmethod
    def _buscar(mapa: dict[int, T], clave: int) -> T:
        """mapa[clave], o PersistenciaError si falta (BD modificada a mano)."""
        if clave not in mapa:
            raise PersistenciaError(DATO_DANADO)
        return mapa[clave]

    @staticmethod
    def _texto_a_estado(texto: str) -> EstadoConsulta:
        """'COMPLETADA' -> EstadoConsulta.COMPLETADA."""
        try:
            return EstadoConsulta(texto)
        except ValueError as error:
            raise PersistenciaError(
                "Hay un registro con un estado dañado en la base de datos."
            ) from error
