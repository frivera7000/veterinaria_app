"""
Pruebas de utils/ (funciones de la consola) y de los datos de demostración.

Las funciones pedir_* usan input(). Para probarlas sin teclado se REEMPLAZA
input() por una función falsa que entrega respuestas escritas de antemano
(unittest.mock.patch). Así se comprueba que vuelven a preguntar cuando el
usuario se equivoca.
"""

import io
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import main
from config import Configuracion
from exceptions import (
    ConfiguracionError,
    DatosInvalidosError,
    ElementoNoEncontradoError,
    PersistenciaError,
)
from models import EstadoCita, EstadoConsulta, Feriado
from screens.mascotas_screen import pedir_raza
from screens.menu_principal_screen import iniciar_menu_principal
from tests.test_clinica_service import crear_servicio
from tests.test_feriado_service import crear_feriado_service
from utils import (
    formatear_decimal,
    formatear_fecha,
    formatear_pesos,
    formatear_rut,
    formatear_telefono,
    limpiar_pantalla,
    mostrar_error_negocio,
    mostrar_titulo,
    pedir_confirmacion,
    pedir_entero,
    pedir_fecha,
    pedir_opcion,
    pedir_texto,
)
from utils.datos_demo import (
    cargar_datos_demo,
    fecha_feriado_de_demo,
    hay_datos_cargados,
)


def simular(funcion, respuestas, *args, **kwargs):
    """Ejecuta 'funcion' como si el usuario escribiera 'respuestas' en orden.

    Devuelve (resultado, preguntas_hechas, texto_impreso):
      - preguntas_hechas: lista con cada mensaje que mostró input()
      - texto_impreso: todo lo que la función imprimió con print()
    """
    entradas = iter(respuestas)
    preguntas = []

    def input_falso(mensaje=""):
        preguntas.append(mensaje)
        return next(entradas)  # la siguiente respuesta "tecleada"

    salida = io.StringIO()
    with patch("builtins.input", input_falso), redirect_stdout(salida):
        resultado = funcion(*args, **kwargs)
    return resultado, preguntas, salida.getvalue()


# ======================================================================
# 1. PEDIR DATOS (vuelven a preguntar si se escribe mal)
# ======================================================================
class TestPedirEntero(unittest.TestCase):

    def test_repite_hasta_recibir_un_entero(self) -> None:
        resultado, preguntas, salida = simular(
            pedir_entero, ["abc", "5.5", "", "5.000", " 42 "], "Precio: "
        )
        self.assertEqual(resultado, 42)
        self.assertEqual(len(preguntas), 5)  # preguntó 5 veces
        self.assertEqual(salida.count("Debe ingresar un número entero"), 4)

    def test_acepta_negativos(self) -> None:
        # Que sea > 0 es regla del MODELO; utils solo revisa que sea número
        self.assertEqual(simular(pedir_entero, ["-500"], "Precio: ")[0], -500)

    def test_enter_mantiene_el_valor_actual(self) -> None:
        resultado, preguntas, _ = simular(
            pedir_entero, [""], "Cantidad", valor_actual=3
        )
        self.assertEqual(resultado, 3)
        self.assertIn("Enter = mantener 3", preguntas[0])

    def test_con_valor_actual_igual_acepta_uno_nuevo(self) -> None:
        resultado, _, _ = simular(pedir_entero, ["x", "7"], "Cantidad", valor_actual=3)
        self.assertEqual(resultado, 7)


class TestPedirTexto(unittest.TestCase):

    def test_quita_espacios_externos(self) -> None:
        self.assertEqual(simular(pedir_texto, ["  Ana  "], "Nombre: ")[0], "Ana")

    def test_texto_vacio_se_devuelve_para_que_lo_rechace_el_modelo(self) -> None:
        # No repite: "no puede estar vacío" es regla del modelo (DRY)
        resultado, preguntas, _ = simular(pedir_texto, [""], "Nombre: ")
        self.assertEqual(resultado, "")
        self.assertEqual(len(preguntas), 1)

    def test_enter_mantiene_el_valor_actual(self) -> None:
        resultado, preguntas, _ = simular(
            pedir_texto, ["   "], "Indicaciones", valor_actual="1 c/12h"
        )
        self.assertEqual(resultado, "1 c/12h")
        self.assertIn("mantener '1 c/12h'", preguntas[0])


