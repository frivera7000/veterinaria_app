"""
Tests de dao/consulta_dao.py con una BD temporal (nunca la real).

Cada test arma primero todas las tablas "padre" (catálogos, dueña, mascota,
veterinario y medicamentos), porque CONSULTA y RECETA_MEDICA apuntan a ellas.

Para simular "dos ventanas abiertas" basta con leer la MISMA consulta dos
veces: son dos objetos distintos que no se enteran de lo que hace el otro,
igual que dos programas abiertos a la vez.
"""

import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from dao import (
    ConsultaDAO,
    EspecialidadDAO,
    EspecieDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    RazaDAO,
    VeterinarioDAO,
)
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    PersistenciaError,
    ReferenciaIntegridadError,
    StockInsuficienteError,
)
from main import crear_tablas
from models import (
    Consulta,
    EstadoConsulta,
    Mascota,
    Medicamento,
    RecetaMedica,
)
from services import CatalogoService
from tests.test_veterinario_dao import ConexionQueCuenta

GENERAL, PERRO = 1, 1
FECHA = date(2026, 11, 23)


class BaseConsultaDAO(unittest.TestCase):
    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.conexion = ConexionQueCuenta(Path(self.carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        # Padres antes que hijos
        especialidades = EspecialidadDAO(self.conexion)
        especialidades.cargar_catalogo(CatalogoService.crear_catalogo_especialidades())
        especies = EspecieDAO(self.conexion)
        especies.cargar_catalogo(CatalogoService.crear_catalogo_especies())
        perro = especies.obtener_por_id_estricto(PERRO)
        razas = RazaDAO(self.conexion)
        razas.cargar_catalogo(CatalogoService.crear_catalogo_razas())

        ana = PropietarioDAO(self.conexion).insertar(
            "12345678-5", "Ana", "Pérez", "912345678", "Los Ángeles"
        )
        self.firulais = MascotaDAO(self.conexion).insertar(
            ana.id_propietario,
            "Firulais",
            date(2020, 1, 1),
            razas.obtener_por_id_estricto(PERRO),
        )

        self.veterinarios = VeterinarioDAO(self.conexion)
        carlos = self.veterinarios.insertar(
            "11111111-1",
            "Carlos",
            "Soto",
            "987654321",
            [especialidades.obtener_por_id_estricto(GENERAL)],
        )
        self.veterinarios.asignar_especie(carlos.id_veterinario, PERRO)
        self.carlos = self.veterinarios.obtener_por_id_estricto(carlos.id_veterinario)

        self.medicamentos = MedicamentoDAO(self.conexion)
        self.amoxicilina = self.medicamentos.insertar("Amoxicilina", 5000, 10)
        self.meloxicam = self.medicamentos.insertar("Meloxicam", 3000, 4)

        self.dao = ConsultaDAO(self.conexion, self.veterinarios, self.medicamentos)

    def tearDown(self) -> None:
        self.carpeta.cleanup()

    # ---------- ayudantes (hacen lo mismo que hará el servicio) ----------
    def agendar(
        self,
        valor_base: int = 20000,
        fecha: date = FECHA,
        mascota: Mascota | None = None,
    ) -> Consulta:
        """El DAO la guarda y la devuelve con su ID."""
        mascota = mascota or self.firulais
        return self.dao.insertar(
            mascota.id_mascota, fecha, "Control", valor_base, self.carlos
        )

    def diagnosticar(self, consulta: Consulta, diagnostico: str = "Otitis") -> Consulta:
        """Guarda el diagnóstico (AGENDADA -> EN_ATENCION) y la vuelve a leer."""
        self.dao.registrar_detalle(consulta.id_consulta, diagnostico, "Antibiótico")
        return self.leer(consulta)

    def en_atencion(self) -> Consulta:
        return self.diagnosticar(self.agendar())

    def recetar(self, consulta: Consulta, medicamento=None, cantidad=2):
        """Guarda la línea y la suma también a ESE objeto (como al releerla)."""
        receta = self.dao.insertar_receta(
            consulta.detalle.id_detalle,
            cantidad,
            "1 c/12h",
            medicamento or self.amoxicilina,
        )
        consulta.agregar_receta(receta)
        return receta

    def leer(self, consulta: Consulta) -> Consulta:
        return self.dao.obtener_por_id_estricto(consulta.id_consulta)

    def completar(self, consulta: Consulta) -> None:
        consulta.cambiar_estado(EstadoConsulta.COMPLETADA)  # reglas (modelo)
        self.dao.completar(consulta)  # guardar (DAO)

    def stock(self, medicamento: Medicamento) -> int:
        return self.medicamentos.obtener_por_id_estricto(
            medicamento.id_medicamento
        ).stock

    def stocks(self) -> tuple:
        """(stock de Amoxicilina, stock de Meloxicam), leídos de la BD."""
        return self.stock(self.amoxicilina), self.stock(self.meloxicam)

    def ejecutar_sql(self, sql: str, datos=()) -> None:
        """SQL directo: simula a alguien que escribe sin pasar por el programa."""
        with self.conexion.obtener_conexion() as conn:
            conn.execute(sql, datos)

    def contar(self, sql: str) -> int:
        with self.conexion.obtener_conexion() as conn:
            return conn.execute(sql).fetchone()[0]


# ======================================================================
# TABLAS
# ======================================================================
class TestTablas(BaseConsultaDAO):
    SQL_CONSULTA = (
        "INSERT INTO CONSULTA (id_mascota, id_veterinario, fecha_consulta,"
        " motivo, valor_base, estado) VALUES (?, ?, ?, ?, ?, ?)"
    )

    def test_la_bd_rechaza_consultas_invalidas(self) -> None:
        for caso, datos in {
            "estado inventado": (1, 1, "2026-11-23", "Control", 0, "PAGADA"),
            "estado en minúscula": (1, 1, "2026-11-23", "Control", 0, "agendada"),
            "valor negativo": (1, 1, "2026-11-23", "Control", -1, "AGENDADA"),
            "fecha imposible": (1, 1, "2026-02-31", "Control", 0, "AGENDADA"),
            "fecha de pantalla": (1, 1, "23-11-2026", "Control", 0, "AGENDADA"),
            "motivo vacío": (1, 1, "2026-11-23", "", 0, "AGENDADA"),
            "valor como texto": (1, 1, "2026-11-23", "Control", "abc", "AGENDADA"),
            "mascota inexistente": (99, 1, "2026-11-23", "Control", 0, "AGENDADA"),
            "vet inexistente": (1, 99, "2026-11-23", "Control", 0, "AGENDADA"),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(self.SQL_CONSULTA, datos)

    def test_la_bd_rechaza_recetas_invalidas(self) -> None:
        consulta = self.en_atencion()
        sql = (
            "INSERT INTO RECETA_MEDICA (id_detalle, id_medicamento, cantidad,"
            " instrucciones, precio_cobrado) VALUES (?, ?, ?, ?, ?)"
        )
        id_detalle = consulta.detalle.id_detalle
        for caso, datos in {
            "cantidad 0": (id_detalle, 1, 0, "1 c/12h", 0),
            "precio cobrado negativo": (id_detalle, 1, 2, "1 c/12h", -1),
            "precio cobrado nulo": (id_detalle, 1, 2, "1 c/12h", None),
            "instrucciones vacías": (id_detalle, 1, 2, "", 0),
            "medicamento inexistente": (id_detalle, 99, 2, "1 c/12h", 0),
            "detalle inexistente": (99, 1, 2, "1 c/12h", 0),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.ejecutar_sql(sql, datos)

    def test_una_consulta_tiene_a_lo_mas_un_detalle(self) -> None:
        consulta = self.en_atencion()
        with self.assertRaises(sqlite3.IntegrityError):
            self.ejecutar_sql(
                "INSERT INTO DETALLE_CONSULTA (id_consulta, diagnostico,"
                " tratamiento) VALUES (?, 'Otra', 'Otra')",
                (consulta.id_consulta,),
            )


# ======================================================================
# C y R: AGENDAR Y LEER
# ======================================================================
class TestInsertarYLeer(BaseConsultaDAO):
    def test_guarda_y_lee_igual(self) -> None:
        guardada = self.agendar(15000)
        self.assertEqual(guardada.id_consulta, 1)
        leida = self.leer(guardada)
        self.assertIsNot(leida, guardada)  # otro objeto, leído de la BD
        self.assertEqual(leida.fecha_consulta, FECHA)
        self.assertIsInstance(leida.fecha_consulta, date)
        self.assertEqual((leida.motivo, leida.valor_base), ("Control", 15000))
        self.assertEqual(leida.estado, EstadoConsulta.AGENDADA)
        self.assertIs(leida.tiene_detalle(), False)
        # El veterinario vuelve COMPLETO (lo arma el VeterinarioDAO)
        self.assertEqual(leida.veterinario.rut, "11111111-1")
        self.assertEqual(len(leida.veterinario.especialidades), 1)
        self.assertEqual(len(leida.veterinario.especies), 1)

    def test_se_guarda_el_texto_del_estado_y_la_fecha_iso(self) -> None:
        self.agendar()
        with self.conexion.obtener_conexion() as conn:
            sql = "SELECT estado, fecha_consulta FROM CONSULTA"
            fila = conn.execute(sql).fetchone()
        self.assertEqual(tuple(fila), ("AGENDADA", "2026-11-23"))

    def test_listar_por_mascota_y_todas(self) -> None:
        self.agendar()
        self.agendar()
        self.assertEqual(len(self.dao.listar_por_mascota(self.firulais.id_mascota)), 2)
        self.assertEqual(len(self.dao.listar_todas()), 2)
        self.assertEqual(self.dao.listar_por_mascota(99), [])  # nunca None

    def test_obtener_inexistente(self) -> None:
        for id_inexistente in (99, 0, -1, 10**20):
            with self.subTest(id=id_inexistente):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.dao.obtener_por_id_estricto(id_inexistente)

    def test_mascota_inexistente_no_deja_nada(self) -> None:
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.insertar(99, FECHA, "Control", 0, self.carlos)
        self.assertEqual(self.dao.listar_todas(), [])
        self.assertEqual(self.agendar().id_consulta, 1)  # no gastó el ID

    def test_datos_invalidos_no_llegan_a_la_bd(self) -> None:
        # El modelo limpia y valida ANTES del INSERT (validar_datos)
        for caso, datos in {
            "motivo vacío": (FECHA, "", 0, self.carlos),
            "valor negativo": (FECHA, "Control", -1, self.carlos),
            "sin veterinario": (FECHA, "Control", 0, "Carlos"),
            "fecha como texto": ("2026-11-23", "Control", 0, self.carlos),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(DatosInvalidosError):
                    self.dao.insertar(self.firulais.id_mascota, *datos)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM CONSULTA"), 0)

    def test_leer_no_tiene_problema_n_mas_1(self) -> None:
        # 10 consultas con 2 recetas cada una: siempre las mismas 7 lecturas
        # (3 de consultas + 3 del VeterinarioDAO + 1 del MedicamentoDAO).
        # Preguntando una por una serían más de 30.
        for _ in range(10):
            consulta = self.en_atencion()
            self.recetar(consulta, self.amoxicilina)
            self.recetar(consulta, self.meloxicam)
        self.conexion.selects.clear()
        self.assertEqual(len(self.dao.listar_todas()), 10)
        self.assertEqual(len(self.conexion.selects), 7)

    def test_agrupar_por_mascota(self) -> None:
        # Para armar las fichas de TODOS los dueños de una vez (sin N+1)
        self.agendar(10000)
        self.agendar(20000)
        grupos = self.dao.agrupar_por_mascota()
        self.assertEqual(list(grupos), [self.firulais.id_mascota])
        self.assertEqual(
            [c.valor_base for c in grupos[self.firulais.id_mascota]], [10000, 20000]
        )
        self.assertEqual(grupos.get(99, []), [])  # sin consultas: no aparece

    def test_agrupar_tampoco_tiene_problema_n_mas_1(self) -> None:
        for _ in range(5):
            self.recetar(self.en_atencion())
        self.conexion.selects.clear()
        self.dao.agrupar_por_mascota()
        self.assertEqual(len(self.conexion.selects), 7)

    def test_el_mismo_medicamento_es_el_mismo_objeto_en_una_lectura(self) -> None:
        # Necesario para que la suma por medicamento (stock) funcione
        consulta = self.en_atencion()
        self.recetar(consulta, cantidad=3)
        self.recetar(consulta, cantidad=3)
        detalle = self.leer(consulta).detalle
        primera, segunda = detalle.recetas
        self.assertIs(primera.medicamento, segunda.medicamento)


# ======================================================================
# U: DIAGNÓSTICO (AGENDADA -> EN_ATENCION)
# ======================================================================
class TestFiltrosEnLaBD(BaseConsultaDAO):
    """Lo que antes se filtraba en Python ahora lo responde la BD (WHERE,
    JOIN, ORDER BY): estos tests revisan que el filtro esté en el SQL."""

    def setUp(self) -> None:
        super().setUp()
        # Un segundo dueño con su perro, para ver que no se mezclan
        pedro = PropietarioDAO(self.conexion).insertar(
            "11111111-1", "Pedro", "Rojas", "987654321", "Talca"
        )
        self.rocky = MascotaDAO(self.conexion).insertar(
            pedro.id_propietario, "Rocky", date(2021, 5, 5), self.firulais.raza
        )
        self.id_pedro = pedro.id_propietario

    def agendar_el(self, fecha: date, mascota: Mascota | None = None) -> Consulta:
        return self.agendar(20000, fecha, mascota)

    def test_agrupar_del_propietario_trae_solo_sus_mascotas(self) -> None:
        self.agendar_el(FECHA)
        de_rocky = self.agendar_el(FECHA, self.rocky)
        grupos = self.dao.agrupar_por_mascota_del_propietario(self.id_pedro)
        self.assertEqual(list(grupos), [self.rocky.id_mascota])  # Firulais no
        self.assertEqual(
            [c.id_consulta for c in grupos[self.rocky.id_mascota]],
            [de_rocky.id_consulta],
        )
        self.assertEqual(self.dao.agrupar_por_mascota_del_propietario(99), {})

    def test_agendadas_desde_filtra_estado_y_fecha_y_ordena(self) -> None:
        tarde = self.agendar_el(date(2026, 12, 20))
        temprano = self.agendar_el(date(2026, 12, 10), self.rocky)
        mismo_dia = self.agendar_el(date(2026, 12, 10))
        self.agendar_el(date(2026, 12, 1))  # antes de la fecha: no sale
        atendida = self.agendar_el(date(2026, 12, 15))
        self.diagnosticar(atendida)  # EN_ATENCION: ya no está agendada
        cancelada = self.agendar_el(date(2026, 12, 16))
        self.dao.cancelar(cancelada.id_consulta)

        leidas = self.dao.listar_agendadas_desde(date(2026, 12, 10))
        # Por fecha; el mismo día, por N° (el día límite se incluye)
        self.assertEqual(
            [c.id_consulta for c in leidas],
            [temprano.id_consulta, mismo_dia.id_consulta, tarde.id_consulta],
        )
        self.assertEqual(self.dao.listar_agendadas_desde(date(2027, 1, 1)), [])

    def test_listar_por_estados_filtra_en_la_bd(self) -> None:
        agendada = self.agendar_el(FECHA)
        atendida = self.agendar_el(FECHA)
        atendida = self.diagnosticar(atendida)
        self.recetar(atendida)
        cancelada = self.agendar_el(FECHA)
        self.dao.cancelar(cancelada.id_consulta)

        def en(*estados: EstadoConsulta) -> list:
            return [c.id_consulta for c in self.dao.listar_por_estados(estados)]

        self.assertEqual(en(EstadoConsulta.AGENDADA), [agendada.id_consulta])
        self.assertEqual(
            en(EstadoConsulta.EN_ATENCION, EstadoConsulta.CANCELADA),
            [atendida.id_consulta, cancelada.id_consulta],
        )
        # Con su detalle y receta; las 3 lecturas propias filtran por estado
        self.conexion.selects.clear()
        (leida,) = self.dao.listar_por_estados([EstadoConsulta.EN_ATENCION])
        self.assertEqual(len(leida.detalle.recetas), 1)
        propias = [
            sql
            for sql in self.conexion.selects
            if "FROM CONSULTA" in sql
            or "FROM DETALLE_CONSULTA" in sql
            or "FROM RECETA_MEDICA" in sql
        ]
        self.assertEqual(len(propias), 3)
        for sql in propias:
            self.assertIn("""json_each('["EN_ATENCION"]')""", sql)
        # Sin estados válidos: [] sin ir a la BD
        self.conexion.selects.clear()
        for raros in ([], ["AGENDADA"], [None]):
            with self.subTest(estados=raros):
                self.assertEqual(self.dao.listar_por_estados(raros), [])
        self.assertEqual(self.conexion.selects, [])

    def test_dueno_y_mascota_solo_de_esas_consultas(self) -> None:
        mascotas = MascotaDAO(self.conexion)
        primera = self.agendar_el(FECHA)
        de_rocky = self.agendar_el(FECHA, self.rocky)
        segunda = self.agendar_el(FECHA)
        ids = [segunda.id_consulta, primera.id_consulta, 99]
        grupos = mascotas.agrupar_por_consulta(ids)
        self.assertEqual(list(grupos), [primera.id_consulta, segunda.id_consulta])
        id_dueno, firulais = grupos[primera.id_consulta]
        self.assertEqual(firulais.nombre, "Firulais")
        self.assertNotEqual(id_dueno, self.id_pedro)
        self.assertIs(grupos[segunda.id_consulta][1], firulais)  # mismo objeto
        de_pedro = mascotas.agrupar_por_consulta([de_rocky.id_consulta])
        self.assertEqual(de_pedro[de_rocky.id_consulta][0], self.id_pedro)
        self.conexion.selects.clear()
        for raros in ([], ["1 OR 1=1", True, 1.0, None, 0]):
            with self.subTest(ids=raros):
                self.assertEqual(mascotas.agrupar_por_consulta(raros), {})
        # "[]" es un filtro que no deja pasar a nadie, nunca "sin filtro"
        for sql in self.conexion.selects:
            self.assertIn("json_each('[]')", sql)

    def test_lee_solo_el_veterinario_y_los_medicamentos_que_usa(self) -> None:
        # Antes traía TODOS los vets y TODO el catálogo para armar una consulta
        consulta = self.en_atencion()
        self.recetar(consulta, self.meloxicam)
        self.recetar(consulta, self.meloxicam)
        todos = AssertionError("no debe pedir la lista completa")
        with (
            patch.object(self.veterinarios, "listar_todos", side_effect=todos),
            patch.object(self.medicamentos, "listar_todos", side_effect=todos),
            patch.object(
                self.veterinarios,
                "listar_por_ids",
                wraps=self.veterinarios.listar_por_ids,
            ) as vets,
            patch.object(
                self.medicamentos,
                "listar_por_ids",
                wraps=self.medicamentos.listar_por_ids,
            ) as meds,
        ):
            leida = self.leer(consulta)
        self.assertEqual(set(vets.call_args.args[0]), {self.carlos.id_veterinario})
        self.assertEqual(set(meds.call_args.args[0]), {self.meloxicam.id_medicamento})
        primera, segunda = leida.detalle.recetas
        self.assertEqual(primera.medicamento.nombre_comercial, "MELOXICAM")
        self.assertIs(primera.medicamento, segunda.medicamento)  # mapa de identidad

    def test_contar_por_veterinario_y_por_medicamento(self) -> None:
        # IDs distintos a propósito (vet 2 / mascota 1): si el COUNT mirara la
        # columna equivocada, el número cambiaría
        luisa = self.veterinarios.insertar(
            "7654321-6", "Luisa", "Mora", "912345678", self.carlos.especialidades
        )
        self.agendar_el(FECHA, self.rocky)  # Carlos (1) atiende a Rocky (2)
        consulta = self.agendar_el(FECHA, self.rocky)
        self.dao.insertar(self.firulais.id_mascota, FECHA, "Control", 20000, luisa)
        self.assertEqual(self.dao.contar_por_veterinario(self.carlos.id_veterinario), 2)
        self.assertEqual(self.dao.contar_por_veterinario(luisa.id_veterinario), 1)
        self.assertEqual(self.dao.contar_por_veterinario(99), 0)

        consulta = self.diagnosticar(consulta)
        self.recetar(consulta)
        self.recetar(consulta)
        self.recetar(consulta, self.meloxicam)
        contar = self.dao.contar_recetas_con_medicamento
        self.assertEqual(contar(self.amoxicilina.id_medicamento), 2)
        self.assertEqual(contar(self.meloxicam.id_medicamento), 1)
        self.assertEqual(contar(99), 0)

    def test_los_filtros_no_cambian_la_cantidad_de_select(self) -> None:
        self.agendar_el(date(2026, 12, 10))
        for leer in (
            lambda: self.dao.agrupar_por_mascota_del_propietario(self.id_pedro),
            lambda: self.dao.listar_agendadas_desde(date(2026, 12, 1)),
        ):
            self.conexion.selects.clear()
            leer()
            # 3 propias + 3 del VeterinarioDAO + 1 del MedicamentoDAO
            self.assertLessEqual(len(self.conexion.selects), 7)


class TestRegistrarDetalle(BaseConsultaDAO):
    def test_guarda_el_detalle_y_cambia_el_estado_juntos(self) -> None:
        consulta = self.en_atencion()
        self.assertEqual(consulta.detalle.id_detalle, 1)
        leida = self.leer(consulta)
        self.assertEqual(leida.estado, EstadoConsulta.EN_ATENCION)
        self.assertEqual(leida.detalle.diagnostico, "Otitis")

    def test_devuelve_el_detalle_con_el_id_de_la_bd(self) -> None:
        self.en_atencion()
        segunda = self.agendar()
        detalle = self.dao.registrar_detalle(segunda.id_consulta, "Sarna", "Baño")
        self.assertEqual((detalle.id_detalle, detalle.diagnostico), (2, "Sarna"))
        self.assertEqual(self.leer(segunda).detalle.id_detalle, 2)

    def test_dos_ventanas_registran_el_diagnostico(self) -> None:
        consulta = self.agendar()
        ventana_1, ventana_2 = self.leer(consulta), self.leer(consulta)
        self.diagnosticar(ventana_1, "Otitis")
        # La segunda no se enteró: en SU objeto seguía AGENDADA
        self.assertEqual(ventana_2.estado, EstadoConsulta.AGENDADA)
        with self.assertRaises(OperacionInvalidaError):
            self.diagnosticar(ventana_2, "Sarna")
        # Queda el primer diagnóstico, uno solo
        detalle = self.leer(consulta).detalle
        self.assertEqual(detalle.diagnostico, "Otitis")
        self.assertEqual(self.contar("SELECT COUNT(*) FROM DETALLE_CONSULTA"), 1)

    def test_consulta_cancelada_en_otra_ventana(self) -> None:
        consulta = self.agendar()
        self.dao.cancelar(consulta.id_consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.diagnosticar(consulta)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM DETALLE_CONSULTA"), 0)

    def test_consulta_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.registrar_detalle(99, "Otitis", "Antibiótico")

    def test_datos_invalidos_no_llegan_a_la_bd(self) -> None:
        consulta = self.agendar()
        for diagnostico, tratamiento in (("", "Nada"), ("Otitis", "  "), (5, "x")):
            with self.subTest(diagnostico=diagnostico, tratamiento=tratamiento):
                with self.assertRaises(DatosInvalidosError):
                    self.dao.registrar_detalle(
                        consulta.id_consulta, diagnostico, tratamiento
                    )
        self.assertEqual(self.contar("SELECT COUNT(*) FROM DETALLE_CONSULTA"), 0)
        # Ni siquiera cambió el estado (todo o nada)
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.AGENDADA)


# ======================================================================
# RECETAS
# ======================================================================
class TestRecetas(BaseConsultaDAO):
    def test_insertar_y_leer(self) -> None:
        consulta = self.en_atencion()
        receta = self.recetar(consulta, self.meloxicam, cantidad=3)
        self.assertEqual(receta.id_receta_medica, 1)
        detalle = self.leer(consulta).detalle
        (leida,) = detalle.recetas
        self.assertEqual(leida.medicamento.nombre_comercial, "MELOXICAM")
        self.assertEqual(leida.cantidad, 3)
        self.assertIs(leida.fue_despachada, False)  # todavía no se cobra

    def test_actualizar_y_eliminar(self) -> None:
        consulta = self.en_atencion()
        receta = self.recetar(consulta)
        otra = self.recetar(consulta, self.meloxicam)
        consulta.modificar_receta(receta, 5, "1 c/8h")
        self.dao.actualizar_receta(receta)
        self.dao.eliminar_receta(otra.id_receta_medica)
        detalle = self.leer(consulta).detalle
        (leida,) = detalle.recetas
        self.assertEqual((leida.cantidad, leida.instrucciones), (5, "1 c/8h"))

    def test_no_se_tocan_recetas_si_la_consulta_no_esta_en_atencion(self) -> None:
        consulta = self.en_atencion()
        receta = self.recetar(consulta)
        self.completar(consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.insertar_receta(
                consulta.detalle.id_detalle, 1, "1 c/12h", self.meloxicam
            )
        with self.assertRaises(OperacionInvalidaError):
            self.dao.actualizar_receta(receta)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.eliminar_receta(receta.id_receta_medica)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM RECETA_MEDICA"), 1)

    def test_receta_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.eliminar_receta(99)
        fantasma = RecetaMedica(99, 1, "1 c/12h", self.amoxicilina)
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.actualizar_receta(fantasma)

    def test_medicamento_que_no_esta_en_la_bd(self) -> None:
        consulta = self.en_atencion()
        inventado = Medicamento(99, "Inventado", 100, 5)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.insertar_receta(
                consulta.detalle.id_detalle, 1, "1 c/12h", inventado
            )

    def test_datos_invalidos_no_llegan_a_la_bd(self) -> None:
        consulta = self.en_atencion()
        for caso, datos in {
            "cantidad 0": (0, "1 c/12h", self.amoxicilina),
            "cantidad como texto": ("2", "1 c/12h", self.amoxicilina),
            "sin indicaciones": (2, "", self.amoxicilina),
            "sin medicamento": (2, "1 c/12h", "AMOXICILINA"),
        }.items():
            with self.subTest(caso=caso):
                with self.assertRaises(DatosInvalidosError):
                    self.dao.insertar_receta(consulta.detalle.id_detalle, *datos)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM RECETA_MEDICA"), 0)

    def test_medicamento_recetado_no_se_puede_eliminar(self) -> None:
        # Con la tabla RECETA_MEDICA REAL (antes se probaba con una de prueba)
        self.recetar(self.en_atencion())
        with self.assertRaises(ReferenciaIntegridadError) as error:
            self.medicamentos.eliminar(self.amoxicilina.id_medicamento)
        self.assertIn("recetas", str(error.exception))

    def test_mascota_y_veterinario_con_consultas_no_se_eliminan(self) -> None:
        self.agendar()
        with self.assertRaises(ReferenciaIntegridadError):
            self.veterinarios.eliminar(self.carlos.id_veterinario)
        with self.assertRaises(ReferenciaIntegridadError):
            MascotaDAO(self.conexion).eliminar(self.firulais.id_mascota)


# ======================================================================
# COMPLETAR (una sola transacción)
# ======================================================================
class TestCompletar(BaseConsultaDAO):
    def test_guarda_estado_stock_y_precios(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta, self.amoxicilina, cantidad=2)
        self.recetar(consulta, self.amoxicilina, cantidad=3)  # se suman: 5
        self.recetar(consulta, self.meloxicam, cantidad=1)
        self.completar(consulta)
        leida = self.leer(consulta)
        self.assertEqual(leida.estado, EstadoConsulta.COMPLETADA)
        self.assertEqual(self.stocks(), (5, 3))
        precios = [r.precio_cobrado for r in leida.detalle.recetas]
        self.assertEqual(precios, [5000, 5000, 3000])

    def test_leer_muchas_veces_no_vuelve_a_cobrar(self) -> None:
        # EL problema que resolvió la opción A, ahora con la BD real
        consulta = self.en_atencion()
        self.recetar(consulta, cantidad=2)
        self.completar(consulta)
        for _ in range(5):
            self.leer(consulta)
            self.dao.listar_todas()
        self.assertEqual(self.stock(self.amoxicilina), 8)  # se descontó UNA vez

    def test_el_precio_queda_congelado_en_la_bd(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta, cantidad=2)
        self.completar(consulta)
        # La farmacia sube el precio DESPUÉS
        subido = self.medicamentos.obtener_por_id_estricto(1)
        subido.precio = 9000
        self.medicamentos.actualizar(subido)
        # 20.000 + 2 x 5.000 (el de ese día, no los 9.000 de hoy)
        self.assertEqual(self.leer(consulta).calcular_costo_total_consulta(), 30000)

    def test_dos_ventanas_despachan_el_mismo_stock(self) -> None:
        # Hay 10 Amoxicilinas. Dos consultas piden 6 cada una, y cada ventana
        # leyó el stock ANTES de que la otra completara: las dos ven 10.
        primera, segunda = self.en_atencion(), self.en_atencion()
        self.recetar(primera, cantidad=6)
        self.recetar(segunda, cantidad=6)
        ventana_1, ventana_2 = self.leer(primera), self.leer(segunda)
        self.completar(ventana_1)  # stock 10 -> 4
        # En memoria la ventana 2 cree que hay 10, así que el MODELO la deja...
        ventana_2.cambiar_estado(EstadoConsulta.COMPLETADA)
        # ...pero la BD revisa "stock >= 6" con el stock REAL y la detiene
        with self.assertRaises(StockInsuficienteError) as error:
            self.dao.completar(ventana_2)
        self.assertIn("AMOXICILINA (se piden 6, hay 4)", str(error.exception))
        # Nada a medias: la segunda sigue EN_ATENCION, sin cobrar, stock 4
        leida = self.leer(segunda)
        self.assertEqual(leida.estado, EstadoConsulta.EN_ATENCION)
        self.assertIs(leida.detalle.recetas[0].fue_despachada, False)
        self.assertEqual(self.stock(self.amoxicilina), 4)

    def test_todo_o_nada_si_falta_un_medicamento(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta, self.amoxicilina, cantidad=2)  # alcanza
        self.recetar(consulta, self.meloxicam, cantidad=3)  # alcanza (hay 4)...
        ventana = self.leer(consulta)
        # ...pero otra ventana se lleva 2 Meloxicam antes (queda 2)
        otra = self.en_atencion()
        self.recetar(otra, self.meloxicam, cantidad=2)
        self.completar(otra)
        ventana.cambiar_estado(EstadoConsulta.COMPLETADA)
        with self.assertRaises(StockInsuficienteError):
            self.dao.completar(ventana)
        # La Amoxicilina (que sí alcanzaba) tampoco se descontó
        self.assertEqual(self.stocks(), (10, 2))
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.EN_ATENCION)

    def test_completar_dos_veces_desde_dos_ventanas(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta, cantidad=3)
        ventana_1, ventana_2 = self.leer(consulta), self.leer(consulta)
        self.completar(ventana_1)
        ventana_2.cambiar_estado(EstadoConsulta.COMPLETADA)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.completar(ventana_2)
        self.assertEqual(self.stock(self.amoxicilina), 7)  # se descontó UNA vez

    def test_otra_ventana_la_cancelo(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta, cantidad=3)
        ventana = self.leer(consulta)
        self.dao.cancelar(consulta.id_consulta)  # la otra ventana cancela
        ventana.cambiar_estado(EstadoConsulta.COMPLETADA)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.completar(ventana)
        # Sigue CANCELADA y no se cobró ni se descontó nada
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.CANCELADA)
        self.assertEqual(self.stock(self.amoxicilina), 10)

    def test_otra_ventana_agrego_una_receta(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta, cantidad=2)
        ventana_1, ventana_2 = self.leer(consulta), self.leer(consulta)
        self.recetar(ventana_2, self.meloxicam, cantidad=1)  # la 1 no la conoce
        ventana_1.cambiar_estado(EstadoConsulta.COMPLETADA)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.completar(ventana_1)
        # Si se hubiera guardado, la receta de Meloxicam quedaba sin cobrar
        self.assertEqual(self.stock(self.amoxicilina), 10)
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.EN_ATENCION)

    def test_otra_ventana_anulo_una_receta(self) -> None:
        consulta = self.en_atencion()
        receta = self.recetar(consulta, cantidad=2)
        ventana = self.leer(consulta)
        self.dao.eliminar_receta(receta.id_receta_medica)
        ventana.cambiar_estado(EstadoConsulta.COMPLETADA)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.completar(ventana)
        self.assertEqual(self.stock(self.amoxicilina), 10)

    def test_solo_guarda_consultas_ya_completadas(self) -> None:
        consulta = self.en_atencion()
        with self.assertRaises(PersistenciaError):
            self.dao.completar(consulta)  # el modelo no la completó
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.EN_ATENCION)


# ======================================================================
# CANCELAR
# ======================================================================
class TestCancelar(BaseConsultaDAO):
    def test_cancelar_agendada_o_en_atencion(self) -> None:
        agendada = self.agendar()
        en_atencion = self.en_atencion()
        self.recetar(en_atencion, cantidad=3)
        for consulta in (agendada, en_atencion):
            with self.subTest(id=consulta.id_consulta):
                self.dao.cancelar(consulta.id_consulta)
                self.assertEqual(self.leer(consulta).estado, EstadoConsulta.CANCELADA)
        self.assertEqual(self.stock(self.amoxicilina), 10)  # no toca stock

    def test_no_se_cancela_una_terminada(self) -> None:
        consulta = self.en_atencion()
        self.completar(consulta)
        with self.assertRaises(OperacionInvalidaError):
            self.dao.cancelar(consulta.id_consulta)
        self.assertEqual(self.leer(consulta).estado, EstadoConsulta.COMPLETADA)

    def test_cancelar_inexistente(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.cancelar(99)


# ======================================================================
# DATOS DAÑADOS (alguien modificó el archivo a mano)
# ======================================================================
class TestDatosDanados(BaseConsultaDAO):
    def test_estado_inventado(self) -> None:
        with self.conexion.obtener_conexion() as conn:
            conn.execute("PRAGMA ignore_check_constraints = ON;")
            conn.execute(
                TestTablas.SQL_CONSULTA,
                (1, 1, "2026-11-23", "Control", 0, "PAGADA"),
            )
        with self.assertRaises(PersistenciaError):
            self.dao.listar_todas()

    def test_combinacion_imposible_la_rechaza_el_modelo(self) -> None:
        # La BD no puede revisar "COMPLETADA exige detalle" (son dos tablas),
        # pero el modelo sí, al leer: la segunda barrera funciona
        self.ejecutar_sql(
            TestTablas.SQL_CONSULTA, (1, 1, "2026-11-23", "Control", 0, "COMPLETADA")
        )
        with self.assertRaises(PersistenciaError) as error:
            self.dao.obtener_por_id_estricto(1)
        self.assertIsInstance(error.exception.__cause__, ValueError)

    def test_receta_cobrada_en_una_consulta_sin_completar(self) -> None:
        consulta = self.en_atencion()
        self.recetar(consulta)
        self.ejecutar_sql("UPDATE RECETA_MEDICA SET precio_cobrado = 1")
        with self.assertRaises(PersistenciaError):
            self.leer(consulta)


class TestSeguridad(BaseConsultaDAO):
    def test_inyeccion_en_los_textos(self) -> None:
        # Los textos viajan por '?': se guardan tal cual, no se ejecutan
        ataque = "x'); DROP TABLE CONSULTA; --"
        consulta = self.dao.insertar(1, FECHA, ataque, 0, self.carlos)
        self.assertEqual(self.leer(consulta).motivo, ataque)
        self.assertEqual(len(self.dao.listar_todas()), 1)

    def test_duplicado_de_detalle_no_muestra_detalles_tecnicos(self) -> None:
        # Alguien devolvió a mano la consulta a AGENDADA (ya tenía detalle):
        # el UPDATE de estado pasa, pero el UNIQUE impide un segundo detalle
        self.en_atencion()
        self.ejecutar_sql("UPDATE CONSULTA SET estado = 'AGENDADA'")
        with self.assertRaises(ElementoDuplicadoError) as error:
            self.dao.registrar_detalle(1, "Otra", "Antibiótico")
        self.assertNotIn("UNIQUE", str(error.exception))


if __name__ == "__main__":
    unittest.main()
