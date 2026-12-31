"""
Tests de screens/agenda_screen.py: que cada NÚMERO de la pantalla corresponda
a lo que se eligió. El reloj es fijo (lunes 04-01-2027, 10:10).

Cómo ejecutarlos:
    py -m unittest tests.test_agenda_screen -v
"""

from datetime import date, time
from unittest import mock

from exceptions import PersistenciaError, ServicioExternoError
from models import EstadoCita, Feriado, MotivoCita
from screens.agenda_screen import (
    mostrar_aviso_por_asignar,
    pedir_hora,
    subflujo_asignar,
    subflujo_cambiar_hora,
    subflujo_cambiar_veterinario,
    subflujo_cancelar,
    subflujo_recibir,
    subflujo_reservar,
    subflujo_ver_dia,
)
from screens.feriado_screen import subflujo_citas_en_feriados
from services import CitaService, HoraAgenda
from tests.test_cita_service import CONEJO, GATO, LAS_10, LUNES, MARTES, BaseCitas
from tests.test_feriado_service import crear_feriado_service
from tests.test_utilidades import simular

RUT = "12.345.678-5"
TELEFONO = "912345678"


class BaseAgenda(BaseCitas):
    def setUp(self) -> None:
        super().setUp()
        # No borra la consola de quien corre los tests
        parche = mock.patch("utils.utilidades.limpiar_pantalla")
        parche.start()
        self.addCleanup(parche.stop)

    def usar(self, respuestas: list[str]) -> str:
        """Reserva respondiendo eso y devuelve lo que se mostró."""
        return simular(subflujo_reservar, respuestas, self.servicios)[2]


class TestPedirHora(BaseAgenda):
    def test_las_no_disponibles_no_tienen_numero(self) -> None:
        horas = [
            HoraAgenda(time(9, 0), True),
            HoraAgenda(time(9, 30), False),
            HoraAgenda(time(10, 0), True),
        ]
        hora, _, salida = simular(pedir_hora, ["2"], horas)
        self.assertEqual(hora, time(10, 0))
        self.assertRegex(salida, r"-  09:30 \(no disponible\)")
        self.assertIsNone(simular(pedir_hora, ["0"], horas)[0])
        # Fuera de la lista vuelve a preguntar
        hora, preguntas, _ = simular(pedir_hora, ["3", "1"], horas)
        self.assertEqual((hora, len(preguntas)), (time(9, 0), 2))

    def test_sin_horas_libres_no_pregunta(self) -> None:
        horas = [HoraAgenda(time(9, 0), False)]
        hora, preguntas, salida = simular(pedir_hora, [], horas)
        self.assertEqual((hora, preguntas), (None, []))
        self.assertIn("No quedan horas", salida)


