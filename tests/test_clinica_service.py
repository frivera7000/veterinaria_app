"""
Pruebas automatizadas de los servicios de la clínica (propietarios,
veterinarios, catálogos, mascotas, farmacia y consultas).

Cómo ejecutarlas (desde la carpeta del proyecto):
    py -m unittest -v
"""

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from models import (
    Consulta,
    DetalleConsulta,
    Especialidad,
    Especie,
    EstadoConsulta,
    Feriado,
    Mascota,
    Medicamento,
    Propietario,
    Raza,
    RecetaMedica,
    Veterinario,
)
from database import ConexionDB
from main import armar_servicios, crear_tablas
from utils.validaciones import (
    CANTIDAD_RECETA_MAXIMA,
    EDAD_GERIATRICA_MAXIMA,
    LARGO_NOMBRE_CATALOGO,
    LARGO_NOMBRE_MASCOTA,
    LARGO_NOMBRE_PERSONA,
    LARGO_TEXTO_CORTO,
    LARGO_TEXTO_LARGO,
    PRECIO_MAXIMO,
    SIN_COBRAR,
    STOCK_MAXIMO,
    VALOR_BASE_MAXIMO,
)
from clientes import FeriadosCliente
from services import FarmaciaService, FeriadoService, ServiciosClinica
from tests.test_feriado_service import crear_feriado_service
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    StockInsuficienteError,
    OperacionInvalidaError,
    ServicioExternoError,
    VetCareError,
)

# RUTs válidos (con dígito verificador correcto) para usar en las pruebas
RUT_1 = "12345678-5"
RUT_2 = "11111111-1"
RUT_3 = "87654321-4"


def crear_servicio(
    test: unittest.TestCase, feriados: FeriadoService | None = None
) -> ServiciosClinica:
    """Los servicios con su propia BD temporal, NUEVA y vacía (solo catálogos).

    Se arma igual que en el programa (armar_servicios de main.py), con los DAO
    reales: así los tests prueban también los CHECK, las FK y las
    transacciones. addCleanup borra la carpeta al terminar el test, aunque
    falle (la BD real database/clinica_vetcare.db nunca se toca).
    """
    carpeta = tempfile.TemporaryDirectory()
    test.addCleanup(carpeta.cleanup)
    conexion = ConexionDB(Path(carpeta.name) / "prueba.db")
    crear_tablas(conexion)
    # Sin feriados por defecto: TestAgendarEnFeriado pasa los suyos
    return armar_servicios(conexion, feriados or crear_feriado_service())


# ======================================================================
# 1. PROPIETARIOS (incluye validación de RUT y teléfono)
# ======================================================================
class TestPropietarios(unittest.TestCase):

    def setUp(self) -> None:
        # Se ejecuta ANTES de cada test: servicio nuevo y vacío
        self.servicio = crear_servicio(self)

    def registrar(self, **cambios):
        """Registra un propietario con datos válidos por defecto.
        Con **cambios se reemplaza solo el dato que se quiere probar.
        Ej: self.registrar(telefono="123") -> todo válido menos el teléfono.
        """
        datos = {
            "rut": RUT_1,
            "nombre": "Ana",
            "apellido": "Pérez",
            "telefono": "912345678",
            "comuna": "Los Ángeles",
        }
        datos.update(cambios)
        return self.servicio.propietarios.registrar_propietario(**datos)

    # ---------- Registro correcto ----------

    def test_registrar_propietario_valido(self) -> None:
        p = self.registrar()
        self.assertEqual(p.id_propietario, 1)  # el sistema le dio el ID
        self.assertEqual(p.nombre_completo, "Ana Pérez")
        self.assertEqual(
            ids(self.servicio.propietarios.listar_propietarios()), ids([p])
        )

    def test_ids_son_correlativos(self) -> None:
        p1 = self.registrar(rut=RUT_1)
        p2 = self.registrar(rut=RUT_2)
        self.assertEqual((p1.id_propietario, p2.id_propietario), (1, 2))

    def test_rut_se_normaliza(self) -> None:
        # Todas estas formas de escribir un RUT terminan como CUERPO-DV
        casos = [
            ("12.345.678-5", "12345678-5"),
            ("12345678-5", "12345678-5"),
            ("123456785", "12345678-5"),
            ("10000013-k", "10000013-K"),  # K minúscula -> mayúscula
            ("7654321-6", "7654321-6"),  # cuerpo de 7 dígitos
        ]
        for escrito, esperado in casos:
            with self.subTest(rut=escrito):
                servicio = crear_servicio(self)  # nuevo en cada caso: sin duplicados
                p = servicio.propietarios.registrar_propietario(
                    escrito, "Ana", "Pérez", "912345678", "Los Ángeles"
                )
                self.assertEqual(p.rut, esperado)

    # ---------- Datos inválidos ----------

    def test_rut_invalido(self) -> None:
        casos = [
            "12345678-9",  # dígito verificador incorrecto
            "1234-5",  # muy corto
            "12 345 678-5",  # espacios internos
            "",  # vacío
            None,  # no es texto
            12345678,  # número en vez de texto
            "١٢٣٤٥٦٧٨-5",  # dígitos árabes: Python los considera "dígitos"
            "１２３４５６７８-5",  # dígitos de ancho completo
        ]
        for rut in casos:
            with self.subTest(rut=rut):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(rut=rut)

    def test_telefono_invalido(self) -> None:
        casos = [
            "12345678",
            "1234567890",
            "91234567a",
            "",
            None,
            912345678,
            "91234567²",  # superíndice: isdigit() solo lo aceptaría
            "٩١٢٣٤٥٦٧٨",  # dígitos árabes
        ]
        for telefono in casos:
            with self.subTest(telefono=telefono):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(telefono=telefono)

    def test_nombre_y_apellido_invalidos(self) -> None:
        casos = [
            {"nombre": ""},
            {"nombre": "123"},
            {"nombre": "Ana2"},
            {"nombre": 123},
            {"apellido": "   "},
            {"apellido": None},
        ]
        for cambio in casos:
            with self.subTest(**cambio):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(**cambio)

    def test_nombres_compuestos_validos(self) -> None:
        # Espacios, guion y apóstrofe están permitidos en nombres de persona
        p = self.registrar(nombre="María Paz", apellido="O'Higgins-Riquelme")
        self.assertEqual(p.nombre_completo, "María Paz O'Higgins-Riquelme")

    # ---------- Comuna (obligatoria) y email (opcional) ----------

    def test_comuna_se_guarda_con_su_nombre_oficial(self) -> None:
        casos = [
            ("los angeles", "Los Ángeles"),  # sin tilde
            ("SAN PEDRO DE LA PAZ", "San Pedro de la Paz"),
            ("  nunoa  ", "Ñuñoa"),  # sin ñ
            ("o'higgins", "O'Higgins"),
            ("torres   del  paine", "Torres del Paine"),  # espacios juntados
            ("tiltil", "Til Til"),
        ]
        for escrita, esperada in casos:
            with self.subTest(comuna=escrita):
                servicio = crear_servicio(self)
                p = servicio.propietarios.registrar_propietario(
                    RUT_1, "Ana", "Pérez", "912345678", escrita
                )
                self.assertEqual(p.comuna, esperada)

    def test_comuna_invalida(self) -> None:
        # Lista blanca estricta: la comuna se envía a la API del clima
        casos = [
            "",
            "   ",
            None,
            123,
            "Comuna 1",
            "Temuco&key=x",  # intento de agregar otro parámetro a la URL
            "Los/Angeles",
            "Temuco\x1b[2J",  # carácter de control
            "A" * 41,  # pasa el tope de 40
            "Gotham",  # bien escrita, pero no es una comuna de Chile
            "Concepsion",
        ]
        for comuna in casos:
            with self.subTest(comuna=comuna):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(comuna=comuna)
        self.assertEqual(self.servicio.propietarios.listar_propietarios(), [])

    def test_email_es_opcional_y_queda_en_minusculas(self) -> None:
        sin_email = self.registrar(rut=RUT_1)
        self.assertEqual(sin_email.email, "")  # "" = sin correo, nunca None
        self.assertIs(sin_email.tiene_email(), False)
        p = self.registrar(rut=RUT_2, email="  Ana.Perez@EXAMPLE.com ")
        self.assertEqual(p.email, "ana.perez@example.com")
        self.assertIs(p.tiene_email(), True)
        leido = self.servicio.propietarios.buscar_propietario_por_id(p.id_propietario)
        assert leido is not None
        self.assertEqual(leido.email, "ana.perez@example.com")  # quedó GUARDADO

    def test_email_invalido(self) -> None:
        casos = [
            None,  # el dominio no acepta None: "sin email" es ""
            "   ",  # solo espacios no es "sin email"
            "ana",
            "ana@",
            "@example.com",
            "ana@example",  # sin terminación
            "ana@example.c",  # terminación de 1 letra
            "ana..perez@example.com",  # puntos seguidos
            ".ana@example.com",
            "ana perez@example.com",
            "ñandú@example.com",  # no ASCII
            "ana@-example.com",
            "ana@x.cl'--",
            123,
            "a" * 250 + "@x.cl",  # pasa el tope de 254
        ]
        for email in casos:
            with self.subTest(email=email):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(email=email)
        self.assertEqual(self.servicio.propietarios.listar_propietarios(), [])

    # ---------- Duplicados ----------

    def test_rut_duplicado_aunque_se_escriba_distinto(self) -> None:
        self.registrar(rut="12345678-5")
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.registrar(rut="12.345.678-5")  # es el MISMO RUT
        # El servicio pregunta ANTES de guardar y dice cuál RUT (el UNIQUE de
        # la BD es la segunda barrera, con un mensaje más general)
        self.assertIn("12345678-5", str(error.exception))

    # ---------- Un fallo no deja nada a medias ----------

    def test_registro_fallido_no_guarda_ni_gasta_id(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.registrar(telefono="123")
        self.assertEqual(self.servicio.propietarios.listar_propietarios(), [])
        # El siguiente registro válido recibe el ID 1 (el fallido no lo gastó)
        self.assertEqual(self.registrar().id_propietario, 1)

    # ---------- Búsqueda ----------

    def test_buscar_por_rut(self) -> None:
        p = self.registrar(rut="12345678-5")
        # Con la BD cada lectura es un objeto nuevo: "el mismo" = mismo ID
        self.assertEqual(
            ids(self.servicio.propietarios.buscar_propietario_por_rut("12.345.678-5")),
            ids(p),
        )
        self.assertIsNone(self.servicio.propietarios.buscar_propietario_por_rut(RUT_2))
        # Un RUT mal escrito no lanza error: simplemente no existe
        self.assertIsNone(self.servicio.propietarios.buscar_propietario_por_rut("abc"))

    def test_buscar_por_id(self) -> None:
        p = self.registrar()
        self.assertEqual(
            ids(self.servicio.propietarios.buscar_propietario_por_id(1)), ids(p)
        )
        self.assertIsNone(self.servicio.propietarios.buscar_propietario_por_id(99))

    # ---------- Editar (todos los datos, incluido el RUT) ----------

    def editar(self, **cambios):
        """Edita al propietario ID 1; por defecto deja los mismos datos."""
        datos = {
            "id_propietario": 1,
            "rut": RUT_1,
            "nombre": "Ana",
            "apellido": "Pérez",
            "telefono": "912345678",
            "comuna": "Los Ángeles",
        }
        datos.update(cambios)
        return self.servicio.propietarios.actualizar_propietario(**datos)

    def test_editar_todos_los_datos(self) -> None:
        self.registrar()
        p = self.editar(
            rut="11.111.111-1",
            nombre="Ana María",
            apellido="Rojas",
            telefono="987654321",
        )
        self.assertEqual(p.rut, "11111111-1")  # normalizado por el modelo
        leido = self.servicio.propietarios.buscar_propietario_por_id(
            1
        )  # quedó GUARDADO
        assert leido is not None
        self.assertEqual(
            (leido.rut, leido.nombre_completo, leido.telefono),
            ("11111111-1", "Ana María Rojas", "987654321"),
        )
        self.assertIsNone(self.servicio.propietarios.buscar_propietario_por_rut(RUT_1))

    def test_editar_sin_cambiar_el_rut_no_es_duplicado(self) -> None:
        # Su propio RUT "ya existe", pero es el suyo: se puede guardar igual
        self.registrar()
        self.assertEqual(self.editar(telefono="987654321").telefono, "987654321")

    def test_editar_con_el_rut_de_otro_es_duplicado(self) -> None:
        self.registrar(rut=RUT_1)
        self.registrar(rut=RUT_2)
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.editar(rut="11.111.111-1")
        self.assertIn(RUT_2, str(error.exception))
        leido = self.servicio.propietarios.buscar_propietario_por_id(1)
        self.assertEqual(leido.rut, RUT_1)  # no se guardó nada

    def test_editar_con_datos_invalidos_no_cambia_nada(self) -> None:
        self.registrar()
        casos = [
            {"rut": "12345678-9"},
            {"telefono": "123"},
            {"nombre": "Ana2"},
            {"comuna": "Comuna 1"},
            {"email": "ana@"},
        ]
        for cambio in casos:
            with self.subTest(**cambio):
                with self.assertRaises(DatosInvalidosError):
                    # El nombre cambia ANTES del dato malo: tampoco se guarda
                    self.editar(apellido="Rojas", **cambio)
                leido = self.servicio.propietarios.buscar_propietario_por_id(1)
                self.assertEqual(leido.nombre_completo, "Ana Pérez")

    def test_editar_comuna_y_poner_o_quitar_email(self) -> None:
        self.registrar()
        p = self.editar(comuna="nacimiento", email="Ana@Example.com")
        self.assertEqual((p.comuna, p.email), ("Nacimiento", "ana@example.com"))
        self.editar(comuna="Nacimiento", email="")  # "" = quitar el email
        leido = self.servicio.propietarios.buscar_propietario_por_id(1)
        assert leido is not None
        self.assertEqual((leido.comuna, leido.email), ("Nacimiento", ""))

    def test_editar_no_pierde_las_mascotas(self) -> None:
        self.registrar()
        self.servicio.mascotas.registrar_mascota("Luna", hace_anios(2), RAZA_PERRO, 1)
        p = self.editar(rut=RUT_3)
        self.assertEqual([m.nombre for m in p.mascotas], ["Luna"])

    def test_editar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.editar(id_propietario=99)

    # ---------- Eliminar ----------

    def test_eliminar_sin_mascotas(self) -> None:
        self.registrar()
        borrado = self.servicio.propietarios.eliminar_propietario(1)
        self.assertEqual(borrado.nombre_completo, "Ana Pérez")  # para el aviso
        self.assertEqual(self.servicio.propietarios.listar_propietarios(), [])

    def test_no_se_elimina_con_mascotas(self) -> None:
        self.registrar()
        self.servicio.mascotas.registrar_mascota("Luna", hace_anios(2), RAZA_PERRO, 1)
        with self.assertRaises(OperacionInvalidaError) as error:
            self.servicio.propietarios.eliminar_propietario(1)
        # El servicio pregunta antes y dice cuáles (la FK es la 2a barrera)
        self.assertIn("Luna", str(error.exception))
        self.assertIsNotNone(self.servicio.propietarios.buscar_propietario_por_id(1))

    def test_eliminar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.propietarios.eliminar_propietario(99)

    def test_id_eliminado_no_se_reutiliza(self) -> None:
        self.registrar(rut=RUT_1)
        self.servicio.propietarios.eliminar_propietario(1)
        self.assertEqual(self.registrar(rut=RUT_2).id_propietario, 2)

    # ---------- Encapsulamiento ----------

    def test_listar_devuelve_copia(self) -> None:
        self.registrar()
        lista = self.servicio.propietarios.listar_propietarios()
        lista.clear()  # se borra la copia...
        self.assertEqual(
            len(self.servicio.propietarios.listar_propietarios()), 1
        )  # ...no la real


# IDs fijos de los catálogos precargados por CatalogoService (para no usar
# "números mágicos" sueltos en los tests)
ESPECIE_PERRO = 1  # tradicional
ESPECIE_GATO = 2  # tradicional
ESPECIE_CONEJO = 3  # exótica
# NO ESPECIFICADA de cada especie (tiene su mismo ID)
RAZA_PERRO, RAZA_GATO, RAZA_CONEJO = 1, 2, 3
RAZA_PUG = 104
ESPECIALIDAD_GENERAL = 1  # NO atiende exóticos
ESPECIALIDAD_CIRUGIA = 2  # NO atiende exóticos
ESPECIALIDAD_EXOTICOS = 3  # SÍ atiende exóticos


# ======================================================================
# 2a. CATÁLOGOS (especies y especialidades precargadas)
# ======================================================================
class TestCatalogos(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)

    def test_catalogo_de_especies(self) -> None:
        especies = self.servicio.catalogo.listar_especies()
        self.assertEqual(len(especies), 11)
        self.assertEqual([e.id_especie for e in especies], list(range(1, 12)))
        # Solo perro y gato son tradicionales; el resto son exóticas
        tradicionales = [e.nombre_especie for e in especies if not e.es_exotica]
        self.assertEqual(tradicionales, ["PERRO", "GATO"])
        # Todos los nombres, como los medicamentos: mayúsculas y sin tildes
        for especie in especies:
            with self.subTest(especie=especie.nombre_especie):
                self.assertEqual(especie.nombre_especie, especie.nombre_especie.upper())
                self.assertTrue(especie.nombre_especie.isascii())

    def test_catalogo_de_especialidades(self) -> None:
        especialidades = self.servicio.catalogo.listar_especialidades()
        self.assertEqual(len(especialidades), 6)
        # Solo UNA especialidad está habilitada para exóticos
        habilitadas = [e.id_especialidad for e in especialidades if e.atiende_exoticos]
        self.assertEqual(habilitadas, [ESPECIALIDAD_EXOTICOS])
        for especialidad in especialidades:
            nombre = especialidad.nombre_especialidad
            with self.subTest(especialidad=nombre):
                self.assertTrue(nombre == nombre.upper() and nombre.isascii())

    def test_buscar_en_catalogos(self) -> None:
        perro = self.servicio.catalogo.buscar_especie_por_id(ESPECIE_PERRO)
        self.assertIsNotNone(perro)
        assert perro is not None  # (solo para que Pylance sepa que no es None)
        self.assertEqual(perro.nombre_especie, "PERRO")
        self.assertIsNone(self.servicio.catalogo.buscar_especie_por_id(99))
        self.assertIsNone(self.servicio.catalogo.buscar_especialidad_por_id(99))

    def test_listar_catalogos_devuelve_copia(self) -> None:
        self.servicio.catalogo.listar_especies().clear()
        self.servicio.catalogo.listar_especialidades().clear()
        self.assertEqual(len(self.servicio.catalogo.listar_especies()), 11)
        self.assertEqual(len(self.servicio.catalogo.listar_especialidades()), 6)


# ======================================================================
# 2b. VETERINARIOS
# ======================================================================
class TestVeterinarios(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)

    def registrar(self, **cambios):
        """Registra un veterinario con datos válidos por defecto."""
        datos = {
            "rut": RUT_2,
            "nombre": "Carlos",
            "apellido": "Soto",
            "telefono": "987654321",
            "ids_especialidades": [ESPECIALIDAD_GENERAL],
        }
        datos.update(cambios)
        return self.servicio.veterinarios.registrar_veterinario(**datos)

    def test_registrar_veterinario_valido(self) -> None:
        v = self.registrar(ids_especialidades=[ESPECIALIDAD_EXOTICOS])
        self.assertEqual(v.id_veterinario, 1)
        self.assertEqual(v.nombre_completo, "Carlos Soto")
        # Recibe la especialidad del catálogo (igual = mismo ID)
        self.assertEqual(len(v.especialidades), 1)
        self.assertEqual(
            ids(v.especialidades[0]),
            ids(
                self.servicio.catalogo.buscar_especialidad_por_id(ESPECIALIDAD_EXOTICOS)
            ),
        )
        self.assertEqual(v.especies, [])  # nace sin especies asignadas

    def test_registrar_con_varias_especialidades(self) -> None:
        v = self.registrar(
            ids_especialidades=[ESPECIALIDAD_GENERAL, ESPECIALIDAD_CIRUGIA]
        )
        self.assertEqual(
            [e.id_especialidad for e in v.especialidades],
            [ESPECIALIDAD_GENERAL, ESPECIALIDAD_CIRUGIA],
        )

    def test_lista_de_especialidades_invalida(self) -> None:
        casos = {
            "vacía": [],
            "no es lista": ESPECIALIDAD_GENERAL,
            "None": None,
            "repetida": [ESPECIALIDAD_GENERAL, ESPECIALIDAD_GENERAL],
            "con texto": ["1"],
            "con bool": [True],
            "con otra lista": [[1]],
        }
        for caso, ids in casos.items():
            with self.subTest(caso=caso):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(ids_especialidades=ids)
        self.assertEqual(self.servicio.veterinarios.listar_veterinarios(), [])

    def test_especialidades_no_se_pueden_vaciar_desde_afuera(self) -> None:
        v = self.registrar()
        v.especialidades.clear()  # se borra la COPIA...
        self.assertEqual(len(v.especialidades), 1)  # ...no la real

    def test_campos_en_blanco_o_solo_enter(self) -> None:
        # "" = el usuario solo apretó Enter; "   " = solo espacios
        for campo in ("rut", "nombre", "apellido", "telefono"):
            for vacio in ("", "   "):
                with self.subTest(campo=campo, valor=repr(vacio)):
                    with self.assertRaises(DatosInvalidosError):
                        self.registrar(**{campo: vacio})
        self.assertEqual(self.servicio.veterinarios.listar_veterinarios(), [])

    def test_especialidad_inexistente(self) -> None:
        # Aunque la primera exista, si UNA no existe no se registra nada
        for ids in ([99], [ESPECIALIDAD_GENERAL, 99]):
            with self.subTest(ids=ids):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.registrar(ids_especialidades=ids)
        self.assertEqual(self.servicio.veterinarios.listar_veterinarios(), [])

    def test_rut_duplicado(self) -> None:
        self.registrar(rut="11111111-1")
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.registrar(rut="11.111.111-1")
        self.assertIn("11111111-1", str(error.exception))  # dice cuál RUT

    def test_mismo_rut_como_propietario_y_veterinario(self) -> None:
        # Decisión de diseño: son ROLES distintos, se registran por separado
        self.servicio.propietarios.registrar_propietario(
            RUT_2, "Carlos", "Soto", "987654321", "Los Ángeles"
        )
        v = self.registrar(rut=RUT_2)
        self.assertEqual(v.id_veterinario, 1)

    def test_registro_fallido_no_gasta_id(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.registrar(telefono="123")
        self.assertEqual(self.registrar().id_veterinario, 1)

    def test_buscar_veterinario(self) -> None:
        v = self.registrar(rut=RUT_2)
        self.assertEqual(
            ids(self.servicio.veterinarios.buscar_veterinario_por_id(1)), ids(v)
        )
        self.assertEqual(
            ids(self.servicio.veterinarios.buscar_veterinario_por_rut("11.111.111-1")),
            ids(v),
        )
        self.assertIsNone(self.servicio.veterinarios.buscar_veterinario_por_id(99))
        self.assertIsNone(self.servicio.veterinarios.buscar_veterinario_por_rut("abc"))


# ======================================================================
# 2c. ASIGNAR ESPECIES A VETERINARIOS (regla de exóticos)
# ======================================================================
class TestAsignarEspecies(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)
        # Un veterinario general (NO exóticos) y uno de exóticos
        self.vet_general = self.servicio.veterinarios.registrar_veterinario(
            RUT_1, "Ana", "Rojas", "911111111", [ESPECIALIDAD_GENERAL]
        )
        self.vet_exoticos = self.servicio.veterinarios.registrar_veterinario(
            RUT_2, "Luis", "Mora", "922222222", [ESPECIALIDAD_EXOTICOS]
        )

    def leer(self, veterinario: Veterinario) -> Veterinario:
        """Vuelve a leer el veterinario desde la BD (lo que quedó GUARDADO).

        El objeto del setUp es una lectura vieja: no se entera de los cambios.
        """
        leido = self.servicio.veterinarios.buscar_veterinario_por_id(
            veterinario.id_veterinario
        )
        assert leido is not None
        return leido

    def test_listar_los_que_atienden_una_especie(self) -> None:
        # Para agendar: la pantalla muestra solo a estos (los filtra la BD)
        general, exoticos = self.vet_general, self.vet_exoticos
        atienden = self.servicio.veterinarios.listar_veterinarios_que_atienden
        self.assertEqual(atienden(ESPECIE_PERRO), [])
        for vet, especie in (
            (general, ESPECIE_PERRO),
            (exoticos, ESPECIE_PERRO),
            (exoticos, ESPECIE_CONEJO),
        ):
            self.servicio.veterinarios.asignar_especie_a_veterinario(
                vet.id_veterinario, especie
            )
        self.assertEqual(
            ids(atienden(ESPECIE_PERRO)),
            [general.id_veterinario, exoticos.id_veterinario],
        )
        self.assertEqual(ids(atienden(ESPECIE_CONEJO)), [exoticos.id_veterinario])
        self.assertEqual(atienden(99), [])

    def test_especie_tradicional_a_veterinario_general(self) -> None:
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.vet_general.id_veterinario, ESPECIE_PERRO
        )
        perro = self.servicio.catalogo.buscar_especie_por_id(ESPECIE_PERRO)
        assert perro is not None
        self.assertTrue(self.leer(self.vet_general).puede_atender_especie(perro))

    def test_especie_exotica_a_veterinario_general_se_rechaza(self) -> None:
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.veterinarios.asignar_especie_a_veterinario(
                self.vet_general.id_veterinario, ESPECIE_CONEJO
            )
        self.assertEqual(self.leer(self.vet_general).especies, [])  # no quedó

    def test_especie_exotica_a_veterinario_de_exoticos(self) -> None:
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.vet_exoticos.id_veterinario, ESPECIE_CONEJO
        )
        self.assertEqual(
            [e.nombre_especie for e in self.leer(self.vet_exoticos).especies],
            ["CONEJO"],
        )

    def test_vet_de_exoticos_tambien_puede_atender_tradicionales(self) -> None:
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.vet_exoticos.id_veterinario, ESPECIE_GATO
        )
        self.assertEqual(len(self.leer(self.vet_exoticos).especies), 1)

    def test_devuelve_el_veterinario_actualizado(self) -> None:
        # La pantalla muestra el objeto que DEVUELVE el servicio: debe traer
        # el cambio (no la lectura vieja de antes)
        vet = self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.vet_general.id_veterinario, ESPECIE_PERRO
        )
        self.assertEqual([e.id_especie for e in vet.especies], [ESPECIE_PERRO])

    def test_especie_repetida(self) -> None:
        id_vet = self.vet_general.id_veterinario
        self.servicio.veterinarios.asignar_especie_a_veterinario(id_vet, ESPECIE_PERRO)
        with self.assertRaises(ElementoDuplicadoError):
            self.servicio.veterinarios.asignar_especie_a_veterinario(
                id_vet, ESPECIE_PERRO
            )
        self.assertEqual(len(self.leer(self.vet_general).especies), 1)  # sin duplicar

    def test_veterinario_o_especie_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.veterinarios.asignar_especie_a_veterinario(99, ESPECIE_PERRO)
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.veterinarios.asignar_especie_a_veterinario(
                self.vet_general.id_veterinario, 99
            )

    def test_con_varias_especialidades_basta_una_de_exoticos(self) -> None:
        vet = self.servicio.veterinarios.registrar_veterinario(
            RUT_3,
            "Luisa",
            "Mora",
            "933333333",
            [ESPECIALIDAD_GENERAL, ESPECIALIDAD_EXOTICOS],
        )
        assert vet.id_veterinario is not None
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            vet.id_veterinario, ESPECIE_CONEJO
        )
        self.assertTrue(self.leer(vet).tiene_especies_exoticas())