class TestPedirFecha(unittest.TestCase):

    def test_formato_chileno_con_guion_o_barra(self) -> None:
        for escrito in ("25-12-2020", "25/12/2020", "  25-12-2020 "):
            with self.subTest(escrito=escrito):
                self.assertEqual(
                    simular(pedir_fecha, [escrito], "Fecha: ")[0], date(2020, 12, 25)
                )

    def test_acepta_dia_y_mes_sin_cero(self) -> None:
        self.assertEqual(simular(pedir_fecha, ["5-3-2021"], "F: ")[0], date(2021, 3, 5))

    def test_repite_si_la_fecha_no_sirve(self) -> None:
        respuestas = [
            "",  # solo Enter
            "2020-12-25",  # formato AAAA-MM-DD (no es el acordado)
            "31-02-2025",  # el 31 de febrero no existe
            "hola",
            "25-12-2020",  # recién esta sirve
        ]
        resultado, _, salida = simular(pedir_fecha, respuestas, "Fecha: ")
        self.assertEqual(resultado, date(2020, 12, 25))
        self.assertEqual(salida.count("Fecha inválida"), 4)

    def test_devuelve_date_sin_hora(self) -> None:
        resultado = simular(pedir_fecha, ["25-12-2020"], "Fecha: ")[0]
        self.assertIs(type(resultado), date)  # date, NO datetime

    def test_enter_mantiene_la_fecha_actual(self) -> None:
        actual = date(2019, 4, 8)
        resultado, preguntas, _ = simular(pedir_fecha, [""], "Fecha", actual)
        self.assertEqual(resultado, actual)
        self.assertIn("08-04-2019", preguntas[0])  # se muestra cuál se mantiene
        # Y si escribe otra, se usa la nueva
        nueva = simular(pedir_fecha, ["01-01-2020"], "Fecha", actual)[0]
        self.assertEqual(nueva, date(2020, 1, 1))


class TestPedirOpcion(unittest.TestCase):

    def test_repite_si_esta_fuera_del_menu(self) -> None:
        resultado, _, salida = simular(
            pedir_opcion, ["9", "-1", "x", "3"], "Opción: ", 0, 5
        )
        self.assertEqual(resultado, 3)
        self.assertEqual(salida.count("Opción inválida"), 2)  # 9 y -1
        self.assertEqual(salida.count("Debe ingresar"), 1)  # "x"

    def test_acepta_los_extremos(self) -> None:
        self.assertEqual(simular(pedir_opcion, ["0"], "Op: ", 0, 5)[0], 0)
        self.assertEqual(simular(pedir_opcion, ["5"], "Op: ", 0, 5)[0], 5)


    def test_enter_mantiene_el_valor_actual(self) -> None:
        self.assertEqual(simular(pedir_opcion, [""], "Op", 0, 5, 0)[0], 0)
        # Escribir otro sigue revisando el rango
        self.assertEqual(simular(pedir_opcion, ["9", "4"], "Op", 0, 5, 2)[0], 4)


