"""RecetaMedica: una línea de la receta (medicamento, cantidad, indicación)."""

from typing import Optional
from models.medicamento import Medicamento
from models.entidad import Entidad
from models.validaciones import (
    CANTIDAD_RECETA_MAXIMA,
    validar_entero_positivo,
    validar_id_nuevo,
    validar_texto,
)


class RecetaMedica(Entidad):
    """Una línea de la receta; al cobrar congela el precio."""

    def __init__(
        self,
        cantidad: int,
        instrucciones: str,
        medicamento: Medicamento,
        precio_cobrado: Optional[int] = None,
        id_receta_medica: Optional[int] = None,
    ) -> None:
        """Crea la línea. precio_cobrado lo pasa SOLO el DAO (receta ya
        cobrada leída de la BD): se copia sin descontar stock."""
        self.cantidad = cantidad
        self.instrucciones = instrucciones
        self.medicamento = medicamento
        # None = aún no se cobra. Sin setter: solo lo llena _despachar()
        self.__precio_cobrado: Optional[int] = None
        if precio_cobrado is not None:
            self.__precio_cobrado = validar_entero_positivo(
                precio_cobrado, "precio cobrado"
            )
        self.__id_receta_medica: Optional[int] = None
        if id_receta_medica is not None:
            self.asignar_id(id_receta_medica)

    @property
    def id_receta_medica(self) -> Optional[int]:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_receta_medica

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
        return self.__id_receta_medica

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_receta_medica = validar_id_nuevo(
            self.__id_receta_medica, valor, "ID de la receta médica"
        )

    @property
    def cantidad(self) -> int:
        """Unidades recetadas."""
        return self.__cantidad

    @cantidad.setter
    def cantidad(self, valor: int) -> None:
        """Mayor a 0 y con tope."""
        self.__cantidad = validar_entero_positivo(
            valor, "cantidad prescrita", CANTIDAD_RECETA_MAXIMA
        )

    @property
    def instrucciones(self) -> str:
        """Indicación para el dueño (ej: "1 al día por 5 días")."""
        return self.__instrucciones

    @instrucciones.setter
    def instrucciones(self, valor: str) -> None:
        """Texto obligatorio."""
        self.__instrucciones = validar_texto(valor, "instrucciones")

    @property
    def medicamento(self) -> Medicamento:
        """Medicamento recetado."""
        return self.__medicamento

    @medicamento.setter
    def medicamento(self, valor: Medicamento) -> None:
        """Debe ser un objeto Medicamento."""
        if not isinstance(valor, Medicamento):
            raise ValueError("Debe asignarse un objeto Medicamento válido.")
        self.__medicamento = valor

    @property
    def precio_cobrado(self) -> Optional[int]:
        """Precio congelado al cobrar (None = aún no se cobra)."""
        return self.__precio_cobrado

    @property
    def fue_despachada(self) -> bool:
        """¿Ya se cobró y descontó del stock?"""
        return self.__precio_cobrado is not None

    @property
    def precio_unitario(self) -> int:
        """Antes de cobrar: precio ACTUAL (presupuesto). Después: el CONGELADO,
        aunque la farmacia cambie el precio."""
        if self.__precio_cobrado is not None:
            return self.__precio_cobrado
        return self.__medicamento.precio

    def _actualizar_dosis(self, nueva_cantidad: int, nuevas_instrucciones: str) -> None:
        """Cambia cantidad e indicación juntas, o ninguna (solo la llama
        Consulta.modificar_receta)."""
        cantidad_anterior = self.__cantidad
        self.cantidad = nueva_cantidad
        try:
            self.instrucciones = nuevas_instrucciones
        except ValueError:
            self.__cantidad = cantidad_anterior
            raise

    def calcular_subtotal(self) -> int:
        """Cantidad x precio unitario."""
        return self.__cantidad * self.precio_unitario

    def _despachar(self) -> None:
        """Descuenta stock y congela el precio (solo la llama Consulta al
        completar)."""
        if self.fue_despachada:
            raise ValueError("Esta receta ya fue despachada.")  # sin stock doble
        # Primero el stock (si falla, no se congela nada) y después el precio
        self.__medicamento.descontar_stock(self.__cantidad)
        self.__precio_cobrado = self.__medicamento.precio