# ======================================================================
# 2d. AGREGAR Y QUITAR ESPECIALIDADES (la regla de exóticos sigue valiendo)
# ======================================================================
class TestEspecialidadesDeVeterinario(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)
        self.vet = self.servicio.veterinarios.registrar_veterinario(
            RUT_1, "Ana", "Rojas", "911111111", [ESPECIALIDAD_GENERAL]
        )
        assert self.vet.id_veterinario is not None
        self.id_vet: int = self.vet.id_veterinario

    def leer_vet(self) -> Veterinario:
        """El veterinario como quedó GUARDADO (self.vet es una lectura vieja)."""
        vet = self.servicio.veterinarios.buscar_veterinario_por_id(self.id_vet)
        assert vet is not None
        return vet

    def ids_especialidades(self) -> list:
        return [e.id_especialidad for e in self.leer_vet().especialidades]

    def test_agregar_especialidad(self) -> None:
        self.servicio.veterinarios.agregar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_CIRUGIA
        )
        self.assertEqual(
            self.ids_especialidades(), [ESPECIALIDAD_GENERAL, ESPECIALIDAD_CIRUGIA]
        )

    def test_corregir_la_especialidad_y_despues_asignar_exotica(self) -> None:
        # 1. Falla: es solo de Medicina General
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.veterinarios.asignar_especie_a_veterinario(
                self.id_vet, ESPECIE_CONEJO
            )
        # 2. Se le agrega la especialidad de exóticos...
        self.servicio.veterinarios.agregar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_EXOTICOS
        )
        # 3. ...y ahora sí puede atender al conejo
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.id_vet, ESPECIE_CONEJO
        )
        self.assertEqual(
            [e.id_especie for e in self.leer_vet().especies], [ESPECIE_CONEJO]
        )

    def test_agregar_repetida_o_inexistente(self) -> None:
        with self.assertRaises(ElementoDuplicadoError):
            self.servicio.veterinarios.agregar_especialidad_a_veterinario(
                self.id_vet, ESPECIALIDAD_GENERAL
            )
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.veterinarios.agregar_especialidad_a_veterinario(
                self.id_vet, 99
            )
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.veterinarios.agregar_especialidad_a_veterinario(
                99, ESPECIALIDAD_CIRUGIA
            )
        self.assertEqual(self.ids_especialidades(), [ESPECIALIDAD_GENERAL])

    def test_quitar_especialidad(self) -> None:
        self.servicio.veterinarios.agregar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_CIRUGIA
        )
        self.servicio.veterinarios.quitar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_GENERAL
        )
        self.assertEqual(self.ids_especialidades(), [ESPECIALIDAD_CIRUGIA])

    def test_no_se_puede_quitar_la_unica(self) -> None:
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.veterinarios.quitar_especialidad_a_veterinario(
                self.id_vet, ESPECIALIDAD_GENERAL
            )
        self.assertEqual(self.ids_especialidades(), [ESPECIALIDAD_GENERAL])

    def test_quitar_una_que_no_tiene(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.veterinarios.quitar_especialidad_a_veterinario(
                self.id_vet, ESPECIALIDAD_CIRUGIA
            )

    def test_no_se_puede_quitar_la_que_habilita_sus_exoticos(self) -> None:
        self.servicio.veterinarios.agregar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_EXOTICOS
        )
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.id_vet, ESPECIE_CONEJO
        )
        # Quitar Exóticos dejaría al conejo atendido por alguien no habilitado
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.veterinarios.quitar_especialidad_a_veterinario(
                self.id_vet, ESPECIALIDAD_EXOTICOS
            )
        self.assertIn(ESPECIALIDAD_EXOTICOS, self.ids_especialidades())
        # Quitar OTRA (Medicina General) sí se puede: la de exóticos queda
        self.servicio.veterinarios.quitar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_GENERAL
        )
        self.assertEqual(self.ids_especialidades(), [ESPECIALIDAD_EXOTICOS])

    def test_sin_especies_exoticas_si_se_puede_quitar_exoticos(self) -> None:
        self.servicio.veterinarios.agregar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_EXOTICOS
        )
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.id_vet, ESPECIE_PERRO
        )
        self.servicio.veterinarios.quitar_especialidad_a_veterinario(
            self.id_vet, ESPECIALIDAD_EXOTICOS
        )
        self.assertEqual(self.ids_especialidades(), [ESPECIALIDAD_GENERAL])

    def test_el_modelo_tambien_protege_la_lista(self) -> None:
        # Aunque alguien se salte el servicio, el modelo no deja vaciar la lista
        general = self.vet.especialidades[0]
        with self.assertRaises(DatosInvalidosError):
            self.vet.quitar_especialidad(general)
        with self.assertRaises(DatosInvalidosError):
            self.vet.agregar_especialidad("CIRUGIA")  # type: ignore[arg-type]


def hace_anios(anios: int) -> date:
    """Fecha de hoy pero hace X años (ej: hace_anios(7) = cumple 7 hoy).
    Si hoy es 29 de febrero y ese año no fue bisiesto, usa el 28.
    """
    hoy = date.today()
    try:
        return hoy.replace(year=hoy.year - anios)
    except ValueError:
        return hoy.replace(year=hoy.year - anios, day=28)


