"""Consulta: la atención de una mascota (estados, receta y cobro)."""

from datetime import date
from exceptions import DatosInvalidosError
from models.estadoconsulta import EstadoConsulta
from models.veterinario import Veterinario
from models.detalleconsulta import DetalleConsulta
from models.recetamedica import RecetaMedica
from models.medicamento import Medicamento
from utils.validaciones import (
    VALOR_BASE_MAXIMO,
    validar_entero_no_negativo,
    validar_fecha,
    validar_id,
    validar_texto,
)


class Consulta:
    """Raíz del agregado Consulta -> DetalleConsulta -> RecetaMedica: desde
    afuera solo se habla con la consulta."""

    # Máquina de estados: a qué estados se puede pasar desde cada uno.
    # Único lugar de esta regla (frozenset = no se puede modificar)
    _TRANSICIONES: dict[EstadoConsulta, frozenset[EstadoConsulta]] = {
        EstadoConsulta.AGENDADA: frozenset(
            {EstadoConsulta.EN_ATENCION, EstadoConsulta.CANCELADA}
        ),
        EstadoConsulta.EN_ATENCION: frozenset(
            {EstadoConsulta.COMPLETADA, EstadoConsulta.CANCELADA}
        ),
        EstadoConsulta.COMPLETADA: frozenset(),  # estado final
        EstadoConsulta.CANCELADA: frozenset(),  # estado final
    }

    def __init__(
        self,
        id_consulta: int,
        fecha_consulta: date,
        motivo: str,
        valor_base: int,
        veterinario: Veterinario,
        detalles: tuple[DetalleConsulta, ...] = (),
        estado: EstadoConsulta = EstadoConsulta.AGENDADA,
    ) -> None:
        """Crea la consulta YA GUARDADA (la arma el DAO): ID obligatorio.
        Nace AGENDADA y sin detalle; 'detalles' (0 o 1) y 'estado' solo vienen
        al leer de la BD."""
        self.__id_consulta = validar_id(id_consulta, "ID de la consulta")
        self.fecha_consulta = fecha_consulta
        self.motivo = motivo
        self.valor_base = valor_base
        self.veterinario = veterinario
        # Se COPIAN sin cambiar_estado(), que volvería a descontar stock
        self._validar_estado_guardado(estado, detalles)
        self.__estado: EstadoConsulta = estado
        # Multiplicidad 0..1 del UML: lista de 0 o 1 detalle (nunca None)
        self.__detalles: list[DetalleConsulta] = list(detalles)

    @staticmethod
    def validar_datos(
        fecha_consulta: date, motivo: str, valor_base: int, veterinario: Veterinario
    ) -> tuple[date, str, int, Veterinario]:
        """Datos de una consulta NUEVA, limpios y validados ANTES de guardarla
        (mismas reglas que los setters). DatosInvalidosError si alguno no sirve."""
        return (
            Consulta._limpiar_fecha(fecha_consulta),
            Consulta._limpiar_motivo(motivo),
            Consulta._limpiar_valor_base(valor_base),
            Consulta._limpiar_veterinario(veterinario),
        )

    @staticmethod
    def _validar_estado_guardado(
        estado: EstadoConsulta, detalles: tuple[DetalleConsulta, ...]
    ) -> None:
        """Revisa que estado + detalle sean una combinación posible (ej: no
        existe una COMPLETADA sin detalle)."""
        if not isinstance(estado, EstadoConsulta):
            raise DatosInvalidosError("Debe proporcionar un estado de consulta válido.")
        if not isinstance(detalles, tuple) or len(detalles) > 1:
            raise DatosInvalidosError("Una consulta tiene a lo más un detalle clínico.")
        if not all(isinstance(d, DetalleConsulta) for d in detalles):
            raise DatosInvalidosError("Debe registrar un DetalleConsulta válido.")

        # 1. AGENDADA nunca tiene detalle; EN_ATENCION y COMPLETADA siempre
        if estado == EstadoConsulta.AGENDADA and detalles:
            raise DatosInvalidosError(
                "Una consulta AGENDADA no puede tener detalle clínico."
            )
        if (
            estado in (EstadoConsulta.EN_ATENCION, EstadoConsulta.COMPLETADA)
            and not detalles
        ):
            raise DatosInvalidosError(
                f"Una consulta {estado.value} debe tener detalle clínico."
            )

        # 2. COMPLETADA = todas las recetas cobradas; las demás, ninguna
        for detalle in detalles:
            completada = estado == EstadoConsulta.COMPLETADA
            for receta in detalle.recetas:
                if receta.fue_despachada != completada:
                    raise DatosInvalidosError(
                        "Las recetas cobradas no calzan con el estado "
                        f"{estado.value} de la consulta."
                    )

    @property
    def id_consulta(self) -> int:
        """ID de la BD (sin setter: no cambia)."""
        return self.__id_consulta

    @property
    def fecha_consulta(self) -> date:
        """Día de la consulta."""
        return self.__fecha_consulta

    @fecha_consulta.setter
    def fecha_consulta(self, valor: date) -> None:
        """Solo exige fecha: "no en el pasado" lo revisa el servicio (el DAO
        debe poder cargar consultas antiguas)."""
        self.__fecha_consulta = self._limpiar_fecha(valor)

    @property
    def motivo(self) -> str:
        """Por qué viene la mascota."""
        return self.__motivo

    @motivo.setter
    def motivo(self, valor: str) -> None:
        """Texto obligatorio."""
        self.__motivo = self._limpiar_motivo(valor)

    @property
    def valor_base(self) -> int:
        """Precio de la atención (sin medicamentos)."""
        return self.__valor_base

    @valor_base.setter
    def valor_base(self, valor: int) -> None:
        """0 o más (0 = control gratis) y con tope."""
        self.__valor_base = self._limpiar_valor_base(valor)

    @property
    def veterinario(self) -> Veterinario:
        """Quién atiende."""
        return self.__veterinario

    @veterinario.setter
    def veterinario(self, valor: Veterinario) -> None:
        """Debe ser un objeto Veterinario."""
        self.__veterinario = self._limpiar_veterinario(valor)

    # Una regla por dato, usada por el setter y por validar_datos
    @staticmethod
    def _limpiar_fecha(valor: object) -> date:
        return validar_fecha(valor, "fecha de la consulta")

    @staticmethod
    def _limpiar_motivo(valor: object) -> str:
        return validar_texto(valor, "motivo de la consulta")

    @staticmethod
    def _limpiar_valor_base(valor: object) -> int:
        return validar_entero_no_negativo(valor, "valor base", VALOR_BASE_MAXIMO)

    @staticmethod
    def _limpiar_veterinario(valor: object) -> Veterinario:
        if not isinstance(valor, Veterinario):
            raise DatosInvalidosError("Debe asignarse un Veterinario válido.")
        return valor

    # Estado y detalle sin setter: solo cambian con cambiar_estado() y
    # registrar_detalle(), que revisan las reglas
    @property
    def estado(self) -> EstadoConsulta:
        """Estado actual."""
        return self.__estado

    def tiene_detalle(self) -> bool:
        """¿Ya se registró el diagnóstico? (preguntar antes de leer detalle)"""
        return bool(self.__detalles)

    @property
    def detalle(self) -> DetalleConsulta:
        """Datos clínicos. Antes de iniciar la atención no existen: DatosInvalidosError
        (nunca devuelve None)."""
        if not self.__detalles:
            raise DatosInvalidosError("La consulta aún no tiene detalle clínico.")
        return self.__detalles[0]

    # ---------- Preguntas (no cambian nada; el servicio pregunta antes de actuar)

    def puede_cambiar_a(self, nuevo_estado: EstadoConsulta) -> bool:
        """¿Se permite pasar a ese estado? (EN_ATENCION exige detalle)"""
        if not isinstance(nuevo_estado, EstadoConsulta):
            raise DatosInvalidosError("Debe proporcionar un estado de consulta válido.")
        if nuevo_estado not in self._TRANSICIONES[self.__estado]:
            return False
        if nuevo_estado == EstadoConsulta.EN_ATENCION and not self.__detalles:
            return False
        return True

    def puede_registrar_detalle(self) -> bool:
        """¿Se puede registrar el diagnóstico? (una vez, en AGENDADA)"""
        return self.__estado == EstadoConsulta.AGENDADA and not self.__detalles

    def puede_modificar_recetas(self) -> bool:
        """¿Se puede tocar la receta? (solo EN_ATENCION: después ya se cobró)"""
        return self.__estado == EstadoConsulta.EN_ATENCION and bool(self.__detalles)

    def medicamentos_sin_stock(self) -> list[tuple[Medicamento, int]]:
        """[(medicamento, total pedido)] de los que NO alcanzan ([] = hay de
        todo). Suma por ID de medicamento: dos recetas de Amoxicilina (2 + 3)
        piden 5."""
        medicamentos: dict[int, Medicamento] = {}
        pedidos: dict[int, int] = {}
        for r in self._todas_las_recetas():
            id_med = r.medicamento.id_medicamento
            medicamentos[id_med] = r.medicamento
            pedidos[id_med] = pedidos.get(id_med, 0) + r.cantidad
        return [
            (medicamentos[id_med], total)
            for id_med, total in pedidos.items()
            if not medicamentos[id_med].hay_stock_suficiente(total)
        ]

    def hay_stock_para_todas_las_recetas(self) -> bool:
        """¿Alcanza el stock para toda la receta?"""
        return not self.medicamentos_sin_stock()

    # ---------- Acciones ----------

    def cambiar_estado(self, nuevo_estado: EstadoConsulta) -> None:
        """Pasa a otro estado; al COMPLETAR descuenta stock y cobra (todo o
        nada)."""
        if not isinstance(nuevo_estado, EstadoConsulta):
            raise DatosInvalidosError("Debe proporcionar un estado de consulta válido.")
        if not self.puede_cambiar_a(nuevo_estado):
            raise DatosInvalidosError(
                f"Transición no permitida: de {self.__estado.value} "
                f"a {nuevo_estado.value}."
            )
        # Se revisa TODO el stock antes de descontar, para no despachar a medias
        if nuevo_estado == EstadoConsulta.COMPLETADA:
            if not self.hay_stock_para_todas_las_recetas():
                raise DatosInvalidosError(
                    "No se puede completar la consulta: stock insuficiente."
                )
            self._despachar_recetas()
        self.__estado = nuevo_estado

    def registrar_detalle(self, detalle: DetalleConsulta) -> None:
        """Guarda el diagnóstico (una sola vez: no se reemplaza)."""
        if not isinstance(detalle, DetalleConsulta):
            raise DatosInvalidosError("Debe registrar un DetalleConsulta válido.")
        if not self.puede_registrar_detalle():
            raise DatosInvalidosError(
                "El detalle clínico solo se registra una vez y en una consulta "
                f"AGENDADA (estado actual: {self.__estado.value})."
            )
        self.__detalles = [detalle]

    def _obtener_detalle_editable(self) -> DetalleConsulta:
        """El detalle, si la receta se puede modificar; si no, DatosInvalidosError."""
        if not self.puede_modificar_recetas():
            raise DatosInvalidosError(
                "Solo se pueden cambiar recetas de una consulta EN_ATENCION "
                f"con detalle clínico (estado actual: {self.__estado.value})."
            )
        return self.__detalles[0]

    def agregar_receta(self, receta: RecetaMedica) -> None:
        """Agrega una línea a la receta (NO descuenta stock: eso es al completar)."""
        detalle = self._obtener_detalle_editable()
        detalle._agregar_receta_interna(receta)

    def modificar_receta(
        self, receta: RecetaMedica, nueva_cantidad: int, nuevas_instrucciones: str
    ) -> None:
        """Cambia cantidad e indicación de una línea de ESTA consulta."""
        detalle = self._obtener_detalle_editable()
        # Se cambia SU línea (la que se guarda), buscada por ID
        propia = detalle._receta_propia(receta)
        propia._actualizar_dosis(nueva_cantidad, nuevas_instrucciones)

    def anular_receta(self, receta: RecetaMedica) -> None:
        """Quita una línea (cambiar de medicamento = anular + agregar)."""
        detalle = self._obtener_detalle_editable()
        detalle._quitar_receta_interna(detalle._receta_propia(receta))

    def _despachar_recetas(self) -> None:
        """Despacha todas las líneas. Interno: si fuera público, se podría
        llamar dos veces y descontar el stock doble."""
        for r in self._todas_las_recetas():
            r._despachar()

    def _todas_las_recetas(self) -> list[RecetaMedica]:
        """Las líneas de la receta ([] si aún no hay detalle)."""
        return [r for d in self.__detalles for r in d.recetas]

    def calcular_costo_medicamentos(self) -> int:
        """Subtotal de la receta (precio congelado si ya se cobró; sin detalle, 0)."""
        return sum(r.calcular_subtotal() for r in self._todas_las_recetas())

    def calcular_costo_total_consulta(self) -> int:
        """Atención (valor base) + medicamentos."""
        return self.__valor_base + self.calcular_costo_medicamentos()
