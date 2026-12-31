"""VeterinarioService: veterinarios, sus especialidades y especies."""

from dao import CitaDAO, ConsultaDAO, VeterinarioDAO
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
)
from models import Especialidad, Veterinario
from services.ayudantes import buscar_o_none, cambiar_datos_persona, obtener
from services.catalogo_service import CatalogoService
from utils.mensajes import NO_EXISTE_CON_ID, NO_SE_PUEDE_ELIMINAR
from utils.validaciones import validar_rut


class VeterinarioService:
    """Registrar y editar veterinarios; la regla de exóticos al asignar una
    especie o quitar una especialidad."""

    def __init__(
        self,
        veterinario_dao: VeterinarioDAO,
        catalogo: CatalogoService,
        consulta_dao: ConsultaDAO,
        cita_dao: CitaDAO,
    ) -> None:
        """El catálogo dice qué especies/especialidades existen; consultas y
        citas solo se CUENTAN (no se elimina a quien ya las tiene)."""
        self.__veterinarios = veterinario_dao
        self.__catalogo = catalogo
        self.__consultas = consulta_dao
        self.__citas = cita_dao

    def buscar_veterinario_por_rut(self, rut: str) -> Veterinario | None:
        """Busca por RUT en cualquier formato; o None."""
        try:
            rut_busqueda = validar_rut(rut)
        except ValueError:
            return None
        try:
            return self.__veterinarios.obtener_por_rut_estricto(rut_busqueda)
        except ElementoNoEncontradoError:
            return None

    def buscar_veterinario_por_id(self, id_veterinario: int) -> Veterinario | None:
        """El veterinario, o None."""
        return buscar_o_none(
            self.__veterinarios.obtener_por_id_estricto, id_veterinario
        )

    def registrar_veterinario(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        ids_especialidades: list[int],
    ) -> Veterinario:
        """Registra un veterinario con una o más especialidades del catálogo."""
        # 1. Las especialidades deben existir en el catálogo
        especialidades = self._obtener_especialidades(ids_especialidades)

        # 2. El modelo limpia y valida los datos (sin crear nada)
        datos = Veterinario.validar_datos(
            rut, nombre, apellido, telefono, especialidades
        )

        # 3. Duplicados: RUT ya normalizado
        rut_limpio = datos[0]
        if self.__veterinarios.existe_rut(rut_limpio):
            raise ElementoDuplicadoError(
                f"Ya existe un veterinario con el RUT {rut_limpio}."
            )

        # 4. Guardar al final (veterinario y especialidades, juntos)
        return self.__veterinarios.insertar(*datos)

    def listar_veterinarios(self) -> list[Veterinario]:
        """Todos, con especialidades y especies."""
        return self.__veterinarios.listar_todos()

    def listar_veterinarios_que_atienden(self, id_especie: int) -> list[Veterinario]:
        """Solo los que atienden esa especie (lo filtra la BD). Para elegir:
        registrar_sin_hora igual vuelve a revisar al veterinario elegido."""
        return self.__veterinarios.listar_por_especie(id_especie)

    def actualizar_veterinario(
        self, id_veterinario: int, rut: str, nombre: str, apellido: str, telefono: str
    ) -> Veterinario:
        """Edita los datos personales, incluido el RUT."""
        veterinario = self._obtener_veterinario(id_veterinario)
        rut_anterior = veterinario.rut
        cambiar_datos_persona(veterinario, rut, nombre, apellido, telefono)
        if veterinario.rut != rut_anterior and self.__veterinarios.existe_rut(
            veterinario.rut
        ):
            raise ElementoDuplicadoError(
                f"Ya existe un veterinario con el RUT {veterinario.rut}."
            )
        self.__veterinarios.actualizar(veterinario)
        return veterinario

    def eliminar_veterinario(self, id_veterinario: int) -> Veterinario:
        """Elimina un veterinario SIN consultas ni citas (tampoco canceladas:
        el historial debe decir quién atendió)."""
        veterinario = self._obtener_veterinario(id_veterinario)
        # Cuenta la BD (COUNT), no Python comparando objetos
        cantidad = self.__consultas.contar_por_veterinario(id_veterinario)
        if cantidad:
            raise OperacionInvalidaError(
                NO_SE_PUEDE_ELIMINAR.format(
                    nombre=veterinario.nombre_completo,
                    detalle=f"{cantidad} consulta(s) en el historial",
                )
            )
        citas = self.__citas.contar_por_veterinario(id_veterinario)
        if citas:
            raise OperacionInvalidaError(
                NO_SE_PUEDE_ELIMINAR.format(
                    nombre=veterinario.nombre_completo,
                    detalle=f"{citas} cita(s) en la agenda",
                )
            )
        # Sus especialidades y especies se borran solas (ON DELETE CASCADE)
        self.__veterinarios.eliminar(id_veterinario)
        return veterinario

    def agregar_especialidad_a_veterinario(
        self, id_veterinario: int, id_especialidad: int
    ) -> Veterinario:
        """Le agrega una especialidad (sin repetir)."""
        veterinario = self._obtener_veterinario(id_veterinario)
        especialidad = self.__catalogo.obtener_especialidad(id_especialidad)
        if veterinario.tiene_especialidad(especialidad):
            raise ElementoDuplicadoError(
                f"{veterinario.nombre_completo} ya tiene la especialidad "
                f"'{especialidad.nombre_especialidad}'."
            )
        # Primero el modelo (si falla, no se guarda) y después la BD
        veterinario.agregar_especialidad(especialidad)
        self.__veterinarios.agregar_especialidad(id_veterinario, id_especialidad)
        return veterinario

    def quitar_especialidad_a_veterinario(
        self, id_veterinario: int, id_especialidad: int
    ) -> Veterinario:
        """Le quita una especialidad: nunca la única, ni la que lo habilita
        para los exóticos que atiende."""
        veterinario = self._obtener_veterinario(id_veterinario)
        especialidad = self.__catalogo.obtener_especialidad(id_especialidad)

        # Preguntar ANTES de actuar
        if not veterinario.tiene_especialidad(especialidad):
            raise ElementoNoEncontradoError(
                f"{veterinario.nombre_completo} no tiene la especialidad "
                f"'{especialidad.nombre_especialidad}'."
            )
        if len(veterinario.especialidades) == 1:
            raise OperacionInvalidaError(
                f"No se puede quitar '{especialidad.nombre_especialidad}': "
                "el veterinario debe tener al menos una especialidad."
            )
        # Exóticos: alguna de las que le QUEDAN debe habilitarlo (por ID: son
        # objetos de lecturas distintas)
        quedan_exoticos = any(
            e.atiende_exoticos
            for e in veterinario.especialidades
            if e.id_especialidad != especialidad.id_especialidad
        )
        if veterinario.tiene_especies_exoticas() and not quedan_exoticos:
            raise OperacionInvalidaError(
                f"No se puede quitar '{especialidad.nombre_especialidad}': "
                f"{veterinario.nombre_completo} atiende especies exóticas y "
                "ninguna otra de sus especialidades lo habilita."
            )
        veterinario.quitar_especialidad(especialidad)
        self.__veterinarios.quitar_especialidad(id_veterinario, id_especialidad)
        return veterinario

    def asignar_especie_a_veterinario(
        self, id_veterinario: int, id_especie: int
    ) -> Veterinario:
        """Le asigna una especie; una exótica solo si ALGUNA especialidad suya
        atiende exóticos."""
        veterinario = self._obtener_veterinario(id_veterinario)
        especie = self.__catalogo.obtener_especie(id_especie)

        if veterinario.puede_atender_especie(especie):
            raise ElementoDuplicadoError(
                f"{veterinario.nombre_completo} ya tiene asignada "
                f"la especie '{especie.nombre_especie}'."
            )

        if especie.es_exotica and not veterinario.atiende_exoticos():
            raise OperacionInvalidaError(
                f"'{especie.nombre_especie}' es exótica y ninguna especialidad de "
                f"{veterinario.nombre_completo} está habilitada para exóticos."
            )

        veterinario.agregar_especie_atendida(especie)
        self.__veterinarios.asignar_especie(id_veterinario, id_especie)
        return veterinario

    # ---------- Internos ----------

    def _obtener_veterinario(self, id_veterinario: int) -> Veterinario:
        """El veterinario, o ElementoNoEncontradoError."""
        return obtener(
            self.__veterinarios.obtener_por_id_estricto,
            id_veterinario,
            NO_EXISTE_CON_ID.format(elemento="El veterinario", id=id_veterinario),
        )

    def _obtener_especialidades(self, ids: object) -> list[Especialidad]:
        """IDs -> especialidades (al menos uno, sin repetidos, todos existentes)."""
        if not isinstance(ids, (list, tuple)) or not ids:
            raise DatosInvalidosError(
                "Debe elegir al menos una especialidad para el veterinario."
            )
        # Antes de set(): con una lista adentro, set() lanzaría TypeError
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise DatosInvalidosError("Los IDs de especialidad deben ser números.")
        if len(set(ids)) != len(ids):
            raise DatosInvalidosError("Hay una especialidad repetida en la lista.")
        return [self.__catalogo.obtener_especialidad(id_e) for id_e in ids]
