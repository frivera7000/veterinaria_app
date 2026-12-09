"""MascotaService: mascotas de los propietarios."""

from datetime import date

from dao import ConsultaDAO, MascotaDAO, PropietarioDAO
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
)
from models import Mascota
from services.base_service import BaseService
from services.catalogo_service import CatalogoService
from utils.mensajes import NO_EXISTE_CON_ID, NO_SE_PUEDE_ELIMINAR


class MascotaService(BaseService):
    """Registrar, editar y eliminar mascotas (sin repetir nombre + especie en
    el mismo dueño)."""

    def __init__(
        self,
        mascota_dao: MascotaDAO,
        propietario_dao: PropietarioDAO,
        catalogo: CatalogoService,
        consulta_dao: ConsultaDAO,
    ) -> None:
        """Dueños y consultas solo se LEEN (el dueño debe existir; con
        consultas no se borra ni se cambia la especie)."""
        self.__mascotas = mascota_dao
        self.__propietarios = propietario_dao
        self.__catalogo = catalogo
        self.__consultas = consulta_dao

    def buscar_mascota_por_id(self, id_mascota: int) -> Mascota | None:
        """La mascota con su historial de consultas, o None."""
        mascota = self._buscar_o_none(
            self.__mascotas.obtener_por_id_estricto, id_mascota
        )
        if mascota is not None:
            for consulta in self.__consultas.listar_por_mascota(id_mascota):
                mascota.agregar_consulta(consulta)
        return mascota

    def registrar_mascota(
        self,
        nombre: str,
        fecha_nacimiento: date,
        id_especie: int,
        id_propietario: int,
    ) -> Mascota:
        """Registra una mascota de un dueño (sin repetir nombre + especie)."""
        # 1. El dueño y la especie deben existir
        propietario = self._buscar_o_none(
            self.__propietarios.obtener_por_id_estricto, id_propietario
        )
        if propietario is None:
            raise ElementoNoEncontradoError(
                f"No se puede registrar la mascota. "
                f"El propietario ID {id_propietario} no existe."
            )

        especie = self.__catalogo.obtener_especie(id_especie)

        # 2. El modelo limpia y valida nombre y fecha (sin crear nada)
        nombre, fecha_nacimiento, especie = self._validar_datos(
            Mascota.validar_datos, nombre, fecha_nacimiento, especie
        )

        # 3. Mismo dueño + nombre + especie = duplicado (exacto: el modelo ya
        #    normalizó el nombre)
        if self.__mascotas.existe_igual(id_propietario, nombre, id_especie):
            raise ElementoDuplicadoError(
                f"{propietario.nombre_completo} ya tiene una mascota "
                f"'{nombre}' de especie {especie.nombre_especie}."
            )

        # 4. Guardar con su dueño: el DAO la devuelve armada con su ID
        return self.__mascotas.insertar(
            id_propietario, nombre, fecha_nacimiento, especie
        )

    def listar_mascotas(self) -> list[Mascota]:
        """Todas, con sus consultas (2 lecturas fijas, sin N+1)."""
        consultas_de = self.__consultas.agrupar_por_mascota()
        mascotas = self.__mascotas.listar_todas()
        for mascota in mascotas:
            for consulta in consultas_de.get(mascota.id_mascota, []):
                mascota.agregar_consulta(consulta)
        return mascotas

    def actualizar_mascota(
        self,
        id_mascota: int,
        nombre: str,
        fecha_nacimiento: date,
        id_especie: int,
    ) -> Mascota:
        """Edita nombre, fecha y especie (la especie solo si NO tiene
        consultas)."""
        mascota = self.buscar_mascota_por_id(id_mascota)  # con sus consultas
        if mascota is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota)
            )
        nueva_especie = self.__catalogo.obtener_especie(id_especie)
        nombre_anterior = mascota.nombre
        especie_anterior = mascota.especie

        cambia_especie = nueva_especie.id_especie != especie_anterior.id_especie
        if cambia_especie and mascota.consultas:
            raise OperacionInvalidaError(
                f"No se puede cambiar la especie de {mascota.nombre}: ya tiene "
                f"{len(mascota.consultas)} consulta(s) en su historial."
            )
        try:
            mascota.nombre = nombre
            mascota.fecha_nacimiento = fecha_nacimiento
            mascota.especie = nueva_especie
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # Duplicado solo si cambió nombre o especie (si no, la que "existe" es
        # ella misma)
        cambio_clave = cambia_especie or mascota.nombre != nombre_anterior
        id_dueno = self.__mascotas.obtener_id_propietario(id_mascota)
        if cambio_clave and self.__mascotas.existe_igual(
            id_dueno, mascota.nombre, id_especie
        ):
            raise ElementoDuplicadoError(
                f"El dueño ya tiene una mascota '{mascota.nombre}' de especie "
                f"{nueva_especie.nombre_especie}."
            )
        self.__mascotas.actualizar(mascota)
        return mascota

    def eliminar_mascota(self, id_mascota: int) -> Mascota:
        """Elimina una mascota SIN consultas; devuelve la borrada (para el aviso)."""
        mascota = self.buscar_mascota_por_id(id_mascota)
        if mascota is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota)
            )
        if mascota.consultas:
            raise OperacionInvalidaError(
                NO_SE_PUEDE_ELIMINAR.format(
                    nombre=mascota.nombre,
                    detalle=f"{len(mascota.consultas)} consulta(s) en su "
                    "historial clínico",
                )
            )
        self.__mascotas.eliminar(id_mascota)  # la FK es la segunda barrera
        return mascota
