"""CatalogoService: catálogos fijos de especies, razas y especialidades."""

from dao import EspecialidadDAO, EspecieDAO, RazaDAO
from exceptions import DatosInvalidosError
from models import Especialidad, Especie, Raza
from services.ayudantes import buscar_o_none, obtener


class CatalogoService:
    """Especies, razas y especialidades (ID fijo; agregar una = una línea). Lo usan
    VeterinarioService y MascotaService; de las especies solo se edita la edad
    geriátrica."""

    def __init__(
        self,
        especie_dao: EspecieDAO,
        especialidad_dao: EspecialidadDAO,
        raza_dao: RazaDAO,
    ) -> None:
        """Recibe sus 3 DAO (inyectados) y carga los catálogos si faltan."""
        self.__especies = especie_dao
        self.__especialidades = especialidad_dao
        self.__razas = raza_dao
        self.__especies.cargar_catalogo(self.crear_catalogo_especies())
        self.__especialidades.cargar_catalogo(self.crear_catalogo_especialidades())
        # Después de las especies: cada raza apunta a la suya
        self.__razas.cargar_catalogo(self.crear_catalogo_razas())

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

    @staticmethod
    def crear_catalogo_razas() -> list[Raza]:
        """Razas comunes de perro y gato, más una "NO ESPECIFICADA" por especie.

        IDs: la NO ESPECIFICADA usa el de su especie; perros desde 101 y gatos
        desde 201 (una raza nueva sigue la cuenta de su grupo).
        """
        especies = {
            e.nombre_especie: e for e in CatalogoService.crear_catalogo_especies()
        }
        razas = [
            Raza(e.id_especie, Raza.NO_ESPECIFICADA, e, False)
            for e in especies.values()
        ]
        datos = [
            # (id, nombre, especie, es_braquicefala)
            (101, "MESTIZO", "PERRO", False),
            (102, "BULLDOG FRANCES", "PERRO", True),
            (103, "BULLDOG INGLES", "PERRO", True),
            (104, "PUG", "PERRO", True),
            (105, "BOXER", "PERRO", True),
            (106, "BOSTON TERRIER", "PERRO", True),
            (107, "PEKINES", "PERRO", True),
            (108, "SHIH TZU", "PERRO", True),
            (109, "LABRADOR", "PERRO", False),
            (110, "GOLDEN RETRIEVER", "PERRO", False),
            (111, "PASTOR ALEMAN", "PERRO", False),
            (112, "POODLE", "PERRO", False),
            (113, "CHIHUAHUA", "PERRO", False),
            (114, "YORKSHIRE", "PERRO", False),
            (115, "DACHSHUND", "PERRO", False),
            (116, "COCKER SPANIEL", "PERRO", False),
            (117, "BEAGLE", "PERRO", False),
            (118, "SCHNAUZER", "PERRO", False),
            (119, "BORDER COLLIE", "PERRO", False),
            (120, "HUSKY SIBERIANO", "PERRO", False),
            (121, "ROTTWEILER", "PERRO", False),
            (122, "PITBULL", "PERRO", False),
            (123, "TERRIER CHILENO", "PERRO", False),
            (201, "MESTIZO", "GATO", False),
            (202, "PERSA", "GATO", True),
            (203, "HIMALAYO", "GATO", True),
            (204, "EXOTICO DE PELO CORTO", "GATO", True),
            (205, "SIAMES", "GATO", False),
            (206, "MAINE COON", "GATO", False),
            (207, "ANGORA", "GATO", False),
            (208, "RAGDOLL", "GATO", False),
            (209, "BENGALI", "GATO", False),
            (210, "SPHYNX", "GATO", False),
        ]
        razas.extend(
            Raza(id_r, nombre, especies[especie], braquicefala)
            for id_r, nombre, especie, braquicefala in datos
        )
        return razas

    def listar_especies(self) -> list[Especie]:
        """Todo el catálogo de especies."""
        return self.__especies.listar_todas()

    def buscar_especie_por_id(self, id_especie: int) -> Especie | None:
        """La especie, o None."""
        return buscar_o_none(self.__especies.obtener_por_id_estricto, id_especie)

    def obtener_especie(self, id_especie: int) -> Especie:
        """La especie, o ElementoNoEncontradoError."""
        return obtener(
            self.__especies.obtener_por_id_estricto,
            id_especie,
            f"La especie ID {id_especie} no existe en el catálogo.",
        )

    def listar_razas_de(self, id_especie: int) -> list[Raza]:
        """Las razas de esa especie (la NO ESPECIFICADA va primero)."""
        return self.__razas.listar_por_especie(id_especie)

    def obtener_raza(self, id_raza: int) -> Raza:
        """La raza, o ElementoNoEncontradoError."""
        return obtener(
            self.__razas.obtener_por_id_estricto,
            id_raza,
            f"La raza ID {id_raza} no existe en el catálogo.",
        )

    def obtener_raza_no_especificada(self, id_especie: int) -> Raza:
        """La NO ESPECIFICADA de esa especie (tiene su mismo ID), o
        ElementoNoEncontradoError si la especie no existe."""
        return self.obtener_raza(self.obtener_especie(id_especie).id_especie)

    def listar_especialidades(self) -> list[Especialidad]:
        """Todo el catálogo de especialidades."""
        return self.__especialidades.listar_todas()

    def buscar_especialidad_por_id(self, id_especialidad: int) -> Especialidad | None:
        """La especialidad, o None."""
        return buscar_o_none(
            self.__especialidades.obtener_por_id_estricto, id_especialidad
        )

    def obtener_especialidad(self, id_especialidad: int) -> Especialidad:
        """La especialidad, o ElementoNoEncontradoError."""
        return obtener(
            self.__especialidades.obtener_por_id_estricto,
            id_especialidad,
            f"La especialidad ID {id_especialidad} no existe en el catálogo.",
        )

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