# ======================================================================
# 3. MASCOTAS
# ======================================================================
class TestMascotas(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)
        # Dos dueños para probar que la regla de duplicados es POR dueño
        self.dueno = self.servicio.propietarios.registrar_propietario(
            RUT_1, "Ana", "Pérez", "912345678", "Los Ángeles"
        )
        self.otro_dueno = self.servicio.propietarios.registrar_propietario(
            RUT_2, "Pedro", "Díaz", "998877665", "Los Ángeles"
        )

    def registrar(self, **cambios):
        """Registra una mascota con datos válidos por defecto (perro de Ana)."""
        datos = {
            "nombre": "Firulais",
            "fecha_nacimiento": hace_anios(3),
            "id_raza": RAZA_PERRO,
            "id_propietario": self.dueno.id_propietario,
        }
        datos.update(cambios)
        return self.servicio.mascotas.registrar_mascota(**datos)

    def mascotas_de(self, dueno: Propietario) -> list:
        """Las mascotas del dueño como quedaron GUARDADAS (self.dueno es una
        lectura vieja: no se entera de las mascotas que se registran después)."""
        leido = self.servicio.propietarios.buscar_propietario_por_id(
            dueno.id_propietario
        )
        assert leido is not None
        return leido.mascotas

    # ---------- Registro correcto ----------

    def test_registrar_mascota_valida(self) -> None:
        m = self.registrar()
        self.assertEqual(m.id_mascota, 1)
        self.assertEqual(m.especie.nombre_especie, "PERRO")
        self.assertEqual(m.consultas, [])  # nace sin consultas
        # Quedó guardada con su dueño
        self.assertEqual(ids(self.mascotas_de(self.dueno)), ids([m]))
        self.assertEqual(ids(self.servicio.mascotas.listar_mascotas()), ids([m]))

    def test_nombre_con_numeros_y_letras_es_valido(self) -> None:
        self.assertEqual(self.registrar(nombre="Firulais 2").nombre, "Firulais 2")

    def test_nombre_se_guarda_siempre_de_una_sola_forma(self) -> None:
        # Primera letra de cada palabra en mayúscula; acepta tildes y ñ
        casos = {
            "ñoño": "Ñoño",
            "ÑOÑO": "Ñoño",
            "ángel": "Ángel",
            "  luna   rosa ": "Luna Rosa",
            "SEÑOR BIGOTES": "Señor Bigotes",
            "copito-de-nieve": "Copito-de-nieve",
            "firulais 2do": "Firulais 2do",
        }
        for escrito, esperado in casos.items():
            with self.subTest(nombre=escrito):
                servicio = crear_servicio(self)  # nuevo: sin duplicados entre casos
                dueno = servicio.propietarios.registrar_propietario(
                    RUT_1, "Ana", "Pérez", "912345678", "Los Ángeles"
                )
                m = servicio.mascotas.registrar_mascota(
                    escrito, hace_anios(3), RAZA_PERRO, dueno.id_propietario
                )
                self.assertEqual(m.nombre, esperado)

    def test_la_especie_es_la_de_su_raza(self) -> None:
        pug = self.registrar(id_raza=RAZA_PUG)
        self.assertEqual(pug.raza.nombre_raza, "PUG")
        self.assertIs(pug.especie, pug.raza.especie)
        guardada = self.mascotas_de(self.dueno)[0]
        self.assertEqual(
            (guardada.raza.nombre_raza, guardada.especie.nombre_especie),
            ("PUG", "PERRO"),
        )

    def test_mismo_nombre_y_especie_con_otra_raza_es_duplicado(self) -> None:
        self.registrar(id_raza=RAZA_PERRO)
        with self.assertRaises(ElementoDuplicadoError):
            self.registrar(id_raza=RAZA_PUG)
        self.assertEqual(len(self.mascotas_de(self.dueno)), 1)

    def test_la_mascota_solo_acepta_una_raza(self) -> None:
        pug = self.registrar(id_raza=RAZA_PUG)
        for malo in (None, "PUG", 104, pug.especie):
            with self.subTest(raza=malo):
                with self.assertRaises(DatosInvalidosError):
                    pug.raza = malo  # type: ignore[assignment]
        self.assertEqual(pug.raza.id_raza, RAZA_PUG)

    def test_raza_no_especificada_de_una_especie(self) -> None:
        catalogo = self.servicio.catalogo
        raza = catalogo.obtener_raza_no_especificada(ESPECIE_CONEJO)
        self.assertFalse(raza.esta_especificada())
        self.assertEqual(raza.especie.id_especie, ESPECIE_CONEJO)
        # 104 es una raza (PUG) pero no una especie
        with self.assertRaises(ElementoNoEncontradoError):
            catalogo.obtener_raza_no_especificada(RAZA_PUG)

    def test_nacida_hoy_es_valida(self) -> None:
        self.assertEqual(self.registrar(fecha_nacimiento=date.today()).id_mascota, 1)

    # ---------- Datos inválidos ----------

    def test_nombre_invalido(self) -> None:
        for nombre in ("", "   ", "12345", None, 123, "Luna\x00"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(nombre=nombre)

    def test_fecha_nacimiento_invalida(self) -> None:
        casos = [
            date.today() + timedelta(days=1),  # futura
            datetime.now(),  # con hora (antes botaba el programa)
            "2020-01-01",  # texto, no fecha
            None,
        ]
        for fecha in casos:
            with self.subTest(fecha=fecha):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(fecha_nacimiento=fecha)

    def test_propietario_o_especie_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.registrar(id_propietario=99)
        with self.assertRaises(ElementoNoEncontradoError):
            self.registrar(id_raza=99)
        self.assertEqual(self.servicio.mascotas.listar_mascotas(), [])

    # ---------- Duplicados: mismo dueño + misma especie + mismo nombre ----------

    def test_mismo_dueno_misma_especie_mismo_nombre(self) -> None:
        self.registrar(nombre="Firulais")
        # No importan mayúsculas ni espacios externos
        for repetido in ("Firulais", "FIRULAIS", "  firulais  "):
            with self.subTest(nombre=repetido):
                with self.assertRaises(ElementoDuplicadoError):
                    self.registrar(nombre=repetido)
        self.assertEqual(len(self.mascotas_de(self.dueno)), 1)

    def test_duplicado_con_ene_y_espacios_al_medio(self) -> None:
        self.registrar(nombre="Ñoño")
        self.registrar(nombre="Luna Rosa")
        for repetido in ("ñoño", "ÑOÑO", "luna  rosa", "LUNA ROSA"):
            with self.subTest(nombre=repetido):
                with self.assertRaises(ElementoDuplicadoError):
                    self.registrar(nombre=repetido)
        self.assertEqual(len(self.mascotas_de(self.dueno)), 2)

    def test_mismo_nombre_con_otra_especie_es_valido(self) -> None:
        self.registrar(nombre="Luna", id_raza=RAZA_PERRO)
        self.registrar(nombre="Luna", id_raza=RAZA_GATO)
        self.assertEqual(len(self.mascotas_de(self.dueno)), 2)

    def test_mismo_nombre_con_otro_dueno_es_valido(self) -> None:
        self.registrar(nombre="Luna")
        self.registrar(nombre="Luna", id_propietario=self.otro_dueno.id_propietario)
        self.assertEqual(len(self.mascotas_de(self.dueno)), 1)
        self.assertEqual(len(self.mascotas_de(self.otro_dueno)), 1)

    # ---------- Un fallo no deja nada a medias ----------

    def test_registro_fallido_no_guarda_ni_enlaza_ni_gasta_id(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.registrar(nombre="")
        self.assertEqual(self.servicio.mascotas.listar_mascotas(), [])
        self.assertEqual(self.mascotas_de(self.dueno), [])  # el dueño tampoco
        self.assertEqual(self.registrar().id_mascota, 1)

    # ---------- Edad y paciente geriátrico (perro: geriátrico desde los 7) ----------

    def test_calcular_edad(self) -> None:
        mascota = self.registrar(fecha_nacimiento=hace_anios(5))
        self.assertEqual(mascota.calcular_edad(), 5)

    def test_edad_cuando_aun_no_cumple_anios(self) -> None:
        # Cumple 5 años MAÑANA -> hoy todavía tiene 4
        mascota = self.registrar(fecha_nacimiento=hace_anios(5) + timedelta(days=1))
        self.assertEqual(mascota.calcular_edad(), 4)

    def test_paciente_geriatrico(self) -> None:
        casos = [(6, False), (7, True), (12, True)]  # (edad, ¿geriátrico?)
        for edad, esperado in casos:
            with self.subTest(edad=edad):
                mascota = self.registrar(
                    nombre=f"Perro de {edad}", fecha_nacimiento=hace_anios(edad)
                )
                self.assertEqual(mascota.es_paciente_geriatrico(), esperado)

    def test_buscar_mascota_por_id(self) -> None:
        m = self.registrar()
        self.assertEqual(ids(self.servicio.mascotas.buscar_mascota_por_id(1)), ids(m))
        self.assertIsNone(self.servicio.mascotas.buscar_mascota_por_id(99))


# ======================================================================
# 4. MEDICAMENTOS / FARMACIA
# ======================================================================
class TestMedicamentos(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)

    def registrar(self, **cambios):
        """Registra un medicamento con datos válidos por defecto."""
        datos = {"nombre_comercial": "Amoxicilina", "precio": 5000, "stock": 10}
        datos.update(cambios)
        return self.servicio.farmacia.registrar_medicamento(**datos)

    def leer(self, medicamento: Medicamento) -> Medicamento:
        """El medicamento como quedó GUARDADO en la BD."""
        leido = self.servicio.farmacia.buscar_medicamento_por_id(
            medicamento.id_medicamento
        )
        assert leido is not None
        return leido

    # ---------- Registro correcto ----------

    def test_registrar_medicamento_valido(self) -> None:
        m = self.registrar()
        self.assertEqual(m.id_medicamento, 1)
        self.assertEqual(m.nombre_comercial, "AMOXICILINA")
        self.assertEqual((m.precio, m.stock), (5000, 10))
        self.assertEqual(ids(self.servicio.farmacia.listar_medicamentos()), ids([m]))

    def test_stock_inicial_cero_es_valido(self) -> None:
        # Se puede registrar un medicamento que todavía no llega a bodega
        self.assertEqual(self.registrar(stock=0).stock, 0)

    def test_nombre_se_guarda_sin_espacios_externos(self) -> None:
        m = self.registrar(nombre_comercial="  Amoxicilina 500mg ")
        self.assertEqual(m.nombre_comercial, "AMOXICILINA 500MG")

    def test_nombre_se_guarda_siempre_en_mayusculas(self) -> None:
        for escrito in ("paracetamol", "Paracetamol", "PARACETAMOL", "pArAcEtAmOl"):
            with self.subTest(nombre=escrito):
                m = crear_servicio(self).farmacia.registrar_medicamento(
                    escrito, 5000, 10
                )
                self.assertEqual(m.nombre_comercial, "PARACETAMOL")

    def test_nombre_junta_los_espacios_repetidos(self) -> None:
        m = self.registrar(nombre_comercial="  vitamina    c  ")
        self.assertEqual(m.nombre_comercial, "VITAMINA C")

    def test_nombre_acepta_numeros_y_simbolos_comunes(self) -> None:
        for escrito in ("Vitamina B12", "Suero 0.9%", "Amoxi/Clav (250+50)"):
            with self.subTest(nombre=escrito):
                m = self.registrar(nombre_comercial=escrito)
                self.assertEqual(m.nombre_comercial, escrito.upper())

    # ---------- Datos inválidos ----------

    def test_nombre_con_tilde_u_otros_simbolos_se_rechaza(self) -> None:
        # "Café" es "Café" con la tilde como carácter aparte (pasa al
        # pegar texto).
        nombres = (
            "Ácido fólico",
            "ácido",
            "Niño",
            "Pingüino",
            "Interferon β",
            "Amoxi®",
            "Café",
        )
        # (Los invisibles, como el tabulador de "Amoxi\tcilina", tienen otro
        # mensaje: están en TestTextosYTopes)
        for nombre in nombres:
            with self.subTest(nombre=nombre):
                with self.assertRaises(DatosInvalidosError) as error:
                    self.registrar(nombre_comercial=nombre)
                self.assertIn("tildes", str(error.exception))
        # Ningún rechazo dejó datos a medias ni gastó un ID
        self.assertEqual(self.servicio.farmacia.listar_medicamentos(), [])
        self.assertEqual(self.registrar().id_medicamento, 1)

    def test_nombre_invalido(self) -> None:
        for nombre in ("", "   ", "500", None):
            with self.subTest(nombre=nombre):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(nombre_comercial=nombre)

    def test_precio_invalido(self) -> None:
        # Precio: entero (CLP sin decimales) y MAYOR a 0
        for precio in (0, -100, 5000.5, "5000", True, None):
            with self.subTest(precio=precio):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(precio=precio)

    def test_stock_invalido(self) -> None:
        # Stock: entero y MAYOR O IGUAL a 0
        for stock in (-1, 2.5, "10", True, None):
            with self.subTest(stock=stock):
                with self.assertRaises(DatosInvalidosError):
                    self.registrar(stock=stock)
        self.assertEqual(self.servicio.farmacia.listar_medicamentos(), [])

    # ---------- Duplicados (por nombre, sin importar mayúsculas) ----------

    def test_nombre_duplicado(self) -> None:
        self.registrar(nombre_comercial="Amoxicilina")
        for repetido in ("Amoxicilina", "AMOXICILINA", "  amoxicilina  "):
            with self.subTest(nombre=repetido):
                with self.assertRaises(ElementoDuplicadoError):
                    self.registrar(nombre_comercial=repetido)
        self.assertEqual(len(self.servicio.farmacia.listar_medicamentos()), 1)

    def test_nombre_duplicado_sin_importar_espacios(self) -> None:
        self.registrar(nombre_comercial="Amoxicilina 500mg")
        for repetido in (
            "AMOXICILINA 500 MG",
            "amoxicilina500mg",
            "Amoxicilina   500mg",
        ):
            with self.subTest(nombre=repetido):
                with self.assertRaises(ElementoDuplicadoError) as error:
                    self.registrar(nombre_comercial=repetido)
                # El mensaje nombra al que YA existe, para poder encontrarlo
                self.assertIn("'AMOXICILINA 500MG'", str(error.exception))
        self.assertEqual(len(self.servicio.farmacia.listar_medicamentos()), 1)

    def test_otra_dosis_no_es_duplicado(self) -> None:
        for nombre in ("Amoxicilina 500mg", "Amoxicilina 250mg", "Amoxicilina"):
            self.registrar(nombre_comercial=nombre)
        self.assertEqual(len(self.servicio.farmacia.listar_medicamentos()), 3)

    def test_registro_fallido_no_gasta_id(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.registrar(precio=0)
        self.assertEqual(self.registrar().id_medicamento, 1)

    # ---------- Búsqueda ----------

    def test_buscar_medicamento(self) -> None:
        m = self.registrar(nombre_comercial="Amoxicilina")
        self.assertEqual(
            ids(self.servicio.farmacia.buscar_medicamento_por_id(1)), ids(m)
        )
        self.assertEqual(
            ids(self.servicio.farmacia.buscar_medicamento_por_nombre("amoxicilina")),
            ids(m),
        )
        self.assertIsNone(self.servicio.farmacia.buscar_medicamento_por_id(99))
        self.assertIsNone(self.servicio.farmacia.buscar_medicamento_por_nombre("Otro"))
        self.assertIsNone(self.servicio.farmacia.buscar_medicamento_por_nombre(None))

    # ---------- Actualizar precio ----------

    def test_actualizar_precio(self) -> None:
        m = self.registrar(precio=5000)
        devuelto = self.servicio.farmacia.actualizar_precio_medicamento(
            m.id_medicamento, 6500
        )
        self.assertEqual(devuelto.precio, 6500)  # lo que muestra la pantalla
        self.assertEqual(self.leer(m).precio, 6500)  # lo que quedó guardado

    def test_actualizar_precio_invalido_no_cambia_nada(self) -> None:
        m = self.registrar(precio=5000)
        for precio in (0, -1, 99.9, True):
            with self.subTest(precio=precio):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.farmacia.actualizar_precio_medicamento(
                        m.id_medicamento, precio
                    )
        self.assertEqual(self.leer(m).precio, 5000)  # sigue el precio anterior

    def test_actualizar_precio_medicamento_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.farmacia.actualizar_precio_medicamento(99, 6500)

    # ---------- Reponer stock (la ÚNICA forma de subir el stock) ----------

    def test_reponer_stock_suma(self) -> None:
        m = self.registrar(stock=10)
        devuelto = self.servicio.farmacia.reponer_stock_medicamento(m.id_medicamento, 5)
        self.assertEqual(devuelto.stock, 15)
        self.assertEqual(self.leer(m).stock, 15)

    def test_reponer_cantidad_invalida_no_cambia_nada(self) -> None:
        m = self.registrar(stock=10)
        # 0 o negativo no se permite: un negativo serviría para BAJAR el stock
        # saltándose el flujo de la consulta
        for cantidad in (0, -5, 2.5, "5", True):
            with self.subTest(cantidad=cantidad):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.farmacia.reponer_stock_medicamento(
                        m.id_medicamento, cantidad
                    )
        self.assertEqual(self.leer(m).stock, 10)

    def test_reponer_stock_medicamento_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.farmacia.reponer_stock_medicamento(99, 5)

    def test_servicio_no_tiene_metodo_para_descontar_stock(self) -> None:
        # Decisión de diseño: el stock SOLO baja al completar una consulta
        self.assertFalse(hasattr(self.servicio, "descontar_stock_medicamento"))


# ======================================================================
# BASE COMÚN PARA LOS TESTS DE CONSULTAS (bloques 5 y 6)
# ======================================================================
class BaseConsultas(unittest.TestCase):
    """Arma un escenario completo listo para agendar consultas.

    No tiene métodos test_: solo prepara datos. Las clases de abajo heredan
    de ella y así no repiten este setUp (DRY).
    """

    def setUp(self) -> None:
        self.servicio = crear_servicio(self, self.crear_feriados())
        self.dueno = self.servicio.propietarios.registrar_propietario(
            RUT_1, "Ana", "Pérez", "912345678", "Los Ángeles"
        )
        # Veterinario general que atiende PERROS (no exóticos)
        self.vet = self.servicio.veterinarios.registrar_veterinario(
            RUT_2, "Carlos", "Soto", "987654321", [ESPECIALIDAD_GENERAL]
        )
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            self.vet.id_veterinario, ESPECIE_PERRO
        )
        self.perro = self.servicio.mascotas.registrar_mascota(
            "Firulais", hace_anios(3), RAZA_PERRO, self.dueno.id_propietario
        )
        self.conejo = self.servicio.mascotas.registrar_mascota(
            "Tambor", hace_anios(1), RAZA_CONEJO, self.dueno.id_propietario
        )
        self.amoxicilina = self.servicio.farmacia.registrar_medicamento(
            "Amoxicilina", 5000, 10
        )
        self.meloxicam = self.servicio.farmacia.registrar_medicamento(
            "Meloxicam", 3000, 4
        )

    def crear_feriados(self) -> FeriadoService:
        """Sin feriados (TestAgendarEnFeriado lo cambia por unos simulados)."""
        return crear_feriado_service()

    def agendar(self, **cambios):
        """Agenda una consulta válida por defecto (Firulais, hoy, $20.000)."""
        datos = {
            "id_mascota": self.perro.id_mascota,
            "id_veterinario": self.vet.id_veterinario,
            "fecha_consulta": date.today(),
            "motivo": "Control anual",
            "valor_base": 20000,
        }
        datos.update(cambios)
        return self.servicio.consultas.agendar_consulta(**datos)

    def consulta_en_atencion(self):
        """Agenda una consulta y le registra el detalle -> queda EN_ATENCION."""
        consulta = self.agendar()
        self.servicio.consultas.agregar_detalle_consulta(
            consulta.id_consulta, "Otitis leve", "Limpieza y antibiótico"
        )
        return self.leer(consulta)

    # ---------- Volver a leer: lo que quedó GUARDADO en la BD ----------
    # Un objeto leído antes NO se entera de los cambios posteriores (es una
    # "fotocopia" vieja). Para revisar el resultado hay que leer de nuevo.

    def leer(self, consulta: Consulta) -> Consulta:
        leida = self.servicio.consultas.buscar_consulta_por_id(consulta.id_consulta)
        assert leida is not None
        return leida

    def recetas_de(self, consulta: Consulta) -> list:
        detalle = self.leer(consulta).detalle
        assert detalle is not None
        return detalle.recetas

    def receta(self, consulta: Consulta, receta: RecetaMedica) -> RecetaMedica:
        for r in self.recetas_de(consulta):
            if r.id_receta_medica == receta.id_receta_medica:
                return r
        raise AssertionError("La receta ya no está en la consulta")

    def stock(self, medicamento: Medicamento) -> int:
        leido = self.servicio.farmacia.buscar_medicamento_por_id(
            medicamento.id_medicamento
        )
        assert leido is not None
        return leido.stock

    def stocks(self) -> tuple:
        """(stock de Amoxicilina, stock de Meloxicam), leídos de la BD."""
        return self.stock(self.amoxicilina), self.stock(self.meloxicam)

    def consultas_de(self, mascota: Mascota) -> list:
        leida = self.servicio.mascotas.buscar_mascota_por_id(mascota.id_mascota)
        assert leida is not None
        return leida.consultas

    def recetar(
        self, consulta, medicamento=None, cantidad=2, instrucciones="1 c/12h"
    ):
        """Agrega una receta (por defecto 2 Amoxicilinas) a la consulta."""
        if medicamento is None:
            medicamento = self.amoxicilina
        return self.servicio.consultas.agregar_receta_a_consulta(
            consulta.id_consulta, medicamento.id_medicamento, cantidad, instrucciones
        )


# ======================================================================
# 5a. AGENDAR CONSULTA
# ======================================================================
class TestAgendarConsulta(BaseConsultas):

    def test_agendar_consulta_valida(self) -> None:
        c = self.agendar()
        self.assertEqual(c.id_consulta, 1)
        self.assertEqual(self.leer(c).estado, EstadoConsulta.AGENDADA)  # nace AGENDADA
        self.assertIs(c.tiene_detalle(), False)  # todavía sin detalle clínico
        with self.assertRaises(DatosInvalidosError):
            c.detalle  # nunca devuelve None: avisa que no hay
        self.assertEqual(ids(c.veterinario), ids(self.vet))
        # Quedó enlazada a la mascota y guardada en el servicio
        self.assertEqual(ids(self.consultas_de(self.perro)), ids([c]))
        self.assertEqual(ids(self.servicio.consultas.listar_consultas()), ids([c]))
        # La lista de mascotas también trae el historial de cada una
        mascotas = {m.nombre: m for m in self.servicio.mascotas.listar_mascotas()}
        self.assertEqual(ids(mascotas["Firulais"].consultas), ids([c]))
        self.assertEqual(mascotas["Tambor"].consultas, [])

    def test_fecha_hoy_o_futura_es_valida(self) -> None:
        self.agendar(fecha_consulta=date.today())
        self.agendar(fecha_consulta=date.today() + timedelta(days=30))
        self.assertEqual(len(self.consultas_de(self.perro)), 2)

    def test_fecha_pasada_se_rechaza(self) -> None:
        with self.assertRaises(OperacionInvalidaError):
            self.agendar(fecha_consulta=date.today() - timedelta(days=1))

    def test_valor_base_cero_es_valido(self) -> None:
        # Ej: control post-operatorio sin costo
        self.assertEqual(self.agendar(valor_base=0).valor_base, 0)

    def test_datos_invalidos(self) -> None:
        casos = [
            {"motivo": ""},
            {"motivo": "   "},
            {"motivo": None},
            {"valor_base": -1},
            {"valor_base": 1500.5},
            {"valor_base": True},
            {"fecha_consulta": datetime.now()},
            {"fecha_consulta": "2030-01-01"},
        ]
        for cambio in casos:
            with self.subTest(**cambio):
                with self.assertRaises(DatosInvalidosError):
                    self.agendar(**cambio)

    def test_mascota_o_veterinario_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.agendar(id_mascota=99)
        with self.assertRaises(ElementoNoEncontradoError):
            self.agendar(id_veterinario=99)

    def test_veterinario_que_no_atiende_la_especie(self) -> None:
        # self.vet atiende perros, pero NO conejos
        with self.assertRaises(OperacionInvalidaError):
            self.agendar(id_mascota=self.conejo.id_mascota)

    def test_agendar_fallido_no_deja_nada_a_medias(self) -> None:
        with self.assertRaises(OperacionInvalidaError):
            self.agendar(id_mascota=self.conejo.id_mascota)
        self.assertEqual(self.consultas_de(self.conejo), [])
        self.assertEqual(self.servicio.consultas.listar_consultas(), [])
        self.assertEqual(self.agendar().id_consulta, 1)  # no gastó ID

    def test_buscar_consulta_por_id(self) -> None:
        c = self.agendar()
        self.assertEqual(ids(self.servicio.consultas.buscar_consulta_por_id(1)), ids(c))
        self.assertIsNone(self.servicio.consultas.buscar_consulta_por_id(99))


# ======================================================================
# 5a-bis. AGENDAR EN FERIADO (API 3): se pregunta, no se bloquea
# ======================================================================
EN_10_DIAS = date.today() + timedelta(days=10)
EN_20_DIAS = date.today() + timedelta(days=20)


def ids(valor):
    """Para comparar como la BD, por ID: un objeto -> su ID; una lista o tupla
    -> lista de IDs; textos y números quedan igual. (Cada lectura arma objetos
    nuevos, así que comparar los objetos mismos daría siempre distinto.)"""
    if isinstance(valor, (list, tuple)):
        return [ids(v) for v in valor]
    for nombre in (
        "id_propietario",
        "id_veterinario",
        "id_mascota",
        "id_consulta",
        "id_detalle",
        "id_receta_medica",
        "id_medicamento",
        "id_especie",
        "id_especialidad",
    ):
        if hasattr(valor, nombre):
            return getattr(valor, nombre)
    return valor


class TestAgendarEnFeriado(BaseConsultas):
    """En 10 días hay un feriado normal y en 20 uno irrenunciable (simulados)."""

    def crear_feriados(self) -> FeriadoService:
        self.feriado_normal = Feriado(EN_10_DIAS, "Feriado de prueba", False)
        self.irrenunciable = Feriado(EN_20_DIAS, "Feriado irrenunciable", True)
        # Cliente simulado guardado en self: un test puede "cortar internet"
        self.cliente_feriados = mock.Mock(spec=FeriadosCliente)
        self.cliente_feriados.obtener_feriados.side_effect = lambda anio: [
            feriado
            for feriado in (self.feriado_normal, self.irrenunciable)
            if feriado.fecha.year == anio
        ]
        return FeriadoService(self.cliente_feriados)

    def test_feriado_sin_confirmar_se_rechaza_y_no_guarda_nada(self) -> None:
        with self.assertRaises(OperacionInvalidaError) as contexto:
            self.agendar(fecha_consulta=EN_10_DIAS)
        mensaje = str(contexto.exception)
        self.assertIn("Feriado de prueba", mensaje)
        self.assertIn(EN_10_DIAS.strftime("%d-%m-%Y"), mensaje)
        self.assertIn("Confirme", mensaje)
        self.assertEqual(self.servicio.consultas.listar_consultas(), [])
        self.assertEqual(self.agendar().id_consulta, 1)  # no gastó ID

    def test_feriado_confirmado_se_agenda(self) -> None:
        consulta = self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=True)
        self.assertEqual(self.leer(consulta).fecha_consulta, EN_10_DIAS)

    def test_irrenunciable_tambien_se_pregunta_y_no_se_bloquea(self) -> None:
        # Decidido con Fer: si hay quien atienda, se agenda igual
        with self.assertRaises(OperacionInvalidaError) as contexto:
            self.agendar(fecha_consulta=EN_20_DIAS)
        self.assertIn("feriado irrenunciable", str(contexto.exception))
        consulta = self.agendar(fecha_consulta=EN_20_DIAS, confirmar_feriado=True)
        self.assertEqual(self.leer(consulta).fecha_consulta, EN_20_DIAS)

    def test_dia_normal_no_necesita_confirmar(self) -> None:
        self.agendar(fecha_consulta=EN_10_DIAS - timedelta(days=1))
        # Confirmar en un día normal no cambia nada
        self.agendar(fecha_consulta=date.today(), confirmar_feriado=True)
        self.assertEqual(len(self.servicio.consultas.listar_consultas()), 2)

    def test_confirmar_solo_acepta_true(self) -> None:
        # "s" o 1 no son una confirmación (la pantalla manda True)
        for valor in ("s", 1, "True", None):
            with self.subTest(valor=valor):
                with self.assertRaises(OperacionInvalidaError):
                    self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=valor)

    def test_sin_internet_se_agenda_igual(self) -> None:
        # Decidido con Fer: no se deja sin atención a un animal por la API
        self.cliente_feriados.obtener_feriados.side_effect = ServicioExternoError(
            "El servicio de feriados no respondió a tiempo."
        )
        consulta = self.agendar(fecha_consulta=EN_10_DIAS)
        self.assertEqual(self.leer(consulta).fecha_consulta, EN_10_DIAS)

    def test_las_otras_reglas_van_antes_que_el_feriado(self) -> None:
        # Fecha pasada o vet que no atiende la especie: falla igual aunque
        # se confirme el feriado
        with self.assertRaises(OperacionInvalidaError):
            self.agendar(
                id_mascota=self.conejo.id_mascota,
                fecha_consulta=EN_10_DIAS,
                confirmar_feriado=True,
            )

    def test_consultar_feriado_para_la_pantalla(self) -> None:
        feriado = self.servicio.consultas.consultar_feriado(EN_20_DIAS)
        assert feriado is not None
        self.assertEqual(feriado.nombre, "Feriado irrenunciable")
        self.assertIs(feriado.irrenunciable, True)
        self.assertIsNone(self.servicio.consultas.consultar_feriado(date.today()))

    # --- Opción 3 del menú: revisar la agenda contra los feriados ---

    def test_revisar_lista_solo_las_agendadas_en_feriado_por_fecha(self) -> None:
        irrenunciable = self.agendar(fecha_consulta=EN_20_DIAS, confirmar_feriado=True)
        self.agendar(fecha_consulta=date.today())  # día normal: no sale
        normal = self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=True)
        revision = self.servicio.consultas.revisar_consultas_en_feriados()
        # Ordenadas por fecha, no por orden de agendado
        self.assertEqual(
            ids([(c, f.nombre) for c, f in revision.en_feriado]),
            ids(
                [
                    (normal, "Feriado de prueba"),
                    (irrenunciable, "Feriado irrenunciable"),
                ]
            ),
        )
        self.assertEqual(revision.sin_verificar, ())

    def test_revisar_mismo_dia_ordena_por_numero(self) -> None:
        primera = self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=True)
        segunda = self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=True)
        revision = self.servicio.consultas.revisar_consultas_en_feriados()
        self.assertEqual(
            ids([c for c, _ in revision.en_feriado]), ids([primera, segunda])
        )

    def test_revisar_ignora_canceladas_y_en_atencion(self) -> None:
        cancelada = self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=True)
        self.servicio.consultas.cancelar_consulta(cancelada.id_consulta)
        en_atencion = self.agendar(fecha_consulta=EN_20_DIAS, confirmar_feriado=True)
        self.servicio.consultas.agregar_detalle_consulta(
            en_atencion.id_consulta, "Otitis leve", "Limpieza"
        )
        revision = self.servicio.consultas.revisar_consultas_en_feriados()
        self.assertEqual(revision.en_feriado, ())

    def test_revisar_sin_consultas_no_sale_a_internet(self) -> None:
        revision = self.servicio.consultas.revisar_consultas_en_feriados()
        self.assertEqual((revision.en_feriado, revision.sin_verificar), ((), ()))
        self.cliente_feriados.obtener_feriados.assert_not_called()

    def test_revisar_sin_internet_las_deja_sin_verificar(self) -> None:
        # Internet caído desde antes de agendar (si no, el año queda en memoria)
        self.cliente_feriados.obtener_feriados.side_effect = ServicioExternoError(
            "Sin conexión."
        )
        consulta = self.agendar(fecha_consulta=EN_10_DIAS)
        revision = self.servicio.consultas.revisar_consultas_en_feriados()
        self.assertEqual(revision.en_feriado, ())
        self.assertEqual(ids(revision.sin_verificar), ids((consulta,)))

    def test_revisar_un_anio_desconocido_no_tumba_la_lista(self) -> None:
        # 2150: fuera del rango de la API -> solo ESA queda sin verificar
        lejana = self.agendar(fecha_consulta=date(2150, 1, 2))
        en_feriado = self.agendar(fecha_consulta=EN_10_DIAS, confirmar_feriado=True)
        revision = self.servicio.consultas.revisar_consultas_en_feriados()
        self.assertEqual(ids([c for c, _ in revision.en_feriado]), ids([en_feriado]))
        self.assertEqual(ids(revision.sin_verificar), ids((lejana,)))

    def test_consultar_feriado_sin_internet_avisa(self) -> None:
        # La pantalla necesita saber "no sé" para mostrar el aviso
        self.cliente_feriados.obtener_feriados.side_effect = ServicioExternoError(
            "Sin conexión."
        )
        with self.assertRaises(ServicioExternoError):
            self.servicio.consultas.consultar_feriado(EN_10_DIAS)


