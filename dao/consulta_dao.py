"""
DAO de las consultas: CONSULTA + sus tablas HIJAS DETALLE_CONSULTA (0 o 1
diagnóstico) y RECETA_MEDICA (líneas). Un solo DAO porque la Consulta es la
raíz del agregado.

Entre que el servicio LEE y GUARDA, otra ventana pudo cambiar la consulta:
cada escritura repite la condición en el WHERE y rowcount = 0 avisa.
"""

import sqlite3
from typing import Dict, List, Optional, Tuple, TypeVar

from dao.base_dao import BaseDAO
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
    Consulta,
    DetalleConsulta,
    EstadoConsulta,
    Medicamento,
    RecetaMedica,
    Veterinario,
)


_MENSAJE_CAMBIO = (
    "La consulta cambió en otra ventana. Vuelva a abrirla e intente de nuevo."
)

# "Cualquier tipo": _buscar(veterinarios, 1) devuelve un Veterinario
T = TypeVar("T")


class ConsultaDAO(BaseDAO):
    """Guarda y lee consultas con su diagnóstico y receta."""

    def __init__(
        self,
        conexion_db: ConexionDB,
        veterinario_dao: VeterinarioDAO,
        medicamento_dao: MedicamentoDAO,
    ) -> None:
        """Recibe los DAO que arman veterinarios y medicamentos (no copia su
        código)."""
        # Antes del super(): ese constructor llama a crear_tabla()
        self.__veterinarios = veterinario_dao
        self.__medicamentos = medicamento_dao
        super().__init__(conexion_db)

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
        # precio_cobrado NULL = aún no se cobra. La FK a MEDICAMENTO impide
        # eliminar un medicamento recetado
        ddl_receta = """
            CREATE TABLE IF NOT EXISTS RECETA_MEDICA (
                id_receta_medica INTEGER PRIMARY KEY AUTOINCREMENT,
                id_detalle       INTEGER NOT NULL,
                id_medicamento   INTEGER NOT NULL,
                cantidad         INTEGER NOT NULL,
                instrucciones    TEXT    NOT NULL,
                precio_cobrado   INTEGER,
                CONSTRAINT chk_cantidad CHECK (cantidad > 0),
                CONSTRAINT chk_instrucciones CHECK (
                    instrucciones <> '' AND instrucciones = trim(instrucciones)
                ),
                CONSTRAINT chk_precio CHECK (
                    precio_cobrado IS NULL OR precio_cobrado > 0
                ),
                FOREIGN KEY (id_detalle) REFERENCES DETALLE_CONSULTA (id_detalle),
                FOREIGN KEY (id_medicamento) REFERENCES MEDICAMENTO (id_medicamento)
            ) STRICT;
        """
        with self._abrir_sesion("preparar las tablas de consultas") as conn:
            conn.execute(ddl_consulta)
            conn.execute(ddl_detalle)
            conn.execute(ddl_receta)

    # ------------------------------------------------------------------
    # C: CONSULTA NUEVA
    # ------------------------------------------------------------------
    def insertar(self, consulta: Consulta, id_mascota: int) -> None:
        """Guarda una consulta nueva de esa mascota y le asigna el ID de la BD
        (la consulta no sabe de qué mascota es: llega aparte)."""
        if consulta.id_consulta is not None:
            raise PersistenciaError("La consulta ya está guardada.")
        if consulta.detalle is not None:
            # El diagnóstico se guarda con registrar_detalle; aquí se perdería
            raise PersistenciaError("Una consulta nueva no puede traer detalle.")
        sql = """
            INSERT INTO CONSULTA (id_mascota, id_veterinario, fecha_consulta,
                                  motivo, valor_base, estado)
            VALUES (?, ?, ?, ?, ?, ?);
        """
        with self._abrir_sesion(
            "guardar la consulta", referencia="La mascota o el veterinario no existen."
        ) as conn:
            cursor = conn.execute(
                sql,
                (
                    id_mascota,
                    consulta.veterinario.id_veterinario,
                    consulta.fecha_consulta.isoformat(),
                    consulta.motivo,
                    consulta.valor_base,
                    consulta.estado.value,  # Enum -> 'AGENDADA'
                ),
            )
            id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError("La base de datos no entregó el ID.")
        consulta.asignar_id(id_nuevo)

    # ------------------------------------------------------------------
    # R: LEER
    # ------------------------------------------------------------------
    def listar_todas(self) -> List[Consulta]:
        """Todas, en orden de registro."""
        return self._leer_consultas(id_mascota=None, id_consulta=None)

    def listar_por_mascota(self, id_mascota: int) -> List[Consulta]:
        """Las consultas de una mascota ([] si no tiene o no existe)."""
        return self._leer_consultas(id_mascota=id_mascota, id_consulta=None)

    def agrupar_por_mascota(self) -> Dict[int, List[Consulta]]:
        """{id_mascota: [consultas]} en una lectura (sin N+1). Una mascota sin
        consultas no aparece: usar .get(id, [])."""
        grupos: Dict[int, List[Consulta]] = {}
        for id_mascota, consulta in self._leer_con_mascota(None, None):
            grupos.setdefault(id_mascota, []).append(consulta)
        return grupos

    def obtener_por_id_estricto(self, id_consulta: int) -> Consulta:
        """La consulta con ese ID, o ElementoNoEncontradoError."""
        consultas: List[Consulta] = []
        if self._es_id_posible(id_consulta):
            consultas = self._leer_consultas(id_mascota=None, id_consulta=id_consulta)
        if not consultas:
            raise ElementoNoEncontradoError(
                f"La consulta con ID {id_consulta} no existe."
            )
        return consultas[0]

    # ------------------------------------------------------------------
    # U: AVANZAR LA CONSULTA
    # ------------------------------------------------------------------
    def registrar_detalle(self, consulta: Consulta) -> None:
        """Guarda el diagnóstico y pasa a EN_ATENCION, juntos (solo si sigue
        AGENDADA: otra ventana pudo atenderla o cancelarla)."""
        detalle = consulta.detalle
        if (
            detalle is None
            or detalle.id_detalle is not None
            or consulta.estado != EstadoConsulta.EN_ATENCION
        ):
            raise PersistenciaError("La consulta no trae un diagnóstico nuevo.")
        sql_estado = """
            UPDATE CONSULTA SET estado = 'EN_ATENCION'
            WHERE id_consulta = ? AND estado = 'AGENDADA';
        """
        sql_detalle = """
            INSERT INTO DETALLE_CONSULTA (id_consulta, diagnostico, tratamiento)
            VALUES (?, ?, ?);
        """
        with self._abrir_sesion(
            "guardar el diagnóstico",
            duplicado="La consulta ya tiene un diagnóstico.",
        ) as conn:
            cursor = conn.execute(sql_estado, (consulta.id_consulta,))
            self._revisar_cambio(conn, cursor, consulta.id_consulta)
            cursor = conn.execute(
                sql_detalle,
                (consulta.id_consulta, detalle.diagnostico, detalle.tratamiento),
            )
            id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError("La base de datos no entregó el ID.")
        detalle.asignar_id(id_nuevo)

    def cancelar(self, id_consulta: int) -> None:
        """Pasa a CANCELADA si todavía no terminó. No toca el stock."""
        sql = """
            UPDATE CONSULTA SET estado = 'CANCELADA'
            WHERE id_consulta = ? AND estado IN ('AGENDADA', 'EN_ATENCION');
        """
        with self._abrir_sesion("cancelar la consulta") as conn:
            cursor = conn.execute(sql, (id_consulta,))
            self._revisar_cambio(conn, cursor, id_consulta)

    def completar(self, consulta: Consulta) -> None:
        """Guarda estado, stock y precios congelados en UNA transacción (todo
        o nada). En memoria el servicio ya completó la consulta."""
        detalle = consulta.detalle
        if consulta.estado != EstadoConsulta.COMPLETADA or detalle is None:
            raise PersistenciaError("Solo se guarda una consulta ya COMPLETADA.")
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
              AND precio_cobrado IS NULL;
        """
        sql_sin_cobrar = """
            SELECT COUNT(*) FROM RECETA_MEDICA
            WHERE id_detalle = ? AND precio_cobrado IS NULL;
        """
        # Suma por medicamento: dos líneas de 3 Meloxicam descuentan 6 juntas
        pedidos: Dict[Medicamento, int] = {}
        for receta in detalle.recetas:
            pedidos[receta.medicamento] = (
                pedidos.get(receta.medicamento, 0) + receta.cantidad
            )

        with self._abrir_sesion("completar la consulta") as conn:
            # 1. Estado (si otra ventana la completó o canceló, se detiene)
            cursor = conn.execute(sql_estado, (consulta.id_consulta,))
            self._revisar_cambio(conn, cursor, consulta.id_consulta)
            # 2. Stock
            for medicamento, cantidad in pedidos.items():
                datos = (cantidad, medicamento.id_medicamento, cantidad)
                if conn.execute(sql_stock, datos).rowcount == 0:
                    raise StockInsuficienteError(
                        self._mensaje_sin_stock(conn, medicamento, cantidad)
                    )
            # 3. Precios congelados
            for receta in detalle.recetas:
                datos_precio = (
                    receta.precio_cobrado,
                    receta.id_receta_medica,
                    detalle.id_detalle,
                )
                if conn.execute(sql_precio, datos_precio).rowcount == 0:
                    raise OperacionInvalidaError(_MENSAJE_CAMBIO)  # la borraron
            # 4. Ninguna línea sin cobrar (otra ventana pudo agregar una)
            if conn.execute(sql_sin_cobrar, (detalle.id_detalle,)).fetchone()[0]:
                raise OperacionInvalidaError(_MENSAJE_CAMBIO)

    # ------------------------------------------------------------------
    # RECETAS (solo mientras la consulta está EN_ATENCION)
    # ------------------------------------------------------------------
    def insertar_receta(self, detalle: DetalleConsulta, receta: RecetaMedica) -> None:
        """Guarda una línea nueva y le asigna el ID. INSERT ... SELECT: solo
        si la consulta sigue EN_ATENCION."""
        if receta.id_receta_medica is not None:
            raise PersistenciaError("La receta ya está guardada.")
        sql = """
            INSERT INTO RECETA_MEDICA
                (id_detalle, id_medicamento, cantidad, instrucciones)
            SELECT d.id_detalle, ?, ?, ?
            FROM DETALLE_CONSULTA AS d
            JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
            WHERE d.id_detalle = ? AND c.estado = 'EN_ATENCION';
        """
        with self._abrir_sesion(
            "guardar la receta", referencia="El medicamento no existe."
        ) as conn:
            cursor = conn.execute(
                sql,
                (
                    receta.medicamento.id_medicamento,
                    receta.cantidad,
                    receta.instrucciones,
                    detalle.id_detalle,
                ),
            )
            if cursor.rowcount == 0:
                raise OperacionInvalidaError(
                    "Solo se agregan recetas a una consulta EN_ATENCION."
                )
            id_nuevo = cursor.lastrowid
        if id_nuevo is None:
            raise PersistenciaError("La base de datos no entregó el ID.")
        receta.asignar_id(id_nuevo)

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
        with self._abrir_sesion("actualizar la receta") as conn:
            cursor = conn.execute(
                sql, (receta.cantidad, receta.instrucciones, receta.id_receta_medica)
            )
            self._revisar_receta(conn, cursor, receta.id_receta_medica)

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
        with self._abrir_sesion("anular la receta") as conn:
            cursor = conn.execute(sql, (id_receta_medica,))
            self._revisar_receta(conn, cursor, id_receta_medica)

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    @staticmethod
    def _revisar_cambio(
        conn: sqlite3.Connection, cursor: sqlite3.Cursor, id_consulta: Optional[int]
    ) -> None:
        """Si el UPDATE no cambió nada, lanza el error que corresponde (no
        existe / cambió en otra ventana); dentro del with = rollback."""
        if cursor.rowcount > 0:
            return
        sql = "SELECT EXISTS (SELECT 1 FROM CONSULTA WHERE id_consulta = ?);"
        if conn.execute(sql, (id_consulta,)).fetchone()[0] == 0:
            raise ElementoNoEncontradoError(
                f"La consulta con ID {id_consulta} no existe."
            )
        raise OperacionInvalidaError(_MENSAJE_CAMBIO)

    @staticmethod
    def _revisar_receta(
        conn: sqlite3.Connection, cursor: sqlite3.Cursor, id_receta: Optional[int]
    ) -> None:
        """Como _revisar_cambio, para una receta."""
        if cursor.rowcount > 0:
            return
        sql = "SELECT EXISTS (SELECT 1 FROM RECETA_MEDICA WHERE id_receta_medica = ?);"
        if conn.execute(sql, (id_receta,)).fetchone()[0] == 0:
            raise ElementoNoEncontradoError(f"La receta con ID {id_receta} no existe.")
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

    def _leer_consultas(
        self, id_mascota: Optional[int], id_consulta: Optional[int]
    ) -> List[Consulta]:
        """Las consultas sin el ID de la mascota (None = sin filtro)."""
        pares = self._leer_con_mascota(id_mascota, id_consulta)
        return [consulta for _, consulta in pares]

    def _leer_con_mascota(
        self, id_mascota: Optional[int], id_consulta: Optional[int]
    ) -> List[Tuple[int, Consulta]]:
        """Pares (id de la mascota, consulta) con detalle y recetas. Siempre 3
        SELECT con el mismo filtro (sin N+1); None = no filtrar."""
        sql_consultas = """
            SELECT c.id_consulta, c.id_mascota, c.id_veterinario, c.fecha_consulta,
                   c.motivo, c.valor_base, c.estado
            FROM CONSULTA AS c
            WHERE (? IS NULL OR c.id_mascota = ?)
              AND (? IS NULL OR c.id_consulta = ?)
            ORDER BY c.id_consulta;
        """
        sql_detalles = """
            SELECT d.id_detalle, d.id_consulta, d.diagnostico, d.tratamiento
            FROM DETALLE_CONSULTA AS d
            JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
            WHERE (? IS NULL OR c.id_mascota = ?)
              AND (? IS NULL OR c.id_consulta = ?);
        """
        sql_recetas = """
            SELECT r.id_receta_medica, r.id_detalle, r.id_medicamento,
                   r.cantidad, r.instrucciones, r.precio_cobrado
            FROM RECETA_MEDICA AS r
            JOIN DETALLE_CONSULTA AS d ON d.id_detalle = r.id_detalle
            JOIN CONSULTA AS c ON c.id_consulta = d.id_consulta
            WHERE (? IS NULL OR c.id_mascota = ?)
              AND (? IS NULL OR c.id_consulta = ?)
            ORDER BY r.id_receta_medica;
        """
        datos = (id_mascota, id_mascota, id_consulta, id_consulta)
        with self._abrir_sesion("leer las consultas") as conn:
            filas_c = conn.execute(sql_consultas, datos).fetchall()
            filas_d = conn.execute(sql_detalles, datos).fetchall()
            filas_r = conn.execute(sql_recetas, datos).fetchall()
        if not filas_c:
            return []

        # Veterinarios y medicamentos: una vez por lectura, a SUS DAO. Mapa de
        # identidad: dos líneas de AMOXICILINA comparten el objeto
        veterinarios: Dict[int, Veterinario] = {
            v.id_veterinario: v
            for v in self.__veterinarios.listar_todos()
            if v.id_veterinario is not None
        }
        medicamentos: Dict[int, Medicamento] = {
            m.id_medicamento: m
            for m in self.__medicamentos.listar_todos()
            if m.id_medicamento is not None
        }

        # De adentro hacia afuera: recetas -> detalle -> consulta
        recetas_de: Dict[int, List[RecetaMedica]] = {}
        for fila in filas_r:
            receta = self._construir(
                RecetaMedica,
                cantidad=fila["cantidad"],
                instrucciones=fila["instrucciones"],
                medicamento=self._buscar(medicamentos, fila["id_medicamento"]),
                precio_cobrado=fila["precio_cobrado"],  # None o el congelado
                id_receta_medica=fila["id_receta_medica"],
            )
            recetas_de.setdefault(fila["id_detalle"], []).append(receta)

        detalle_de: Dict[int, DetalleConsulta] = {}
        for fila in filas_d:
            detalle_de[fila["id_consulta"]] = self._construir(
                DetalleConsulta,
                diagnostico=fila["diagnostico"],
                tratamiento=fila["tratamiento"],
                recetas=recetas_de.get(fila["id_detalle"], []),
                id_detalle=fila["id_detalle"],
            )

        # Por el constructor, SIN cambiar_estado(): se copia lo guardado (no
        # descuenta stock de nuevo)
        return [
            (
                fila["id_mascota"],
                self._construir(
                    Consulta,
                    fecha_consulta=self._texto_a_fecha(fila["fecha_consulta"]),
                    motivo=fila["motivo"],
                    valor_base=fila["valor_base"],
                    veterinario=self._buscar(veterinarios, fila["id_veterinario"]),
                    detalle=detalle_de.get(fila["id_consulta"]),
                    estado=self._texto_a_estado(fila["estado"]),
                    id_consulta=fila["id_consulta"],
                ),
            )
            for fila in filas_c
        ]

    @staticmethod
    def _buscar(mapa: Dict[int, T], clave: int) -> T:
        """mapa[clave], o PersistenciaError si falta (BD modificada a mano)."""
        if clave not in mapa:
            raise PersistenciaError(
                "Hay un registro con datos dañados en la base de datos."
            )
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