class TestReservar(BaseAgenda):
    def test_reserva_y_asigna_en_el_momento(self) -> None:
        # gato, vacuna, sin comentario, martes, 3a hora (10:00), asignar a Marta
        salida = self.usar(
            [RUT, TELEFONO, "2", "2", "", "05-01-2027", "3", "s", "2", ""]
        )
        (cita,) = self.servicio.listar_citas_del_dia(MARTES)
        self.assertEqual(cita.especie.id_especie, GATO)
        self.assertEqual(cita.motivo, MotivoCita.VACUNA)
        self.assertEqual(cita.hora, LAS_10)
        self.assertEqual(cita.estado, EstadoCita.ASIGNADA)
        self.assertEqual(cita.veterinario.id_veterinario, self.marta)
        self.assertIn("martes 05-01-2027 a las 10:00", salida)

    def test_domingo_permite_elegir_otra_fecha(self) -> None:
        salida = self.usar(
            [RUT, TELEFONO, "1", "4", "Corte de uñas"]
            + ["10-01-2027", "s", "05-01-2027", "0", "s", "05-01-2027", "1", "n", ""]
        )
        self.assertIn("domingos", salida)
        (cita,) = self.servicio.listar_por_asignar()
        self.assertEqual(cita.comentario, "Corte de uñas")
        self.assertEqual(cita.hora, time(9, 0))

    def test_cita_activa_se_muestra_y_no_sigue(self) -> None:
        self.servicios.propietarios.registrar_propietario(
            RUT, "Ana", "Pérez", TELEFONO, "Los Ángeles"
        )
        self.reservar(rut=RUT)
        salida = self.usar([RUT, ""])
        self.assertIn("Ana Pérez ya tiene una cita activa: martes 05-01-2027", salida)

    def test_cliente_registrado_usa_su_telefono_con_enter(self) -> None:
        self.servicios.propietarios.registrar_propietario(
            RUT, "Ana", "Pérez", "998877665", "Los Ángeles"
        )
        self.usar([RUT, "", "1", "1", "", "05-01-2027", "1", "n", ""])
        (cita,) = self.servicio.listar_por_asignar()
        self.assertEqual(cita.telefono, "998877665")

    def test_salidas_sin_reservar(self) -> None:
        for caso, respuestas in {
            "RUT malo": ["hola", ""],
            "animal fuera de la lista": [RUT, TELEFONO, "0", ""],
            "teléfono malo": [RUT, "1", "1", "1", "", "05-01-2027", "1", ""],
            "no quiso otra fecha": [RUT, TELEFONO, "1", "1", "", "10-01-2027"]
            + ["n", ""],
            "sin plantel": [RUT, TELEFONO, "8", ""],
        }.items():
            with self.subTest(caso=caso):
                self.usar(respuestas)
                self.assertEqual(self.servicio.contar_por_asignar(), 0)


class TestAsignarYVer(BaseAgenda):
    def test_asigna_la_hora_elegida(self) -> None:
        self.reservar()
        conejo = self.reservar(CONEJO)
        respuestas = [str(conejo.id_cita), "1", ""]
        salida = simular(subflujo_asignar, respuestas, self.servicio)[2]
        self.assertIn("asignada a Luisa Soto", salida)
        self.assertEqual(self.servicio.contar_por_asignar(), 1)

    def test_no_asigna_si_no_se_elige_una_de_la_lista(self) -> None:
        cita = self.reservar()
        for respuestas in (["0", ""], ["99", ""], [str(cita.id_cita), "0", ""]):
            with self.subTest(respuestas=respuestas):
                simular(subflujo_asignar, respuestas, self.servicio)
                self.assertEqual(self.servicio.contar_por_asignar(), 1)

    def test_nadie_libre_da_el_telefono(self) -> None:
        # Alguien asignó al único que atendía: Luisa queda ocupada por SQL
        cita = self.reservar(CONEJO)
        with self.conexion.obtener_conexion() as conn:
            conn.execute(
                "INSERT INTO CITA (rut, telefono, id_especie, motivo, fecha, hora,"
                " id_veterinario, estado) VALUES ('11111111-1', '912345678', 3,"
                " 'CONTROL', '2027-01-05', '10:00', ?, 'ASIGNADA')",
                (self.luisa,),
            )
        salida = simular(subflujo_asignar, [str(cita.id_cita), ""], self.servicio)[2]
        self.assertIn("+56 9 1234 5678", salida)

    def test_ver_un_dia(self) -> None:
        self.reservar()
        asignada = self.reservar(GATO)
        self.servicio.asignar_veterinario(asignada.id_cita, self.carlos)
        salida = simular(subflujo_ver_dia, ["05-01-2027", ""], self.servicio)[2]
        self.assertIn("(sin asignar)", salida)
        self.assertRegex(salida, r"GATO .*Carlos Soto .*ASIGNADA")
        self.assertTrue(all(len(linea) <= 80 for linea in salida.splitlines()))
        salida = simular(subflujo_ver_dia, ["06-01-2027", ""], self.servicio)[2]
        self.assertIn("No hay horas", salida)