# ======================================================================
# 5b. DETALLE CLÍNICO (diagnóstico y tratamiento)
# ======================================================================
class TestDetalleConsulta(BaseConsultas):

    def test_registrar_detalle_inicia_la_atencion(self) -> None:
        c = self.agendar()
        d = self.servicio.consultas.agregar_detalle_consulta(
            c.id_consulta, "Otitis leve", "Limpieza"
        )
        self.assertEqual(d.id_detalle, 1)
        self.assertEqual(ids(self.leer(c).detalle), ids(d))
        self.assertEqual(self.leer(c).estado, EstadoConsulta.EN_ATENCION)  # cambió solo
        self.assertEqual(d.recetas, [])

    def test_detalle_se_registra_una_sola_vez(self) -> None:
        c = self.consulta_en_atencion()
        detalle_original = c.detalle
        with self.assertRaises(ElementoDuplicadoError):
            self.servicio.consultas.agregar_detalle_consulta(
                c.id_consulta, "Otro", "Otro"
            )
        self.assertEqual(
            ids(self.leer(c).detalle), ids(detalle_original)
        )  # no se reemplazó

    def test_no_se_registra_detalle_en_consulta_cancelada(self) -> None:
        c = self.agendar()
        self.servicio.consultas.cancelar_consulta(c.id_consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.consultas.agregar_detalle_consulta(
                c.id_consulta, "Otitis", "Limpieza"
            )

    def test_datos_en_blanco_no_cambian_la_consulta(self) -> None:
        c = self.agendar()
        casos = [("", "Limpieza"), ("Otitis", "   "), (None, "Limpieza")]
        for diagnostico, tratamiento in casos:
            with self.subTest(diagnostico=diagnostico, tratamiento=tratamiento):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.consultas.agregar_detalle_consulta(
                        c.id_consulta, diagnostico, tratamiento
                    )
        self.assertIs(self.leer(c).tiene_detalle(), False)
        self.assertEqual(self.leer(c).estado, EstadoConsulta.AGENDADA)  # sigue igual

    def test_consulta_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.consultas.agregar_detalle_consulta(99, "Otitis", "Limpieza")


# ======================================================================
# 5c. RECETAS (solo mientras la consulta está EN_ATENCION)
# ======================================================================
class TestRecetas(BaseConsultas):

    # ---------- Agregar ----------

    def test_agregar_receta(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, cantidad=2)
        self.assertEqual(r.id_receta_medica, 1)
        self.assertEqual(ids(self.recetas_de(c)), ids([r]))

    def test_agregar_receta_no_descuenta_stock(self) -> None:
        # El stock baja recién al COMPLETAR la consulta (bloque 6)
        c = self.consulta_en_atencion()
        self.recetar(c, cantidad=3)
        self.assertEqual(self.stock(self.amoxicilina), 10)

    def test_se_puede_recetar_mas_que_el_stock(self) -> None:
        # Recetar no se bloquea por stock: se revisa al completar
        # (así se puede reponer stock mientras el paciente espera)
        c = self.consulta_en_atencion()
        self.recetar(c, cantidad=50)
        self.assertEqual(self.stock(self.amoxicilina), 10)

    def test_no_se_receta_en_consulta_agendada(self) -> None:
        c = self.agendar()  # sin detalle -> todavía AGENDADA
        with self.assertRaises(OperacionInvalidaError):
            self.recetar(c)

    def test_no_se_receta_en_consulta_completada_o_cancelada(self) -> None:
        completada = self.consulta_en_atencion()
        self.servicio.consultas.finalizar_consulta(completada.id_consulta)
        cancelada = self.consulta_en_atencion()
        self.servicio.consultas.cancelar_consulta(cancelada.id_consulta)
        for c in (completada, cancelada):
            with self.subTest(estado=self.leer(c).estado.value):
                with self.assertRaises(OperacionInvalidaError):
                    self.recetar(c)

    def test_medicamento_inexistente(self) -> None:
        c = self.consulta_en_atencion()
        with self.assertRaises(ElementoNoEncontradoError) as error:
            self.servicio.consultas.agregar_receta_a_consulta(
                c.id_consulta, 99, 1, "1 c/12h"
            )
        self.assertIn("El medicamento con ID 99", str(error.exception))

    def test_datos_invalidos_no_agregan_receta(self) -> None:
        c = self.consulta_en_atencion()
        casos = [
            (0, "1 c/12h"),  # cantidad 0
            (-1, "1 c/12h"),  # negativa
            (1.5, "1 c/12h"),  # con decimales
            (True, "1 c/12h"),  # booleano
            (2, ""),  # instrucciones en blanco
        ]
        for cantidad, instrucciones in casos:
            with self.subTest(cantidad=cantidad, instrucciones=instrucciones):
                with self.assertRaises(DatosInvalidosError):
                    self.recetar(c, cantidad=cantidad, instrucciones=instrucciones)
        self.assertEqual(self.recetas_de(c), [])
        self.assertEqual(self.recetar(c).id_receta_medica, 1)  # no gastó ID

    # ---------- Modificar ----------

    def test_modificar_receta(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, cantidad=2, instrucciones="1 c/12h")
        self.servicio.consultas.modificar_receta_de_consulta(
            c.id_consulta, r.id_receta_medica, 4, "1 c/8h"
        )
        guardada = self.receta(c, r)
        self.assertEqual((guardada.cantidad, guardada.instrucciones), (4, "1 c/8h"))

    def test_modificar_con_datos_invalidos_no_cambia_nada(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, cantidad=2, instrucciones="1 c/12h")
        # Cantidad VÁLIDA + instrucciones vacías: no debe quedar la cantidad
        # nueva a medias (el modelo deshace el cambio)
        for cantidad, instrucciones in [(0, "1 c/8h"), (5, ""), (5, "   ")]:
            with self.subTest(cantidad=cantidad, instrucciones=instrucciones):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.consultas.modificar_receta_de_consulta(
                        c.id_consulta, r.id_receta_medica, cantidad, instrucciones
                    )
        guardada = self.receta(c, r)
        self.assertEqual((guardada.cantidad, guardada.instrucciones), (2, "1 c/12h"))

    def test_no_se_modifica_receta_de_otra_consulta(self) -> None:
        # Seguridad: no se puede tocar la receta de OTRA consulta cambiando el ID
        c1 = self.consulta_en_atencion()
        c2 = self.consulta_en_atencion()
        receta_de_c1 = self.recetar(c1, cantidad=2)
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.consultas.modificar_receta_de_consulta(
                c2.id_consulta, receta_de_c1.id_receta_medica, 9, "x"
            )
        self.assertEqual(self.receta(c1, receta_de_c1).cantidad, 2)

    def test_no_se_modifica_receta_en_consulta_completada(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, cantidad=2)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.consultas.modificar_receta_de_consulta(
                c.id_consulta, r.id_receta_medica, 9, "x"
            )
        self.assertEqual(self.receta(c, r).cantidad, 2)

    # ---------- Anular ----------

    def test_anular_receta(self) -> None:
        c = self.consulta_en_atencion()
        r1 = self.recetar(c, self.amoxicilina)
        r2 = self.recetar(c, self.meloxicam)
        self.servicio.consultas.anular_receta_de_consulta(
            c.id_consulta, r1.id_receta_medica
        )
        self.assertEqual(ids(self.recetas_de(c)), ids([r2]))

    def test_no_se_anula_receta_de_otra_consulta_ni_inexistente(self) -> None:
        c1 = self.consulta_en_atencion()
        c2 = self.consulta_en_atencion()
        receta_de_c1 = self.recetar(c1)
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.consultas.anular_receta_de_consulta(
                c2.id_consulta, receta_de_c1.id_receta_medica
            )
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.consultas.anular_receta_de_consulta(c1.id_consulta, 99)
        self.assertEqual(ids(self.recetas_de(c1)), ids([receta_de_c1]))

    def test_no_se_anula_receta_en_consulta_completada(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.consultas.anular_receta_de_consulta(
                c.id_consulta, r.id_receta_medica
            )

    # ---------- IDs de receta ----------

    def test_receta_recibe_id_al_agregarse_y_no_se_reutiliza(self) -> None:
        c = self.consulta_en_atencion()
        r1 = self.recetar(c)
        self.assertEqual(r1.id_receta_medica, 1)  # ya tiene ID, sin completar
        self.servicio.consultas.anular_receta_de_consulta(
            c.id_consulta, r1.id_receta_medica
        )
        # Como el AUTOINCREMENT de una BD: el 1 anulado no se vuelve a usar
        self.assertEqual(self.recetar(c).id_receta_medica, 2)


# ======================================================================
# 6a. ESTADOS DE LA CONSULTA (máquina de estados)
# ======================================================================
class TestEstadosConsulta(BaseConsultas):

    def crear_en_estado(self, estado: EstadoConsulta):
        """Devuelve una consulta en el estado pedido, pasando por el flujo real."""
        if estado == EstadoConsulta.AGENDADA:
            return self.agendar()
        consulta = self.consulta_en_atencion()
        if estado == EstadoConsulta.COMPLETADA:
            self.servicio.consultas.finalizar_consulta(consulta.id_consulta)
        elif estado == EstadoConsulta.CANCELADA:
            self.servicio.consultas.cancelar_consulta(consulta.id_consulta)
        return self.leer(consulta)

    def test_tabla_completa_de_transiciones(self) -> None:
        # Las 16 combinaciones (4 estados x 4 destinos). Solo estas 4 se permiten:
        A, E, C, X = (
            EstadoConsulta.AGENDADA,
            EstadoConsulta.EN_ATENCION,
            EstadoConsulta.COMPLETADA,
            EstadoConsulta.CANCELADA,
        )
        permitidas = {(E, C), (E, X), (A, X)}
        # (A, E) también es válida, pero SOLO con detalle: se prueba aparte
        for origen in EstadoConsulta:
            consulta = self.crear_en_estado(origen)
            for destino in EstadoConsulta:
                with self.subTest(origen=origen.value, destino=destino.value):
                    esperado = (origen, destino) in permitidas
                    self.assertEqual(consulta.puede_cambiar_a(destino), esperado)

    def test_en_atencion_exige_detalle(self) -> None:
        # Sin detalle no puede empezar la atención; con detalle sí
        consulta = self.agendar()
        self.assertFalse(consulta.puede_cambiar_a(EstadoConsulta.EN_ATENCION))
        self.servicio.consultas.agregar_detalle_consulta(
            consulta.id_consulta, "Otitis", "x"
        )
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.EN_ATENCION)

    def test_no_se_completa_una_consulta_agendada(self) -> None:
        c = self.agendar()
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.leer(c).estado, EstadoConsulta.AGENDADA)

    def test_cancelar_desde_agendada_o_en_atencion(self) -> None:
        for estado in (EstadoConsulta.AGENDADA, EstadoConsulta.EN_ATENCION):
            with self.subTest(desde=estado.value):
                c = self.crear_en_estado(estado)
                self.servicio.consultas.cancelar_consulta(c.id_consulta)
                self.assertEqual(self.leer(c).estado, EstadoConsulta.CANCELADA)

    def test_estados_finales_no_cambian(self) -> None:
        # COMPLETADA y CANCELADA son finales: ni completar ni cancelar de nuevo
        acciones = (
            self.servicio.consultas.finalizar_consulta,
            self.servicio.consultas.cancelar_consulta,
        )
        for estado in (EstadoConsulta.COMPLETADA, EstadoConsulta.CANCELADA):
            c = self.crear_en_estado(estado)
            for accion in acciones:
                with self.subTest(estado=estado.value, accion=accion.__name__):
                    with self.assertRaises(OperacionInvalidaError):
                        accion(c.id_consulta)
                    self.assertEqual(self.leer(c).estado, estado)  # no cambió

    def test_consulta_inexistente(self) -> None:
        acciones = (
            self.servicio.consultas.finalizar_consulta,
            self.servicio.consultas.cancelar_consulta,
        )
        for accion in acciones:
            with self.subTest(accion=accion.__name__):
                with self.assertRaises(ElementoNoEncontradoError):
                    accion(99)