class TestPedirRaza(unittest.TestCase):
    """El número de la lista NO es el ID de la raza: se prueba que calcen."""

    PERRO, GATO, CONEJO = 1, 2, 3

    def setUp(self) -> None:
        self.catalogo = crear_servicio(self).catalogo

    def test_cada_numero_de_la_lista_entrega_esa_raza(self) -> None:
        for especie, cantidad in ((self.PERRO, 23), (self.GATO, 10)):
            for numero in range(1, cantidad + 1):
                with self.subTest(especie=especie, numero=numero):
                    raza, _, salida = simular(
                        pedir_raza, [str(numero)], self.catalogo, especie
                    )
                    self.assertRegex(salida, rf"\b{numero}\. {raza.nombre_raza}\b")
                    self.assertEqual(raza.especie.id_especie, especie)

    def test_cero_es_no_especificada_y_fuera_de_la_lista_repite(self) -> None:
        raza, preguntas, _ = simular(
            pedir_raza, ["24", "104", "0"], self.catalogo, self.PERRO
        )
        self.assertFalse(raza.esta_especificada())
        self.assertEqual(len(preguntas), 3)

    def test_enter_mantiene_la_actual(self) -> None:
        for id_raza in (104, self.PERRO):  # PUG y NO ESPECIFICADA
            with self.subTest(id=id_raza):
                actual = self.catalogo.obtener_raza(id_raza)
                raza = simular(pedir_raza, [""], self.catalogo, self.PERRO, actual)[0]
                self.assertEqual(raza.id_raza, id_raza)

    def test_sin_razas_no_pregunta_y_especie_inexistente_avisa(self) -> None:
        raza, preguntas, _ = simular(pedir_raza, [], self.catalogo, self.CONEJO)
        self.assertEqual((raza.id_raza, preguntas), (self.CONEJO, []))
        with self.assertRaises(ElementoNoEncontradoError):
            simular(pedir_raza, [], self.catalogo, 104)


class TestPedirConfirmacion(unittest.TestCase):

    def test_respuestas_validas(self) -> None:
        casos = [("s", True), ("SI", True), ("sí", True), (" n ", False), ("No", False)]
        for respuesta, esperado in casos:
            with self.subTest(respuesta=respuesta):
                resultado = simular(pedir_confirmacion, [respuesta], "¿?")[0]
                self.assertIs(resultado, esperado)

    def test_repite_si_no_es_si_o_no(self) -> None:
        resultado, preguntas, _ = simular(pedir_confirmacion, ["quizás", "", "s"], "¿?")
        self.assertTrue(resultado)
        self.assertEqual(len(preguntas), 3)


# ======================================================================
# 2. MOSTRAR DATOS
# ======================================================================
class TestFormatear(unittest.TestCase):

    def test_formatear_fecha(self) -> None:
        self.assertEqual(formatear_fecha(date(2020, 12, 25)), "25-12-2020")
        self.assertEqual(formatear_fecha(date(2021, 3, 5)), "05-03-2021")

    def test_formatear_pesos_con_punto_de_miles(self) -> None:
        casos = [(0, "$0"), (500, "$500"), (15000, "$15.000"), (1234567, "$1.234.567")]
        for monto, esperado in casos:
            with self.subTest(monto=monto):
                self.assertEqual(formatear_pesos(monto), esperado)

    def test_formatear_decimal_con_punto_de_miles_y_coma_decimal(self) -> None:
        casos = [
            ("0", "0,00"),
            ("5", "5,00"),
            ("1034.97", "1.034,97"),
            ("1234567.8", "1.234.567,80"),
        ]
        for valor, esperado in casos:
            with self.subTest(valor=valor):
                self.assertEqual(formatear_decimal(Decimal(valor)), esperado)

    def test_formatear_decimal_redondea_hacia_arriba_el_medio(self) -> None:
        # El formato de Python solo daría "0,00" y "1.034,96" (redondeo al par)
        casos = [("0.005", "0,01"), ("1034.965", "1.034,97"), ("2.994", "2,99")]
        for valor, esperado in casos:
            with self.subTest(valor=valor):
                self.assertEqual(formatear_decimal(Decimal(valor)), esperado)

    def test_formatear_decimal_con_un_decimal_para_temperaturas(self) -> None:
        casos = [
            ("31.2", "31,2"),
            ("31.25", "31,3"),
            ("28", "28,0"),
            ("-5.55", "-5,6"),
            ("-0.04", "0,0"),  # sin "-0,0"
        ]
        for valor, esperado in casos:
            with self.subTest(valor=valor):
                self.assertEqual(formatear_decimal(Decimal(valor), 1), esperado)

    def test_formatear_rut_con_puntos(self) -> None:
        casos = [
            ("12345678-5", "12.345.678-5"),
            ("7654321-6", "7.654.321-6"),
            ("10000013-K", "10.000.013-K"),
            ("abc", "abc"),  # sin la forma CUERPO-DV: se muestra igual
            ("١٢٣-4", "١٢٣-4"),  # dígitos árabes: no se convierten
        ]
        for rut, esperado in casos:
            with self.subTest(rut=rut):
                self.assertEqual(formatear_rut(rut), esperado)

    def test_formatear_telefono_chileno(self) -> None:
        casos = [
            ("912345678", "+56 9 1234 5678"),
            ("223456789", "+56 2 2345 6789"),  # fijo de Santiago
            ("12345", "12345"),  # sin 9 dígitos: se muestra igual
        ]
        for telefono, esperado in casos:
            with self.subTest(telefono=telefono):
                self.assertEqual(formatear_telefono(telefono), esperado)

    def test_formatear_telefono_solo_digitos_0_a_9(self) -> None:
        # Números árabes: isdigit() los acepta, pero no son un teléfono
        self.assertEqual(formatear_telefono("٩١٢٣٤٥٦٧٨"), "٩١٢٣٤٥٦٧٨")

    def test_limpiar_pantalla_sin_el_comando_no_cierra_el_programa(self) -> None:
        for sistema in ("nt", "posix"):
            for falla in (FileNotFoundError(), PermissionError()):
                with self.subTest(sistema=sistema, falla=type(falla).__name__):
                    with (
                        patch("utils.utilidades.os.name", sistema),
                        patch(
                            "utils.utilidades.subprocess.run", side_effect=falla
                        ) as run,
                    ):
                        limpiar_pantalla()  # no debe lanzar nada
                    run.assert_called_once()

    def test_mostrar_titulo_centrado_de_80(self) -> None:
        salida = io.StringIO()
        with patch("utils.utilidades.limpiar_pantalla"), redirect_stdout(salida):
            mostrar_titulo("PROPIETARIOS", "Listado")
        lineas = salida.getvalue().splitlines()
        self.assertEqual(lineas[0], "=" * 80)
        self.assertEqual(lineas[1].strip(), "PROPIETARIOS - LISTADO")
        self.assertEqual(len(lineas[1]) - len(lineas[1].lstrip()), 29)  # centrado
        self.assertEqual(lineas[2], "=" * 80)

    def test_mostrar_error_negocio(self) -> None:
        salida = io.StringIO()
        with redirect_stdout(salida):
            mostrar_error_negocio(DatosInvalidosError("El precio debe ser mayor a 0."))
        texto = salida.getvalue()
        self.assertIn("[!] REGLA DE NEGOCIO: El precio debe ser mayor a 0.", texto)
        self.assertIn("No se guardó ningún cambio. Intente nuevamente.", texto)


