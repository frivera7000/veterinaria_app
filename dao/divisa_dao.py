"""
DAO del RESPALDO del dólar (tabla DIVISA): el ÚLTIMO valor que llegó bien
de la API, una fila por moneda. Si la API falla, se muestra este
("degradación elegante"). La llave es el código ("dolar"): Divisa no tiene ID.
"""

import sqlite3
from decimal import Decimal, InvalidOperation

from dao.ayudantes import (
    ERRORES_BD,
    construir,
    texto_a_fecha,
    traducir_error,
)
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoNoEncontradoError,
    PersistenciaError,
)
from models import Divisa


class DivisaDAO:
    """Guarda y lee el último valor de cada divisa."""

    def __init__(self, conexion_db: ConexionDB) -> None:
        """Guarda la conexión (la tabla la crea crear_tablas, en main.py)."""
        self.__conexion_db = conexion_db

    def crear_tabla(self) -> None:
        """Crea la tabla DIVISA si no existe."""
        # valor TEXT y no REAL: REAL es float, no exacto. chk_valor: solo
        # dígitos y UN punto, porque CAST se queda con el comienzo del texto
        # ("1034,97" -> 1034, "100abc" -> 100) y eso solo no basta
        ddl = """
            CREATE TABLE IF NOT EXISTS DIVISA (
                codigo TEXT NOT NULL PRIMARY KEY,
                nombre TEXT NOT NULL,
                valor  TEXT NOT NULL,
                fecha  TEXT NOT NULL,
                CONSTRAINT chk_codigo CHECK (
                    codigo <> '' AND codigo NOT GLOB '*[^a-z_]*'
                ),
                CONSTRAINT chk_valor CHECK (
                    valor NOT GLOB '*[^0-9.]*'
                    AND valor NOT GLOB '*.*.*'
                    AND CAST(valor AS REAL) > 0
                ),
                CONSTRAINT chk_fecha CHECK (fecha IS date(fecha))
            ) STRICT;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(ddl)
        except ERRORES_BD as error:
            raise traducir_error(error, "preparar la tabla del dólar") from error

    # ------------------------------------------------------------------
    # C / U: guardar (crea la fila o la reemplaza)
    # ------------------------------------------------------------------
    def guardar(self, divisa: Divisa) -> None:
        """Inserta o actualiza ("upsert") la divisa; uno más viejo nunca pisa
        al guardado (WHERE fecha nueva >= fecha guardada)."""
        sql = """
            INSERT INTO DIVISA (codigo, nombre, valor, fecha)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (codigo) DO UPDATE SET
                nombre = excluded.nombre,
                valor = excluded.valor,
                fecha = excluded.fecha
            WHERE excluded.fecha >= DIVISA.fecha;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                conn.execute(
                    sql,
                    (
                        divisa.codigo,
                        divisa.nombre,
                        # sqlite3 no acepta Decimal: texto con todos sus
                        # decimales. "f": str() puede dar "1E+3" y no "1000"
                        format(divisa.valor, "f"),
                        divisa.fecha.isoformat(),  # date -> "2026-12-01"
                    ),
                )
        except ERRORES_BD as error:
            raise traducir_error(error, "guardar el valor del dólar") from error

    # ------------------------------------------------------------------
    # R
    # ------------------------------------------------------------------
    def obtener_por_codigo_estricto(self, codigo: str) -> Divisa:
        """La última divisa guardada con ese código, o ElementoNoEncontradoError
        (nunca None: regla de los DAO). Si el código no es texto,
        DatosInvalidosError: el problema es el código, no que falte el valor."""
        if not isinstance(codigo, str):
            raise DatosInvalidosError("El código de la divisa debe ser texto.")
        sql = """
            SELECT codigo, nombre, valor, fecha
            FROM DIVISA
            WHERE codigo = ?;
        """
        try:
            with self.__conexion_db.obtener_conexion() as conn:
                fila = conn.execute(sql, (codigo.strip().lower(),)).fetchone()
        except ERRORES_BD as error:
            raise traducir_error(error, "leer el valor guardado del dólar") from error
        if fila is None:
            raise ElementoNoEncontradoError(
                "No hay un valor guardado del dólar todavía."
            )
        return self._fila_a_divisa(fila)

    # ------------------------------------------------------------------
    # AYUDANTES INTERNOS
    # ------------------------------------------------------------------
    def _fila_a_divisa(self, fila: sqlite3.Row) -> Divisa:
        """Fila de la tabla -> objeto Divisa."""
        # Hidratar por el constructor: Divisa vuelve a validar lo leído
        return construir(
            Divisa,
            codigo=fila["codigo"],
            nombre=fila["nombre"],
            valor=self._texto_a_decimal(fila["valor"]),
            fecha=texto_a_fecha(fila["fecha"]),
        )

    @staticmethod
    def _texto_a_decimal(texto: object) -> Decimal:
        """'1034.97' -> Decimal('1034.97'). Un texto dañado (una tabla
        creada antes del CHECK actual puede tener "1034,97") lanza
        InvalidOperation, que NO es ValueError: se atrapa aquí."""
        try:
            return Decimal(str(texto))
        except InvalidOperation as error:
            raise PersistenciaError(
                "El valor guardado del dólar está dañado en la base de datos."
            ) from error
