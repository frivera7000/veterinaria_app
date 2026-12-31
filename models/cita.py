"""Cita: una hora reservada. La consulta se crea después, cuando llega el
paciente: aquí todavía no se sabe qué mascota es, solo qué animal."""

from datetime import date, time

from exceptions import DatosInvalidosError
from models.especie import Especie
from models.estadocita import EstadoCita
from models.motivocita import MotivoCita
from models.veterinario import Veterinario
from utils.validaciones import (
    LARGO_COMENTARIO_CITA,
    SIN_COMENTARIO,
    validar_fecha,
    validar_hora,
    validar_id,
    validar_rut,
    validar_telefono,
    validar_texto,
)


class Cita:
    """Reserva de una hora con el RUT del dueño. Sin setters: los cambios se
    guardan con el DAO y se vuelve a leer."""

    def __init__(
        self,
        id_cita: int,
        rut: str,
        telefono: str,
        especie: Especie,
        motivo: MotivoCita,
        comentario: str,
        fecha: date,
        hora: time,
        veterinarios: tuple[Veterinario, ...] = (),
        estado: EstadoCita = EstadoCita.POR_ASIGNAR,
    ) -> None:
        """Crea la cita YA GUARDADA (la arma el DAO): ID obligatorio.
        Nace POR_ASIGNAR y sin veterinario; 'veterinarios' (0 o 1) y 'estado'
        solo vienen al leer de la BD."""
        self.__id_cita = validar_id(id_cita, "ID de la cita")
        (
            self.__rut,
            self.__telefono,
            self.__especie,
            self.__motivo,
            self.__comentario,
            self.__fecha,
            self.__hora,
        ) = self.validar_datos(rut, telefono, especie, motivo, comentario, fecha, hora)
        self._validar_estado_guardado(estado, veterinarios)
        self.__estado = estado
        # Multiplicidad 0..1: tupla de 0 o 1 veterinario (nunca None)
        self.__veterinarios = veterinarios

    @staticmethod
    def validar_datos(
        rut: str,
        telefono: str,
        especie: Especie,
        motivo: MotivoCita,
        comentario: str,
        fecha: date,
        hora: time,
    ) -> tuple[str, str, Especie, MotivoCita, str, date, time]:
        """Datos de una cita NUEVA, limpios y validados ANTES de guardarla.
        El horario de la clínica y "no en el pasado" los revisa el servicio:
        si el horario cambia, las citas antiguas se deben poder leer igual."""
        if not isinstance(especie, Especie):
            raise DatosInvalidosError("Debe proporcionar una especie válida.")
        if not isinstance(motivo, MotivoCita):
            raise DatosInvalidosError("Debe elegir un motivo de la lista.")
        return (
            validar_rut(rut),
            validar_telefono(telefono),
            especie,
            motivo,
            Cita._limpiar_comentario(comentario, motivo),
            validar_fecha(fecha, "fecha de la cita"),
            validar_hora(hora, "hora de la cita"),
        )

    @staticmethod
    def _limpiar_comentario(valor: object, motivo: MotivoCita) -> str:
        """Opcional ("" = sin comentario), salvo con el motivo OTRO."""
        sin_texto = isinstance(valor, str) and not valor.strip()
        if sin_texto and motivo != MotivoCita.OTRO:
            return SIN_COMENTARIO
        return validar_texto(valor, "comentario", LARGO_COMENTARIO_CITA)

    @staticmethod
    def _validar_estado_guardado(
        estado: EstadoCita, veterinarios: tuple[Veterinario, ...]
    ) -> None:
        """Revisa que estado + veterinario sean una combinación posible."""
        if not isinstance(estado, EstadoCita):
            raise DatosInvalidosError("Debe proporcionar un estado de cita válido.")
        if not isinstance(veterinarios, tuple) or len(veterinarios) > 1:
            raise DatosInvalidosError("Una cita tiene a lo más un veterinario.")
        if not all(isinstance(v, Veterinario) for v in veterinarios):
            raise DatosInvalidosError("Debe proporcionar un veterinario válido.")
        if estado == EstadoCita.POR_ASIGNAR and veterinarios:
            raise DatosInvalidosError(
                "Una cita POR_ASIGNAR no puede tener veterinario."
            )
        # CANCELADA puede tener o no: se cancela antes o después de asignar
        if estado in (EstadoCita.ASIGNADA, EstadoCita.RECIBIDA) and not veterinarios:
            raise DatosInvalidosError(
                f"Una cita {estado.value} debe tener veterinario."
            )

    @property
    def id_cita(self) -> int:
        """ID de la BD."""
        return self.__id_cita

    @property
    def rut(self) -> str:
        """RUT de quien reserva (puede no estar registrado todavía)."""
        return self.__rut

    @property
    def telefono(self) -> str:
        """Para llamar si hay que cambiar la hora."""
        return self.__telefono

    @property
    def especie(self) -> Especie:
        """Qué animal es: decide qué veterinarios sirven."""
        return self.__especie

    @property
    def motivo(self) -> MotivoCita:
        """Por qué viene."""
        return self.__motivo

    def describir_motivo(self) -> str:
        """'Vacuna', 'Vacuna: antirrábica' o, si es OTRO, solo el comentario.
        Es el motivo que recibe la consulta cuando llega el paciente."""
        if self.__motivo == MotivoCita.OTRO:
            return self.__comentario
        if not self.__comentario:
            return self.__motivo.texto
        return f"{self.__motivo.texto}: {self.__comentario}"

    @property
    def comentario(self) -> str:
        """Explicación del motivo ("" = no escribió)."""
        return self.__comentario

    @property
    def fecha(self) -> date:
        """Día reservado."""
        return self.__fecha

    @property
    def hora(self) -> time:
        """Hora en que empieza."""
        return self.__hora

    @property
    def estado(self) -> EstadoCita:
        """Estado actual."""
        return self.__estado

    def tiene_veterinario(self) -> bool:
        """¿Ya se le asignó? (preguntar antes de leer veterinario)"""
        return bool(self.__veterinarios)

    @property
    def veterinario(self) -> Veterinario:
        """Quién atenderá. Si aún no se asigna, DatosInvalidosError (nunca
        devuelve None)."""
        if not self.__veterinarios:
            raise DatosInvalidosError("La cita aún no tiene veterinario asignado.")
        return self.__veterinarios[0]
