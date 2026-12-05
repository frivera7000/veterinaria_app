"""Consulta: la atención de una mascota (estados, receta y cobro)."""

from datetime import date
from typing import Optional, Dict, FrozenSet
from models.estadoconsulta import EstadoConsulta
from models.veterinario import Veterinario
from models.detalleconsulta import DetalleConsulta
from models.recetamedica import RecetaMedica
from models.medicamento import Medicamento
from models.entidad import Entidad
from models.validaciones import (
    VALOR_BASE_MAXIMO,
    validar_entero_no_negativo,
    validar_fecha,
    validar_id_nuevo,
    validar_texto,
)


class Consulta(Entidad):
    """Raíz del agregado Consulta -> DetalleConsulta -> RecetaMedica: desde
    afuera solo se habla con la consulta."""

    # Máquina de estados: a qué estados se puede pasar desde cada uno.
    # Único lugar de esta regla (frozenset = no se puede modificar)
    _TRANSICIONES: Dict[EstadoConsulta, FrozenSet[EstadoConsulta]] = {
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
        fecha_consulta: date,
        motivo: str,
        valor_base: int,
        veterinario: Veterinario,
        detalle: Optional[DetalleConsulta] = None,
        estado: EstadoConsulta = EstadoConsulta.AGENDADA,
        id_consulta: Optional[int] = None,
    ) -> None:
        """Crea la consulta (nace AGENDADA y sin detalle). 'detalle' y
        'estado' los pasa SOLO el DAO al leer de la BD."""
        self.fecha_consulta = fecha_consulta
        self.motivo = motivo
        self.valor_base = valor_base
        self.veterinario = veterinario
        # Se COPIAN sin cambiar_estado(), que volvería a descontar stock
        self._validar_estado_guardado(estado, detalle)
        self.__estado: EstadoConsulta = estado
        self.__detalle: Optional[DetalleConsulta] = detalle
        self.__id_consulta: Optional[int] = None
        if id_consulta is not None:
            self.asignar_id(id_consulta)

    @staticmethod
    def _validar_estado_guardado(
        estado: EstadoConsulta, detalle: Optional[DetalleConsulta]
    ) -> None:
        """Revisa que estado + detalle sean una combinación posible (ej: no
        existe una COMPLETADA sin detalle)."""
        if not isinstance(estado, EstadoConsulta):
            raise ValueError("Debe proporcionar un estado de consulta válido.")
        if detalle is not None and not isinstance(detalle, DetalleConsulta):
            raise ValueError("Debe registrar un DetalleConsulta válido.")

        # 1. AGENDADA nunca tiene detalle; EN_ATENCION y COMPLETADA siempre
        if estado == EstadoConsulta.AGENDADA and detalle is not None:
            raise ValueError("Una consulta AGENDADA no puede tener detalle clínico.")
        if (
            estado in (EstadoConsulta.EN_ATENCION, EstadoConsulta.COMPLETADA)
            and detalle is None
        ):
            raise ValueError(
                f"Una consulta {estado.value} debe tener detalle clínico."
            )

        # 2. COMPLETADA = todas las recetas cobradas; las demás, ninguna
        if detalle is not None:
            completada = estado == EstadoConsulta.COMPLETADA
            for receta in detalle.recetas:
                if receta.fue_despachada != completada:
                    raise ValueError(
                        "Las recetas cobradas no calzan con el estado "
                        f"{estado.value} de la consulta."
                    )

    @property
    def id_consulta(self) -> Optional[int]:
        """ID de la BD (None si aún no se guarda)."""
        return self.__id_consulta

    def _id_entidad(self) -> Optional[int]:
        """ID para la igualdad (models/entidad.py)."""
        return self.__id_consulta

    def asignar_id(self, valor: int) -> None:
        """Asigna el ID una sola vez."""
        self.__id_consulta = validar_id_nuevo(
            self.__id_consulta, valor, "ID de la consulta"
        )

    @property
    def fecha_consulta(self) -> date:
        """Día de la consulta."""
        return self.__fecha_consulta

    @fecha_consulta.setter
    def fecha_consulta(self, valor: date) -> None:
        """Solo exige fecha: "no en el pasado" lo revisa el servicio (el DAO
        debe poder cargar consultas antiguas)."""
        self.__fecha_consulta = validar_fecha(valor, "fecha de la consulta")

    @property
    def motivo(self) -> str:
        """Por qué viene la mascota."""
        return self.__motivo

    @motivo.setter
    def motivo(self, valor: str) -> None:
        """Texto obligatorio."""
        self.__motivo = validar_texto(valor, "motivo de la consulta")

    @property
    def valor_base(self) -> int:
        """Precio de la atención (sin medicamentos)."""
        return self.__valor_base

    @valor_base.setter
    def valor_base(self, valor: int) -> None:
        """0 o más (0 = control gratis) y con tope."""
        self.__valor_base = validar_entero_no_negativo(
            valor, "valor base", VALOR_BASE_MAXIMO
        )

    @property
    def veterinario(self) -> Veterinario:
        """Quién atiende."""
        return self.__veterinario

    @veterinario.setter
    def veterinario(self, valor: Veterinario) -> None:
        """Debe ser un objeto Veterinario."""
        if not isinstance(valor, Veterinario):
            raise ValueError("Debe asignarse un Veterinario válido.")
        self.__veterinario = valor

    # Estado y detalle sin setter: solo cambian con cambiar_estado() y
    # registrar_detalle(), que revisan las reglas
    @property
    def estado(self) -> EstadoConsulta:
        """Estado actual."""
        return self.__estado

    @property
    def detalle(self) -> Optional[DetalleConsulta]:
        """Datos clínicos (None hasta iniciar la atención)."""
        return self.__detalle

    # ---------- Preguntas (no cambian nada; el servicio pregunta antes de actuar)

    def puede_cambiar_a(self, nuevo_estado: EstadoConsulta) -> bool:
        """¿Se permite pasar a ese estado? (EN_ATENCION exige detalle)"""
        if nuevo_estado not in self._TRANSICIONES[self.__estado]:
            return False
        if nuevo_estado == EstadoConsulta.EN_ATENCION and self.__detalle is None:
            return False
        return True

    def puede_registrar_detalle(self) -> bool:
        """¿Se puede registrar el diagnóstico? (una vez, en AGENDADA)"""
        return self.__estado == EstadoConsulta.AGENDADA and self.__detalle is None

    def puede_modificar_recetas(self) -> bool:
        """¿Se puede tocar la receta? (solo EN_ATENCION: después ya se cobró)"""
        return (
            self.__estado == EstadoConsulta.EN_ATENCION and self.__detalle is not None
        )

    def medicamentos_sin_stock(self) -> Dict[Medicamento, int]:
        """{medicamento: total pedido} de los que NO alcanzan ({} = hay de todo).
        Suma por medicamento: dos recetas de Amoxicilina (2 + 3) piden 5."""
        if self.__detalle is None:
            return {}
        acumulado: Dict[Medicamento, int] = {}
        for r in self.__detalle.recetas:
            acumulado[r.medicamento] = acumulado.get(r.medicamento, 0) + r.cantidad
        return {
            med: total
            for med, total in acumulado.items()
            if not med.hay_stock_suficiente(total)
        }

    def hay_stock_para_todas_las_recetas(self) -> bool:
        """¿Alcanza el stock para toda la receta?"""
        return not self.medicamentos_sin_stock()

    # ---------- Acciones ----------

    def cambiar_estado(self, nuevo_estado: EstadoConsulta) -> None:
        """Pasa a otro estado; al COMPLETAR descuenta stock y cobra (todo o
        nada)."""
        if not isinstance(nuevo_estado, EstadoConsulta):
            raise ValueError("Debe proporcionar un estado de consulta válido.")
        if not self.puede_cambiar_a(nuevo_estado):
            raise ValueError(
                f"Transición no permitida: de {self.__estado.value} "
                f"a {nuevo_estado.value}."
            )
        # Se revisa TODO el stock antes de descontar, para no despachar a medias
        if nuevo_estado == EstadoConsulta.COMPLETADA:
            if not self.hay_stock_para_todas_las_recetas():
                raise ValueError(
                    "No se puede completar la consulta: stock insuficiente."
                )
            self._despachar_recetas()
        self.__estado = nuevo_estado

    def registrar_detalle(self, detalle: DetalleConsulta) -> None:
        """Guarda el diagnóstico (una sola vez: no se reemplaza)."""
        if not isinstance(detalle, DetalleConsulta):
            raise ValueError("Debe registrar un DetalleConsulta válido.")
        if not self.puede_registrar_detalle():
            raise ValueError(
                "El detalle clínico solo se registra una vez y en una consulta "
                f"AGENDADA (estado actual: {self.__estado.value})."
            )
        self.__detalle = detalle

    def _obtener_detalle_editable(self) -> DetalleConsulta:
        """El detalle, si la receta se puede modificar; si no, ValueError."""
        if not self.puede_modificar_recetas():
            raise ValueError(
                "Solo se pueden cambiar recetas de una consulta EN_ATENCION "
                f"con detalle clínico (estado actual: {self.__estado.value})."
            )
        assert self.__detalle is not None  # para Pylance: ya se revisó arriba
        return self.__detalle

    def agregar_receta(self, receta: RecetaMedica) -> None:
        """Agrega una línea a la receta (NO descuenta stock: eso es al completar)."""
        detalle = self._obtener_detalle_editable()
        detalle._agregar_receta_interna(receta)

    def modificar_receta(
        self, receta: RecetaMedica, nueva_cantidad: int, nuevas_instrucciones: str
    ) -> None:
        """Cambia cantidad e indicación de una línea de ESTA consulta."""
        detalle = self._obtener_detalle_editable()
        if receta not in detalle.recetas:
            raise ValueError("La receta especificada no pertenece a esta consulta.")
        receta._actualizar_dosis(nueva_cantidad, nuevas_instrucciones)

    def anular_receta(self, receta: RecetaMedica) -> None:
        """Quita una línea (cambiar de medicamento = anular + agregar)."""
        detalle = self._obtener_detalle_editable()
        if receta not in detalle.recetas:
            raise ValueError("La receta especificada no pertenece a esta consulta.")
        detalle._quitar_receta_interna(receta)

    def _despachar_recetas(self) -> None:
        """Despacha todas las líneas. Interno: si fuera público, se podría
        llamar dos veces y descontar el stock doble."""
        if self.__detalle is not None:
            for r in self.__detalle.recetas:
                r._despachar()

    def calcular_costo_medicamentos(self) -> int:
        """Subtotal de la receta (precio congelado si ya se cobró; sin detalle, 0)."""
        if self.__detalle is None:
            return 0
        return sum(r.calcular_subtotal() for r in self.__detalle.recetas)

    def calcular_costo_total_consulta(self) -> int:
        """Atención (valor base) + medicamentos."""
        return self.__valor_base + self.calcular_costo_medicamentos()
