"""CitaService: la agenda. Horas disponibles, reservar, asignar, cambiar
y cancelar."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from dao import CitaDAO, VeterinarioDAO
from exceptions import OperacionInvalidaError, ServicioExternoError
from models import Cita, EstadoCita, Feriado, MotivoCita, Veterinario
from services.ayudantes import exigir_confirmacion_feriado, obtener
from services.catalogo_service import CatalogoService
from services.feriado_service import FeriadoService
from utils.mensajes import NO_EXISTE_CON_ID
from utils.validaciones import validar_fecha, validar_hora, validar_rut

# Horario de la clínica: cambiarlo es cambiar estas líneas (las citas
# antiguas se siguen leyendo: el modelo y la tabla no lo revisan)
HORA_APERTURA = time(9, 0)
HORA_CIERRE = time(19, 0)
DURACION_BLOQUE = timedelta(minutes=30)
MESES_ADELANTE = 2  # se reserva este mes y los dos siguientes
DOMINGO = 6  # date.weekday(): lunes = 0


@dataclass(frozen=True)
class HoraAgenda:
    """Una hora del día para mostrar: disponible o en gris."""

    hora: time
    disponible: bool


@dataclass(frozen=True)
class CitasEnFeriado:
    """Resultado de revisar la agenda contra los feriados (API 3)."""

    # (cita, feriado) por fecha y hora: recepción debe confirmarlas
    en_feriado: tuple[tuple[Cita, Feriado], ...]
    # No se pudo saber si son feriado (sin internet o año que la API no conoce)
    sin_verificar: tuple[Cita, ...]


class CitaService:
    """Una sola agenda para web y mesón: las dos usan estas reglas."""

    def __init__(
        self,
        cita_dao: CitaDAO,
        veterinario_dao: VeterinarioDAO,
        catalogo: CatalogoService,
        feriado_service: FeriadoService,
        ahora: Callable[[], datetime] = datetime.now,
    ) -> None:
        """'ahora' se inyecta para que los tests no dependan del reloj."""
        self.__citas = cita_dao
        self.__veterinarios = veterinario_dao
        self.__catalogo = catalogo
        self.__feriados = feriado_service
        self.__ahora = ahora

    # ---------- Horas disponibles ----------

    def ultima_fecha(self) -> date:
        """Hasta qué día se puede reservar: el último del mes límite."""
        hoy = self.__ahora().date()
        # Meses contados desde 0 (divmod da año y mes): el día 1 del mes
        # siguiente al límite, menos un día (sirve con 28, 30 o 31)
        anio, mes = divmod(hoy.year * 12 + hoy.month - 1 + MESES_ADELANTE + 1, 12)
        return date(anio, mes + 1, 1) - timedelta(days=1)

    def horas_del_dia(self, fecha: date, id_especie: int) -> list[HoraAgenda]:
        """TODAS las horas del día; las que no se pueden tomar para ese animal
        vienen con disponible=False (el gris)."""
        self._revisar_dia(fecha)
        self._exigir_plantel(id_especie)
        llenas = self.__citas.listar_horas_llenas(fecha, id_especie)
        return [
            HoraAgenda(hora, hora not in llenas and not self._ya_paso(fecha, hora))
            for hora in self._bloques()
        ]

    # ---------- Reservar ----------

    def reservar(
        self,
        rut: str,
        telefono: str,
        id_especie: int,
        motivo: MotivoCita,
        comentario: str,
        fecha: date,
        hora: time,
        confirmar_feriado: bool = False,
    ) -> Cita:
        """Reserva una hora; queda POR_ASIGNAR. Revisa todo otra vez: el gris
        es solo visual."""
        especie = self.__catalogo.obtener_especie(id_especie)
        datos = Cita.validar_datos(
            rut, telefono, especie, motivo, comentario, fecha, hora
        )
        self._revisar_dia(fecha)
        self._revisar_hora(fecha, hora)
        self._exigir_plantel(id_especie)
        exigir_confirmacion_feriado(self.__feriados, fecha, confirmar_feriado)

        # El cupo y "un RUT, una cita" los revisa el DAO al guardar, en la
        # misma transacción: si no, dos ventanas tomarían el último cupo
        return self.__citas.insertar(*datos, hoy=self.__ahora().date())

    def buscar_cita_activa(self, rut: str) -> Cita | None:
        """La cita pendiente (de hoy en adelante) de ese RUT, o None. SOLO para
        el mesón: la web no debe mostrarla (el RUT no prueba quién es)."""
        activas = self.__citas.listar_activas_por_rut(
            validar_rut(rut), self.__ahora().date()
        )
        return activas[0] if activas else None

    def listar_citas_del_dia(self, fecha: date) -> list[Cita]:
        """Todas las de ese día por hora, también las canceladas."""
        return self.__citas.listar_por_fecha(validar_fecha(fecha, "fecha de la cita"))

    # ---------- Feriados (API 3) ----------

    def consultar_feriado(self, fecha: date) -> Feriado | None:
        """El feriado de esa fecha, o None si es un día normal (para que la
        pantalla pregunte ANTES de reservar). Sin internet, ServicioExternoError:
        "no sé" no es "no es feriado"."""
        return self.__feriados.buscar_feriado(fecha)

    def revisar_citas_en_feriados(self) -> CitasEnFeriado:
        """Citas pendientes que caen en feriado, para confirmar que alguien
        atiende. Una que no se puede revisar queda aparte: no tumba la lista."""
        en_feriado: list[tuple[Cita, Feriado]] = []
        sin_verificar: list[Cita] = []
        for cita in self.__citas.listar_activas_desde(self.__ahora().date()):
            # FeriadoService pide cada año una sola vez (memoria)
            try:
                feriado = self.__feriados.buscar_feriado(cita.fecha)
            except ServicioExternoError:
                sin_verificar.append(cita)
                continue
            if feriado is not None:
                en_feriado.append((cita, feriado))
        return CitasEnFeriado(tuple(en_feriado), tuple(sin_verificar))

    # ---------- Asignar veterinario (recepción) ----------

    def contar_por_asignar(self) -> int:
        """Cuántas esperan veterinario (para el aviso del menú)."""
        return self.__citas.contar_por_asignar(self.__ahora().date())

    def listar_por_asignar(self) -> list[Cita]:
        """Citas sin veterinario, de hoy en adelante, por fecha y hora."""
        return self.__citas.listar_por_asignar(self.__ahora().date())

    def listar_veterinarios_libres(self, id_cita: int) -> list[Veterinario]:
        """Quiénes pueden tomar esa cita: atienden el animal y no tienen otra a
        esa hora."""
        return self.__citas.listar_veterinarios_libres(self._obtener_cita(id_cita))

    def asignar_veterinario(self, id_cita: int, id_veterinario: int) -> Cita:
        """Le asigna un veterinario. También sirve para cambiarlo por otro
        mientras el paciente no llegue."""
        cita = self._obtener_cita(id_cita)
        if cita.estado not in (EstadoCita.POR_ASIGNAR, EstadoCita.ASIGNADA):
            raise OperacionInvalidaError(
                f"No se puede asignar veterinario: la cita ID {id_cita} está "
                f"{cita.estado.value}."
            )
        veterinario = obtener(
            self.__veterinarios.obtener_por_id_estricto,
            id_veterinario,
            NO_EXISTE_CON_ID.format(elemento="El veterinario", id=id_veterinario),
        )
        if not veterinario.puede_atender_especie(cita.especie):
            raise OperacionInvalidaError(
                f"{veterinario.nombre_completo} no atiende la especie "
                f"{cita.especie.nombre_especie}."
            )
        # Si ya tiene otra cita a esa hora, lo frena el índice único
        self.__citas.asignar_veterinario(id_cita, id_veterinario)
        return self._obtener_cita(id_cita)

    # ---------- Cambiar la hora o cancelar (recepción) ----------

    def cambiar_hora(
        self, id_cita: int, fecha: date, hora: time, confirmar_feriado: bool = False
    ) -> Cita:
        """La mueve a otro día u hora, con las mismas reglas que reservar.
        Mantiene al veterinario si está libre; si no, queda POR_ASIGNAR."""
        cita = self._obtener_cita(id_cita)
        self._exigir_pendiente(cita)
        self._revisar_dia(fecha)
        validar_hora(hora, "hora de la cita")
        if (fecha, hora) == (cita.fecha, cita.hora):
            raise OperacionInvalidaError("La cita ya es ese día a esa hora.")
        self._revisar_hora(fecha, hora)
        exigir_confirmacion_feriado(self.__feriados, fecha, confirmar_feriado)
        self.__citas.cambiar_hora(id_cita, fecha, hora)
        return self._obtener_cita(id_cita)

    def cancelar(self, id_cita: int) -> None:
        """Cancela la cita: libera la hora, y ese RUT puede reservar otra."""
        self._exigir_pendiente(self._obtener_cita(id_cita))
        self.__citas.cancelar(id_cita)

    # ---------- Internos ----------

    def _exigir_pendiente(self, cita: Cita) -> None:
        """Solo se cambia o cancela una que todavía puede ocurrir."""
        if cita.estado not in (EstadoCita.POR_ASIGNAR, EstadoCita.ASIGNADA):
            raise OperacionInvalidaError(
                f"La cita ID {cita.id_cita} ya está {cita.estado.value}."
            )
        # Una de un día pasado ya no es activa: moverla podría dejar dos
        if cita.fecha < self.__ahora().date():
            raise OperacionInvalidaError(
                f"La cita ID {cita.id_cita} era el {cita.fecha:%d-%m-%Y}: ya pasó."
            )

    def _revisar_hora(self, fecha: date, hora: time) -> None:
        """Un bloque del horario que no haya empezado."""
        if hora not in self._bloques():
            raise OperacionInvalidaError(
                f"La clínica no atiende a las {hora:%H:%M}. Elija una hora de la lista."
            )
        if self._ya_paso(fecha, hora):
            raise OperacionInvalidaError(f"Las {hora:%H:%M} de hoy ya pasaron.")

    def _obtener_cita(self, id_cita: int) -> Cita:
        """La cita, o ElementoNoEncontradoError."""
        return obtener(
            self.__citas.obtener_por_id_estricto,
            id_cita,
            NO_EXISTE_CON_ID.format(elemento="La cita", id=id_cita),
        )

    def _revisar_dia(self, fecha: date) -> None:
        """Desde hoy hasta el límite, y no domingo."""
        validar_fecha(fecha, "fecha de la cita")
        if fecha < self.__ahora().date():
            raise OperacionInvalidaError("No se puede reservar en una fecha pasada.")
        if fecha > self.ultima_fecha():
            raise OperacionInvalidaError(
                f"Solo se puede reservar hasta el {self.ultima_fecha():%d-%m-%Y}."
            )
        if fecha.weekday() == DOMINGO:
            raise OperacionInvalidaError(
                "No disponible: la clínica no atiende los domingos."
            )

    def _exigir_plantel(self, id_especie: int) -> None:
        """Alguien debe atender ese animal; si no, no hay horas que ofrecer."""
        especie = self.__catalogo.obtener_especie(id_especie)
        if not self.__veterinarios.listar_por_especie(id_especie):
            raise OperacionInvalidaError(
                f"Ningún veterinario atiende la especie {especie.nombre_especie}."
            )

    def _ya_paso(self, fecha: date, hora: time) -> bool:
        """¿Ese bloque ya empezó?"""
        return datetime.combine(fecha, hora) < self.__ahora()

    @staticmethod
    def _bloques() -> list[time]:
        """09:00, 09:30 ... 18:30 (el último termina justo al cierre)."""
        bloques = []
        # timedelta no se suma a un time: se usa un día cualquiera
        inicio = datetime.combine(date.min, HORA_APERTURA)
        cierre = datetime.combine(date.min, HORA_CIERRE)
        while inicio + DURACION_BLOQUE <= cierre:
            bloques.append(inicio.time())
            inicio += DURACION_BLOQUE
        return bloques
