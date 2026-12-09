"""Medicamento: producto de la farmacia."""

from decimal import Decimal
from exceptions import DatosInvalidosError
from models.divisa import Divisa
from utils.validaciones import (
    PRECIO_MAXIMO,
    STOCK_MAXIMO,
    validar_entero_no_negativo,
    validar_entero_positivo,
    validar_id,
    validar_nombre_en_mayusculas,
)


class Medicamento:
    """Producto con nombre comercial, precio y stock."""

    def __init__(
        self, id_medicamento: int, nombre_comercial: str, precio: int, stock: int
    ) -> None:
        """Crea el medicamento YA GUARDADO (lo arma el DAO): el ID es obligatorio."""
        self.__id_medicamento = validar_id(id_medicamento, "ID del medicamento")
        self.nombre_comercial = nombre_comercial
        self.precio = precio
        self.stock = stock

    @staticmethod
    def validar_datos(
        nombre_comercial: str, precio: int, stock: int
    ) -> tuple[str, int, int]:
        """Datos de un medicamento NUEVO, limpios y validados ANTES de guardarlo
        (mismas reglas que los setters). DatosInvalidosError si alguno no sirve."""
        return (
            Medicamento._limpiar_nombre(nombre_comercial),
            Medicamento._limpiar_precio(precio),
            Medicamento._limpiar_stock(stock),
        )

    @property
    def id_medicamento(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_medicamento

    @property
    def nombre_comercial(self) -> str:
        """Nombre en MAYÚSCULAS."""
        return self.__nombre_comercial

    @nombre_comercial.setter
    def nombre_comercial(self, valor: str) -> None:
        """"Amoxicilina 500mg" -> "AMOXICILINA 500MG"; con tilde se rechaza."""
        self.__nombre_comercial = self._limpiar_nombre(valor)

    @property
    def precio(self) -> int:
        """Precio por unidad, en pesos."""
        return self.__precio

    @precio.setter
    def precio(self, valor: int) -> None:
        """Pesos enteros, mayor a 0 y con tope."""
        self.__precio = self._limpiar_precio(valor)

    @property
    def stock(self) -> int:
        """Unidades disponibles."""
        return self.__stock

    @stock.setter
    def stock(self, valor: int) -> None:
        """0 (agotado) o más, nunca negativo."""
        self.__stock = self._limpiar_stock(valor)

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_nombre(valor: object) -> str:
        return validar_nombre_en_mayusculas(valor, "nombre comercial")

    @staticmethod
    def _limpiar_precio(valor: object) -> int:
        return validar_entero_positivo(valor, "precio", PRECIO_MAXIMO)

    @staticmethod
    def _limpiar_stock(valor: object) -> int:
        return validar_entero_no_negativo(valor, "stock", STOCK_MAXIMO)

    def calcular_arancel_usd(self, dolar_actual: Divisa) -> Decimal:
        """Precio en dólares, calculado en memoria (nunca se guarda en la BD)."""
        # Otra moneda (o un float suelto) daría un precio "en dólares" falso
        if not isinstance(dolar_actual, Divisa) or dolar_actual.codigo != "dolar":
            raise DatosInvalidosError(
                "Para el arancel en USD se necesita el valor del dólar."
            )
        return dolar_actual.convertir_desde_pesos(self.__precio)

    def hay_stock_suficiente(self, cantidad: int) -> bool:
        """¿Alcanza el stock para esa cantidad? (entero > 0)"""
        return self.__stock >= validar_entero_positivo(cantidad, "cantidad")

    def descontar_stock(self, cantidad: int) -> None:
        """Resta unidades (solo al completar una consulta)."""
        # Se valida: con -5, "descontar" sumaría 5 unidades
        validar_entero_positivo(cantidad, "cantidad a descontar")
        if not self.hay_stock_suficiente(cantidad):
            raise DatosInvalidosError(
                f"Stock insuficiente para {self.__nombre_comercial}."
            )
        self.__stock -= cantidad