# ======================================================================
# 6b. COMPLETAR CONSULTA (único momento en que baja el stock)
# ======================================================================
class TestTablasDeConsultas(BaseConsultas):
    """Lo que usan las tablas de consultas: la BD filtra por estado y trae
    dueño y mascota SOLO de las consultas que se muestran."""

    def test_listar_consultas_filtra_por_estado(self) -> None:
        agendada = self.agendar()
        en_atencion = self.consulta_en_atencion()
        cancelada = self.agendar()
        self.servicio.consultas.cancelar_consulta(cancelada.id_consulta)
        listar = self.servicio.consultas.listar_consultas
        self.assertEqual(ids(listar()), ids([agendada, en_atencion, cancelada]))
        self.assertEqual(ids(listar(EstadoConsulta.AGENDADA)), ids([agendada]))
        self.assertEqual(
            ids(listar(EstadoConsulta.EN_ATENCION, EstadoConsulta.CANCELADA)),
            ids([en_atencion, cancelada]),
        )
        self.assertEqual(listar(EstadoConsulta.COMPLETADA), [])

    def test_duenos_y_mascotas_solo_de_las_consultas_pedidas(self) -> None:
        pedro = self.servicio.propietarios.registrar_propietario(
            RUT_3, "Pedro", "Rojas", "987654321", "Talca"
        )
        rocky = self.servicio.mascotas.registrar_mascota(
            "Rocky", hace_anios(2), RAZA_PERRO, pedro.id_propietario
        )
        de_firulais = self.agendar()
        de_rocky = self.agendar(id_mascota=rocky.id_mascota)

        fichas = self.servicio.consultas.duenos_y_mascotas_de([de_rocky])
        self.assertEqual(list(fichas), [de_rocky.id_consulta])  # Firulais no
        dueno, mascota = fichas[de_rocky.id_consulta]
        self.assertEqual(dueno.nombre_completo, "Pedro Rojas")
        self.assertEqual(mascota.nombre, "Rocky")

        # Cada consulta con SU dueño (no el mismo para todas)
        ambas = self.servicio.consultas.duenos_y_mascotas_de([de_firulais, de_rocky])
        self.assertEqual(
            [ambas[c.id_consulta][0].nombre_completo for c in (de_firulais, de_rocky)],
            ["Ana Pérez", "Pedro Rojas"],
        )
        self.assertEqual(self.servicio.consultas.duenos_y_mascotas_de([]), {})


class TestCompletarConsulta(BaseConsultas):

    def test_completar_descuenta_stock(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=3)
        self.recetar(c, self.meloxicam, cantidad=1)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.leer(c).estado, EstadoConsulta.COMPLETADA)
        self.assertEqual(self.stocks(), (7, 3))

    def test_completar_sin_recetas(self) -> None:
        c = self.consulta_en_atencion()
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.leer(c).estado, EstadoConsulta.COMPLETADA)
        self.assertEqual(self.stock(self.amoxicilina), 10)

    def test_stock_exacto_alcanza(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=10)  # hay justo 10
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.stock(self.amoxicilina), 0)

    def test_sin_stock_no_completa_ni_descuenta_nada(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=50)  # hay 10 -> falta
        self.recetar(c, self.meloxicam, cantidad=2)  # hay 4  -> alcanza
        with self.assertRaises(StockInsuficienteError) as error:
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        # El mensaje dice QUÉ falta, cuánto se pide y cuánto hay
        self.assertIn("AMOXICILINA (se piden 50, hay 10)", str(error.exception))
        self.assertNotIn("MELOXICAM", str(error.exception))
        # Todo o nada: la consulta sigue abierta y NINGÚN stock cambió
        self.assertEqual(self.leer(c).estado, EstadoConsulta.EN_ATENCION)
        self.assertEqual(self.stocks(), (10, 4))

    def test_las_recetas_siguen_con_su_id_si_falta_stock(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, cantidad=50)
        with self.assertRaises(StockInsuficienteError):
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(ids(self.recetas_de(c)), ids([r]))
        self.assertEqual(r.id_receta_medica, 1)
        # El precio se congela recién al cobrar (antes no existe)
        self.assertIs(self.receta(c, r).fue_despachada, False)
        with self.assertRaises(DatosInvalidosError):
            self.receta(c, r).precio_cobrado

    def test_stock_se_suma_por_medicamento(self) -> None:
        # Dos recetas de 3 Meloxicam: cada una alcanza (hay 4), pero JUNTAS piden 6
        c = self.consulta_en_atencion()
        self.recetar(c, self.meloxicam, cantidad=3)
        self.recetar(c, self.meloxicam, cantidad=3)
        with self.assertRaises(StockInsuficienteError) as error:
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertIn("MELOXICAM (se piden 6, hay 4)", str(error.exception))
        self.assertEqual(self.stock(self.meloxicam), 4)

    def test_reponer_stock_y_reintentar(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, cantidad=50)
        with self.assertRaises(StockInsuficienteError):
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.servicio.farmacia.reponer_stock_medicamento(
            self.amoxicilina.id_medicamento, 40
        )
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.stock(self.amoxicilina), 0)

    def test_corregir_receta_y_reintentar(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, cantidad=50)
        with self.assertRaises(StockInsuficienteError):
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.servicio.consultas.modificar_receta_de_consulta(
            c.id_consulta, r.id_receta_medica, 5, "1 c/12h"
        )
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.stock(self.amoxicilina), 5)

    def test_completar_dos_veces_no_descuenta_doble(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, cantidad=3)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertEqual(self.stock(self.amoxicilina), 7)  # se descontó UNA vez

    def test_cancelar_no_toca_stock(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, cantidad=3)
        self.servicio.consultas.cancelar_consulta(c.id_consulta)
        self.assertEqual(self.stock(self.amoxicilina), 10)