# ======================================================================
# 3. DATOS DE DEMOSTRACIÓN
# ======================================================================
class TestDatosDemo(unittest.TestCase):

    def setUp(self) -> None:
        self.servicio = crear_servicio(self)

    def test_carga_sin_errores_y_cuenta_bien(self) -> None:
        # Si una regla del modelo cambiara y el demo no la cumpliera,
        # cargar_datos_demo lanzaría VetCareError y este test fallaría
        resumen = cargar_datos_demo(self.servicio)
        self.assertEqual(
            resumen,
            {
                "propietarios": 2,
                "veterinarios": 2,
                "mascotas": 4,
                "medicamentos": 3,
                "consultas": 5,
                "citas": 3,
            },
        )

    def test_hay_datos_cargados(self) -> None:
        self.assertFalse(hay_datos_cargados(self.servicio))  # sistema vacío
        cargar_datos_demo(self.servicio)
        self.assertTrue(hay_datos_cargados(self.servicio))

    def test_consultas_quedan_en_distintos_estados(self) -> None:
        cargar_datos_demo(self.servicio)
        estados = [c.estado for c in self.servicio.consultas.listar_consultas()]
        self.assertEqual(
            estados,
            [
                EstadoConsulta.AGENDADA,
                EstadoConsulta.AGENDADA,
                EstadoConsulta.EN_ATENCION,
                EstadoConsulta.COMPLETADA,
                EstadoConsulta.CANCELADA,
            ],
        )

    def test_la_consulta_en_atencion_se_puede_completar(self) -> None:
        # El demo deja todo listo para mostrar el flujo de cobro
        cargar_datos_demo(self.servicio)
        consulta = self.servicio.consultas.finalizar_consulta(3)
        self.assertEqual(consulta.estado, EstadoConsulta.COMPLETADA)
        # 18.000 (base) + 2 x 3.000 (Meloxicam) = 24.000
        self.assertEqual(self.servicio.consultas.calcular_costo_consulta(3), 24000)

    def test_deja_facturacion_y_stock_descontado(self) -> None:
        # Consulta 4 COMPLETADA: 15.000 + 2 x 5.000 (Amoxicilina) = 25.000
        cargar_datos_demo(self.servicio)
        self.assertEqual(self.servicio.consultas.calcular_costo_consulta(4), 25000)
        self.assertEqual(
            self.servicio.propietarios.obtener_historial_facturacion(1), 25000
        )
        amoxicilina = self.servicio.farmacia.buscar_medicamento_por_nombre(
            "Amoxicilina 500mg"
        )
        assert amoxicilina is not None
        self.assertEqual(amoxicilina.stock, 18)  # 20 - 2 despachadas

    def test_incluye_casos_para_mostrar_avisos(self) -> None:
        cargar_datos_demo(self.servicio)
        firulais = self.servicio.mascotas.buscar_mascota_por_id(1)
        ivermectina = self.servicio.farmacia.buscar_medicamento_por_nombre(
            "Ivermectina"
        )
        assert firulais is not None and ivermectina is not None
        self.assertTrue(firulais.es_paciente_geriatrico())  # aviso GERIÁTRICO
        self.assertEqual(ivermectina.stock, 0)  # aviso SIN STOCK

    def test_carga_aunque_hoy_y_en_una_semana_sean_feriado(self) -> None:
        # El demo reserva desde hoy: si cae en feriado, confirma igual
        hoy = date.today()
        feriados = crear_feriado_service(
            Feriado(hoy, "Feriado de hoy", True),
            Feriado(hoy + timedelta(days=7), "Feriado en una semana", False),
        )
        servicio = crear_servicio(self, feriados)
        self.assertEqual(cargar_datos_demo(servicio)["citas"], 3)

    def test_deja_la_agenda_lista_para_probar(self) -> None:
        fecha = fecha_feriado_de_demo(date.today())
        feriados = crear_feriado_service(Feriado(fecha, "Glorias Navales", False))
        servicio = crear_servicio(self, feriados)
        cargar_datos_demo(servicio)
        # Una por asignar, de alguien que no está registrado
        (pendiente,) = servicio.citas.listar_por_asignar()
        self.assertIsNone(
            servicio.propietarios.buscar_propietario_por_rut(pendiente.rut)
        )
        # La de Pedro, con veterinario: se puede recibir
        de_pedro = servicio.citas.buscar_cita_activa("11111111-1")
        assert de_pedro is not None
        self.assertEqual(de_pedro.estado, EstadoCita.ASIGNADA)
        # Y la de Ana: en el feriado (menú 3) si se alcanza a reservar
        revision = servicio.citas.revisar_citas_en_feriados()
        self.assertEqual(
            "12345678-5" in [c.rut for c, _ in revision.en_feriado],
            fecha <= servicio.citas.ultima_fecha(),
        )
        self.assertIsNotNone(servicio.citas.buscar_cita_activa("12345678-5"))

    def test_fecha_feriado_de_demo(self) -> None:
        # Siempre después de hoy, de la lista de feriados fijos y no domingo
        casos = {
            date(2026, 12, 9): date(2027, 5, 21),  # ya pasó el 8-12
            date(2026, 12, 8): date(2027, 5, 21),  # hoy mismo NO cuenta
            date(2027, 5, 22): date(2027, 7, 16),
            date(2027, 7, 16): date(2027, 11, 1),  # el 15-08-2027 es domingo
        }
        for hoy, esperada in casos.items():
            with self.subTest(hoy=hoy):
                self.assertEqual(fecha_feriado_de_demo(hoy), esperada)


