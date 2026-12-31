"""ConsultaService: llegada del paciente, atención, receta y cobro."""

from collections.abc import Callable
from datetime import datetime

from dao import (
    CitaDAO,
    ConsultaDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    VeterinarioDAO,
)
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    StockInsuficienteError,
)
from models import (
    Consulta,
    DetalleConsulta,
    EstadoCita,
    EstadoConsulta,
    Mascota,
    Medicamento,
    Propietario,
    RecetaMedica,
    Veterinario,
)
from services.ayudantes import buscar_o_none, obtener
from utils.mensajes import NO_EXISTE_CON_ID


class ConsultaService:
    """Ciclo de una consulta: llega -> diagnóstico -> receta -> completar
    (descuenta stock y cobra) o cancelar. Consulta es la raíz del agregado."""

    def __init__(
        self,
        consulta_dao: ConsultaDAO,
        mascota_dao: MascotaDAO,
        veterinario_dao: VeterinarioDAO,
        medicamento_dao: MedicamentoDAO,
        propietario_dao: PropietarioDAO,
        cita_dao: CitaDAO,
        ahora: Callable[[], datetime] = datetime.now,
    ) -> None:
        """Lo demás solo se LEE (debe existir / para mostrar la ficha). 'ahora'
        se inyecta para que los tests no dependan del reloj."""
        self.__consultas = consulta_dao
        self.__mascotas = mascota_dao
        self.__veterinarios = veterinario_dao
        self.__medicamentos = medicamento_dao
        self.__propietarios = propietario_dao
        self.__citas = cita_dao
        self.__ahora = ahora

    def buscar_consulta_por_id(self, id_consulta: int) -> Consulta | None:
        """La consulta, o None."""
        return buscar_o_none(self.__consultas.obtener_por_id_estricto, id_consulta)

    # ---------- Llega el paciente ----------

    def recibir_cita(self, id_cita: int, id_mascota: int, valor_base: int) -> Consulta:
        """El paciente llegó a su hora: crea la consulta con el veterinario y el
        motivo de la cita, que queda RECIBIDA."""
        cita = obtener(
            self.__citas.obtener_por_id_estricto,
            id_cita,
            NO_EXISTE_CON_ID.format(elemento="La cita", id=id_cita),
        )
        if cita.estado != EstadoCita.ASIGNADA:
            raise OperacionInvalidaError(
                "Solo se recibe una cita ASIGNADA (la cita ID "
                f"{id_cita} está {cita.estado.value})."
            )
        if cita.fecha != self.__ahora().date():
            raise OperacionInvalidaError(
                f"La cita ID {id_cita} no es para hoy: es el {cita.fecha:%d-%m-%Y}."
            )
        mascota = self._obtener_mascota(id_mascota)
        dueno = self.__propietarios.obtener_por_id_estricto(
            self.__mascotas.obtener_id_propietario(id_mascota)
        )
        if dueno.rut != cita.rut:
            raise OperacionInvalidaError(
                f"{mascota.nombre} no es de quien reservó la hora (RUT {cita.rut})."
            )
        self._exigir_que_atienda(cita.veterinario, mascota)
        # Consulta nueva + cita RECIBIDA: las dos o ninguna
        return self.__consultas.insertar_de_cita(cita, id_mascota, valor_base)

    def registrar_sin_hora(
        self, id_mascota: int, id_veterinario: int, motivo: str, valor_base: int
    ) -> Consulta:
        """Urgencia: el paciente ya está aquí. Siempre es para hoy, a cualquier
        hora, y no ocupa cupo en la agenda."""
        mascota = self._obtener_mascota(id_mascota)
        veterinario = obtener(
            self.__veterinarios.obtener_por_id_estricto,
            id_veterinario,
            NO_EXISTE_CON_ID.format(elemento="El veterinario", id=id_veterinario),
        )
        self._exigir_que_atienda(veterinario, mascota)
        # El DAO la valida con el modelo antes de guardarla
        return self.__consultas.insertar(
            id_mascota, self.__ahora().date(), motivo, valor_base, veterinario
        )

    # ---------- Detalle clínico ----------

    def agregar_detalle_consulta(
        self, id_consulta: int, diagnostico: str, tratamiento: str
    ) -> DetalleConsulta:
        """Registra el diagnóstico e inicia la atención (pasa a EN_ATENCION)."""
        consulta = self._obtener_consulta(id_consulta)

        # Preguntar al modelo antes de actuar
        if consulta.tiene_detalle():
            raise ElementoDuplicadoError(
                f"La consulta ID {id_consulta} ya tiene un detalle clínico."
            )
        if not consulta.puede_registrar_detalle():
            raise OperacionInvalidaError(
                f"Solo se registra el detalle de una consulta AGENDADA "
                f"(la consulta ID {id_consulta} está {consulta.estado.value})."
            )

        diagnostico, tratamiento = DetalleConsulta.validar_datos(
            diagnostico, tratamiento
        )

        # Diagnóstico + EN_ATENCION juntos en la BD (el DAO repite la
        # condición AGENDADA por si otra ventana la cambió)
        return self.__consultas.registrar_detalle(id_consulta, diagnostico, tratamiento)

    # ---------- Recetas (solo mientras la consulta está EN_ATENCION) ----------

    def agregar_receta_a_consulta(
        self,
        id_consulta: int,
        id_medicamento: int,
        cantidad: int,
        instrucciones: str,
    ) -> RecetaMedica:
        """Agrega un medicamento a la receta (NO descuenta stock)."""
        consulta = self._obtener_consulta(id_consulta)
        self._exigir_recetas_editables(consulta)
        medicamento = self._obtener_medicamento(id_medicamento)
        cantidad, instrucciones, medicamento = RecetaMedica.validar_datos(
            cantidad, instrucciones, medicamento
        )

        # Se guarda en SU detalle (el DAO repite la condición EN_ATENCION)
        return self.__consultas.insertar_receta(
            consulta.detalle.id_detalle, cantidad, instrucciones, medicamento
        )

    def modificar_receta_de_consulta(
        self,
        id_consulta: int,
        id_receta_medica: int,
        nueva_cantidad: int,
        nuevas_instrucciones: str,
    ) -> RecetaMedica:
        """Cambia cantidad e indicación de una línea de la receta."""
        consulta = self._obtener_consulta(id_consulta)
        self._exigir_recetas_editables(consulta)
        receta = self._obtener_receta_de_consulta(consulta, id_receta_medica)

        # El estado ya se revisó: un ValueError aquí es por los DATOS
        try:
            consulta.modificar_receta(receta, nueva_cantidad, nuevas_instrucciones)
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        self.__consultas.actualizar_receta(receta)
        return receta

    def anular_receta_de_consulta(
        self, id_consulta: int, id_receta_medica: int
    ) -> RecetaMedica:
        """Quita una línea de la receta (cambiar de medicamento = anular +
        agregar)."""
        consulta = self._obtener_consulta(id_consulta)
        self._exigir_recetas_editables(consulta)
        receta = self._obtener_receta_de_consulta(consulta, id_receta_medica)
        consulta.anular_receta(receta)
        self.__consultas.eliminar_receta(id_receta_medica)
        return receta

    # ---------- Cierre y cobro ----------

    def finalizar_consulta(self, id_consulta: int) -> Consulta:
        """Completa y cobra: descuenta stock y congela precios (todo o nada)."""
        consulta = self._obtener_consulta(id_consulta)

        # 1. ¿Se puede completar? (decide la tabla de estados del modelo)
        if not consulta.puede_cambiar_a(EstadoConsulta.COMPLETADA):
            raise OperacionInvalidaError(
                "Solo se puede completar una consulta EN_ATENCION "
                f"(la consulta ID {id_consulta} está {consulta.estado.value})."
            )

        # 2. ¿Alcanza el stock? Se dice exactamente qué falta
        faltantes = consulta.medicamentos_sin_stock()
        if faltantes:
            detalle_faltantes = ", ".join(
                f"{med.nombre_comercial} (se piden {pedido}, hay {med.stock})"
                for med, pedido in faltantes
            )
            raise StockInsuficienteError(
                f"No se puede completar la consulta ID {id_consulta}. "
                f"Falta stock de: {detalle_faltantes}."
            )

        # 3. En memoria (no falla: ya se revisó)
        consulta.cambiar_estado(EstadoConsulta.COMPLETADA)

        # 4. UNA transacción; si otra ventana se llevó el stock, la BD lo frena
        self.__consultas.completar(consulta)
        return consulta

    def cancelar_consulta(self, id_consulta: int) -> Consulta:
        """Cancela una consulta AGENDADA o EN_ATENCION (no toca el stock)."""
        consulta = self._obtener_consulta(id_consulta)

        if not consulta.puede_cambiar_a(EstadoConsulta.CANCELADA):
            raise OperacionInvalidaError(
                f"No se puede cancelar la consulta ID {id_consulta}: "
                f"ya está {consulta.estado.value}."
            )

        consulta.cambiar_estado(EstadoConsulta.CANCELADA)
        self.__consultas.cancelar(id_consulta)
        return consulta

    def calcular_costo_consulta(self, id_consulta: int) -> int:
        """Total: presupuesto antes de completar, lo cobrado después."""
        consulta = self._obtener_consulta(id_consulta)
        return consulta.calcular_costo_total_consulta()

    # ---------- Listados ----------

    def listar_consultas(self, *estados: EstadoConsulta) -> list[Consulta]:
        """Todas, o solo las de esos estados (filtra la BD con WHERE)."""
        if not estados:
            return self.__consultas.listar_todas()
        return self.__consultas.listar_por_estados(estados)

    def duenos_y_mascotas_de(
        self, consultas: list[Consulta]
    ) -> dict[int, tuple[Propietario, Mascota]]:
        """{N° de consulta: (dueño, mascota)} SOLO de esas consultas, para
        mostrarlas. 2 lecturas (JOIN), no se recorre toda la clínica. El dueño
        viene sin su lista de mascotas: son datos para mostrar."""
        por_consulta = self.__mascotas.agrupar_por_consulta(
            c.id_consulta for c in consultas
        )
        duenos = {
            p.id_propietario: p
            for p in self.__propietarios.listar_por_ids(
                {id_dueno for id_dueno, _ in por_consulta.values()}
            )
        }
        return {
            numero: (duenos[id_dueno], mascota)
            for numero, (id_dueno, mascota) in por_consulta.items()
            if id_dueno in duenos
        }

    # ---------- Internos ----------

    def _obtener_consulta(self, id_consulta: int) -> Consulta:
        """La consulta, o ElementoNoEncontradoError."""
        return obtener(
            self.__consultas.obtener_por_id_estricto,
            id_consulta,
            NO_EXISTE_CON_ID.format(elemento="La consulta", id=id_consulta),
        )

    @staticmethod
    def _exigir_que_atienda(veterinario: Veterinario, mascota: Mascota) -> None:
        """OperacionInvalidaError si no atiende la especie de la mascota."""
        if not veterinario.puede_atender_especie(mascota.especie):
            raise OperacionInvalidaError(
                f"{veterinario.nombre_completo} no atiende la especie "
                f"{mascota.especie.nombre_especie}."
            )

    @staticmethod
    def _obtener_receta_de_consulta(
        consulta: Consulta, id_receta_medica: int
    ) -> RecetaMedica:
        """La línea de receta, buscada SOLO dentro de esta consulta (cambiando
        el ID no se toca la de otra)."""
        if consulta.tiene_detalle():
            for r in consulta.detalle.recetas:
                if r.id_receta_medica == id_receta_medica:
                    return r
        raise ElementoNoEncontradoError(
            f"La receta ID {id_receta_medica} no existe en la consulta "
            f"ID {consulta.id_consulta}."
        )

    @staticmethod
    def _exigir_recetas_editables(consulta: Consulta) -> None:
        """OperacionInvalidaError si la receta ya no se puede tocar (estado)."""
        if not consulta.puede_modificar_recetas():
            raise OperacionInvalidaError(
                "Solo se pueden cambiar recetas de una consulta EN_ATENCION "
                f"(la consulta ID {consulta.id_consulta} está "
                f"{consulta.estado.value})."
            )

    def _obtener_mascota(self, id_mascota: int) -> Mascota:
        """La mascota (sin consultas), o ElementoNoEncontradoError."""
        return obtener(
            self.__mascotas.obtener_por_id_estricto,
            id_mascota,
            NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota),
        )

    def _obtener_medicamento(self, id_medicamento: int) -> Medicamento:
        """El medicamento, o ElementoNoEncontradoError."""
        return obtener(
            self.__medicamentos.obtener_por_id_estricto,
            id_medicamento,
            NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento),
        )