class TestRecibir(BaseAgenda):
    """Hoy es lunes: la pantalla usa el mismo día que el reloj de los tests."""

    def setUp(self) -> None:
        super().setUp()
        parche = mock.patch("screens.agenda_screen.date", mock.Mock(wraps=date))
        parche.start().today.return_value = LUNES
        self.addCleanup(parche.stop)

    def recibir(self, *respuestas: str) -> str:
        return simular(subflujo_recibir, respuestas, self.servicios)[2]

    def hoy(self, **cambios):
        return self.reservar(rut=RUT, fecha=LUNES, hora=time(11, 0), **cambios)

    def registrar_ana(self) -> int:
        ana = self.servicios.propietarios.registrar_propietario(
            RUT, "Ana", "Pérez", TELEFONO, "Los Ángeles"
        )
        for nombre, raza in (("Firulais", 1), ("Tambor", CONEJO), ("Luna", GATO)):
            self.servicios.mascotas.registrar_mascota(
                nombre, date(2024, 1, 1), raza, ana.id_propietario
            )
        return ana.id_propietario

    def test_primera_visita_registra_todo_y_crea_la_consulta(self) -> None:
        self.hoy(id_especie=GATO)
        salida = self.recibir(
            *[RUT, "2"],  # sin asignar: se elige a Marta
            *["Ana", "Pérez", "", "Los Ángeles", ""],  # Enter = teléfono de la cita
            *["1", "Luna", "0", "01-01-2024", "15000", ""],
        )
        self.assertIn("Luna con Marta Soto", salida)
        (consulta,) = self.consultas.listar_consultas()
        self.assertEqual(consulta.valor_base, 15000)
        dueno = self.servicios.propietarios.buscar_propietario_por_rut(RUT)
        assert dueno is not None
        self.assertEqual(dueno.telefono, TELEFONO)
        self.assertEqual([m.nombre for m in dueno.mascotas], ["Luna"])

    def test_ofrece_solo_las_mascotas_que_atiende_el_veterinario(self) -> None:
        self.registrar_ana()
        cita = self.hoy()
        self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        salida = self.recibir(RUT, "2", "20000", "")
        self.assertNotIn("Tambor", salida)
        self.assertIn("Luna con Carlos Soto", salida)

    def test_salidas_sin_recibir(self) -> None:
        self.assertIn("no tiene una hora", self.recibir(RUT, ""))
        self.assertIn("RUT", self.recibir("hola", ""))
        otro_dia = self.reservar(rut=RUT)
        self.assertIn("no es hoy: es el martes 05-01", self.recibir(RUT, ""))
        self.cancelar(otro_dia)
        self.registrar_ana()
        cita = self.hoy()
        self.assertIn("sigue reservada", self.recibir(RUT, "0", ""))  # sin vet
        self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        for respuestas in (
            [RUT, "0", ""],  # no elige mascota
            [RUT, "3", "Firulais", "0", "01-01-2024", ""],  # nombre repetido
            [RUT, "1", "-5", ""],  # valor malo
        ):
            with self.subTest(respuestas=respuestas):
                self.assertIn("sigue reservada", self.recibir(*respuestas))
        self.assertEqual(self.consultas.listar_consultas(), [])
        self.assertIsNotNone(self.servicio.buscar_cita_activa(RUT))


