"""Medicamento: producto de la farmacia."""

from decimal import Decimal
from typing import Optional
from models.divisa import Divisa
from models.entidad import Entidad
from models.validaciones import (
    PRECIO_MAXIMO,
    STOCK_MAXIMO,
    validar_entero_no_negativo,
    validar_entero_positivo,
    validar_id_nuevo,
    validar_nombre_en_mayusculas,
)


class Medicamento(Entidad):
    """Producto con nombre comercial, precio y stock."""

    def __init__(
        self,
        nombre_comercial: str,
        precio: int,
        stock: int,
        id_medicamento: Optional[int] = None,
    ) -> None:
        """Crea el medicamento (el ID llega solo al leerlo de la BD)."""
        self.nombre_comercial = nombre_comercial
        self.precio = precio
        self.stock = stock
        self.__id_medicamento: Optional[int] = None
        if id_medicamento is not None:
            self.asignar_id(id_medicamento)

    @property
    def id_medicamento(self) -> Optional[int]:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_medicamento

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
        return self.__id_medicamento

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_medicamento = validar_id_nuevo(
            self.__id_medicamento, valor, "ID del medicamento"
        )

    @property
    def nombre_comercial(self) -> str:
        """Nombre en MAYÚSCULAS."""
        return self.__nombre_comercial

    @nombre_comercial.setter
    def nombre_comercial(self, valor: str) -> None:
        """"Amoxicilina 500mg" -> "AMOXICILINA 500MG"; con tilde se rechaza."""
        self.__nombre_comercial = validar_nombre_en_mayusculas(
            valor, "nombre comercial"
        )

    @property
    def precio(self) -> int:
        """Precio por unidad, en pesos."""
        return self.__precio

    @precio.setter
    def precio(self, valor: int) -> None:
        """Pesos enteros, mayor a 0 y con tope."""
        self.__precio = validar_entero_positivo(valor, "precio", PRECIO_MAXIMO)

    @property
    def stock(self) -> int:
        """Unidades disponibles."""
        return self.__stock

    @stock.setter
    def stock(self, valor: int) -> None:
        """0 (agotado) o más, nunca negativo."""
        self.__stock = validar_entero_no_negativo(valor, "stock", STOCK_MAXIMO)

    def calcular_arancel_usd(self, dolar_actual: Divisa) -> Decimal:
        """Precio en dólares, calculado en memoria (nunca se guarda en la BD)."""
        # Otra moneda (o un float suelto) daría un precio "en dólares" falso
        if not isinstance(dolar_actual, Divisa) or dolar_actual.codigo != "dolar":
            raise ValueError("Para el arancel en USD se necesita el valor del dólar.")
        return dolar_actual.convertir_desde_pesos(self.__precio)

    def hay_stock_suficiente(self, cantidad: int) -> bool:
        """¿Alcanza el stock para esa cantidad?"""
        return self.__stock >= cantidad

    def descontar_stock(self, cantidad: int) -> None:
        """Resta unidades (solo al completar una consulta)."""
        # Se valida: con -5, "descontar" sumaría 5 unidades
        validar_entero_positivo(cantidad, "cantidad a descontar")
        if not self.hay_stock_suficiente(cantidad):
            raise ValueError(f"Stock insuficiente para {self.__nombre_comercial}.")
        self.__stock -= cantidad
