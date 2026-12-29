"""MascotaService: mascotas de los propietarios."""

from datetime import date

from dao import ConsultaDAO, MascotaDAO, PropietarioDAO
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    OperacionInvalidaError,
)
from models import Mascota
from services.ayudantes import buscar_o_none, obtener
from services.catalogo_service import CatalogoService
from utils.mensajes import NO_EXISTE_CON_ID, NO_SE_PUEDE_ELIMINAR


class MascotaService:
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
        return buscar_o_none(self._obtener_mascota, id_mascota)

    def registrar_mascota(
        self,
        nombre: str,
        fecha_nacimiento: date,
        id_raza: int,
        id_propietario: int,
    ) -> Mascota:
        """Registra una mascota de un dueño (sin repetir nombre + especie). La
        especie es la de la raza."""
        # 1. El dueño y la raza deben existir
        propietario = obtener(
            self.__propietarios.obtener_por_id_estricto,
            id_propietario,
            "No se puede registrar la mascota. "
            f"El propietario ID {id_propietario} no existe.",
        )

        raza = self.__catalogo.obtener_raza(id_raza)

        # 2. El modelo limpia y valida nombre y fecha (sin crear nada)
        nombre, fecha_nacimiento, raza = Mascota.validar_datos(
            nombre, fecha_nacimiento, raza
        )

        # 3. Mismo dueño + nombre + especie = duplicado (exacto: el modelo ya
        #    normalizó el nombre)
        especie = raza.especie
        if self.__mascotas.existe_igual(id_propietario, nombre, especie.id_especie):
            raise ElementoDuplicadoError(
                f"{propietario.nombre_completo} ya tiene una mascota "
                f"'{nombre}' de especie {especie.nombre_especie}."
            )

        # 4. Guardar con su dueño: el DAO la devuelve armada con su ID
        return self.__mascotas.insertar(id_propietario, nombre, fecha_nacimiento, raza)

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
        id_raza: int,
    ) -> Mascota:
        """Edita nombre, fecha y raza. Una raza de OTRA especie, solo si NO
        tiene consultas."""
        mascota = self._obtener_mascota(id_mascota)
        nueva_raza = self.__catalogo.obtener_raza(id_raza)
        nueva_especie = nueva_raza.especie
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
            mascota.raza = nueva_raza
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # Duplicado solo si cambió nombre o especie (si no, la que "existe" es
        # ella misma)
        cambio_clave = cambia_especie or mascota.nombre != nombre_anterior
        id_dueno = self.__mascotas.obtener_id_propietario(id_mascota)
        if cambio_clave and self.__mascotas.existe_igual(
            id_dueno, mascota.nombre, nueva_especie.id_especie
        ):
            raise ElementoDuplicadoError(
                f"El dueño ya tiene una mascota '{mascota.nombre}' de especie "
                f"{nueva_especie.nombre_especie}."
            )
        self.__mascotas.actualizar(mascota)
        return mascota

    def eliminar_mascota(self, id_mascota: int) -> Mascota:
        """Elimina una mascota SIN consultas; devuelve la borrada (para el aviso)."""
        mascota = self._obtener_mascota(id_mascota)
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

    # ---------- Internos ----------

    def _obtener_mascota(self, id_mascota: int) -> Mascota:
        """La mascota con sus consultas, o ElementoNoEncontradoError."""
        mascota = obtener(
            self.__mascotas.obtener_por_id_estricto,
            id_mascota,
            NO_EXISTE_CON_ID.format(elemento="La mascota", id=id_mascota),
        )
        for consulta in self.__consultas.listar_por_mascota(id_mascota):
            mascota.agregar_consulta(consulta)
        return mascota
