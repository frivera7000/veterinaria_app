"""PropietarioService: dueños, su ficha y lo facturado."""

from dao import ConsultaDAO, MascotaDAO, PropietarioDAO
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
)
from models import Consulta, Mascota, Propietario
from services.base_service import BaseService
from utils.comunas import comunas_parecidas
from utils.mensajes import NO_EXISTE_CON_ID, NO_SE_PUEDE_ELIMINAR
from utils.validaciones import SIN_EMAIL, validar_comuna, validar_rut


class PropietarioService(BaseService):
    """Registrar, editar, eliminar y ver la ficha de un propietario (con sus
    mascotas y consultas, para el total facturado)."""

    def __init__(
        self,
        propietario_dao: PropietarioDAO,
        mascota_dao: MascotaDAO,
        consulta_dao: ConsultaDAO,
    ) -> None:
        """Mascotas y consultas solo se LEEN: arman la ficha del dueño."""
        self.__propietarios = propietario_dao
        self.__mascotas = mascota_dao
        self.__consultas = consulta_dao

    def buscar_propietario_por_id(self, id_propietario: int) -> Propietario | None:
        """El propietario con sus mascotas, o None."""
        propietario = self._buscar_o_none(
            self.__propietarios.obtener_por_id_estricto, id_propietario
        )
        return self._armar_propietario(propietario)

    def buscar_propietario_por_rut(self, rut: str) -> Propietario | None:
        """Busca por RUT en cualquier formato ('12.345.678-5'); o None."""
        try:
            rut_busqueda = validar_rut(rut)
        except ValueError:
            return None  # un RUT mal escrito no existe
        try:
            propietario = self.__propietarios.obtener_por_rut_estricto(rut_busqueda)
        except ElementoNoEncontradoError:
            return None
        return self._armar_propietario(propietario)

    def registrar_propietario(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: str = SIN_EMAIL,
    ) -> Propietario:
        """Registra un propietario nuevo (RUT único) y lo devuelve con su ID.
        email SIN_EMAIL ("") = sin correo."""
        # 1. El modelo limpia y valida todo (sin crear nada): normaliza el RUT
        #    y deja la comuna con su nombre oficial
        datos = self._validar_datos(
            Propietario.validar_datos, rut, nombre, apellido, telefono, comuna, email
        )

        # 2. Duplicado, con el RUT ya normalizado (2a barrera: UNIQUE de la BD)
        rut_limpio = datos[0]
        if self.__propietarios.existe_rut(rut_limpio):
            raise ElementoDuplicadoError(
                f"Ya existe un propietario con el RUT {rut_limpio}."
            )

        # 3. Guardar al final: el DAO lo devuelve armado con su ID
        return self.__propietarios.insertar(*datos)

    def actualizar_propietario(
        self,
        id_propietario: int,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: str = SIN_EMAIL,
    ) -> Propietario:
        """Edita todos sus datos, incluido el RUT (las mascotas siguen unidas
        por el ID). email SIN_EMAIL ("") = queda sin correo."""
        propietario = self._obtener_propietario(id_propietario)
        rut_anterior = propietario.rut

        # Si un setter falla, queda a medias solo en memoria: no se guarda nada
        self._cambiar_datos_persona(propietario, rut, nombre, apellido, telefono)
        try:
            propietario.comuna = comuna
            propietario.email = email
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # El RUT nuevo no puede ser de OTRO (el suyo, si no cambió, sí)
        if propietario.rut != rut_anterior and self.__propietarios.existe_rut(
            propietario.rut
        ):
            raise ElementoDuplicadoError(
                f"Ya existe un propietario con el RUT {propietario.rut}."
            )
        self.__propietarios.actualizar(propietario)
        armado = self._armar_propietario(propietario)  # con sus mascotas
        assert armado is not None
        return armado

    def eliminar_propietario(self, id_propietario: int) -> Propietario:
        """Elimina un propietario SIN mascotas; devuelve el borrado (para el
        aviso)."""
        propietario = self._obtener_propietario(id_propietario)
        mascotas = self.__mascotas.listar_por_propietario(id_propietario)
        if mascotas:
            nombres = ", ".join(m.nombre for m in mascotas)
            raise OperacionInvalidaError(
                NO_SE_PUEDE_ELIMINAR.format(
                    nombre=propietario.nombre_completo,
                    detalle=f"{len(mascotas)} mascota(s) registrada(s) ({nombres})",
                )
            )
        # Si otra ventana le registró una mascota recién, lo frena la FK
        self.__propietarios.eliminar(id_propietario)
        return propietario

    def listar_propietarios(self) -> list[Propietario]:
        """Todos, con sus mascotas y consultas."""
        return self._armar_propietarios(self.__propietarios.listar_todos())

    def obtener_historial_facturacion(self, id_propietario: int) -> int:
        """Total cobrado a un dueño (solo consultas COMPLETADAS)."""
        propietario = self._armar_propietario(self._obtener_propietario(id_propietario))
        assert propietario is not None
        return propietario.obtener_historial_facturacion()

    # ---------- Ayudas para escribir bien la comuna (antes de registrar) ----------

    @staticmethod
    def revisar_comuna(comuna: str) -> str:
        """Revisa la comuna apenas se escribe; devuelve el nombre oficial
        ("los angeles" -> "Los Ángeles")."""
        try:
            return validar_comuna(comuna)
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

    @staticmethod
    def buscar_comunas_parecidas(comuna: str) -> list[str]:
        """Hasta 3 comunas parecidas ("Concepsion" -> ["Concepción", ...]).
        Solo para sugerir "¿quiso decir...?"."""
        if not isinstance(comuna, str):
            return []
        return comunas_parecidas(comuna)

    # ---------- Internos ----------

    def _obtener_propietario(self, id_propietario: int) -> Propietario:
        """El propietario, o ElementoNoEncontradoError."""
        propietario = self._buscar_o_none(
            self.__propietarios.obtener_por_id_estricto, id_propietario
        )
        if propietario is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El propietario", id=id_propietario)
            )
        return propietario

    def _armar_propietarios(self, propietarios: list[Propietario]) -> list[Propietario]:
        """Une propietarios -> mascotas -> consultas con 2 lecturas agrupadas
        (dueño por dueño sería el problema N+1)."""
        if not propietarios:
            return propietarios
        return self._unir(
            propietarios,
            self.__mascotas.agrupar_por_propietario(),
            self.__consultas.agrupar_por_mascota(),
        )

    @staticmethod
    def _unir(
        propietarios: list[Propietario],
        mascotas_de: dict[int, list[Mascota]],
        consultas_de: dict[int, list[Consulta]],
    ) -> list[Propietario]:
        """Cuelga a cada dueño sus mascotas, y a cada mascota sus consultas."""
        for propietario in propietarios:
            for mascota in mascotas_de.get(propietario.id_propietario, []):
                for consulta in consultas_de.get(mascota.id_mascota, []):
                    mascota.agregar_consulta(consulta)
                propietario.asociar_mascota(mascota)
        return propietarios

    def _armar_propietario(self, propietario: Propietario | None) -> Propietario | None:
        """Arma un solo propietario (None sigue siendo None). Lee SOLO sus
        mascotas y sus consultas (WHERE / JOIN), no las de toda la clínica."""
        if propietario is None:
            return propietario
        id_dueno = propietario.id_propietario
        return self._unir(
            [propietario],
            {id_dueno: self.__mascotas.listar_por_propietario(id_dueno)},
            self.__consultas.agrupar_por_mascota_del_propietario(id_dueno),
        )[0]