# ======================================================================
# 6c. FACTURACIÓN (costo de consulta, precio congelado e historial)
# ======================================================================
class TestFacturacion(BaseConsultas):

    def subir_precio_amoxicilina(self, nuevo_precio: int) -> None:
        self.servicio.farmacia.actualizar_precio_medicamento(
            self.amoxicilina.id_medicamento, nuevo_precio
        )

    def test_costo_total_consulta(self) -> None:
        # 20.000 (base) + 2 x 5.000 (Amoxicilina) + 1 x 3.000 (Meloxicam) = 33.000
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=2)
        self.recetar(c, self.meloxicam, cantidad=1)
        self.assertEqual(
            self.servicio.consultas.calcular_costo_consulta(c.id_consulta), 33000
        )

    def test_costo_sin_recetas_es_el_valor_base(self) -> None:
        c = self.agendar(valor_base=15000)
        self.assertEqual(
            self.servicio.consultas.calcular_costo_consulta(c.id_consulta), 15000
        )
        self.assertEqual(self.leer(c).calcular_costo_medicamentos(), 0)

    def test_desglose_atencion_mas_medicamentos(self) -> None:
        # Como una boleta: $20.000 atención + (2 x $5.000 + 1 x $3.000)
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=2)
        self.recetar(c, self.meloxicam, cantidad=1)
        leida = self.leer(c)
        self.assertEqual(leida.valor_base, 20000)
        self.assertEqual(leida.calcular_costo_medicamentos(), 13000)
        self.assertEqual(leida.calcular_costo_total_consulta(), 33000)

    def test_costo_consulta_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.consultas.calcular_costo_consulta(99)

    def test_antes_de_completar_el_costo_usa_el_precio_actual(self) -> None:
        # Mientras está EN_ATENCION el costo es un presupuesto
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=2)
        self.subir_precio_amoxicilina(6000)
        self.assertEqual(
            self.servicio.consultas.calcular_costo_consulta(c.id_consulta), 32000
        )

    def test_precio_queda_congelado_al_completar(self) -> None:
        c = self.consulta_en_atencion()
        r = self.recetar(c, self.amoxicilina, cantidad=2)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.assertTrue(self.receta(c, r).fue_despachada)
        self.assertEqual(self.receta(c, r).precio_cobrado, 5000)
        # Subir el precio DESPUÉS no cambia lo que ya se cobró
        self.subir_precio_amoxicilina(9000)
        self.assertEqual(
            self.servicio.consultas.calcular_costo_consulta(c.id_consulta), 30000
        )

    def test_historial_suma_solo_consultas_completadas(self) -> None:
        # Segunda mascota del mismo dueño (otro perro, para que Carlos la atienda)
        rex = self.servicio.mascotas.registrar_mascota(
            "Rex", hace_anios(5), RAZA_PERRO, self.dueno.id_propietario
        )
        completada_1 = self.agendar(valor_base=20000)  # Firulais
        completada_2 = self.agendar(id_mascota=rex.id_mascota, valor_base=10000)
        cancelada = self.agendar(valor_base=99000)
        self.agendar(valor_base=50000)  # queda AGENDADA: no se cobra

        for c in (completada_1, completada_2):
            self.servicio.consultas.agregar_detalle_consulta(
                c.id_consulta, "Control", "Nada"
            )
        self.recetar(completada_1, self.amoxicilina, cantidad=1)  # + 5.000
        for c in (completada_1, completada_2):
            self.servicio.consultas.finalizar_consulta(c.id_consulta)
        self.servicio.consultas.cancelar_consulta(cancelada.id_consulta)

        # 25.000 (Firulais) + 10.000 (Rex) = 35.000
        total = self.servicio.propietarios.obtener_historial_facturacion(
            self.dueno.id_propietario
        )
        self.assertEqual(total, 35000)

    def test_historial_no_cambia_si_sube_el_precio(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina, cantidad=2)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        id_dueno = self.dueno.id_propietario
        antes = self.servicio.propietarios.obtener_historial_facturacion(id_dueno)
        self.subir_precio_amoxicilina(9000)
        self.assertEqual(
            self.servicio.propietarios.obtener_historial_facturacion(id_dueno), antes
        )

    def test_historial_de_dueno_sin_consultas_es_cero(self) -> None:
        nuevo = self.servicio.propietarios.registrar_propietario(
            RUT_3, "Rosa", "Vega", "933333333", "Los Ángeles"
        )
        self.assertEqual(
            self.servicio.propietarios.obtener_historial_facturacion(
                nuevo.id_propietario
            ),
            0,
        )

    def test_historial_de_propietario_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.propietarios.obtener_historial_facturacion(99)


