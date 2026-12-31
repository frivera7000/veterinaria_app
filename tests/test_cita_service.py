"""
Tests de services/cita_service.py con los DAO reales y una BD temporal.
El reloj es fijo: lunes 04-01-2027 a las 10:10.

Cómo ejecutarlos:
    py -m unittest tests.test_cita_service -v
"""

import tempfile
import threading
import unittest
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from time import sleep
from unittest import mock

from clientes import FeriadosCliente
from dao import (
    CitaDAO,
    ConsultaDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    VeterinarioDAO,
)
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
    ServicioExternoError,
    VetCareError,
)
from main import armar_servicios, crear_tablas
from models import Cita, Consulta, EstadoCita, EstadoConsulta, Feriado, MotivoCita
from services import CitaService, ConsultaService, FeriadoService
from tests.test_cita import rut_de
from tests.test_feriado_service import crear_feriado_service

PERRO, GATO, CONEJO, HURON = 1, 2, 3, 8
GENERAL, EXOTICOS = 1, 3
LUNES = date(2027, 1, 4)
MARTES = date(2027, 1, 5)
SABADO = date(2027, 1, 9)
DOMINGO = date(2027, 1, 10)
LAS_10, LAS_11 = time(10, 0), time(11, 0)


class BaseCitas(unittest.TestCase):
    """Carlos y Marta atienden perros y gatos; Luisa, solo conejos."""

    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.conexion = ConexionDB(Path(carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        self.ahora = datetime(2027, 1, 4, 10, 10)
        self.servicios = armar_servicios(self.conexion, crear_feriado_service())
        self.servicio = self.crear_agenda(crear_feriado_service())
        self.consultas = self.crear_consultas()
        self.servicios = replace(
            self.servicios, citas=self.servicio, consultas=self.consultas
        )
        self.carlos = self.veterinario("87654321-4", "Carlos", [PERRO, GATO])
        self.marta = self.veterinario("7654321-6", "Marta", [PERRO, GATO])
        self.luisa = self.veterinario("10000013-K", "Luisa", [CONEJO])
        self.numero = 20_000_000

    def crear_agenda(self, feriados: FeriadoService) -> CitaService:
        veterinarios = VeterinarioDAO(self.conexion)
        return CitaService(
            CitaDAO(self.conexion, veterinarios),
            veterinarios,
            self.servicios.catalogo,
            feriados,
            ahora=lambda: self.ahora,
        )

    def crear_consultas(self) -> ConsultaService:
        """Con el mismo reloj fijo de la agenda."""
        veterinarios = VeterinarioDAO(self.conexion)
        medicamentos = MedicamentoDAO(self.conexion)
        return ConsultaService(
            ConsultaDAO(self.conexion, veterinarios, medicamentos),
            MascotaDAO(self.conexion),
            veterinarios,
            medicamentos,
            PropietarioDAO(self.conexion),
            CitaDAO(self.conexion, veterinarios),
            ahora=lambda: self.ahora,
        )

    def veterinario(self, rut: str, nombre: str, especies: list[int]) -> int:
        """Registra al veterinario y devuelve su ID."""
        servicio = self.servicios.veterinarios
        vet = servicio.registrar_veterinario(
            rut, nombre, "Soto", "987654321", [GENERAL, EXOTICOS]
        )
        for especie in especies:
            servicio.asignar_especie_a_veterinario(vet.id_veterinario, especie)
        return vet.id_veterinario

    def reservar(self, id_especie=PERRO, fecha=MARTES, hora=LAS_10, **cambios) -> Cita:
        """Reserva con un RUT distinto cada vez (salvo que se indique)."""
        self.numero += 1
        datos = {
            "rut": rut_de(self.numero),
            "telefono": "912345678",
            "motivo": MotivoCita.CONTROL,
            "comentario": "",
        }
        datos.update(cambios)
        return self.servicio.reservar(
            id_especie=id_especie, fecha=fecha, hora=hora, **datos
        )

    def cancelar(self, cita: Cita) -> None:
        self.servicio.cancelar(cita.id_cita)

    def disponible(self, id_especie=PERRO, fecha=MARTES, hora=LAS_10) -> bool:
        for bloque in self.servicio.horas_del_dia(fecha, id_especie):
            if bloque.hora == hora:
                return bloque.disponible
        raise AssertionError("La hora no está en la lista")


# ======================================================================
# HORARIO
# ======================================================================
class TestHorario(BaseCitas):
    def test_lista_todos_los_bloques_del_dia(self) -> None:
        for dia in (MARTES, SABADO):
            horas = self.servicio.horas_del_dia(dia, PERRO)
            self.assertEqual(len(horas), 20)
            self.assertEqual(horas[0].hora, time(9, 0))
            self.assertEqual(horas[1].hora, time(9, 30))
            self.assertEqual(horas[-1].hora, time(18, 30))
            self.assertTrue(all(h.disponible for h in horas))

    def test_las_horas_que_ya_pasaron_salen_en_gris(self) -> None:
        # Son las 10:10: el bloque de las 10:00 ya empezó
        self.assertFalse(self.disponible(fecha=LUNES, hora=LAS_10))
        self.assertTrue(self.disponible(fecha=LUNES, hora=time(10, 30)))
        with self.assertRaisesRegex(OperacionInvalidaError, "ya pasaron"):
            self.reservar(fecha=LUNES, hora=LAS_10)
        self.reservar(fecha=LUNES, hora=time(10, 30))

    def test_domingo_y_fechas_pasadas_no_se_atienden(self) -> None:
        for dia, mensaje in (
            (DOMINGO, "domingos"),
            (LUNES - timedelta(days=2), "pasada"),
        ):
            with self.subTest(dia=dia):
                with self.assertRaisesRegex(OperacionInvalidaError, mensaje):
                    self.servicio.horas_del_dia(dia, PERRO)
                with self.assertRaisesRegex(OperacionInvalidaError, mensaje):
                    self.reservar(fecha=dia)

    def test_se_reserva_este_mes_y_los_dos_siguientes(self) -> None:
        for hoy, limite in (
            (datetime(2027, 1, 4), date(2027, 3, 31)),
            (datetime(2027, 1, 31), date(2027, 3, 31)),
            (datetime(2026, 12, 31), date(2027, 2, 28)),
            (datetime(2027, 10, 1), date(2027, 12, 31)),
            (datetime(2027, 12, 1), date(2028, 2, 29)),  # bisiesto
        ):
            with self.subTest(hoy=hoy):
                self.ahora = hoy
                self.assertEqual(self.servicio.ultima_fecha(), limite)
        self.ahora = datetime(2027, 1, 4, 10, 10)
        self.reservar(fecha=date(2027, 3, 31))
        for accion in (self.disponible, self.reservar):
            with self.assertRaisesRegex(OperacionInvalidaError, "hasta el 31-03-2027"):
                accion(fecha=date(2027, 4, 1))

    def test_solo_se_reserva_en_un_bloque_de_la_lista(self) -> None:
        for hora in (time(8, 30), time(10, 15), time(19, 0), time(3, 0)):
            with self.subTest(hora=hora):
                with self.assertRaisesRegex(OperacionInvalidaError, "no atiende"):
                    self.reservar(hora=hora)
        self.reservar(hora=time(18, 30))

    def test_fecha_que_no_es_fecha(self) -> None:
        for fecha in ("2027-01-05", None, datetime(2027, 1, 5)):
            with self.subTest(fecha=fecha):
                with self.assertRaises(DatosInvalidosError):
                    self.servicio.horas_del_dia(fecha, PERRO)


# ======================================================================
# CUPOS SEGÚN EL PLANTEL
# ======================================================================
class TestCupos(BaseCitas):
    def test_dos_veterinarios_dos_cupos(self) -> None:
        self.reservar()
        self.assertTrue(self.disponible())
        segunda = self.reservar()
        self.assertFalse(self.disponible())
        with self.assertRaisesRegex(OperacionInvalidaError, "disponibles"):
            self.reservar()
        # Otra hora u otro día siguen libres
        self.assertTrue(self.disponible(hora=LAS_11))
        self.assertTrue(self.disponible(fecha=SABADO))
        # Cancelar devuelve el cupo
        self.cancelar(segunda)
        self.assertTrue(self.disponible())
        self.reservar()

    def test_asignar_no_cambia_los_cupos(self) -> None:
        primera, segunda = self.reservar(), self.reservar()
        self.servicio.asignar_veterinario(primera.id_cita, self.carlos)
        self.assertFalse(self.disponible())
        self.servicio.asignar_veterinario(segunda.id_cita, self.marta)
        self.assertFalse(self.disponible())

    def test_un_gato_tambien_ocupa_al_que_atiende_perros(self) -> None:
        self.reservar(GATO)
        self.reservar(PERRO)
        self.assertFalse(self.disponible(PERRO))
        self.assertFalse(self.disponible(GATO))

    def test_un_gato_asignado_tambien_ocupa(self) -> None:
        gato = self.reservar(GATO)
        self.servicio.asignar_veterinario(gato.id_cita, self.carlos)
        self.assertTrue(self.disponible(PERRO))
        self.reservar(PERRO)
        self.assertFalse(self.disponible(PERRO))

    def test_un_animal_de_otro_plantel_no_ocupa(self) -> None:
        self.reservar(CONEJO)
        self.assertFalse(self.disponible(CONEJO))
        self.assertTrue(self.disponible(PERRO))
        self.reservar(PERRO)
        self.reservar(PERRO)

    def test_siempre_alcanza_para_todos(self) -> None:
        """Plantel cruzado: lo aceptado se puede repartir entre doctores."""
        self.veterinario("11111111-1", "Ivan", [GATO, CONEJO])
        aceptadas = []
        for especie in (GATO, PERRO, CONEJO, PERRO, GATO, CONEJO, PERRO, GATO):
            try:
                aceptadas.append(self.reservar(especie))
            except OperacionInvalidaError:
                continue
        self.assertGreaterEqual(len(aceptadas), 3)
        libres = [
            {
                v.id_veterinario
                for v in self.servicio.listar_veterinarios_libres(c.id_cita)
            }
            for c in aceptadas
        ]
        self.assertTrue(se_pueden_repartir(libres))

    def test_animal_sin_plantel_o_que_no_existe(self) -> None:
        with self.assertRaisesRegex(OperacionInvalidaError, "HURON"):
            self.servicio.horas_del_dia(MARTES, HURON)
        with self.assertRaisesRegex(OperacionInvalidaError, "HURON"):
            self.reservar(HURON)
        for raro in (99, "1", None):
            with self.subTest(id_especie=raro):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.servicio.horas_del_dia(MARTES, raro)

    def test_dos_ventanas_no_toman_el_mismo_ultimo_cupo(self) -> None:
        self.reservar()  # queda UN cupo
        barrera = threading.Barrier(6)
        resultados: list[str] = []

        def tomar(numero: int) -> None:
            barrera.wait()
            try:
                self.servicio.reservar(
                    rut_de(numero),
                    "912345678",
                    PERRO,
                    MotivoCita.CONTROL,
                    "",
                    MARTES,
                    LAS_10,
                )
                resultados.append("ok")
            except VetCareError:
                resultados.append("no")

        hilos = [
            threading.Thread(target=tomar, args=(30_000_000 + n,)) for n in range(6)
        ]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
        self.assertEqual(sorted(resultados), ["no"] * 5 + ["ok"])


def se_pueden_repartir(libres: list[set[int]]) -> bool:
    """¿Existe un veterinario distinto para cada cita? (prueba todas)"""
    if not libres:
        return True
    return any(
        se_pueden_repartir([otros - {vet} for otros in libres[1:]]) for vet in libres[0]
    )


# ======================================================================
# RESERVAR
# ======================================================================
class TestReservar(BaseCitas):
    def test_queda_por_asignar_y_guardada(self) -> None:
        cita = self.reservar(motivo=MotivoCita.OTRO, comentario="Corte de uñas")
        self.assertEqual(cita.estado, EstadoCita.POR_ASIGNAR)
        self.assertEqual((cita.fecha, cita.hora), (MARTES, LAS_10))
        pendientes = self.servicio.listar_por_asignar()
        self.assertEqual([c.id_cita for c in pendientes], [cita.id_cita])

    def test_un_rut_solo_tiene_una_cita_activa(self) -> None:
        cita = self.reservar(rut="12.345.678-5")
        with self.assertRaises(ElementoDuplicadoError) as contexto:
            self.reservar(CONEJO, SABADO, LAS_11, rut="123456785")
        # El mensaje no revela cuándo es la cita: la web lo muestra tal cual
        self.assertNotRegex(str(contexto.exception), r"\d")
        # Asignada sigue activa
        self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        with self.assertRaises(ElementoDuplicadoError):
            self.reservar(rut="12345678-5", hora=LAS_11)
        # Cancelada ya no cuenta
        self.cancelar(cita)
        self.reservar(rut="12345678-5", hora=LAS_11)

    def test_una_cita_de_un_dia_pasado_no_bloquea(self) -> None:
        self.reservar(rut="12345678-5")
        self.ahora = datetime(2027, 1, 5, 20, 0)  # el mismo martes: aún cuenta
        with self.assertRaises(ElementoDuplicadoError):
            self.reservar(rut="12345678-5", fecha=SABADO)
        self.ahora = datetime(2027, 1, 6, 9, 0)  # no llegó
        self.assertIsNone(self.servicio.buscar_cita_activa("12345678-5"))
        self.reservar(rut="12345678-5", fecha=SABADO)

    def test_buscar_cita_activa(self) -> None:
        self.reservar()
        cita = self.reservar(rut="12345678-5", fecha=SABADO)
        encontrada = self.servicio.buscar_cita_activa("12.345.678-5")
        assert encontrada is not None
        self.assertEqual(encontrada.id_cita, cita.id_cita)
        self.assertIsNone(self.servicio.buscar_cita_activa("11111111-1"))
        self.cancelar(cita)
        self.assertIsNone(self.servicio.buscar_cita_activa("12345678-5"))
        with self.assertRaises(DatosInvalidosError):
            self.servicio.buscar_cita_activa("hola")

    def test_datos_invalidos_no_guardan_nada(self) -> None:
        for cambio in (
            {"rut": "1-9"},
            {"telefono": "123"},
            {"motivo": "CONTROL"},
            {"motivo": MotivoCita.OTRO},
            {"hora": "10:00"},
        ):
            with self.subTest(cambio=cambio):
                with self.assertRaises(DatosInvalidosError):
                    self.reservar(**cambio)
        self.assertEqual(self.servicio.listar_por_asignar(), [])

    def test_feriado_pide_confirmacion(self) -> None:
        feriado = Feriado(MARTES, "Feriado de prueba", False)
        self.servicio = self.crear_agenda(crear_feriado_service(feriado))
        for valor in (False, None, "s"):
            with self.subTest(confirmar=valor):
                with self.assertRaisesRegex(OperacionInvalidaError, "feriado"):
                    self.reservar(confirmar_feriado=valor)
        self.reservar(confirmar_feriado=True)
        self.reservar(fecha=SABADO)  # día normal: no pregunta

    def test_sin_internet_se_reserva_igual(self) -> None:
        cliente = mock.Mock(spec=FeriadosCliente)
        cliente.obtener_feriados.side_effect = ServicioExternoError("sin red")
        self.servicio = self.crear_agenda(FeriadoService(cliente))
        self.reservar()


# ======================================================================
# ASIGNAR VETERINARIO
# ======================================================================
class TestAsignar(BaseCitas):
    def libres(self, cita: Cita) -> list[int]:
        veterinarios = self.servicio.listar_veterinarios_libres(cita.id_cita)
        return [v.id_veterinario for v in veterinarios]

    def test_asigna_y_sale_de_las_pendientes(self) -> None:
        cita = self.reservar()
        asignada = self.servicio.asignar_veterinario(cita.id_cita, self.marta)
        self.assertEqual(asignada.estado, EstadoCita.ASIGNADA)
        self.assertEqual(asignada.veterinario.id_veterinario, self.marta)
        self.assertEqual(self.servicio.listar_por_asignar(), [])

    def test_solo_ofrece_a_los_que_atienden_y_estan_libres(self) -> None:
        primera, segunda = self.reservar(), self.reservar(GATO)
        otra_hora = self.reservar(hora=LAS_11)
        self.assertEqual(self.libres(primera), [self.carlos, self.marta])
        self.servicio.asignar_veterinario(primera.id_cita, self.carlos)
        self.assertEqual(self.libres(segunda), [self.marta])
        self.assertEqual(self.libres(otra_hora), [self.carlos, self.marta])
        self.cancelar(primera)
        self.assertEqual(self.libres(segunda), [self.carlos, self.marta])

    def test_no_asigna_a_uno_ocupado_ni_a_quien_no_atiende(self) -> None:
        primera, segunda = self.reservar(), self.reservar()
        self.servicio.asignar_veterinario(primera.id_cita, self.carlos)
        with self.assertRaisesRegex(ElementoDuplicadoError, "otra cita"):
            self.servicio.asignar_veterinario(segunda.id_cita, self.carlos)
        with self.assertRaisesRegex(OperacionInvalidaError, "no atiende"):
            self.servicio.asignar_veterinario(segunda.id_cita, self.luisa)
        for id_cita, id_vet in ((99, self.marta), (segunda.id_cita, 99)):
            with self.subTest(id_cita=id_cita, id_vet=id_vet):
                with self.assertRaises(ElementoNoEncontradoError):
                    self.servicio.asignar_veterinario(id_cita, id_vet)
        self.assertEqual(len(self.servicio.listar_por_asignar()), 1)

    def test_se_puede_cambiar_por_otro(self) -> None:
        cita = self.reservar()
        self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        cambiada = self.servicio.asignar_veterinario(cita.id_cita, self.marta)
        self.assertEqual(cambiada.veterinario.id_veterinario, self.marta)

    def test_una_cita_cancelada_no_se_asigna(self) -> None:
        cita = self.reservar()
        self.cancelar(cita)
        with self.assertRaisesRegex(OperacionInvalidaError, "CANCELADA"):
            self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        # Segunda barrera: si otra ventana la cancela justo antes de guardar
        dao = CitaDAO(self.conexion, VeterinarioDAO(self.conexion))
        with self.assertRaisesRegex(OperacionInvalidaError, "otra ventana"):
            dao.asignar_veterinario(cita.id_cita, self.carlos)

    def test_por_asignar_en_orden_y_sin_las_de_dias_pasados(self) -> None:
        tarde = self.reservar(fecha=SABADO)
        temprano = self.reservar(fecha=MARTES)
        ids = [c.id_cita for c in self.servicio.listar_por_asignar()]
        self.assertEqual(ids, [temprano.id_cita, tarde.id_cita])
        self.ahora = datetime(2027, 1, 6, 9, 0)
        ids = [c.id_cita for c in self.servicio.listar_por_asignar()]
        self.assertEqual(ids, [tarde.id_cita])

    def test_no_se_elimina_un_veterinario_con_citas(self) -> None:
        cita = self.reservar()
        self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        with self.assertRaisesRegex(OperacionInvalidaError, "1 cita"):
            self.servicios.veterinarios.eliminar_veterinario(self.carlos)
        self.servicios.veterinarios.eliminar_veterinario(self.marta)


# ======================================================================
# CAMBIAR LA HORA O CANCELAR
# ======================================================================
class TestCambiarHora(BaseCitas):
    def cambiar(self, cita: Cita, fecha=MARTES, hora=LAS_11, **extra) -> Cita:
        return self.servicio.cambiar_hora(cita.id_cita, fecha, hora, **extra)

    def asignada(self, id_vet: int, **cambios) -> Cita:
        cita = self.reservar(**cambios)
        return self.servicio.asignar_veterinario(cita.id_cita, id_vet)

    def test_mantiene_al_veterinario_libre_y_suelta_la_hora(self) -> None:
        cita = self.asignada(self.carlos)
        self.reservar()  # 10:00 lleno
        self.asignada(self.marta, hora=LAS_11)  # Marta ocupada, Carlos no
        cambiada = self.cambiar(cita)
        self.assertEqual((cambiada.fecha, cambiada.hora), (MARTES, LAS_11))
        self.assertEqual(cambiada.estado, EstadoCita.ASIGNADA)
        self.assertEqual(cambiada.veterinario.id_veterinario, self.carlos)
        self.assertEqual(cambiada.id_cita, cita.id_cita)  # la misma, no otra
        self.assertTrue(self.disponible(hora=LAS_10))
        self.assertFalse(self.disponible(hora=LAS_11))

    def test_si_el_veterinario_esta_ocupado_vuelve_a_por_asignar(self) -> None:
        cita = self.asignada(self.carlos)
        self.asignada(self.carlos, hora=LAS_11)
        cambiada = self.cambiar(cita)
        self.assertEqual(cambiada.estado, EstadoCita.POR_ASIGNAR)
        self.assertFalse(cambiada.tiene_veterinario())

    def test_una_cancelada_no_ocupa_al_veterinario(self) -> None:
        cita = self.asignada(self.carlos)
        self.cancelar(self.asignada(self.carlos, hora=LAS_11))
        self.assertTrue(self.cambiar(cita).tiene_veterinario())

    def test_una_por_asignar_sigue_por_asignar(self) -> None:
        cambiada = self.cambiar(self.reservar(), SABADO)
        self.assertEqual(cambiada.estado, EstadoCita.POR_ASIGNAR)
        self.assertEqual(cambiada.fecha, SABADO)

    def test_mismas_reglas_que_al_reservar(self) -> None:
        cita = self.reservar(CONEJO)
        self.reservar(CONEJO, hora=LAS_11)  # Luisa es la única
        for fecha, hora, mensaje in (
            (MARTES, LAS_10, "ya es ese día"),
            (MARTES, LAS_11, "no están disponibles"),
            (MARTES, time(8, 0), "no atiende"),
            (DOMINGO, LAS_11, "domingos"),
            (LUNES, LAS_10, "ya pasaron"),
            (date(2027, 1, 2), LAS_10, "pasada"),
            (date(2027, 4, 1), LAS_10, "hasta el"),
        ):
            with self.subTest(fecha=fecha, hora=hora):
                with self.assertRaisesRegex(OperacionInvalidaError, mensaje):
                    self.cambiar(cita, fecha, hora)
        with self.assertRaises(DatosInvalidosError):
            self.cambiar(cita, MARTES, "11:00")
        with self.assertRaises(ElementoNoEncontradoError):
            self.servicio.cambiar_hora(99, MARTES, LAS_11)
        horas = [c.hora for c in self.servicio.listar_citas_del_dia(MARTES)]
        self.assertEqual(horas, [LAS_10, LAS_11])

    def test_feriado_pide_confirmacion(self) -> None:
        feriado = Feriado(SABADO, "Feriado de prueba", False)
        self.servicio = self.crear_agenda(crear_feriado_service(feriado))
        cita = self.reservar()
        with self.assertRaisesRegex(OperacionInvalidaError, "feriado"):
            self.cambiar(cita, SABADO)
        self.cambiar(cita, SABADO, confirmar_feriado=True)

    def test_cancelar_libera_la_hora_y_el_rut(self) -> None:
        cita = self.asignada(self.luisa, id_especie=CONEJO, rut="12345678-5")
        self.assertFalse(self.disponible(CONEJO))
        self.servicio.cancelar(cita.id_cita)
        self.assertTrue(self.disponible(CONEJO))
        (guardada,) = self.servicio.listar_citas_del_dia(MARTES)  # no se borra
        self.assertEqual(guardada.estado, EstadoCita.CANCELADA)
        self.reservar(CONEJO, rut="12345678-5")

    def test_cancelada_recibida_o_pasada_ya_no_se_toca(self) -> None:
        cancelada, recibida, pasada = (
            self.reservar(),
            self.asignada(self.carlos),
            self.reservar(hora=time(9, 0)),
        )
        self.cancelar(cancelada)
        with self.conexion.obtener_conexion() as conn:
            conn.execute(
                "UPDATE CITA SET estado = 'RECIBIDA' WHERE id_cita = ?",
                (recibida.id_cita,),
            )
        dao = CitaDAO(self.conexion, VeterinarioDAO(self.conexion))
        for cita, estado in ((cancelada, "CANCELADA"), (recibida, "RECIBIDA")):
            with self.subTest(estado=estado):
                with self.assertRaisesRegex(OperacionInvalidaError, estado):
                    self.cambiar(cita)
                with self.assertRaisesRegex(OperacionInvalidaError, estado):
                    self.cancelar(cita)
                # Segunda barrera: cambió en otra ventana justo antes de guardar
                with self.assertRaisesRegex(OperacionInvalidaError, "otra ventana"):
                    dao.cancelar(cita.id_cita)
                with self.assertRaisesRegex(OperacionInvalidaError, "otra ventana"):
                    dao.cambiar_hora(cita.id_cita, MARTES, LAS_11)
        self.ahora = datetime(2027, 1, 6, 9, 0)
        with self.assertRaisesRegex(OperacionInvalidaError, "ya pasó"):
            self.cambiar(pasada, SABADO)
        with self.assertRaisesRegex(OperacionInvalidaError, "ya pasó"):
            self.cancelar(pasada)

    def test_dos_ventanas_no_se_mueven_al_mismo_ultimo_cupo(self) -> None:
        citas = [self.reservar(CONEJO, hora=time(h, 0)) for h in (12, 13, 14, 15)]
        barrera = threading.Barrier(len(citas))
        resultados: list[str] = []

        def mover(cita: Cita) -> None:
            barrera.wait()
            try:
                self.cambiar(cita)
                resultados.append("ok")
            except VetCareError:
                resultados.append("no")

        # Pausa entre revisar y guardar: sin ella el choque casi nunca ocurre
        leer = CitaDAO._leer_horas_llenas

        def leer_lento(*args) -> list[time]:
            llenas = leer(*args)
            sleep(0.05)
            return llenas

        hilos = [threading.Thread(target=mover, args=(c,)) for c in citas]
        with mock.patch.object(CitaDAO, "_leer_horas_llenas", leer_lento):
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join()
        self.assertEqual(sorted(resultados), ["no"] * 3 + ["ok"])


# ======================================================================
# FERIADOS (API 3)
# ======================================================================
class TestCitasEnFeriado(BaseCitas):
    """El martes es feriado normal y el sábado, irrenunciable (simulados)."""

    def setUp(self) -> None:
        super().setUp()
        feriados = [
            Feriado(MARTES, "Feriado de prueba", False),
            Feriado(SABADO, "Feriado irrenunciable", True),
        ]
        # Cliente simulado guardado en self: un test puede "cortar internet"
        self.cliente = mock.Mock(spec=FeriadosCliente)
        self.cliente.obtener_feriados.side_effect = lambda anio: [
            f for f in feriados if f.fecha.year == anio
        ]
        self.servicio = self.crear_agenda(FeriadoService(self.cliente))

    def en_feriado(self) -> list[tuple[int, str]]:
        revision = self.servicio.revisar_citas_en_feriados()
        return [(c.id_cita, f.nombre) for c, f in revision.en_feriado]

    def test_lista_las_pendientes_por_fecha_y_hora(self) -> None:
        sabado = self.reservar(fecha=SABADO, confirmar_feriado=True)
        tarde = self.reservar(hora=LAS_11, confirmar_feriado=True)
        temprano = self.reservar(confirmar_feriado=True)
        self.servicio.asignar_veterinario(temprano.id_cita, self.carlos)
        self.reservar(fecha=date(2027, 1, 6))  # día normal: no sale
        self.cancelar(self.reservar(fecha=SABADO, confirmar_feriado=True))
        self.assertEqual(
            self.en_feriado(),
            [
                (temprano.id_cita, "Feriado de prueba"),
                (tarde.id_cita, "Feriado de prueba"),
                (sabado.id_cita, "Feriado irrenunciable"),
            ],
        )
        self.ahora = datetime(2027, 1, 6, 9, 0)  # las de días pasados no salen
        self.assertEqual(self.en_feriado(), [(sabado.id_cita, "Feriado irrenunciable")])

    def test_sin_citas_no_sale_a_internet(self) -> None:
        self.assertEqual(self.en_feriado(), [])
        self.cliente.obtener_feriados.assert_not_called()

    def test_las_que_no_se_pueden_revisar_quedan_aparte(self) -> None:
        # En diciembre, la API aún no tiene los del año siguiente
        self.ahora = datetime(2026, 12, 1, 9, 0)
        navidad = Feriado(date(2026, 12, 25), "Feriado de prueba", True)

        def obtener(anio: int) -> list[Feriado]:
            if anio == 2027:
                raise ServicioExternoError("aún no tiene los del año 2027")
            return [navidad]

        self.cliente.obtener_feriados.side_effect = obtener
        lejana = self.reservar()
        cita = self.reservar(fecha=navidad.fecha, confirmar_feriado=True)
        revision = self.servicio.revisar_citas_en_feriados()
        self.assertEqual([c.id_cita for c in revision.sin_verificar], [lejana.id_cita])
        self.assertEqual(self.en_feriado(), [(cita.id_cita, "Feriado de prueba")])

    def test_sin_internet_no_dice_que_no_hay(self) -> None:
        self.cliente.obtener_feriados.side_effect = ServicioExternoError("sin red")
        self.reservar()
        revision = self.servicio.revisar_citas_en_feriados()
        self.assertEqual((revision.en_feriado, len(revision.sin_verificar)), ((), 1))
        with self.assertRaises(ServicioExternoError):
            self.servicio.consultar_feriado(MARTES)

    def test_consultar_feriado_para_la_pantalla(self) -> None:
        feriado = self.servicio.consultar_feriado(SABADO)
        assert feriado is not None
        self.assertTrue(feriado.irrenunciable)
        self.assertIsNone(self.servicio.consultar_feriado(LUNES))


# ======================================================================
# RECIBIR AL PACIENTE (la cita pasa a ser una consulta)
# ======================================================================
class TestRecibir(BaseCitas):
    """Ana reservó para el martes a las 10 con Carlos; hoy ya es martes."""

    def setUp(self) -> None:
        super().setUp()
        self.ana = self.dueno("12345678-5", "Ana")
        self.firulais = self.mascota(self.ana, "Firulais", PERRO)
        self.cita = self.reservar(
            rut="12345678-5", motivo=MotivoCita.VACUNA, comentario="antirrábica"
        )
        self.servicio.asignar_veterinario(self.cita.id_cita, self.carlos)
        self.ahora = datetime(2027, 1, 5, 9, 50)

    def dueno(self, rut: str, nombre: str) -> int:
        return self.servicios.propietarios.registrar_propietario(
            rut, nombre, "Pérez", "912345678", "Los Ángeles"
        ).id_propietario

    def mascota(self, id_dueno: int, nombre: str, id_raza: int) -> int:
        # NO ESPECIFICADA tiene el mismo ID que su especie
        return self.servicios.mascotas.registrar_mascota(
            nombre, date(2024, 1, 1), id_raza, id_dueno
        ).id_mascota

    def recibir(self, id_mascota=None, valor_base=20000) -> Consulta:
        return self.consultas.recibir_cita(
            self.cita.id_cita, id_mascota or self.firulais, valor_base
        )

    def estado(self) -> EstadoCita:
        (cita,) = self.servicio.listar_citas_del_dia(MARTES)
        return cita.estado

    def assertNoSeRecibio(self) -> None:
        self.assertEqual(self.estado(), EstadoCita.ASIGNADA)
        self.assertEqual(self.consultas.listar_consultas(), [])

    def test_crea_la_consulta_con_los_datos_de_la_cita(self) -> None:
        nueva = self.recibir()
        consulta = self.consultas.buscar_consulta_por_id(nueva.id_consulta)
        assert consulta is not None
        self.assertEqual(consulta.estado, EstadoConsulta.AGENDADA)
        self.assertEqual(consulta.fecha_consulta, MARTES)
        self.assertEqual(consulta.motivo, "Vacuna: antirrábica")
        self.assertEqual(consulta.valor_base, 20000)
        self.assertEqual(consulta.veterinario.id_veterinario, self.carlos)
        ficha = self.consultas.duenos_y_mascotas_de([consulta])
        self.assertEqual(ficha[consulta.id_consulta][1].nombre, "Firulais")
        self.assertEqual(self.estado(), EstadoCita.RECIBIDA)
        # Ya no es una cita activa: puede reservar su próximo control
        self.assertIsNone(self.servicio.buscar_cita_activa("12345678-5"))
        self.reservar(rut="12345678-5", fecha=SABADO)

    def test_el_motivo_mas_largo_cabe_en_la_consulta(self) -> None:
        cita = self.reservar(
            hora=LAS_11, motivo=MotivoCita.ENFERMO, comentario="x" * 150
        )
        self.servicio.asignar_veterinario(cita.id_cita, self.marta)
        rex = self.mascota(self.dueno(cita.rut, "Luis"), "Rex", PERRO)
        self.consultas.recibir_cita(cita.id_cita, rex, 0)

    def test_no_se_recibe_dos_veces(self) -> None:
        self.recibir()
        with self.assertRaisesRegex(OperacionInvalidaError, "RECIBIDA"):
            self.recibir()
        self.assertEqual(len(self.consultas.listar_consultas()), 1)

    def test_solo_el_dia_de_la_cita(self) -> None:
        for dia in (4, 6):
            self.ahora = datetime(2027, 1, dia, 10, 0)
            with self.subTest(dia=dia):
                with self.assertRaisesRegex(OperacionInvalidaError, "05-01-2027"):
                    self.recibir()
        self.assertNoSeRecibio()
        self.ahora = datetime(2027, 1, 5, 18, 0)  # llegó tarde: se recibe igual
        self.recibir()

    def test_sin_veterinario_no_se_recibe(self) -> None:
        self.ahora = datetime(2027, 1, 5, 9, 50)
        cita = self.reservar(rut="11111111-1", hora=LAS_11)
        with self.assertRaisesRegex(OperacionInvalidaError, "POR_ASIGNAR"):
            self.consultas.recibir_cita(cita.id_cita, self.firulais, 0)

    def test_mascota_de_otro_dueno_o_que_no_atiende(self) -> None:
        ajena = self.mascota(self.dueno("11111111-1", "Pedro"), "Rocky", PERRO)
        conejo = self.mascota(self.ana, "Tambor", CONEJO)
        with self.assertRaisesRegex(OperacionInvalidaError, "Rocky no es de"):
            self.recibir(ajena)
        with self.assertRaisesRegex(OperacionInvalidaError, "no atiende"):
            self.recibir(conejo)
        # Otro animal que ese veterinario sí atiende: se acepta
        self.assertNoSeRecibio()
        self.recibir(self.mascota(self.ana, "Luna", GATO))

    def test_lo_que_no_existe_o_un_valor_malo_no_guarda_nada(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.recibir(99)
        with self.assertRaises(ElementoNoEncontradoError):
            self.consultas.recibir_cita(99, self.firulais, 0)
        for valor in (-1, "20000", None):
            with self.subTest(valor=valor):
                with self.assertRaises(DatosInvalidosError):
                    self.recibir(valor_base=valor)
        self.assertNoSeRecibio()

    def dao(self) -> ConsultaDAO:
        veterinarios = VeterinarioDAO(self.conexion)
        medicamentos = MedicamentoDAO(self.conexion)
        return ConsultaDAO(self.conexion, veterinarios, medicamentos)

    def test_si_falla_la_consulta_la_cita_no_queda_recibida(self) -> None:
        # La mascota se borra en otra ventana: el INSERT falla por la FK
        # DESPUÉS del UPDATE de la cita, que se debe deshacer
        cita = self.servicio.buscar_cita_activa("12345678-5")
        assert cita is not None
        with self.assertRaisesRegex(VetCareError, "mascota no existe"):
            self.dao().insertar_de_cita(cita, 99, 0)
        self.assertNoSeRecibio()

    def test_si_la_cita_cambio_en_otra_ventana_no_se_crea(self) -> None:
        vieja = self.servicio.buscar_cita_activa("12345678-5")
        assert vieja is not None
        self.servicio.asignar_veterinario(vieja.id_cita, self.marta)
        with self.assertRaisesRegex(OperacionInvalidaError, "otra ventana"):
            self.dao().insertar_de_cita(vieja, self.firulais, 0)
        self.assertNoSeRecibio()
        # Mismo veterinario, pero otra ventana la canceló recién
        leida = self.servicio.buscar_cita_activa("12345678-5")
        assert leida is not None
        self.cancelar(leida)
        with self.assertRaisesRegex(OperacionInvalidaError, "otra ventana"):
            self.dao().insertar_de_cita(leida, self.firulais, 0)
        self.assertEqual(self.consultas.listar_consultas(), [])

    def test_si_cambio_el_dia_o_la_hora_en_otra_ventana_no_se_recibe(self) -> None:
        # Sigue ASIGNADA y con el mismo veterinario: solo cambia el momento
        for fecha, hora in ((MARTES, LAS_11), (SABADO, LAS_11)):
            leida = self.servicio.buscar_cita_activa("12345678-5")
            assert leida is not None
            self.servicio.cambiar_hora(leida.id_cita, fecha, hora)
            with self.subTest(fecha=fecha, hora=hora):
                with self.assertRaisesRegex(OperacionInvalidaError, "otra ventana"):
                    self.dao().insertar_de_cita(leida, self.firulais, 0)
        (cita,) = self.servicio.listar_citas_del_dia(SABADO)
        self.assertEqual(cita.estado, EstadoCita.ASIGNADA)
        self.assertEqual(self.consultas.listar_consultas(), [])

    def test_la_urgencia_es_para_hoy_y_no_ocupa_cupo(self) -> None:
        for _ in range(3):
            consulta = self.consultas.registrar_sin_hora(
                self.firulais, self.marta, "Atropello", 0
            )
            self.assertEqual(consulta.fecha_consulta, MARTES)
        self.assertTrue(self.disponible(hora=LAS_10))  # Marta sigue contando
        self.assertEqual(self.estado(), EstadoCita.ASIGNADA)


if __name__ == "__main__":
    unittest.main()
