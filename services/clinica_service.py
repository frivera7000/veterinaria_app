"""ClinicaService: todas las reglas de negocio de la clínica."""

import re
from dataclasses import dataclass
from datetime import date
from difflib import get_close_matches
from typing import Callable, List, Optional, Tuple, TypeVar
from dao import (
    ConsultaDAO,
    EspecialidadDAO,
    EspecieDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    VeterinarioDAO,
)
from models import (
    Persona,
    Propietario,
    Veterinario,
    Especialidad,
    Especie,
    Mascota,
    EstadoConsulta,
    Medicamento,
    RecetaMedica,
    DetalleConsulta,
    Consulta,
    Feriado,
)
from models.comunas import comunas_parecidas
from models.validaciones import (
    STOCK_MAXIMO,
    validar_comuna,
    validar_entero_positivo,
    validar_nombre_en_mayusculas,
    validar_rut,
)
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    StockInsuficienteError,
    OperacionInvalidaError,
    ServicioExternoError,
)
from services.feriado_service import FeriadoService

# "Cualquier tipo": _buscar_o_none(dao.obtener_por_id_estricto, 1) -> Medicamento
T = TypeVar("T")

# "¿Quiso decir...?" (0 a 1): PARASETAMOL -> PARACETAMOL 0.91 sí; AMOXICILINA
# -> MELOXICAM 0.6 no. Otra dosis también se parece: solo se pregunta
SIMILITUD_MINIMA = 0.8
# Unidades pegadas a un número ("500MG"); otra se avisa, no se rechaza
UNIDADES_CONOCIDAS = frozenset({"MG", "MCG", "G", "KG", "ML", "L", "UI"})


@dataclass(frozen=True)
class ConsultasEnFeriado:
    """Resultado de revisar la agenda contra los feriados (API 3).

    @dataclass escribe el __init__; frozen=True lo deja inmutable."""

    # (consulta, feriado) ordenadas por fecha: recepción debe confirmarlas
    en_feriado: Tuple[Tuple[Consulta, Feriado], ...]
    # No se pudo saber si son feriado (sin internet o año que la API no conoce)
    sin_verificar: Tuple[Consulta, ...]