# ======================================================================
# 6d. RECONSTRUIR UNA CONSULTA DESDE LA BD (lo que hará el ConsultaDAO)
# ======================================================================
class TestReconstruirConsulta(BaseConsultas):
    """El DAO arma los objetos con lo que LEE de la BD, por el constructor.

    Leer una consulta COMPLETADA no puede volver a "atenderla": ni descontar
    stock ni congelar el precio de hoy. Aquí se simula lo que hará el DAO.
    """

    def setUp(self) -> None:
        super().setUp()
        # Como lo leería el DAO HOY: la farmacia subió el precio a 6.000 y quedan 8.
        # La receta se cobró a 5.000 el día que se completó la consulta.
        self.med_leido = Medicamento(1, "AMOXICILINA", 6000, 8)

    def receta_leida(self, precio_cobrado=SIN_COBRAR):
        return RecetaMedica(1, 2, "1 c/12h", self.med_leido, precio_cobrado)

    def consulta_leida(self, estado, detalle=None):
        detalles = () if detalle is None else (detalle,)
        return Consulta(
            1, date(2026, 11, 23), "Control", 10000, self.vet, detalles, estado
        )

    def test_completada_se_lee_sin_volver_a_cobrar(self) -> None:
        recetas = [self.receta_leida(5000)]
        detalle = DetalleConsulta(1, "Otitis", "Antibiótico", recetas)
        c = self.consulta_leida(EstadoConsulta.COMPLETADA, detalle)
        self.assertEqual(c.estado, EstadoConsulta.COMPLETADA)
        self.assertEqual(self.med_leido.stock, 8)  # NO se descontó otra vez
        # 10.000 + 2 x 5.000 (precio congelado, no los 6.000 de hoy)
        self.assertEqual(c.calcular_costo_total_consulta(), 20000)
        # Sigue siendo un estado final: no se puede volver a completar
        self.assertFalse(c.puede_cambiar_a(EstadoConsulta.COMPLETADA))

    def test_completada_se_lee_aunque_hoy_no_haya_stock(self) -> None:
        sin_stock = Medicamento(1, "AMOXICILINA", 6000, 0)
        receta = RecetaMedica(1, 2, "1 c/12h", sin_stock, 5000)
        c = self.consulta_leida(
            EstadoConsulta.COMPLETADA, DetalleConsulta(1, "Otitis", "Nada", [receta])
        )
        self.assertEqual(c.estado, EstadoConsulta.COMPLETADA)
        self.assertEqual(sin_stock.stock, 0)

    def test_en_atencion_leida_sigue_editable(self) -> None:
        detalle = DetalleConsulta(1, "Otitis", "Nada", [self.receta_leida()])
        c = self.consulta_leida(EstadoConsulta.EN_ATENCION, detalle)
        self.assertTrue(c.puede_modificar_recetas())
        # Completarla DESPUÉS de leerla sí despacha (una vez, con el precio de hoy)
        c.cambiar_estado(EstadoConsulta.COMPLETADA)
        self.assertEqual(self.med_leido.stock, 6)
        assert c.detalle is not None
        self.assertEqual(c.detalle.recetas[0].precio_cobrado, 6000)

    def test_combinaciones_validas(self) -> None:
        casos = [
            ("agendada sin detalle", EstadoConsulta.AGENDADA, None),
            ("cancelada sin detalle", EstadoConsulta.CANCELADA, None),
            (
                "cancelada con receta sin cobrar",
                EstadoConsulta.CANCELADA,
                DetalleConsulta(1, "Otitis", "Nada", [self.receta_leida()]),
            ),
            (
                "completada sin recetas",
                EstadoConsulta.COMPLETADA,
                DetalleConsulta(1, "Sano", "Nada"),
            ),
        ]
        for nombre, estado, detalle in casos:
            with self.subTest(nombre):
                c = self.consulta_leida(estado, detalle)
                self.assertEqual(c.estado, estado)
                self.assertIs(c.tiene_detalle(), detalle is not None)
                if detalle is not None:
                    self.assertIs(c.detalle, detalle)

    def test_combinaciones_imposibles_se_rechazan(self) -> None:
        def detalle_con(precio_cobrado):
            receta = self.receta_leida(precio_cobrado)
            return DetalleConsulta(1, "Otitis", "Nada", [receta])

        casos = [
            ("estado como texto", "COMPLETADA", None),
            ("detalle que no es detalle", EstadoConsulta.CANCELADA, "Otitis"),
            ("agendada con detalle", EstadoConsulta.AGENDADA, detalle_con(0)),
            ("en atención sin detalle", EstadoConsulta.EN_ATENCION, None),
            ("completada sin detalle", EstadoConsulta.COMPLETADA, None),
            ("completada sin cobrar", EstadoConsulta.COMPLETADA, detalle_con(0)),
            ("en atención ya cobrada", EstadoConsulta.EN_ATENCION, detalle_con(5000)),
            ("cancelada ya cobrada", EstadoConsulta.CANCELADA, detalle_con(5000)),
        ]
        # 0..1: dos detalles, o una lista en vez de tupla, tampoco
        dos = (detalle_con(0), detalle_con(0))
        malos = ((dos, EstadoConsulta.CANCELADA), ([], EstadoConsulta.AGENDADA))
        for detalles, estado in malos:
            with self.subTest(detalles=detalles):
                with self.assertRaises(DatosInvalidosError):
                    Consulta(1, date.today(), "Control", 1, self.vet, detalles, estado)
        for nombre, estado, detalle in casos:
            with self.subTest(nombre):
                with self.assertRaises(DatosInvalidosError):
                    self.consulta_leida(estado, detalle)

    def test_precio_cobrado_invalido(self) -> None:
        # 0 = SIN_COBRAR (válido); None y False ya no significan "sin cobrar"
        for precio in (None, False, 0.0, -5000, True, "5000", 5000.0):
            with self.subTest(precio=precio):
                with self.assertRaises(DatosInvalidosError):
                    self.receta_leida(precio)

    def test_receta_leida_no_toca_el_medicamento(self) -> None:
        r = self.receta_leida(5000)
        self.assertTrue(r.fue_despachada)
        self.assertEqual(r.precio_unitario, 5000)  # el congelado, no el de hoy
        self.assertEqual((self.med_leido.stock, self.med_leido.precio), (8, 6000))

    def test_detalle_guarda_su_propia_lista_de_recetas(self) -> None:
        lista = [self.receta_leida()]
        detalle = DetalleConsulta(1, "Otitis", "Nada", lista)
        lista.append(self.receta_leida())  # cambiar la lista de afuera...
        self.assertEqual(len(detalle.recetas), 1)  # ...no cambia la del detalle

    def test_detalle_rechaza_algo_que_no_es_receta(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            DetalleConsulta(1, "Otitis", "Nada", ["2 Amoxicilinas"])  # type: ignore

    def test_sin_id_no_existen(self) -> None:
        # El ID es obligatorio: los arma el DAO, ya guardados
        detalle = DetalleConsulta(1, "Otitis", "Nada")
        hoy = date.today()
        for id_malo in (None, 0, True, "1"):
            with self.subTest(id=id_malo):
                with self.assertRaises(DatosInvalidosError):
                    Consulta(id_malo, hoy, "Control", 1, self.vet)  # type: ignore
                with self.assertRaises(DatosInvalidosError):
                    DetalleConsulta(id_malo, "Otitis", "Nada")  # type: ignore
                with self.assertRaises(DatosInvalidosError):
                    RecetaMedica(id_malo, 2, "1 c/12h", self.med_leido)  # type: ignore
        self.assertEqual(detalle.id_detalle, 1)

    def test_none_o_tipo_invalido_lanzan_excepcion_de_dominio(self) -> None:
        # El dominio lanza NUESTRA excepción (no un ValueError de Python)
        casos = {
            "medicamento sin nombre": lambda: Medicamento(1, None, 100, 1),
            "precio como texto": lambda: Medicamento(1, "X", "100", 1),
            "consulta sin veterinario": lambda: Consulta(
                1, date.today(), "Control", 1, None
            ),
            "receta sin medicamento": lambda: RecetaMedica(1, 2, "1 c/12h", None),
            "estado que no existe": lambda: Consulta(
                1, date.today(), "Control", 1, self.vet, estado="X"
            ),
        }
        for caso, crear in casos.items():
            with self.subTest(caso=caso):
                with self.assertRaises(DatosInvalidosError) as ctx:
                    crear()  # type: ignore
                self.assertIs(type(ctx.exception), DatosInvalidosError)
                self.assertIsInstance(ctx.exception, VetCareError)

    def test_metodos_del_dominio_rechazan_none_o_tipo_invalido(self) -> None:
        # Los MÉTODOS también: antes respondían False en silencio o se caían
        # con AttributeError / TypeError
        consulta = self.consulta_en_atencion()
        self.recetar(consulta)
        c = self.leer(consulta)
        vet = c.veterinario
        med = self.amoxicilina
        mascota = Mascota(
            1, "Firulais", date(2020, 1, 1), Raza(1, "PUG", vet.especies[0], True)
        )
        dueno = Propietario(1, RUT_1, "Ana", "Pérez", "912345678", "Nacimiento")
        metodos = {
            "Consulta.puede_cambiar_a": c.puede_cambiar_a,
            "Consulta.anular_receta": c.anular_receta,
            "Consulta.modificar_receta": lambda x: c.modificar_receta(x, 1, "a"),
            "DetalleConsulta(recetas)": lambda x: DetalleConsulta(1, "a", "b", x),
            "Mascota.agregar_consulta": mascota.agregar_consulta,
            "Propietario.asociar_mascota": dueno.asociar_mascota,
            "Medicamento.hay_stock_suficiente": med.hay_stock_suficiente,
            "Veterinario.tiene_especialidad": vet.tiene_especialidad,
            "Veterinario.quitar_especialidad": vet.quitar_especialidad,
            "Veterinario.puede_atender_especie": vet.puede_atender_especie,
        }
        for nombre, metodo in metodos.items():
            for malo in (None, object(), 1.5):
                with self.subTest(metodo=nombre, valor=malo):
                    with self.assertRaises(DatosInvalidosError):
                        metodo(malo)  # type: ignore

    def test_el_servicio_nunca_crea_consultas_ya_avanzadas(self) -> None:
        # Lo que crea el SERVICIO nace como siempre: AGENDADA, sin detalle,
        # y las recetas sin cobrar. Solo completar las cobra.
        c = self.agendar()
        self.assertEqual(c.estado, EstadoConsulta.AGENDADA)
        self.assertIs(c.tiene_detalle(), False)
        c = self.consulta_en_atencion()
        r = self.recetar(c)
        self.assertFalse(r.fue_despachada)


# ======================================================================
# 6c. EDITAR Y ELIMINAR (veterinarios, mascotas, medicamentos, especies)
#     (los propietarios están en TestPropietarios)
# ======================================================================
class TestEditarVeterinario(BaseConsultas):

    def editar(self, **cambios):
        datos = {
            "id_veterinario": self.vet.id_veterinario,
            "rut": RUT_2,
            "nombre": "Carlos",
            "apellido": "Soto",
            "telefono": "987654321",
        }
        datos.update(cambios)
        return self.servicio.veterinarios.actualizar_veterinario(**datos)

    def leer_vet(self) -> Veterinario:
        leido = self.servicio.veterinarios.buscar_veterinario_por_id(
            self.vet.id_veterinario
        )
        assert leido is not None
        return leido

    def test_editar_datos_personales(self) -> None:
        self.editar(rut="87.654.321-4", apellido="Soto Díaz", telefono="911111111")
        v = self.leer_vet()
        self.assertEqual(
            (v.rut, v.nombre_completo, v.telefono),
            (RUT_3, "Carlos Soto Díaz", "911111111"),
        )
        # Especialidades y especies no se tocan al editar los datos
        self.assertEqual([e.id_especialidad for e in v.especialidades], [1])
        self.assertEqual([e.id_especie for e in v.especies], [ESPECIE_PERRO])

    def test_rut_de_otro_veterinario_es_duplicado(self) -> None:
        self.servicio.veterinarios.registrar_veterinario(
            RUT_3, "Luisa", "Mora", "933333333", [ESPECIALIDAD_GENERAL]
        )
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.editar(rut=RUT_3)
        self.assertIn(RUT_3, str(error.exception))
        self.assertEqual(self.leer_vet().rut, RUT_2)

    def test_editar_sin_cambiar_el_rut_no_es_duplicado(self) -> None:
        # Su propio RUT "ya existe", pero es el suyo
        self.editar(telefono="911111111")
        self.assertEqual(self.leer_vet().telefono, "911111111")

    def test_puede_tener_el_rut_de_un_propietario(self) -> None:
        # Roles distintos: un veterinario que también es dueño (decisión 2)
        self.assertEqual(self.editar(rut=RUT_1).rut, RUT_1)

    def test_datos_invalidos_no_cambian_nada(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.editar(nombre="Pedro", telefono="12")
        self.assertEqual(self.leer_vet().nombre, "Carlos")

    def test_editar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.editar(id_veterinario=99)


class TestEliminarVeterinario(BaseConsultas):

    def test_eliminar_sin_consultas(self) -> None:
        luisa = self.servicio.veterinarios.registrar_veterinario(
            RUT_3, "Luisa", "Mora", "933333333", [ESPECIALIDAD_EXOTICOS]
        )
        self.servicio.veterinarios.asignar_especie_a_veterinario(
            luisa.id_veterinario, ESPECIE_CONEJO
        )
        borrada = self.servicio.veterinarios.eliminar_veterinario(luisa.id_veterinario)
        self.assertEqual(borrada.nombre_completo, "Luisa Mora")
        self.assertEqual(
            ids(self.servicio.veterinarios.listar_veterinarios()), ids([self.vet])
        )

    def test_no_se_elimina_con_consultas_ni_canceladas(self) -> None:
        c = self.agendar()
        self.servicio.consultas.cancelar_consulta(c.id_consulta)
        with self.assertRaises(OperacionInvalidaError) as error:
            self.servicio.veterinarios.eliminar_veterinario(self.vet.id_veterinario)
        self.assertIn("1 consulta", str(error.exception))
        self.assertIsNotNone(
            self.servicio.veterinarios.buscar_veterinario_por_id(
                self.vet.id_veterinario
            )
        )

    def test_eliminar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.veterinarios.eliminar_veterinario(99)


class TestEditarMascota(BaseConsultas):

    def editar(self, mascota=None, **cambios):
        """Edita a Firulais (por defecto) dejando sus mismos datos."""
        if mascota is None:
            mascota = self.perro
        datos = {
            "id_mascota": mascota.id_mascota,
            "nombre": mascota.nombre,
            "fecha_nacimiento": mascota.fecha_nacimiento,
            "id_raza": mascota.raza.id_raza,
        }
        datos.update(cambios)
        return self.servicio.mascotas.actualizar_mascota(**datos)

    def leer_mascota(self, mascota: Mascota) -> Mascota:
        leida = self.servicio.mascotas.buscar_mascota_por_id(mascota.id_mascota)
        assert leida is not None
        return leida

    def test_editar_nombre_y_fecha(self) -> None:
        self.editar(nombre="  rex  ", fecha_nacimiento=hace_anios(5))
        m = self.leer_mascota(self.perro)
        self.assertEqual((m.nombre, m.calcular_edad()), ("Rex", 5))

    def test_nombre_y_fecha_se_pueden_editar_aunque_tenga_consultas(self) -> None:
        self.agendar()
        self.assertEqual(self.editar(nombre="Rex").nombre, "Rex")
        self.assertEqual(len(self.consultas_de(self.perro)), 1)  # no las pierde

    def test_cambiar_especie_sin_consultas(self) -> None:
        self.editar(self.conejo, id_raza=RAZA_GATO)
        especie = self.leer_mascota(self.conejo).especie
        self.assertEqual(especie.id_especie, ESPECIE_GATO)

    def test_no_cambia_especie_con_consultas(self) -> None:
        self.agendar()
        with self.assertRaises(OperacionInvalidaError):
            self.editar(nombre="Rex", id_raza=RAZA_GATO)
        m = self.leer_mascota(self.perro)  # no se guardó NADA (ni el nombre)
        self.assertEqual((m.nombre, m.especie.id_especie), ("Firulais", ESPECIE_PERRO))

    def test_la_raza_se_corrige_aunque_tenga_consultas(self) -> None:
        # Misma especie: solo se corrige un dato, el historial sigue válido
        self.agendar()
        self.assertEqual(self.editar(id_raza=RAZA_PUG).raza.nombre_raza, "PUG")
        m = self.leer_mascota(self.perro)
        self.assertEqual((m.raza.id_raza, m.especie.nombre_especie), (104, "PERRO"))
        self.assertEqual(len(m.consultas), 1)

    def test_cambiar_solo_la_raza_no_es_duplicado_de_si_misma(self) -> None:
        self.editar(id_raza=RAZA_PUG)
        self.assertEqual(self.editar(id_raza=RAZA_PERRO).raza.id_raza, RAZA_PERRO)

    def test_nombre_repetido_mismo_dueno_y_especie(self) -> None:
        self.servicio.mascotas.registrar_mascota(
            "Rex", hace_anios(2), RAZA_PERRO, self.dueno.id_propietario
        )
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.editar(nombre="REX")
        # El servicio pregunta ANTES y dice cuál (el UNIQUE es la 2a barrera)
        self.assertIn("'Rex'", str(error.exception))
        self.assertEqual(self.leer_mascota(self.perro).nombre, "Firulais")

    def test_cambiar_solo_la_especie_a_una_repetida(self) -> None:
        # Mismo nombre, otra especie: el servicio debe revisarlo (no solo el
        # UNIQUE de la BD, que da un mensaje genérico)
        self.servicio.mascotas.registrar_mascota(
            "Tambor", hace_anios(2), RAZA_PERRO, self.dueno.id_propietario
        )
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.editar(self.conejo, id_raza=RAZA_PERRO)
        self.assertIn("'Tambor' de especie PERRO", str(error.exception))

    def test_editar_solo_la_fecha_no_es_duplicado_de_si_misma(self) -> None:
        # Mismo nombre y especie: la mascota "que ya existe" es ella misma
        self.editar(fecha_nacimiento=hace_anios(4))
        self.assertEqual(self.leer_mascota(self.perro).calcular_edad(), 4)

    def test_mismo_nombre_con_otra_especie_u_otro_dueno_no_es_duplicado(self) -> None:
        # Tambor (conejo) puede llamarse Firulais: otra especie
        self.assertEqual(self.editar(self.conejo, nombre="Firulais").nombre, "Firulais")
        # Otro dueño con un perro "Bobby": Firulais también puede llamarse Bobby
        pedro = self.servicio.propietarios.registrar_propietario(
            RUT_3, "Pedro", "Lagos", "955555555", "Los Ángeles"
        )
        self.servicio.mascotas.registrar_mascota(
            "Bobby", hace_anios(2), RAZA_PERRO, pedro.id_propietario
        )
        self.assertEqual(self.editar(nombre="Bobby").nombre, "Bobby")

    def test_datos_invalidos(self) -> None:
        casos = [
            {"nombre": "123"},
            {"fecha_nacimiento": date.today() + timedelta(days=1)},
            {"fecha_nacimiento": "01-01-2020"},
        ]
        for cambio in casos:
            with self.subTest(**cambio):
                with self.assertRaises(DatosInvalidosError):
                    self.editar(**cambio)
        self.assertEqual(self.leer_mascota(self.perro).nombre, "Firulais")

    def test_mascota_o_especie_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.mascotas.actualizar_mascota(
                99, "Rex", hace_anios(1), RAZA_PERRO
            )
        with self.assertRaises(ElementoNoEncontradoError):
            self.editar(id_raza=99)


class TestEliminarMascota(BaseConsultas):

    def test_eliminar_sin_consultas(self) -> None:
        borrada = self.servicio.mascotas.eliminar_mascota(self.conejo.id_mascota)
        self.assertEqual(borrada.nombre, "Tambor")
        ana = self.servicio.propietarios.buscar_propietario_por_id(
            self.dueno.id_propietario
        )
        self.assertEqual([m.nombre for m in ana.mascotas], ["Firulais"])

    def test_no_se_elimina_con_consultas(self) -> None:
        self.agendar()
        with self.assertRaises(OperacionInvalidaError) as error:
            self.servicio.mascotas.eliminar_mascota(self.perro.id_mascota)
        self.assertIn("Firulais", str(error.exception))
        sigue = self.servicio.mascotas.buscar_mascota_por_id(self.perro.id_mascota)
        self.assertIsNotNone(sigue)

    def test_sin_mascotas_ya_se_puede_eliminar_al_dueno(self) -> None:
        self.servicio.mascotas.eliminar_mascota(self.perro.id_mascota)
        self.servicio.mascotas.eliminar_mascota(self.conejo.id_mascota)
        self.servicio.propietarios.eliminar_propietario(self.dueno.id_propietario)
        self.assertEqual(self.servicio.propietarios.listar_propietarios(), [])

    def test_eliminar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.mascotas.eliminar_mascota(99)


class TestEliminarMedicamento(BaseConsultas):

    def test_eliminar_sin_recetas(self) -> None:
        borrado = self.servicio.farmacia.eliminar_medicamento(
            self.meloxicam.id_medicamento
        )
        self.assertEqual(borrado.nombre_comercial, "MELOXICAM")
        self.assertEqual(
            ids(self.servicio.farmacia.listar_medicamentos()), ids([self.amoxicilina])
        )

    def test_no_se_elimina_si_esta_recetado(self) -> None:
        c = self.consulta_en_atencion()
        receta = self.recetar(c)
        with self.assertRaises(OperacionInvalidaError) as error:
            self.servicio.farmacia.eliminar_medicamento(self.amoxicilina.id_medicamento)
        self.assertIn("1 receta", str(error.exception))
        # Si se anula la receta (antes de cobrar), ya se puede eliminar
        self.servicio.consultas.anular_receta_de_consulta(
            c.id_consulta, receta.id_receta_medica
        )
        self.servicio.farmacia.eliminar_medicamento(self.amoxicilina.id_medicamento)
        self.assertEqual(
            ids(self.servicio.farmacia.listar_medicamentos()), ids([self.meloxicam])
        )

    def test_no_se_elimina_si_ya_se_cobro(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c)
        self.servicio.consultas.finalizar_consulta(c.id_consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.servicio.farmacia.eliminar_medicamento(self.amoxicilina.id_medicamento)

    def test_eliminar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.farmacia.eliminar_medicamento(99)


class TestEditarEdadGeriatrica(BaseConsultas):

    def es_geriatrico_firulais(self) -> bool:
        leido = self.servicio.mascotas.buscar_mascota_por_id(self.perro.id_mascota)
        assert leido is not None
        return leido.es_paciente_geriatrico()

    def test_cambiar_edad_cambia_quien_es_geriatrico(self) -> None:
        # Firulais tiene 3 años; PERRO es geriátrico desde los 7
        self.assertFalse(self.es_geriatrico_firulais())
        especie = self.servicio.catalogo.actualizar_edad_geriatrica_especie(
            ESPECIE_PERRO, 3
        )
        self.assertEqual(especie.edad_geriatrica, 3)
        self.assertTrue(self.es_geriatrico_firulais())

    def test_nombre_y_exotica_no_cambian(self) -> None:
        self.servicio.catalogo.actualizar_edad_geriatrica_especie(ESPECIE_CONEJO, 6)
        e = self.servicio.catalogo.buscar_especie_por_id(ESPECIE_CONEJO)
        assert e is not None
        self.assertEqual(
            (e.nombre_especie, e.es_exotica, e.edad_geriatrica), ("CONEJO", True, 6)
        )

    def test_edad_invalida(self) -> None:
        for edad in (0, -1, "8", 2.5, True):
            with self.subTest(edad=edad):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.catalogo.actualizar_edad_geriatrica_especie(
                        ESPECIE_PERRO, edad
                    )
        perro = self.servicio.catalogo.buscar_especie_por_id(ESPECIE_PERRO)
        assert perro is not None
        self.assertEqual(perro.edad_geriatrica, 7)

    def test_especie_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.catalogo.actualizar_edad_geriatrica_especie(99, 5)


# ======================================================================
# 6d. TEXTOS Y TOPES (Fer, 29-11): invisibles, largo máximo, máximos de
#     números y lista blanca de símbolos en nombres de medicamentos
# ======================================================================
# Borra la consola y pinta un "[OK]" falso en verde al mostrarse
TEXTO_CON_ESCAPE = "Control \x1b[2J\x1b[32m[OK] pagado\x1b[0m"


class TestTextosYTopes(BaseConsultas):

    def test_invisibles_y_de_control_se_rechazan_en_todos_los_textos(self) -> None:
        s = self.servicio
        c = self.consulta_en_atencion()
        id_dueno = self.dueno.id_propietario
        intentos = {
            "nombre persona": lambda: s.propietarios.registrar_propietario(
                RUT_3, "Ana\x1b[2J", "Pérez", "912345678", "Los Ángeles"
            ),
            "nombre mascota": lambda: s.mascotas.registrar_mascota(
                "Luna\x1b[2J", hace_anios(1), RAZA_PERRO, id_dueno
            ),
            "medicamento con tabulador": lambda: s.farmacia.registrar_medicamento(
                "Amoxi\tcilina", 1000, 1
            ),
            "motivo": lambda: self.agendar(motivo=TEXTO_CON_ESCAPE),
            "instrucciones": lambda: self.recetar(c, instrucciones=TEXTO_CON_ESCAPE),
            "salto de línea": lambda: self.agendar(motivo="Control\nanual"),
        }
        for caso, intento in intentos.items():
            with self.subTest(caso=caso):
                with self.assertRaises(DatosInvalidosError) as error:
                    intento()
                self.assertIn("no válidos", str(error.exception))
        # Diagnóstico (necesita una consulta AGENDADA nueva)
        otra = self.agendar()
        with self.assertRaises(DatosInvalidosError):
            s.consultas.agregar_detalle_consulta(
                otra.id_consulta, TEXTO_CON_ESCAPE, "Reposo"
            )

    def test_largo_maximo_justo_si_y_uno_mas_no(self) -> None:
        s = self.servicio
        c = self.consulta_en_atencion()
        id_dueno = self.dueno.id_propietario
        casos = {
            "nombre persona": (
                LARGO_NOMBRE_PERSONA,
                lambda t: s.propietarios.actualizar_propietario(
                    id_dueno, RUT_1, "A" * t, "Pérez", "912345678", "Los Ángeles"
                ),
            ),
            "nombre mascota": (
                LARGO_NOMBRE_MASCOTA,
                lambda t: s.mascotas.actualizar_mascota(
                    self.perro.id_mascota, "A" * t, hace_anios(3), RAZA_PERRO
                ),
            ),
            "nombre medicamento": (
                LARGO_NOMBRE_CATALOGO,
                lambda t: s.farmacia.registrar_medicamento("A" * t, 1000, 1),
            ),
            "motivo": (
                LARGO_TEXTO_CORTO,
                lambda t: self.agendar(motivo="a" * t),
            ),
            "instrucciones": (
                LARGO_TEXTO_CORTO,
                lambda t: self.recetar(c, instrucciones="a" * t),
            ),
        }
        for caso, (maximo, intento) in casos.items():
            with self.subTest(caso=caso):
                intento(maximo)  # justo el máximo: SÍ se acepta
                with self.assertRaises(DatosInvalidosError) as error:
                    intento(maximo + 1)
                self.assertIn(f"más de {maximo}", str(error.exception))

    def test_diagnostico_y_tratamiento_aceptan_textos_largos(self) -> None:
        otra = self.agendar()
        largo = "a" * LARGO_TEXTO_LARGO
        self.servicio.consultas.agregar_detalle_consulta(otra.id_consulta, largo, largo)
        tercera = self.agendar()
        with self.assertRaises(DatosInvalidosError):
            self.servicio.consultas.agregar_detalle_consulta(
                tercera.id_consulta, largo + "a", "Reposo"
            )

    def test_maximos_de_los_numeros(self) -> None:
        s = self.servicio
        c = self.consulta_en_atencion()
        id_amoxi = self.amoxicilina.id_medicamento
        casos = {
            "precio al registrar": (
                PRECIO_MAXIMO,
                lambda n: s.farmacia.registrar_medicamento(f"Caro {n}", n, 1),
            ),
            "precio al actualizar": (
                PRECIO_MAXIMO,
                lambda n: s.farmacia.actualizar_precio_medicamento(id_amoxi, n),
            ),
            "stock inicial": (
                STOCK_MAXIMO,
                lambda n: s.farmacia.registrar_medicamento(f"Mucho {n}", 1000, n),
            ),
            "cantidad en la receta": (
                CANTIDAD_RECETA_MAXIMA,
                lambda n: self.recetar(c, cantidad=n),
            ),
            "valor base": (VALOR_BASE_MAXIMO, lambda n: self.agendar(valor_base=n)),
            "edad geriátrica": (
                EDAD_GERIATRICA_MAXIMA,
                lambda n: s.catalogo.actualizar_edad_geriatrica_especie(
                    ESPECIE_GATO, n
                ),
            ),
        }
        for caso, (maximo, intento) in casos.items():
            with self.subTest(caso=caso):
                intento(maximo)  # justo el máximo: SÍ se acepta
                with self.assertRaises(DatosInvalidosError) as error:
                    intento(maximo + 1)
                # El mensaje lo muestra con puntos de miles: "10.000.000"
                self.assertIn(f"{maximo:,}".replace(",", "."), str(error.exception))

    def test_reponer_no_deja_pasar_el_stock_maximo(self) -> None:
        id_amoxi = self.amoxicilina.id_medicamento  # stock 10
        s = self.servicio
        self.assertEqual(
            s.farmacia.reponer_stock_medicamento(id_amoxi, STOCK_MAXIMO - 10).stock,
            STOCK_MAXIMO,
        )
        with self.assertRaises(OperacionInvalidaError) as error:
            s.farmacia.reponer_stock_medicamento(id_amoxi, 1)
        self.assertIn("quedaría en", str(error.exception))
        self.assertEqual(self.stock(self.amoxicilina), STOCK_MAXIMO)
        # Una sola reposición más grande que el máximo: es un dato inválido
        with self.assertRaises(DatosInvalidosError):
            s.farmacia.reponer_stock_medicamento(
                self.meloxicam.id_medicamento, STOCK_MAXIMO + 1
            )

    def test_nombre_de_medicamento_solo_con_simbolos_permitidos(self) -> None:
        validos = {
            "Amoxicilina + Acido Clavulanico 875/125mg": (
                "AMOXICILINA + ACIDO CLAVULANICO 875/125MG"
            ),
            "Suero 0,9%": "SUERO 0,9%",
            "Vitamina B12 (oral)": "VITAMINA B12 (ORAL)",
            "Omega-3 1.000mg": "OMEGA-3 1.000MG",
        }
        for escrito, guardado in validos.items():
            with self.subTest(valido=escrito):
                m = self.servicio.farmacia.registrar_medicamento(escrito, 1000, 1)
                self.assertEqual(m.nombre_comercial, guardado)
        invalidos = (
            "X'); DROP TABLE MEDICAMENTO; --",
            "Amoxi;cilina",
            "Amoxi_cilina",
            "Amoxi*",
            'Amoxi"',
            "Amoxi<b>",
            "Amoxi\\cilina",
        )
        for escrito in invalidos:
            with self.subTest(invalido=escrito):
                with self.assertRaises(DatosInvalidosError) as error:
                    self.servicio.farmacia.registrar_medicamento(escrito, 1000, 1)
                self.assertIn("no permitido", str(error.exception))


# ======================================================================
# 6e. AYUDAS PARA EL NOMBRE DEL MEDICAMENTO Y CORREGIRLO (Fer, 29-11)
# ======================================================================
class TestNombreDeMedicamento(BaseConsultas):
    # (BaseConsultas ya registró AMOXICILINA y MELOXICAM)

    def test_revisar_nombre_apenas_se_escribe(self) -> None:
        s = self.servicio
        limpio = s.farmacia.revisar_nombre_medicamento("  ibuprofeno  400mg")
        self.assertEqual(limpio, "IBUPROFENO 400MG")  # como quedaría guardado
        with self.assertRaises(DatosInvalidosError):
            s.farmacia.revisar_nombre_medicamento("Ácido")  # tilde
        with self.assertRaises(DatosInvalidosError):
            s.farmacia.revisar_nombre_medicamento("Amoxi;cilina")  # símbolo
        with self.assertRaises(ElementoDuplicadoError):
            s.farmacia.revisar_nombre_medicamento("amoxicilina")  # ya existe
        # Solo REVISA: no registró nada
        self.assertEqual(len(s.farmacia.listar_medicamentos()), 2)

    def test_sugiere_parecidos_pero_no_iguales_ni_distintos(self) -> None:
        s = self.servicio
        parecidos = s.farmacia.buscar_medicamentos_parecidos("AMOXISILINA")
        self.assertEqual([m.nombre_comercial for m in parecidos], ["AMOXICILINA"])
        self.assertEqual(
            [
                m.nombre_comercial
                for m in s.farmacia.buscar_medicamentos_parecidos("MELOXICAN")
            ],
            ["MELOXICAM"],
        )
        # Nada parecido, o el MISMO nombre (eso es duplicado, no "parecido")
        self.assertEqual(s.farmacia.buscar_medicamentos_parecidos("IBUPROFENO"), [])
        self.assertEqual(s.farmacia.buscar_medicamentos_parecidos("AMOXI CILINA"), [])
        sin_texto = s.farmacia.buscar_medicamentos_parecidos(None)  # type: ignore
        self.assertEqual(sin_texto, [])

    def test_avisa_unidades_desconocidas(self) -> None:
        u = FarmaciaService.unidades_desconocidas
        self.assertEqual(u("AMOXICILINA 500M"), ["500M"])
        self.assertEqual(u("SUERO 10X 5MLS"), ["10X", "5MLS"])
        for bien in (
            "AMOXICILINA 500MG",
            "SUERO 0,9%",
            "INSULINA 100UI",
            "JARABE 5ML",
            "OMEGA-3",
            "VITAMINA B12",
            "AMOXICILINA + ACIDO CLAVULANICO 875/125MG",
        ):
            with self.subTest(nombre=bien):
                self.assertEqual(u(bien), [])

    def test_corregir_nombre_sin_recetas(self) -> None:
        malo = self.servicio.farmacia.registrar_medicamento(
            "Amoxisilina 250mg", 4000, 7
        )
        corregido = self.servicio.farmacia.corregir_nombre_medicamento(
            malo.id_medicamento, "amoxicilina 250mg"
        )
        self.assertEqual(corregido.nombre_comercial, "AMOXICILINA 250MG")
        leido = self.servicio.farmacia.buscar_medicamento_por_id(malo.id_medicamento)
        assert leido is not None
        # Quedó guardado, y el precio y el stock no se tocaron
        self.assertEqual(
            (leido.nombre_comercial, leido.precio, leido.stock),
            ("AMOXICILINA 250MG", 4000, 7),
        )

    def test_no_se_corrige_si_esta_en_una_receta(self) -> None:
        c = self.consulta_en_atencion()
        self.recetar(c, self.amoxicilina)
        with self.assertRaises(OperacionInvalidaError) as error:
            self.servicio.farmacia.corregir_nombre_medicamento(
                self.amoxicilina.id_medicamento, "Ibuprofeno"
            )
        self.assertIn("1 receta", str(error.exception))
        leido = self.servicio.farmacia.buscar_medicamento_por_id(
            self.amoxicilina.id_medicamento
        )
        assert leido is not None
        self.assertEqual(leido.nombre_comercial, "AMOXICILINA")

    def test_corregir_al_nombre_de_otro_es_duplicado(self) -> None:
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.servicio.farmacia.corregir_nombre_medicamento(
                self.meloxicam.id_medicamento, "amoxi cilina"
            )
        self.assertIn("AMOXICILINA", str(error.exception))

    def test_corregir_solo_espacios_no_es_duplicado_de_si_mismo(self) -> None:
        malo = self.servicio.farmacia.registrar_medicamento(
            "Ibuprofeno 400 mg", 1000, 1
        )
        corregido = self.servicio.farmacia.corregir_nombre_medicamento(
            malo.id_medicamento, "Ibuprofeno 400mg"
        )
        self.assertEqual(corregido.nombre_comercial, "IBUPROFENO 400MG")

    def test_corregir_con_datos_invalidos_o_inexistente(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.servicio.farmacia.corregir_nombre_medicamento(
                self.meloxicam.id_medicamento, "Melóxicam"
            )
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.farmacia.corregir_nombre_medicamento(99, "Ibuprofeno")


# ======================================================================
# 7. EL SERVICIO CON LA BASE DE DATOS (cerrar y abrir, dos ventanas, N+1)
# ======================================================================
class TestServicioConBaseDeDatos(unittest.TestCase):
    """Varios servicios sobre el MISMO archivo = cerrar y volver a abrir el
    programa, o dos ventanas abiertas a la vez."""

    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "clinica.db"
        self.servicio = self.abrir()

    def abrir(self, conexion=None) -> ServiciosClinica:
        """Abre el programa sobre la misma BD (como ejecutar main.py otra vez)."""
        conexion = conexion or ConexionDB(self.ruta)
        crear_tablas(conexion)
        return armar_servicios(conexion, crear_feriado_service())

    def atender_y_cobrar(self) -> tuple:
        """Ana, Firulais, Carlos, Amoxicilina (stock 10): consulta COMPLETADA
        con 2 Amoxicilinas a $5.000. Devuelve (dueña, medicamento, consulta)."""
        s = self.servicio
        ana = s.propietarios.registrar_propietario(
            RUT_1, "Ana", "Pérez", "912345678", "Los Ángeles"
        )
        carlos = s.veterinarios.registrar_veterinario(
            RUT_2, "Carlos", "Soto", "987654321", [ESPECIALIDAD_GENERAL]
        )
        s.veterinarios.asignar_especie_a_veterinario(
            carlos.id_veterinario, ESPECIE_PERRO
        )
        firulais = s.mascotas.registrar_mascota(
            "Firulais", hace_anios(3), RAZA_PERRO, ana.id_propietario
        )
        amoxicilina = s.farmacia.registrar_medicamento("Amoxicilina", 5000, 10)
        c = s.consultas.agendar_consulta(
            firulais.id_mascota, carlos.id_veterinario, date.today(), "Control", 20000
        )
        s.consultas.agregar_detalle_consulta(c.id_consulta, "Otitis", "Antibiótico")
        s.consultas.agregar_receta_a_consulta(
            c.id_consulta, amoxicilina.id_medicamento, 2, "1 c/12h"
        )
        s.consultas.finalizar_consulta(c.id_consulta)
        return ana, amoxicilina, c

    def test_abrir_otra_vez_no_pisa_la_edad_geriatrica_editada(self) -> None:
        # El catálogo se carga "solo si falta" (ON CONFLICT DO NOTHING): el
        # 7 del código no vuelve a reemplazar el 9 que se guardó
        self.servicio.catalogo.actualizar_edad_geriatrica_especie(ESPECIE_PERRO, 9)
        otra_vez = self.abrir()
        perro = otra_vez.catalogo.buscar_especie_por_id(ESPECIE_PERRO)
        assert perro is not None
        self.assertEqual(perro.edad_geriatrica, 9)

    def test_los_datos_siguen_al_cerrar_y_abrir(self) -> None:
        ana, amoxicilina, c = self.atender_y_cobrar()
        otra_vez = self.abrir()  # se cerró el programa y se volvió a abrir
        leida = otra_vez.propietarios.buscar_propietario_por_id(ana.id_propietario)
        assert leida is not None
        self.assertEqual([m.nombre for m in leida.mascotas], ["Firulais"])
        consulta = otra_vez.consultas.buscar_consulta_por_id(c.id_consulta)
        assert consulta is not None
        self.assertEqual(consulta.estado, EstadoConsulta.COMPLETADA)
        self.assertEqual(otra_vez.propietarios.obtener_historial_facturacion(1), 30000)

    def test_abrir_muchas_veces_no_vuelve_a_cobrar(self) -> None:
        # EL problema que resolvió la opción A, ahora con el programa entero
        _, amoxicilina, _ = self.atender_y_cobrar()
        for _ in range(3):
            servicio = self.abrir()
            # Lee todo, incluida la COMPLETADA
            servicio.propietarios.listar_propietarios()
            medicamento = servicio.farmacia.buscar_medicamento_por_id(1)
            assert medicamento is not None
            self.assertEqual(medicamento.stock, 8)  # 10 - 2, UNA sola vez
            self.assertEqual(
                servicio.propietarios.obtener_historial_facturacion(1), 30000
            )
        # Y abrir el programa no duplica los catálogos
        self.assertEqual(len(self.abrir().catalogo.listar_especies()), 11)

    def test_otra_ventana_ve_los_cambios_al_tiro(self) -> None:
        # Sin listas en memoria: cada ventana lee la BD en cada operación
        ventana_b = self.abrir()
        self.servicio.farmacia.registrar_medicamento("Meloxicam", 3000, 4)
        self.assertEqual(len(ventana_b.farmacia.listar_medicamentos()), 1)
        with self.assertRaises(ElementoDuplicadoError):
            ventana_b.farmacia.registrar_medicamento("MELOXICAM", 3000, 4)

    def test_otra_ventana_no_puede_despachar_el_stock_que_ya_salio(self) -> None:
        _, amoxicilina, _ = self.atender_y_cobrar()  # quedan 8
        s = self.servicio
        ventana_b = self.abrir()
        # Una segunda consulta pide 8 en la ventana B y una tercera 5 en la A
        segunda = s.consultas.agendar_consulta(1, 1, date.today(), "Control", 0)
        tercera = s.consultas.agendar_consulta(1, 1, date.today(), "Control", 0)
        for consulta, cantidad in ((segunda, 8), (tercera, 5)):
            s.consultas.agregar_detalle_consulta(consulta.id_consulta, "Otitis", "x")
            s.consultas.agregar_receta_a_consulta(
                consulta.id_consulta, 1, cantidad, "x"
            )
        ventana_b.consultas.finalizar_consulta(segunda.id_consulta)  # se lleva las 8
        with self.assertRaises(StockInsuficienteError) as error:
            s.consultas.finalizar_consulta(tercera.id_consulta)
        self.assertIn("se piden 5, hay 0", str(error.exception))

    def test_listar_propietarios_no_tiene_problema_n_mas_1(self) -> None:
        # La ficha de cada dueño trae mascotas y consultas: las lecturas no
        # pueden crecer con la cantidad de dueños
        from tests.test_veterinario_dao import ConexionQueCuenta

        conexion = ConexionQueCuenta(self.ruta)
        self.servicio = self.abrir(conexion)
        self.atender_y_cobrar()
        conexion.selects.clear()
        self.servicio.propietarios.listar_propietarios()
        con_un_dueno = len(conexion.selects)

        for rut, nombre in (("11111111-1", "Pedro"), (RUT_3, "Rosa")):
            dueno = self.servicio.propietarios.registrar_propietario(
                rut, nombre, "Vega", "933333333", "Los Ángeles"
            )
            rex = self.servicio.mascotas.registrar_mascota(
                "Rex", hace_anios(2), RAZA_PERRO, dueno.id_propietario
            )
            self.servicio.consultas.agendar_consulta(
                rex.id_mascota, 1, date.today(), "Control", 0
            )
        conexion.selects.clear()
        self.assertEqual(len(self.servicio.propietarios.listar_propietarios()), 3)
        self.assertEqual(len(conexion.selects), con_un_dueno)

    def test_un_id_raro_no_existe(self) -> None:
        self.atender_y_cobrar()
        # Texto, booleano (True vale 1 en Python), None o un número gigante
        for raro in ("1", True, None, 10**30, -1, 1.0):
            with self.subTest(id=raro):
                self.assertIsNone(
                    self.servicio.propietarios.buscar_propietario_por_id(raro)
                )
                self.assertIsNone(
                    self.servicio.farmacia.buscar_medicamento_por_id(raro)
                )
                self.assertIsNone(self.servicio.consultas.buscar_consulta_por_id(raro))

    def test_la_bd_real_nunca_se_toca_en_los_tests(self) -> None:
        from database import RUTA_DB_POR_DEFECTO

        self.assertNotEqual(self.ruta.resolve(), RUTA_DB_POR_DEFECTO)


# ======================================================================
# COMPARACIÓN POR ID (sin clase base Entidad)
# Con la BD, cada lectura arma objetos nuevos ("fotocopias"): dos lecturas
# del PERRO tienen que contar como la MISMA especie.
# ======================================================================
class TestComparacionPorId(unittest.TestCase):
    """Sin clase base de igualdad: los modelos comparan el ID de forma
    explícita (el ID es la identidad del registro en la BD)."""

    @staticmethod
    def perro(id_especie: int = 1) -> Especie:
        return Especie(id_especie, "PERRO", False, 7)

    @staticmethod
    def general() -> Especialidad:
        return Especialidad(1, "MEDICINA GENERAL", False, False)

    def test_el_veterinario_atiende_a_otra_lectura_de_la_especie(self) -> None:
        # La lista del vet y la mascota vienen de lecturas distintas (objetos
        # distintos): debe bastar con que el ID sea el mismo
        carlos = Veterinario(1, RUT_1, "Carlos", "Soto", "987654321", [self.general()])
        carlos.agregar_especie_atendida(self.perro(1))
        self.assertTrue(carlos.puede_atender_especie(self.perro(1)))
        self.assertTrue(carlos.tiene_especialidad(self.general()))
        self.assertFalse(carlos.puede_atender_especie(self.perro(2)))

    def test_agregar_otra_lectura_no_la_repite(self) -> None:
        carlos = Veterinario(1, RUT_1, "Carlos", "Soto", "987654321", [self.general()])
        carlos.agregar_especie_atendida(self.perro(1))
        carlos.agregar_especie_atendida(self.perro(1))  # misma especie, otro objeto
        carlos.agregar_especialidad(self.general())
        self.assertEqual(len(carlos.especies), 1)
        self.assertEqual(len(carlos.especialidades), 1)

    def test_quitar_con_otra_lectura_deja_las_demas(self) -> None:
        cirugia = Especialidad(2, "CIRUGIA", True, False)
        carlos = Veterinario(
            1, RUT_1, "Carlos", "Soto", "987654321", [self.general(), cirugia]
        )
        carlos.quitar_especialidad(self.general())  # otro objeto, mismo ID
        self.assertEqual(ids(carlos.especialidades), [2])

    def test_especialidad_repetida_por_id_se_rechaza(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            Veterinario(
                1,
                RUT_1,
                "Carlos",
                "Soto",
                "987654321",
                [self.general(), self.general()],
            )

    def test_no_se_repiten_mascotas_ni_consultas_de_otra_lectura(self) -> None:
        def luna() -> Mascota:
            return Mascota(
                7, "Luna", date(2020, 1, 1), Raza(1, "PUG", self.perro(1), True)
            )

        ana = Propietario(1, RUT_1, "Ana", "Pérez", "912345678", "Los Ángeles")
        ana.asociar_mascota(luna())
        ana.asociar_mascota(luna())  # otro objeto, mismo ID
        self.assertEqual(ids(ana.mascotas), [7])
        mascota = luna()
        mascota.agregar_consulta(self.consulta_en_atencion())
        mascota.agregar_consulta(self.consulta_en_atencion())
        self.assertEqual(len(mascota.consultas), 1)

    def test_modificar_y_anular_con_otra_lectura_de_la_receta(self) -> None:
        consulta = self.consulta_en_atencion(1, 2)
        consulta.modificar_receta(self.receta(1), 5, "1 c/8h")  # mismo ID
        consulta.anular_receta(self.receta(2))
        detalle = consulta.detalle
        assert detalle is not None
        self.assertEqual(ids(detalle.recetas), [1])  # quedó la otra
        self.assertEqual(detalle.recetas[0].cantidad, 5)
        with self.assertRaises(DatosInvalidosError):
            consulta.anular_receta(self.receta(99))  # no es de esta consulta

    def receta(self, id_receta: int) -> RecetaMedica:
        amoxicilina = Medicamento(1, "AMOXICILINA", 5000, 10)
        return RecetaMedica(id_receta, 2, "1 c/12h", amoxicilina)

    def consulta_en_atencion(self, *ids_recetas: int) -> Consulta:
        """Consulta 1 EN_ATENCION con esas líneas, armada como la lee el DAO."""
        detalle = DetalleConsulta(
            1, "Otitis", "Limpieza", [self.receta(i) for i in ids_recetas]
        )
        carlos = Veterinario(1, RUT_1, "Carlos", "Soto", "987654321", [self.general()])
        return Consulta(
            1,
            date.today(),
            "Control",
            20000,
            carlos,
            (detalle,),
            EstadoConsulta.EN_ATENCION,
        )

    def test_ningun_modelo_redefine_la_igualdad(self) -> None:
        # Lo pidió la revisión: nada de __eq__/__hash__ escondidos en una clase
        # base; quien compara, compara el ID a la vista
        for clase in (
            Consulta,
            DetalleConsulta,
            Especialidad,
            Especie,
            Mascota,
            Medicamento,
            Propietario,
            Raza,
            RecetaMedica,
            Veterinario,
        ):
            with self.subTest(clase=clase.__name__):
                self.assertIs(clase.__eq__, object.__eq__)
                self.assertIs(clase.__hash__, object.__hash__)


if __name__ == "__main__":
    unittest.main()
