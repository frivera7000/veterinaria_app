"""CatalogoService: catálogos fijos de especies y especialidades."""

from dao import EspecialidadDAO, EspecieDAO
from exceptions import DatosInvalidosError, ElementoNoEncontradoError
from models import Especialidad, Especie
from services.base_service import BaseService


class CatalogoService(BaseService):
    """Especies y especialidades (ID fijo; agregar una = una línea). Lo usan
    VeterinarioService y MascotaService; de las especies solo se edita la edad
    geriátrica."""

    def __init__(
        self, especie_dao: EspecieDAO, especialidad_dao: EspecialidadDAO
    ) -> None:
        """Recibe sus 2 DAO (inyectados) y carga los catálogos si faltan."""
        self.__especies = especie_dao
        self.__especialidades = especialidad_dao
        self.__especies.cargar_catalogo(self.crear_catalogo_especies())
        self.__especialidades.cargar_catalogo(self.crear_catalogo_especialidades())

    @staticmethod
    def crear_catalogo_especies() -> list[Especie]:
        """Catálogo de especies de compañía comunes en Chile."""
        datos = [
            # (id, nombre, es_exotica, edad_geriatrica)
            (1, "PERRO", False, 7),
            (2, "GATO", False, 10),
            (3, "CONEJO", True, 5),
            (4, "HAMSTER", True, 2),
            (5, "COBAYO", True, 4),
            (6, "CHINCHILLA", True, 8),
            (7, "JERBO", True, 2),
            (8, "HURON", True, 4),
            (9, "PERIQUITO AUSTRALIANO", True, 6),
            (10, "CANARIO", True, 7),
            (11, "NINFA (CACATUA NINFA)", True, 10),
        ]
        return [
            Especie(id_e, nombre, exotica, edad)
            for id_e, nombre, exotica, edad in datos
        ]

    @staticmethod
    def crear_catalogo_especialidades() -> list[Especialidad]:
        """Catálogo de especialidades (solo EXOTICOS habilita para exóticas)."""
        datos = [
            # (id, nombre, es_quirurgica, atiende_exoticos)
            (1, "MEDICINA GENERAL", False, False),
            (2, "CIRUGIA", True, False),
            (3, "MEDICINA DE ANIMALES EXOTICOS", False, True),
            (4, "DERMATOLOGIA", False, False),
            (5, "CARDIOLOGIA", False, False),
            (6, "ODONTOLOGIA", True, False),
        ]
        return [
            Especialidad(id_e, nombre, quirurgica, exoticos)
            for id_e, nombre, quirurgica, exoticos in datos
        ]

    def listar_especies(self) -> list[Especie]:
        """Todo el catálogo de especies."""
        return self.__especies.listar_todas()

    def buscar_especie_por_id(self, id_especie: int) -> Especie | None:
        """La especie, o None."""
        return self._buscar_o_none(self.__especies.obtener_por_id_estricto, id_especie)

    def obtener_especie(self, id_especie: int) -> Especie:
        """La especie, o ElementoNoEncontradoError."""
        especie = self.buscar_especie_por_id(id_especie)
        if especie is None:
            raise ElementoNoEncontradoError(
                f"La especie ID {id_especie} no existe en el catálogo."
            )
        return especie

    def listar_especialidades(self) -> list[Especialidad]:
        """Todo el catálogo de especialidades."""
        return self.__especialidades.listar_todas()

    def buscar_especialidad_por_id(self, id_especialidad: int) -> Especialidad | None:
        """La especialidad, o None."""
        return self._buscar_o_none(
            self.__especialidades.obtener_por_id_estricto, id_especialidad
        )

    def obtener_especialidad(self, id_especialidad: int) -> Especialidad:
        """La especialidad, o ElementoNoEncontradoError."""
        especialidad = self.buscar_especialidad_por_id(id_especialidad)
        if especialidad is None:
            raise ElementoNoEncontradoError(
                f"La especialidad ID {id_especialidad} no existe en el catálogo."
            )
        return especialidad

    def actualizar_edad_geriatrica_especie(
        self, id_especie: int, nueva_edad: int
    ) -> Especie:
        """Cambia la edad geriátrica: lo único editable del catálogo ("exótica"
        no: saltaría la regla de exóticos ya aplicada)."""
        especie = self.obtener_especie(id_especie)
        try:
            especie.edad_geriatrica = nueva_edad  # el setter exige entero > 0
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        self.__especies.actualizar(especie)
        return especie
