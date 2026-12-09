"""ConsultaService: agenda, atención, receta y cobro de las consultas."""

from dataclasses import dataclass
from datetime import date

from dao import (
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
    ServicioExternoError,
    StockInsuficienteError,
)
from models import (
    Consulta,
    DetalleConsulta,
    EstadoConsulta,
    Feriado,
    Mascota,
    Medicamento,
    Propietario,
    RecetaMedica,
)
from services.base_service import BaseService
from services.feriado_service import FeriadoService
from utils.mensajes import (
    NO_EXISTE_CON_ID,
    TIPO_FERIADO,
    TIPO_FERIADO_IRRENUNCIABLE,
)


@dataclass(frozen=True)
class ConsultasEnFeriado:
    """Resultado de revisar la agenda contra los feriados (API 3).

    @dataclass escribe el __init__; frozen=True lo deja inmutable."""

    # (consulta, feriado) ordenadas por fecha: recepción debe confirmarlas
    en_feriado: tuple[tuple[Consulta, Feriado], ...]
    # No se pudo saber si son feriado (sin internet o año que la API no conoce)
    sin_verificar: tuple[Consulta, ...]


class ConsultaService(BaseService):
    """Ciclo de una consulta: agendar -> diagnóstico -> receta -> completar
    (descuenta stock y cobra) o cancelar. Consulta es la raíz del agregado."""

    def __init__(
        self,
        consulta_dao: ConsultaDAO,
        mascota_dao: MascotaDAO,
        veterinario_dao: VeterinarioDAO,
        medicamento_dao: MedicamentoDAO,
        propietario_dao: PropietarioDAO,
        feriado_service: FeriadoService,
    ) -> None:
        """Mascotas, veterinarios, medicamentos y dueños solo se LEEN (deben
        existir / para mostrar la ficha). Feriados: regla de agendar (API 3)."""
        self.__consultas = consulta_dao
        self.__mascotas = mascota_dao
        self.__veterinarios = veterinario_dao
        self.__medicamentos = medicamento_dao
        self.__propietarios = propietario_dao
        self.__feriados = feriado_service

    def buscar_consulta_por_id(self, id_consulta: int) -> Consulta | None:
        """La consulta, o None."""
        return self._buscar_o_none(
            self.__consultas.obtener_por_id_estricto, id_consulta
        )

    def agendar_consulta(
        self,
        id_mascota: int,
        id_veterinario: int,
        fecha_consulta: date,
        motivo: str,
        valor_base: int,
        confirmar_feriado: bool = False,
    ) -> Consulta:
        """Agenda una consulta (hoy o futura; el vet debe atender la especie).
        En un feriado, solo si 'confirmar_feriado' es True (hay quien atienda)."""
        # 1. La mascota y el veterinario deben existir
        mascota = self._obtener_mascota(id_mascota)
        veterinario = self._buscar_o_none(
            self.__veterinarios.obtener_por_id_estricto, id_veterinario
        )
        if veterinario is None:
            raise ElementoNoEncontradoError(
                f"No se puede agendar. El veterinario ID {id_veterinario} no existe."
            )

        # 2. Datos limpios por el modelo (todavía no se guarda nada)
        fecha_consulta, motivo, valor_base, veterinario = self._validar_datos(
            Consulta.validar_datos, fecha_consulta, motivo, valor_base, veterinario
        )

        # 3a. Hoy o futura (aquí y no en el modelo: el DAO carga las antiguas)
        if fecha_consulta < date.today():
            raise OperacionInvalidaError(
                "No se puede agendar una consulta en una fecha pasada."
            )

        # 3b. El veterinario debe atender la especie de la mascota
        if not veterinario.puede_atender_especie(mascota.especie):
            raise OperacionInvalidaError(
                f"{veterinario.nombre_completo} no atiende la especie "
                f"{mascota.especie.nombre_especie}."
            )

        # 3c. Feriado (irrenunciable o no): solo con confirmación explícita
        feriado = self._feriado_o_none(fecha_consulta)
        if feriado is not None and confirmar_feriado is not True:
            tipo = TIPO_FERIADO_IRRENUNCIABLE if feriado.irrenunciable else TIPO_FERIADO
            raise OperacionInvalidaError(
                f"El {fecha_consulta:%d-%m-%Y} es {tipo} "
                f"({feriado.nombre}). Confirme que hay quien atienda para "
                "agendar igual."
            )

        # 4. Guardar al final: el DAO la devuelve con su ID
        return self.__consultas.insertar(
            id_mascota, fecha_consulta, motivo, valor_base, veterinario
        )

    def consultar_feriado(self, fecha: date) -> Feriado | None:
        """El feriado de esa fecha, o None si es un día normal (para que la
        pantalla pregunte ANTES de agendar). Sin internet, ServicioExternoError:
        "no sé" no es "no es feriado"."""
        return self.__feriados.buscar_feriado(fecha)

    def _feriado_o_none(self, fecha: date) -> Feriado | None:
        """Como consultar_feriado, pero sin internet da None: se agenda igual
        (decidido con Fer: no se deja sin atención a un animal por la API)."""
        try:
            return self.__feriados.buscar_feriado(fecha)
        except ServicioExternoError:
            return None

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

        diagnostico, tratamiento = self._validar_datos(
            DetalleConsulta.validar_datos, diagnostico, tratamiento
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
        cantidad, instrucciones, medicamento = self._validar_datos(
            RecetaMedica.validar_datos, cantidad, instrucciones, medicamento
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

    def revisar_consultas_en_feriados(self) -> ConsultasEnFeriado:
        """Consultas AGENDADAS de hoy en adelante que caen en feriado, para
        confirmar que alguien atiende (API 3). Una que no se puede revisar
        queda aparte: no tumba la lista completa."""
        # Filtra (AGENDADA, de hoy en adelante) y ordena la BD
        pendientes = self.__consultas.listar_agendadas_desde(date.today())
        en_feriado: list[tuple[Consulta, Feriado]] = []
        sin_verificar: list[Consulta] = []
        for consulta in pendientes:
            # FeriadoService pide cada año una sola vez (memoria)
            try:
                feriado = self.__feriados.buscar_feriado(consulta.fecha_consulta)
            except ServicioExternoError:
                sin_verificar.append(consulta)
                continue
            if feriado is not None:
                en_feriado.append((consulta, feriado))
        return ConsultasEnFeriado(tuple(en_feriado), tuple(sin_verificar))

    # ---------- Internos ----------

    def _obtener_consulta(self, id_consulta: int) -> Consulta:
        """La consulta, o ElementoNoEncontradoError."""
        consulta = self.buscar_consulta_por_id(id_consulta)
        if consulta is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La consulta", id=id_consulta)
            )
        return consulta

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
        mascota = self._buscar_o_none(
            self.__mascotas.obtener_por_id_estricto, id_mascota
        )
        if mascota is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota)
            )
        return mascota

    def _obtener_medicamento(self, id_medicamento: int) -> Medicamento:
        """El medicamento, o ElementoNoEncontradoError."""
        return self._obtener(
            self.__medicamentos.obtener_por_id_estricto,
            id_medicamento,
            NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento),
        )
