"""RecetaMedica: una línea de la receta (medicamento, cantidad, indicación)."""

from exceptions import DatosInvalidosError
from models.medicamento import Medicamento
from utils.validaciones import (
    CANTIDAD_RECETA_MAXIMA,
    SIN_COBRAR,
    validar_entero_positivo,
    validar_id,
    validar_texto,
)


class RecetaMedica:
    """Una línea de la receta; al cobrar congela el precio."""

    def __init__(
        self,
        id_receta_medica: int,
        cantidad: int,
        instrucciones: str,
        medicamento: Medicamento,
        precio_cobrado: int = SIN_COBRAR,
    ) -> None:
        """Crea la línea YA GUARDADA (la arma el DAO): ID obligatorio.
        precio_cobrado solo viene en una receta ya cobrada: se copia sin
        descontar stock."""
        self.__id_receta_medica = validar_id(id_receta_medica, "ID de la receta")
        self.cantidad = cantidad
        self.instrucciones = instrucciones
        self.medicamento = medicamento
        # Sin setter: solo los llena _despachar() (o el DAO al leer una cobrada)
        self.__despachada = False
        self.__precio_cobrado = SIN_COBRAR
        # type(...) is int: False == 0 en Python, pero no es "sin cobrar"
        if type(precio_cobrado) is not int or precio_cobrado != SIN_COBRAR:
            self.__precio_cobrado = validar_entero_positivo(
                precio_cobrado, "precio cobrado"
            )
            self.__despachada = True

    @staticmethod
    def validar_datos(
        cantidad: int, instrucciones: str, medicamento: Medicamento
    ) -> tuple[int, str, Medicamento]:
        """Datos de una línea NUEVA, limpios y validados ANTES de guardarla
        (mismas reglas que los setters). DatosInvalidosError si alguno no sirve."""
        return (
            RecetaMedica._limpiar_cantidad(cantidad),
            RecetaMedica._limpiar_instrucciones(instrucciones),
            RecetaMedica._limpiar_medicamento(medicamento),
        )

    @property
    def id_receta_medica(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_receta_medica

    @property
    def cantidad(self) -> int:
        """Unidades recetadas."""
        return self.__cantidad

    @cantidad.setter
    def cantidad(self, valor: int) -> None:
        """Mayor a 0 y con tope."""
        self.__cantidad = self._limpiar_cantidad(valor)

    @property
    def instrucciones(self) -> str:
        """Indicación para el dueño (ej: "1 al día por 5 días")."""
        return self.__instrucciones

    @instrucciones.setter
    def instrucciones(self, valor: str) -> None:
        """Texto obligatorio."""
        self.__instrucciones = self._limpiar_instrucciones(valor)

    @property
    def medicamento(self) -> Medicamento:
        """Medicamento recetado."""
        return self.__medicamento

    @medicamento.setter
    def medicamento(self, valor: Medicamento) -> None:
        """Debe ser un objeto Medicamento."""
        self.__medicamento = self._limpiar_medicamento(valor)

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_cantidad(valor: object) -> int:
        return validar_entero_positivo(
            valor, "cantidad prescrita", CANTIDAD_RECETA_MAXIMA
        )

    @staticmethod
    def _limpiar_instrucciones(valor: object) -> str:
        return validar_texto(valor, "instrucciones")

    @staticmethod
    def _limpiar_medicamento(valor: object) -> Medicamento:
        if not isinstance(valor, Medicamento):
            raise DatosInvalidosError("Debe asignarse un objeto Medicamento válido.")
        return valor

    @property
    def precio_cobrado(self) -> int:
        """Precio congelado al cobrar. Antes de cobrar no existe: DatosInvalidosError
        (preguntar primero con fue_despachada)."""
        if not self.__despachada:
            raise DatosInvalidosError(
                "Esta receta aún no se cobra: no tiene precio cobrado."
            )
        return self.__precio_cobrado

    @property
    def fue_despachada(self) -> bool:
        """¿Ya se cobró y descontó del stock?"""
        return self.__despachada

    @property
    def precio_unitario(self) -> int:
        """Antes de cobrar: precio ACTUAL (presupuesto). Después: el CONGELADO,
        aunque la farmacia cambie el precio."""
        if self.__despachada:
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
            raise DatosInvalidosError(
                "Esta receta ya fue despachada."
            )  # sin stock doble
        # Primero el stock (si falla, no se congela nada) y después el precio
        self.__medicamento.descontar_stock(self.__cantidad)
        self.__precio_cobrado = self.__medicamento.precio
        self.__despachada = True