# ======================================================================
# 3. PUNTO DE ENTRADA (main.py): cerrar sin mostrar el traceback
# ======================================================================
# Configuración de prueba, ya validada (clave falsa)
CONFIGURACION = Configuracion("clavedeprueba1234567890", "Nacimiento")


class TestMenuPrincipal(unittest.TestCase):
    """Una falla dentro de una opción no cierra el programa."""

    MENU = "screens.menu_principal_screen."

    def elegir(self, error: Exception) -> str:
        """Elige 7 (falla con ese error), Enter y 0 (salir)."""
        with (
            patch(self.MENU + "consultar_clima_para_encabezado"),
            patch(self.MENU + "consultar_dolar_para_encabezado"),
            patch(self.MENU + "consultar_feriado_para_encabezado"),
            patch(self.MENU + "limpiar_pantalla"),
            patch(self.MENU + "mostrar_menu_principal") as menu,
            patch(self.MENU + "ejecutar_submenu_consultas", side_effect=error),
        ):
            salida = simular(iniciar_menu_principal, ["7", "", "0"], Mock(), Mock())[2]
        self.assertEqual(menu.call_count, 2)  # el menú volvió a aparecer
        return salida

    def test_si_la_bd_falla_avisa_y_vuelve_al_menu(self) -> None:
        salida = self.elegir(PersistenciaError("No se pudo leer"))
        self.assertIn("No se pudo continuar: No se pudo leer", salida)
        self.assertIn("Saliendo de VetCare", salida)

    def test_un_error_de_programacion_no_se_esconde(self) -> None:
        # Ese lo atrapa main(), sin mostrar detalles
        with self.assertRaises(RuntimeError):
            self.elegir(RuntimeError("bug"))


