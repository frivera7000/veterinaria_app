"""
Divisa: cuántos pesos vale 1 unidad de una moneda extranjera en un día.

OBJETO DE VALOR: sin ID, importan sus datos, como dos
billetes de $1.000. INMUTABLE (sin setters): nadie altera el valor después
de validarlo; si cambia, llega una Divisa nueva.
"""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from exceptions import DatosInvalidosError
from utils.validaciones import (
    LARGO_NOMBRE_CATALOGO,
    VALOR_DIVISA_MAXIMO,
    validar_decimal_positivo,
    validar_entero_no_negativo,
    validar_fecha,
    validar_nombre,
    validar_texto,
)


class Divisa:
    """Valor de una moneda en pesos en un día (ej: el dólar)."""

    # Lista blanca: solo a-z y "_". El código va dentro de la URL de la API,
    # así que no puede traer "/", "?", "&" ni "../"
    _FORMATO_CODIGO = re.compile(r"[a-z_]+")
    _LARGO_CODIGO = 30
    _CENTAVOS = Decimal("0.01")

    def __init__(self, codigo: str, nombre: str, valor: Decimal, fecha: date) -> None:
        """Crea la divisa validando los 4 datos UNA vez (si uno falla, lanza
        DatosInvalidosError)."""

        self.__codigo = self._validar_codigo(codigo)
        self.__nombre = validar_nombre(
            nombre, "nombre de la divisa", LARGO_NOMBRE_CATALOGO
        )
        self.__valor = validar_decimal_positivo(
            valor, "valor de la divisa", VALOR_DIVISA_MAXIMO
        )
        # Sin "no futura": el Banco Central publica con la fecha en que rige,
        # que puede ser el siguiente día hábil
        self.__fecha = validar_fecha(fecha, "fecha de la divisa")

    @staticmethod
    def _validar_codigo(valor: object) -> str:
        """Texto -> código en minúsculas; solo a-z y "_" (lista blanca)."""
        codigo = validar_texto(valor, "código de la divisa", Divisa._LARGO_CODIGO)
        codigo = codigo.lower()  # "DOLAR" -> "dolar"
        if not Divisa._FORMATO_CODIGO.fullmatch(codigo):
            raise DatosInvalidosError(
                "El campo 'código de la divisa' solo puede tener letras sin "
                "tilde (a-z) y guion bajo (_)."
            )
        return codigo

    @property
    def codigo(self) -> str:
        """Identificador de la moneda en la API (ej: 'dolar')."""
        return self.__codigo

    @property
    def nombre(self) -> str:
        """Nombre para mostrar (ej: 'Dólar observado')."""
        return self.__nombre

    @property
    def valor(self) -> Decimal:
        """Pesos chilenos por 1 unidad de la divisa (ej: Decimal('1034.97'))."""
        return self.__valor

    @property
    def fecha(self) -> date:
        """Día al que corresponde el valor."""
        return self.__fecha

    def convertir_desde_pesos(self, monto_pesos: int) -> Decimal:
        """Pesos -> divisa, con 2 decimales ($45.000 a 1034.97 -> 43.48).
        Redondeo "del colegio": 0.005 -> 0.01 (el de Python daría 0.00)."""
        # 0 se acepta (control gratis)
        monto = validar_entero_no_negativo(monto_pesos, "monto en pesos")
        return (Decimal(monto) / self.__valor).quantize(
            self._CENTAVOS, rounding=ROUND_HALF_UP
        )