class TestCambiarOCancelar(BaseAgenda):
    def setUp(self) -> None:
        super().setUp()
        cita = self.reservar(rut=RUT)
        self.cita = self.servicio.asignar_veterinario(cita.id_cita, self.carlos)

    def actual(self):
        cita = self.servicio.buscar_cita_activa(RUT)
        assert cita is not None
        return cita

    def cambiar(self, *respuestas: str) -> str:
        return simular(subflujo_cambiar_hora, respuestas, self.servicios)[2]

    def test_cambiar_la_hora_mantiene_al_veterinario(self) -> None:
        salida = self.cambiar(RUT, "06-01-2027", "1", "")
        self.assertIn("miércoles 06-01-2027 a las 09:00", salida)
        self.assertIn("Sigue con Carlos Soto", salida)
        self.assertEqual(self.actual().hora, time(9, 0))

    def test_si_esta_ocupado_ofrece_otro(self) -> None:
        otra = self.reservar(hora=time(9, 0))
        self.servicio.asignar_veterinario(otra.id_cita, self.carlos)
        salida = self.cambiar(RUT, "05-01-2027", "1", "1", "")
        self.assertIn("Carlos Soto está ocupado", salida)
        self.assertEqual(self.actual().veterinario.id_veterinario, self.marta)

    def test_cambiar_el_veterinario(self) -> None:
        for numero, esperado in (("0", self.carlos), ("1", self.marta)):
            simular(subflujo_cambiar_veterinario, [RUT, numero, ""], self.servicio)
            self.assertEqual(self.actual().veterinario.id_veterinario, esperado)

    def test_cancelar_pide_confirmacion(self) -> None:
        simular(subflujo_cancelar, [RUT, "n", ""], self.servicio)
        self.assertEqual(self.actual().id_cita, self.cita.id_cita)
        salida = simular(subflujo_cancelar, [RUT, "s", ""], self.servicio)[2]
        self.assertIn("[OK]", salida)
        self.assertIsNone(self.servicio.buscar_cita_activa(RUT))

    def test_salidas_sin_cambiar(self) -> None:
        self.assertIn("No se cambió", self.cambiar(RUT, "10-01-2027", "n", ""))
        for flujo, servicio in (
            (subflujo_cambiar_hora, self.servicios),
            (subflujo_cambiar_veterinario, self.servicio),
            (subflujo_cancelar, self.servicio),
        ):
            for rut in ("11111111-1", "hola"):
                with self.subTest(flujo=flujo.__name__, rut=rut):
                    simular(flujo, [rut, ""], servicio)
        self.assertEqual(self.actual().hora, LAS_10)


class TestMenuFeriados(BaseAgenda):
    """Opción 3 del menú principal."""

    def ver(self) -> str:
        return simular(subflujo_citas_en_feriados, [""], self.servicio)[2]

    def test_muestra_telefono_y_veterinario(self) -> None:
        self.assertIn("[OK] No hay", self.ver())
        feriado = Feriado(MARTES, "Feriado de prueba", True)
        self.servicio = self.crear_agenda(crear_feriado_service(feriado))
        self.reservar(confirmar_feriado=True, comentario="x" * 150)
        asignada = self.reservar(GATO, confirmar_feriado=True)
        self.servicio.asignar_veterinario(asignada.id_cita, self.carlos)
        salida = self.ver()
        self.assertEqual(salida.count("Feriado de prueba (irrenunciable)"), 1)
        self.assertIn("PERRO (sin asignar)", salida)
        self.assertIn("GATO con Carlos Soto", salida)
        self.assertIn("+56 9 1234 5678", salida)
        self.assertNotIn("[OK]", salida)
        self.assertTrue(all(len(linea) <= 80 for linea in salida.splitlines()))

    def test_sin_internet_avisa_y_no_dice_ok(self) -> None:
        feriados = mock.Mock()
        feriados.buscar_feriado.side_effect = ServicioExternoError("sin red")
        self.servicio = self.crear_agenda(feriados)
        self.reservar()
        salida = self.ver()
        self.assertIn("No se pudo revisar", salida)
        self.assertNotIn("[OK]", salida)


class TestAviso(BaseAgenda):
    def aviso(self) -> str:
        return simular(mostrar_aviso_por_asignar, [], self.servicio)[2]

    def test_cuenta_solo_las_pendientes(self) -> None:
        self.assertEqual(self.aviso(), "")
        cita = self.reservar()
        self.assertIn("1 hora por asignar", self.aviso())
        self.reservar()
        self.assertIn("2 horas por asignar", self.aviso())
        self.servicio.asignar_veterinario(cita.id_cita, self.carlos)
        self.assertIn("1 hora por asignar", self.aviso())
        self.ahora = self.ahora.replace(day=6)  # las de días pasados no cuentan
        self.assertEqual(self.aviso(), "")

    def test_si_falla_la_bd_el_menu_sigue(self) -> None:
        servicio = mock.Mock(spec=CitaService)
        servicio.contar_por_asignar.side_effect = PersistenciaError("BD")
        salida = simular(mostrar_aviso_por_asignar, [], servicio)[2]
        self.assertIn("No se pudo revisar", salida)