class TestMain(unittest.TestCase):
    """main() se prueba SIN abrir la BD real: armar_servicios y el menú se
    reemplazan con patch por versiones falsas que lanzan cada error."""

    def ejecutar_main(self, error: BaseException) -> str:
        salida = io.StringIO()
        with (
            # No lee el .env real
            patch("main.Configuracion.cargar", return_value=CONFIGURACION),
            patch("main.ConexionDB"),  # no crea database/clinica_vetcare.db
            patch("main.armar_servicios"),
            patch("main.armar_servicios_externos"),  # sin internet
            patch("main.iniciar_menu_principal", side_effect=error),
            redirect_stdout(salida),
        ):
            main.main()  # si el error escapara, el test fallaría aquí
        return salida.getvalue()

    def test_ctrl_c_o_fin_de_entrada_salen_con_un_mensaje(self) -> None:
        for error in (KeyboardInterrupt(), EOFError()):
            with self.subTest(error=type(error).__name__):
                self.assertIn("Saliendo de VetCare", self.ejecutar_main(error))

    def test_error_inesperado_no_muestra_detalles_internos(self) -> None:
        bug = RuntimeError(r"C:\ruta\secreta.py linea 42 en _metodo_interno")
        salida = self.ejecutar_main(bug)
        self.assertIn("error inesperado", salida)
        for detalle in ("Traceback", "secreta", "RuntimeError", "_metodo"):
            self.assertNotIn(detalle, salida)

    def test_las_tablas_se_crean_una_vez_antes_de_los_servicios(self) -> None:
        orden = Mock()
        with (
            patch("main.Configuracion.cargar", return_value=CONFIGURACION),
            patch("main.ConexionDB") as conexion,
            patch("main.crear_tablas", orden.crear_tablas),
            patch("main.armar_servicios", orden.armar_servicios),
            patch("main.armar_servicios_externos"),
            patch("main.iniciar_menu_principal") as menu,
        ):
            main.main()
        menu.assert_called_once()  # llegó hasta el menú, sin errores
        self.assertEqual(
            [llamada[0] for llamada in orden.mock_calls],
            ["crear_tablas", "armar_servicios"],
        )
        orden.crear_tablas.assert_called_once_with(conexion.return_value)

    def test_construir_los_dao_no_toca_la_bd(self) -> None:
        # Las tablas solo las crea crear_tablas; armar una pieza no escribe
        conexion = Mock(spec=main.ConexionDB)
        for clase in (
            main.EspecieDAO,
            main.EspecialidadDAO,
            main.RazaDAO,
            main.PropietarioDAO,
            main.MascotaDAO,
            main.DivisaDAO,
        ):
            clase(conexion)
        main.ConsultaDAO(
            conexion, main.VeterinarioDAO(conexion), main.MedicamentoDAO(conexion)
        )
        conexion.obtener_conexion.assert_not_called()

    def test_error_al_iniciar_la_bd_dice_que_paso(self) -> None:
        salida = io.StringIO()
        with (
            patch("main.Configuracion.cargar", return_value=CONFIGURACION),
            patch("main.ConexionDB"),
            patch("main.crear_tablas", side_effect=PersistenciaError("BD dañada")),
            redirect_stdout(salida),
        ):
            main.main()
        self.assertIn("No se pudo iniciar VetCare: BD dañada", salida.getvalue())

    def test_armar_servicio_clima_usa_la_configuracion(self) -> None:
        # Solo arma las piezas: no va a internet hasta que se pide el clima
        with main.ClienteHTTP() as cliente_http:
            servicio_clima = main.armar_servicio_clima(CONFIGURACION, cliente_http)
        self.assertEqual(servicio_clima.comuna_sucursal, "Nacimiento")

    def test_la_auditoria_y_la_agenda_usan_las_mismas_piezas(self) -> None:
        with (
            patch("main.Configuracion.cargar", return_value=CONFIGURACION),
            patch("main.ConexionDB") as conexion,
            patch("main.AuditoriaService") as auditoria,
            patch("main.armar_servicios") as armar,
            patch("main.iniciar_menu_principal") as menu,
        ):
            main.main()
        servicios, externos = menu.call_args.args
        self.assertIs(servicios, armar.return_value)
        self.assertIs(externos.auditoria, auditoria.return_value)
        auditoria.assert_called_once_with(
            conexion.return_value, externos.dolar, externos.clima, externos.feriados
        )
        armar.assert_called_once_with(conexion.return_value, externos.feriados)

    def test_los_tiempos_de_espera_salen_de_la_configuracion(self) -> None:
        configuracion = Configuracion("clavedeprueba1234567890", "Nacimiento", 8, 4)
        with (
            patch("main.Configuracion.cargar", return_value=configuracion),
            patch("main.ConexionDB"),
            patch("main.armar_servicios"),
            patch("main.iniciar_menu_principal"),
            patch("main.ClienteHTTP") as cliente_http,
        ):
            main.main()
        cliente_http.assert_called_once_with(timeout_segundos=8, max_intentos=4)

    def test_una_sola_sesion_http_y_se_cierra_siempre(self) -> None:
        # None = el menú termina normal (opción 0)
        for final in (None, KeyboardInterrupt(), RuntimeError()):
            with (
                self.subTest(final=type(final).__name__),
                patch("main.Configuracion.cargar", return_value=CONFIGURACION),
                patch("main.ConexionDB"),
                patch("main.armar_servicios"),
                patch("main.iniciar_menu_principal") as menu,
                patch("clientes.cliente_http.requests.Session") as sesion,
                redirect_stdout(io.StringIO()),
            ):
                # Mientras el menú está abierto, la sesión también
                menu.side_effect = lambda *_: self._revisar_abierta(sesion, final)
                main.main()
                menu.assert_called_once()
                sesion.assert_called_once_with()  # una para las 3 APIs
                sesion.return_value.close.assert_called_once_with()

    def _revisar_abierta(self, sesion: Mock, final: BaseException | None) -> None:
        """Hace de menú: la sesión sigue abierta; después termina como 'final'."""
        sesion.return_value.close.assert_not_called()
        if final is not None:
            raise final

    def test_sin_env_no_inicia_ni_abre_la_bd(self) -> None:
        # Fail-fast: el .env se revisa ANTES de tocar la base de datos
        salida = io.StringIO()
        falla = ConfiguracionError("Falta WEATHER_API_KEY en el archivo .env.")
        with (
            patch("main.Configuracion.cargar", side_effect=falla),
            patch("main.ConexionDB") as conexion,
            redirect_stdout(salida),
        ):
            main.main()
        self.assertIn("No se pudo iniciar VetCare: Falta", salida.getvalue())
        conexion.assert_not_called()


if __name__ == "__main__":
    unittest.main()