class ClinicaService:
    """Reglas de negocio: coordina modelos y DAO. No guarda listas (la BD es
    la única fuente de verdad). Cada operación: LEER con el DAO -> REGLAS en
    memoria -> GUARDAR con el DAO; si una regla falla, no se guarda nada."""

    def __init__(
        self,
        propietario_dao: PropietarioDAO,
        veterinario_dao: VeterinarioDAO,
        especie_dao: EspecieDAO,
        especialidad_dao: EspecialidadDAO,
        mascota_dao: MascotaDAO,
        medicamento_dao: MedicamentoDAO,
        consulta_dao: ConsultaDAO,
        feriado_service: FeriadoService,
    ) -> None:
        """Recibe los 7 DAO y el servicio de feriados (inyectados) y carga los
        catálogos si faltan."""
        self.__propietarios = propietario_dao
        self.__veterinarios = veterinario_dao
        self.__especies = especie_dao
        self.__especialidades = especialidad_dao
        self.__mascotas = mascota_dao
        self.__medicamentos = medicamento_dao
        self.__consultas = consulta_dao
        # Para la regla de agendar en feriado (API 3)
        self.__feriados = feriado_service

        self.__especies.cargar_catalogo(self.crear_catalogo_especies())
        self.__especialidades.cargar_catalogo(self.crear_catalogo_especialidades())

    # ==========================================
    # AYUDANTES
    # ==========================================

    @staticmethod
    def _construir_entidad(clase, **datos):
        """Crea un objeto del dominio; ValueError del modelo -> DatosInvalidosError."""
        try:
            return clase(**datos)
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

    @staticmethod
    def _buscar_o_none(obtener: Callable[[int], T], id_buscado: object) -> Optional[T]:
        """Lo busca con el DAO; si no existe (o el ID no es int) devuelve None."""
        if not isinstance(id_buscado, int) or isinstance(id_buscado, bool):
            return None
        try:
            return obtener(id_buscado)
        except ElementoNoEncontradoError:
            return None

    # ==========================================
    # GESTIÓN DE PROPIETARIOS
    # ==========================================

    def _armar_propietarios(self, propietarios: List[Propietario]) -> List[Propietario]:
        """Une propietarios -> mascotas -> consultas con 2 lecturas agrupadas
        (dueño por dueño sería el problema N+1)."""
        if not propietarios:
            return propietarios
        mascotas_de = self.__mascotas.agrupar_por_propietario()
        consultas_de = self.__consultas.agrupar_por_mascota()
        for propietario in propietarios:
            for mascota in mascotas_de.get(propietario.id_propietario or 0, []):
                for consulta in consultas_de.get(mascota.id_mascota or 0, []):
                    mascota.agregar_consulta(consulta)
                propietario.asociar_mascota(mascota)
        return propietarios

    def _armar_propietario(
        self, propietario: Optional[Propietario]
    ) -> Optional[Propietario]:
        """Arma un solo propietario (None sigue siendo None)."""
        if propietario is None:
            return None
        return self._armar_propietarios([propietario])[0]

    def buscar_propietario_por_id(self, id_propietario: int) -> Optional[Propietario]:
        """El propietario con sus mascotas, o None."""
        propietario = self._buscar_o_none(
            self.__propietarios.obtener_por_id_estricto, id_propietario
        )
        return self._armar_propietario(propietario)

    def buscar_propietario_por_rut(self, rut: str) -> Optional[Propietario]:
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
        email: Optional[str] = None,
    ) -> Propietario:
        """Registra un propietario nuevo (RUT único) y lo devuelve con su ID.
        email None = sin email."""
        # 1. Crear SIN guardar: el modelo valida todo, normaliza el RUT y deja
        #    la comuna con su nombre oficial
        nuevo_propietario = self._construir_entidad(
            Propietario,
            rut=rut,
            nombre=nombre,
            apellido=apellido,
            telefono=telefono,
            comuna=comuna,
            email=email,
        )

        # 2. Duplicado, con el RUT ya normalizado (2a barrera: UNIQUE de la BD)
        if self.__propietarios.existe_rut(nuevo_propietario.rut):
            raise ElementoDuplicadoError(
                f"Ya existe un propietario con el RUT {nuevo_propietario.rut}."
            )

        # 3. Guardar al final: la BD le da su ID
        self.__propietarios.insertar(nuevo_propietario)
        return nuevo_propietario

    def actualizar_propietario(
        self,
        id_propietario: int,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        comuna: str,
        email: Optional[str] = None,
    ) -> Propietario:
        """Edita todos sus datos, incluido el RUT (las mascotas siguen unidas
        por el ID). email None = queda sin email."""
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
                f"No se puede eliminar a {propietario.nombre_completo}: tiene "
                f"{len(mascotas)} mascota(s) registrada(s) ({nombres})."
            )
        # Si otra ventana le registró una mascota recién, lo frena la FK
        self.__propietarios.eliminar(id_propietario)
        return propietario

    @staticmethod
    def _cambiar_datos_persona(
        persona: Persona, rut: str, nombre: str, apellido: str, telefono: str
    ) -> None:
        """Cambia los 4 datos de una persona (propietario o veterinario)."""
        try:
            persona.rut = rut
            persona.nombre = nombre
            persona.apellido = apellido
            persona.telefono = telefono
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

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
    def buscar_comunas_parecidas(comuna: str) -> List[str]:
        """Hasta 3 comunas parecidas ("Concepsion" -> ["Concepción", ...]).
        Solo para sugerir "¿quiso decir...?"."""
        if not isinstance(comuna, str):
            return []
        return comunas_parecidas(comuna)

    def listar_propietarios(self) -> List[Propietario]:
        """Todos, con sus mascotas y consultas."""
        return self._armar_propietarios(self.__propietarios.listar_todos())

    def _obtener_propietario(self, id_propietario: int) -> Propietario:
        """El propietario, o ElementoNoEncontradoError."""
        propietario = self._buscar_o_none(
            self.__propietarios.obtener_por_id_estricto, id_propietario
        )
        if propietario is None:
            raise ElementoNoEncontradoError(
                f"El propietario ID {id_propietario} no existe."
            )
        return propietario

    # ==========================================
    # GESTIÓN DE VETERINARIOS
    # ==========================================

    def buscar_veterinario_por_rut(self, rut: str) -> Optional[Veterinario]:
        """Busca por RUT en cualquier formato; o None."""
        try:
            rut_busqueda = validar_rut(rut)
        except ValueError:
            return None
        try:
            return self.__veterinarios.obtener_por_rut_estricto(rut_busqueda)
        except ElementoNoEncontradoError:
            return None

    def buscar_veterinario_por_id(self, id_veterinario: int) -> Optional[Veterinario]:
        """El veterinario, o None."""
        return self._buscar_o_none(
            self.__veterinarios.obtener_por_id_estricto, id_veterinario
        )

    def registrar_veterinario(
        self,
        rut: str,
        nombre: str,
        apellido: str,
        telefono: str,
        ids_especialidades: List[int],
    ) -> Veterinario:
        """Registra un veterinario con una o más especialidades del catálogo."""
        # 1. Las especialidades deben existir en el catálogo
        especialidades = self._obtener_especialidades(ids_especialidades)

        # 2. Crear SIN guardar: el modelo valida los datos
        nuevo_veterinario = self._construir_entidad(
            Veterinario,
            rut=rut,
            nombre=nombre,
            apellido=apellido,
            telefono=telefono,
            especialidades=especialidades,
        )

        # 3. Duplicados: RUT ya normalizado
        if self.__veterinarios.existe_rut(nuevo_veterinario.rut):
            raise ElementoDuplicadoError(
                f"Ya existe un veterinario con el RUT {nuevo_veterinario.rut}."
            )

        # 4. Guardar al final (veterinario y especialidades, juntos)
        self.__veterinarios.insertar(nuevo_veterinario)
        return nuevo_veterinario

    def listar_veterinarios(self) -> List[Veterinario]:
        """Todos, con especialidades y especies."""
        return self.__veterinarios.listar_todos()

    def actualizar_veterinario(
        self, id_veterinario: int, rut: str, nombre: str, apellido: str, telefono: str
    ) -> Veterinario:
        """Edita los datos personales, incluido el RUT."""
        veterinario = self._obtener_veterinario(id_veterinario)
        rut_anterior = veterinario.rut
        self._cambiar_datos_persona(veterinario, rut, nombre, apellido, telefono)
        if veterinario.rut != rut_anterior and self.__veterinarios.existe_rut(
            veterinario.rut
        ):
            raise ElementoDuplicadoError(
                f"Ya existe un veterinario con el RUT {veterinario.rut}."
            )
        self.__veterinarios.actualizar(veterinario)
        return veterinario

    def eliminar_veterinario(self, id_veterinario: int) -> Veterinario:
        """Elimina un veterinario SIN consultas (ni canceladas: el historial
        debe decir quién atendió)."""
        veterinario = self._obtener_veterinario(id_veterinario)
        # == compara por ID
        cantidad = sum(
            1
            for c in self.__consultas.listar_todas()
            if c.veterinario == veterinario
        )
        if cantidad:
            raise OperacionInvalidaError(
                f"No se puede eliminar a {veterinario.nombre_completo}: tiene "
                f"{cantidad} consulta(s) en el historial."
            )
        # Sus especialidades y especies se borran solas (ON DELETE CASCADE)
        self.__veterinarios.eliminar(id_veterinario)
        return veterinario

    def agregar_especialidad_a_veterinario(
        self, id_veterinario: int, id_especialidad: int
    ) -> Veterinario:
        """Le agrega una especialidad (sin repetir)."""
        veterinario = self._obtener_veterinario(id_veterinario)
        especialidad = self._obtener_especialidad(id_especialidad)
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
        especialidad = self._obtener_especialidad(id_especialidad)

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
        # Exóticos: alguna de las que le QUEDAN debe habilitarlo. "!=" y no
        # "is not": son copias de lecturas distintas (igualdad por ID)
        quedan_exoticos = any(
            e.atiende_exoticos
            for e in veterinario.especialidades
            if e != especialidad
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

    def _obtener_veterinario(self, id_veterinario: int) -> Veterinario:
        """El veterinario, o ElementoNoEncontradoError."""
        veterinario = self.buscar_veterinario_por_id(id_veterinario)
        if veterinario is None:
            raise ElementoNoEncontradoError(
                f"El veterinario ID {id_veterinario} no existe."
            )
        return veterinario

    def _obtener_especialidad(self, id_especialidad: int) -> Especialidad:
        """La especialidad, o ElementoNoEncontradoError."""
        especialidad = self.buscar_especialidad_por_id(id_especialidad)
        if especialidad is None:
            raise ElementoNoEncontradoError(
                f"La especialidad ID {id_especialidad} no existe en el catálogo."
            )
        return especialidad

    def _obtener_especialidades(self, ids: object) -> List[Especialidad]:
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
        return [self._obtener_especialidad(id_e) for id_e in ids]

    # ==========================================
    # CATÁLOGOS: ESPECIES Y ESPECIALIDADES (ID fijo; agregar uno = una línea)
    # ==========================================

    @staticmethod
    def crear_catalogo_especies() -> List[Especie]:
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
            Especie(nombre, exotica, edad, id_especie=id_e)
            for id_e, nombre, exotica, edad in datos
        ]

    @staticmethod
    def crear_catalogo_especialidades() -> List[Especialidad]:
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
            Especialidad(nombre, quirurgica, exoticos, id_especialidad=id_e)
            for id_e, nombre, quirurgica, exoticos in datos
        ]

    def listar_especies(self) -> List[Especie]:
        """Todo el catálogo de especies."""
        return self.__especies.listar_todas()

    def buscar_especie_por_id(self, id_especie: int) -> Optional[Especie]:
        """La especie, o None."""
        return self._buscar_o_none(self.__especies.obtener_por_id_estricto, id_especie)

    def listar_especialidades(self) -> List[Especialidad]:
        """Todo el catálogo de especialidades."""
        return self.__especialidades.listar_todas()

    def actualizar_edad_geriatrica_especie(
        self, id_especie: int, nueva_edad: int
    ) -> Especie:
        """Cambia la edad geriátrica: lo único editable del catálogo ("exótica"
        no: saltaría la regla de exóticos ya aplicada)."""
        especie = self._obtener_especie(id_especie)
        try:
            especie.edad_geriatrica = nueva_edad  # el setter exige entero > 0
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        self.__especies.actualizar(especie)
        return especie

    def _obtener_especie(self, id_especie: int) -> Especie:
        """La especie, o ElementoNoEncontradoError."""
        especie = self.buscar_especie_por_id(id_especie)
        if especie is None:
            raise ElementoNoEncontradoError(
                f"La especie ID {id_especie} no existe en el catálogo."
            )
        return especie

    def buscar_especialidad_por_id(
        self, id_especialidad: int
    ) -> Optional[Especialidad]:
        """La especialidad, o None."""
        return self._buscar_o_none(
            self.__especialidades.obtener_por_id_estricto, id_especialidad
        )

    def asignar_especie_a_veterinario(
        self, id_veterinario: int, id_especie: int
    ) -> Veterinario:
        """Le asigna una especie; una exótica solo si ALGUNA especialidad suya
        atiende exóticos."""
        veterinario = self._obtener_veterinario(id_veterinario)
        especie = self._obtener_especie(id_especie)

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

    # ==========================================
    # GESTIÓN DE MASCOTAS
    # ==========================================

    def buscar_mascota_por_id(self, id_mascota: int) -> Optional[Mascota]:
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

        especie = self._obtener_especie(id_especie)

        # 2. Crear SIN guardar: el modelo valida nombre y fecha
        nueva_mascota = self._construir_entidad(
            Mascota,
            nombre=nombre,
            fecha_nacimiento=fecha_nacimiento,
            especie=especie,
        )

        # 3. Mismo dueño + nombre + especie = duplicado (exacto: el modelo ya
        #    normalizó el nombre)
        if self.__mascotas.existe_igual(
            id_propietario, nueva_mascota.nombre, id_especie
        ):
            raise ElementoDuplicadoError(
                f"{propietario.nombre_completo} ya tiene una mascota "
                f"'{nueva_mascota.nombre}' de especie {especie.nombre_especie}."
            )

        # 4. Guardar con su dueño
        self.__mascotas.insertar(nueva_mascota, id_propietario)
        return nueva_mascota

    def listar_mascotas(self) -> List[Mascota]:
        """Todas, con sus consultas (2 lecturas fijas, sin N+1)."""
        consultas_de = self.__consultas.agrupar_por_mascota()
        mascotas = self.__mascotas.listar_todas()
        for mascota in mascotas:
            for consulta in consultas_de.get(mascota.id_mascota or 0, []):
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
            raise ElementoNoEncontradoError(f"La mascota ID {id_mascota} no existe.")
        nueva_especie = self._obtener_especie(id_especie)
        nombre_anterior = mascota.nombre
        especie_anterior = mascota.especie

        if nueva_especie != especie_anterior and mascota.consultas:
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
        cambio_clave = (mascota.nombre, nueva_especie) != (
            nombre_anterior,
            especie_anterior,
        )
        id_dueno = self._id_dueno_de(id_mascota)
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
            raise ElementoNoEncontradoError(f"La mascota ID {id_mascota} no existe.")
        if mascota.consultas:
            raise OperacionInvalidaError(
                f"No se puede eliminar a {mascota.nombre}: tiene "
                f"{len(mascota.consultas)} consulta(s) en su historial clínico."
            )
        self.__mascotas.eliminar(id_mascota)  # la FK es la segunda barrera
        return mascota

    def _id_dueno_de(self, id_mascota: int) -> int:
        """ID del dueño de la mascota (ella no lo conoce: se busca en la BD)."""
        for id_dueno, mascotas in self.__mascotas.agrupar_por_propietario().items():
            if any(m.id_mascota == id_mascota for m in mascotas):
                return id_dueno
        raise ElementoNoEncontradoError(f"La mascota ID {id_mascota} no existe.")

    def _obtener_mascota(self, id_mascota: int) -> Mascota:
        """La mascota (sin consultas), o ElementoNoEncontradoError."""
        mascota = self._buscar_o_none(
            self.__mascotas.obtener_por_id_estricto, id_mascota
        )
        if mascota is None:
            raise ElementoNoEncontradoError(f"La mascota ID {id_mascota} no existe.")
        return mascota

    # ==========================================
    # GESTIÓN DE MEDICAMENTOS / FARMACIA
    # ==========================================

    def buscar_medicamento_por_id(self, id_medicamento: int) -> Optional[Medicamento]:
        """El medicamento, o None."""
        return self._buscar_o_none(
            self.__medicamentos.obtener_por_id_estricto, id_medicamento
        )

    def buscar_medicamento_por_nombre(self, nombre: str) -> Optional[Medicamento]:
        """Busca sin contar mayúsculas ni espacios ("500mg" = "500 MG"); o None."""
        if not isinstance(nombre, str):
            return None
        clave_buscada = self._clave_medicamento(nombre)
        for m in self.__medicamentos.listar_todos():
            if self._clave_medicamento(m.nombre_comercial) == clave_buscada:
                return m
        return None

    # ---------- Ayudas para escribir bien el nombre (antes de registrar) ----------

    def revisar_nombre_medicamento(self, nombre: str) -> str:
        """Revisa el nombre apenas se escribe (formato y duplicado) y lo
        devuelve como quedaría guardado."""
        try:
            limpio = validar_nombre_en_mayusculas(nombre, "nombre comercial")
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        existente = self.buscar_medicamento_por_nombre(limpio)
        if existente is not None:
            raise ElementoDuplicadoError(
                f"Ya existe un medicamento llamado '{existente.nombre_comercial}'."
            )
        return limpio

    def buscar_medicamentos_parecidos(self, nombre: str) -> List[Medicamento]:
        """Medicamentos con nombre PARECIDO (difflib): "PARASETAMOL" ->
        [PARACETAMOL]. Solo para preguntar "¿quiso decir...?"."""
        if not isinstance(nombre, str):
            return []
        buscado = self._clave_medicamento(nombre)
        por_clave = {
            self._clave_medicamento(m.nombre_comercial): m
            for m in self.__medicamentos.listar_todos()
        }
        por_clave.pop(buscado, None)  # el MISMO nombre es duplicado, no parecido
        claves = get_close_matches(
            buscado, list(por_clave), n=3, cutoff=SIMILITUD_MINIMA
        )
        return [por_clave[clave] for clave in claves]

    @staticmethod
    def unidades_desconocidas(nombre: str) -> List[str]:
        """Unidades desconocidas pegadas a un número: "500M" -> ["500M"] (solo
        un aviso)."""
        if not isinstance(nombre, str):
            return []
        # \d+ = dígitos; [A-Z]+ = letras pegadas
        encontradas = re.findall(r"\d+[A-Z]+", nombre.upper())
        return [
            texto
            for texto in encontradas
            if re.sub(r"^\d+", "", texto) not in UNIDADES_CONOCIDAS
        ]

    @staticmethod
    def _clave_medicamento(nombre: str) -> str:
        """Para COMPARAR: "Amoxicilina 500 mg" -> "AMOXICILINA500MG"."""
        return "".join(nombre.split()).upper()

    def _obtener_medicamento(self, id_medicamento: int) -> Medicamento:
        """El medicamento, o ElementoNoEncontradoError."""
        medicamento = self.buscar_medicamento_por_id(id_medicamento)
        if medicamento is None:
            raise ElementoNoEncontradoError(
                f"El medicamento con ID {id_medicamento} no existe."
            )
        return medicamento

    def registrar_medicamento(
        self, nombre_comercial: str, precio: int, stock: int
    ) -> Medicamento:
        """Registra un medicamento nuevo (nombre único sin contar espacios)."""
        # 1. Crear SIN guardar: el modelo valida nombre, precio y stock
        nuevo_medicamento = self._construir_entidad(
            Medicamento,
            nombre_comercial=nombre_comercial,
            precio=precio,
            stock=stock,
        )

        # 2. Duplicado, con el nombre ya limpio
        nombre_limpio = nuevo_medicamento.nombre_comercial
        existente = self.buscar_medicamento_por_nombre(nombre_limpio)
        if existente is not None:
            raise ElementoDuplicadoError(
                f"Ya existe un medicamento llamado '{existente.nombre_comercial}'."
            )

        # 3. Guardar al final: la BD le da su ID
        self.__medicamentos.insertar(nuevo_medicamento)
        return nuevo_medicamento

    def actualizar_precio_medicamento(
        self, id_medicamento: int, nuevo_precio: int
    ) -> Medicamento:
        """Cambia el precio (no afecta consultas ya cobradas)."""
        medicamento = self._obtener_medicamento(id_medicamento)

        try:
            medicamento.precio = nuevo_precio
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # Solo el precio (no el stock que el objeto leyó antes)
        self.__medicamentos.actualizar_precio(id_medicamento, medicamento.precio)
        return medicamento

    def reponer_stock_medicamento(
        self, id_medicamento: int, cantidad: int
    ) -> Medicamento:
        """Suma unidades al stock (sin pasar el máximo)."""
        # 1. Entero mayor a 0 y hasta el tope
        try:
            validar_entero_positivo(cantidad, "cantidad a reponer", STOCK_MAXIMO)
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # 2. Tiene que existir
        medicamento = self._obtener_medicamento(id_medicamento)

        # 3. El stock que QUEDARÍA tampoco pasa el tope (el DAO lo repite en
        #    el SQL por si otra ventana repuso)
        if medicamento.stock + cantidad > STOCK_MAXIMO:
            raise OperacionInvalidaError(
                f"No se puede reponer {cantidad}: el stock de "
                f"{medicamento.nombre_comercial} quedaría en "
                f"{medicamento.stock + cantidad} y el máximo es {STOCK_MAXIMO}."
            )

        # 4. Suma la BD y se devuelve lo guardado (el stock solo BAJA al
        #    completar una consulta)
        self.__medicamentos.reponer_stock(id_medicamento, cantidad)
        return self.__medicamentos.obtener_por_id_estricto(id_medicamento)

    def corregir_nombre_medicamento(
        self, id_medicamento: int, nuevo_nombre: str
    ) -> Medicamento:
        """Corrige un nombre mal escrito, solo si NO está en ninguna receta (el
        historial diría que se entregó otra cosa)."""
        medicamento = self._obtener_medicamento(id_medicamento)
        cantidad = self._contar_recetas_con(medicamento)
        if cantidad:
            raise OperacionInvalidaError(
                f"No se puede corregir {medicamento.nombre_comercial}: ya está en "
                f"{cantidad} receta(s) y su historial no se puede cambiar."
            )
        clave_anterior = self._clave_medicamento(medicamento.nombre_comercial)
        try:
            medicamento.nombre_comercial = nuevo_nombre  # mismas reglas
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        # Duplicado solo con OTRO medicamento (corregir espacios no cuenta)
        if self._clave_medicamento(medicamento.nombre_comercial) != clave_anterior:
            existente = self.buscar_medicamento_por_nombre(medicamento.nombre_comercial)
            if existente is not None:
                raise ElementoDuplicadoError(
                    "Ya existe un medicamento llamado "
                    f"'{existente.nombre_comercial}'."
                )
        # Solo el nombre (no pisa el stock); el UNIQUE frena a otra ventana
        self.__medicamentos.actualizar_nombre(
            id_medicamento, medicamento.nombre_comercial
        )
        return medicamento

    def _contar_recetas_con(self, medicamento: Medicamento) -> int:
        """Cuántas líneas de receta usan ese medicamento (cobradas o no)."""
        return sum(
            1
            for c in self.__consultas.listar_todas()
            if c.detalle is not None
            for r in c.detalle.recetas
            if r.medicamento == medicamento
        )

    def eliminar_medicamento(self, id_medicamento: int) -> Medicamento:
        """Elimina un medicamento que no esté en NINGUNA receta."""
        medicamento = self._obtener_medicamento(id_medicamento)
        cantidad = self._contar_recetas_con(medicamento)
        if cantidad:
            raise OperacionInvalidaError(
                f"No se puede eliminar {medicamento.nombre_comercial}: está en "
                f"{cantidad} receta(s) de consultas."
            )
        self.__medicamentos.eliminar(id_medicamento)  # la FK es la 2a barrera
        return medicamento

    def listar_medicamentos(self) -> List[Medicamento]:
        """Todo el inventario."""
        return self.__medicamentos.listar_todos()

    # ==========================================
    # GESTIÓN DE CONSULTAS MÉDICAS
    # ==========================================

    def buscar_consulta_por_id(self, id_consulta: int) -> Optional[Consulta]:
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
        veterinario = self.buscar_veterinario_por_id(id_veterinario)
        if veterinario is None:
            raise ElementoNoEncontradoError(
                f"No se puede agendar. El veterinario ID {id_veterinario} no existe."
            )

        # 2. Crear SIN guardar: el modelo valida los datos
        nueva_consulta = self._construir_entidad(
            Consulta,
            fecha_consulta=fecha_consulta,
            motivo=motivo,
            valor_base=valor_base,
            veterinario=veterinario,
        )

        # 3a. Hoy o futura (aquí y no en el modelo: el DAO carga las antiguas)
        if nueva_consulta.fecha_consulta < date.today():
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
        feriado = self._feriado_o_none(nueva_consulta.fecha_consulta)
        if feriado is not None and confirmar_feriado is not True:
            tipo = "feriado irrenunciable" if feriado.irrenunciable else "feriado"
            raise OperacionInvalidaError(
                f"El {nueva_consulta.fecha_consulta:%d-%m-%Y} es {tipo} "
                f"({feriado.nombre}). Confirme que hay quien atienda para "
                "agendar igual."
            )

        # 4. Guardar al final, con su mascota
        self.__consultas.insertar(nueva_consulta, id_mascota)
        return nueva_consulta

    def consultar_feriado(self, fecha: date) -> Optional[Feriado]:
        """El feriado de esa fecha, o None si es un día normal (para que la
        pantalla pregunte ANTES de agendar). Sin internet, ServicioExternoError:
        "no sé" no es "no es feriado"."""
        return self.__feriados.buscar_feriado(fecha)

    def _feriado_o_none(self, fecha: date) -> Optional[Feriado]:
        """Como consultar_feriado, pero sin internet da None: se agenda igual
        (decidido con Fer: no se deja sin atención a un animal por la API)."""
        try:
            return self.__feriados.buscar_feriado(fecha)
        except ServicioExternoError:
            return None

    def _obtener_consulta(self, id_consulta: int) -> Consulta:
        """La consulta, o ElementoNoEncontradoError."""
        consulta = self.buscar_consulta_por_id(id_consulta)
        if consulta is None:
            raise ElementoNoEncontradoError(f"La consulta ID {id_consulta} no existe.")
        return consulta

    @staticmethod
    def _obtener_receta_de_consulta(
        consulta: Consulta, id_receta_medica: int
    ) -> RecetaMedica:
        """La línea de receta, buscada SOLO dentro de esta consulta (cambiando
        el ID no se toca la de otra)."""
        if consulta.detalle is not None:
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

    # ---------- Detalle clínico ----------

    def agregar_detalle_consulta(
        self, id_consulta: int, diagnostico: str, tratamiento: str
    ) -> DetalleConsulta:
        """Registra el diagnóstico e inicia la atención (pasa a EN_ATENCION)."""
        consulta = self._obtener_consulta(id_consulta)

        # Preguntar al modelo antes de actuar
        if consulta.detalle is not None:
            raise ElementoDuplicadoError(
                f"La consulta ID {id_consulta} ya tiene un detalle clínico."
            )
        if not consulta.puede_registrar_detalle():
            raise OperacionInvalidaError(
                f"Solo se registra el detalle de una consulta AGENDADA "
                f"(la consulta ID {id_consulta} está {consulta.estado.value})."
            )

        detalle = self._construir_entidad(
            DetalleConsulta, diagnostico=diagnostico, tratamiento=tratamiento
        )

        # En memoria (no falla: ya se preguntó) y después todo junto a la BD
        consulta.registrar_detalle(detalle)
        consulta.cambiar_estado(EstadoConsulta.EN_ATENCION)
        self.__consultas.registrar_detalle(consulta)
        return detalle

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
        receta = self._construir_entidad(
            RecetaMedica,
            cantidad=cantidad,
            instrucciones=instrucciones,
            medicamento=medicamento,
        )

        # Por la raíz del agregado (Consulta)
        consulta.agregar_receta(receta)
        detalle = consulta.detalle
        assert detalle is not None  # puede_modificar_recetas ya lo aseguró
        self.__consultas.insertar_receta(detalle, receta)
        return receta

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

    # ---------- Cierre de la consulta ----------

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
                for med, pedido in faltantes.items()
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

    def listar_consultas(self) -> List[Consulta]:
        """Todas las consultas."""
        return self.__consultas.listar_todas()

    def revisar_consultas_en_feriados(self) -> ConsultasEnFeriado:
        """Consultas AGENDADAS de hoy en adelante que caen en feriado, para
        confirmar que alguien atiende (API 3). Una que no se puede revisar
        queda aparte: no tumba la lista completa."""
        hoy = date.today()
        pendientes = sorted(
            (
                consulta
                for consulta in self.__consultas.listar_todas()
                if consulta.estado == EstadoConsulta.AGENDADA
                and consulta.fecha_consulta >= hoy
            ),
            key=lambda consulta: (consulta.fecha_consulta, consulta.id_consulta or 0),
        )
        en_feriado: List[Tuple[Consulta, Feriado]] = []
        sin_verificar: List[Consulta] = []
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

    # ==========================================
    # FACTURACIÓN
    # ==========================================

    def calcular_costo_consulta(self, id_consulta: int) -> int:
        """Total: presupuesto antes de completar, lo cobrado después."""
        consulta = self._obtener_consulta(id_consulta)
        return consulta.calcular_costo_total_consulta()

    def obtener_historial_facturacion(self, id_propietario: int) -> int:
        """Total cobrado a un dueño (solo consultas COMPLETADAS)."""
        propietario = self._armar_propietario(self._obtener_propietario(id_propietario))
        assert propietario is not None
        return propietario.obtener_historial_facturacion()
