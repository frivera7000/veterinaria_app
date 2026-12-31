"""
Menú principal de VetCare (dashboard): encabezado con sucursal, clima y
dólar, y deriva a cada submenú. Salir = 0.
"""

from datetime import date

from exceptions import VetCareError
from models import Clima, Feriado
from services import CitaService, DolarObtenido, ServiciosClinica, ServiciosExternos
from screens.agenda_screen import (
    ejecutar_submenu_agenda,
    mostrar_aviso_por_asignar,
)
from screens.auditoria_screen import subflujo_auditoria
from screens.clima_screen import (
    consultar_clima_para_encabezado,
    mostrar_clima_encabezado,
)
from screens.dolar_screen import (
    consultar_dolar_para_encabezado,
    mostrar_dolar_encabezado,
    subflujo_ver_dolar,
)
from screens.feriado_screen import (
    consultar_feriado_para_encabezado,
    mostrar_feriado_encabezado,
    subflujo_citas_en_feriados,
)
from screens.propietarios_screen import ejecutar_submenu_propietarios
from screens.veterinarios_screen import ejecutar_submenu_veterinarios
from screens.mascotas_screen import ejecutar_submenu_mascotas
from screens.farmacia_screen import ejecutar_submenu_farmacia
from screens.consultas_screen import ejecutar_submenu_consultas
from utils import (
    limpiar_pantalla,
    mostrar_error_negocio,
    mostrar_separador,
    mostrar_titulo,
    pausar,
    pedir_confirmacion,
    pedir_opcion,
)
from utils.datos_demo import cargar_datos_demo, hay_datos_cargados
from utils.mensajes import SELECCIONE_OPCION


def mostrar_menu_principal(
    comuna_sucursal: str,
    clima: Clima | None,
    dolar: DolarObtenido | None,
    feriado: Feriado | None,
    citas: CitaService,
) -> None:
    """Dashboard: encabezado en vivo + opciones del menú principal."""
    mostrar_titulo("VETCARE SYSTEM v3.0", "Gestión clínica y farmacéutica")
    mostrar_clima_encabezado(comuna_sucursal, clima)
    mostrar_dolar_encabezado(dolar)
    # "Hoy" se mira en cada vuelta: si el programa queda abierto de un día
    # para otro, "en 2 días" pasa a "mañana"
    mostrar_feriado_encabezado(feriado, date.today())
    mostrar_aviso_por_asignar(citas)
    mostrar_separador("=")
    print(" 1. Gestión Farmacéutica e Insumos Médicos")
    print(" 2. Registro de Propietarios y Fichas Clínicas")
    print(" 3. Agenda en Feriados: Horas por Confirmar")
    print(" 4. Auditoría y Estado de Conectividad de Servicios")
    print(" 5. Veterinarios")
    print(" 6. Mascotas")
    print(" 7. Consultas y Recetas")
    print(" 8. Ver dólar del día")
    print(" 9. Cargar datos de demostración")
    print("10. Agenda: Reservar Horas y Recibir Pacientes")
    print(" 0. Salir del Sistema")
    mostrar_separador("=")


def subflujo_cargar_demo(servicios: ServiciosClinica) -> None:
    """Opción 9: carga datos de ejemplo (solo en un sistema vacío)."""
    mostrar_titulo("DATOS DE DEMOSTRACIÓN")
    # Solo en un sistema vacío: encima de otros datos chocaría con duplicados
    if hay_datos_cargados(servicios):
        print("\n[!] Ya hay datos registrados. El demo solo se carga en un")
        print("    sistema vacío (para no mezclarse con datos reales).")
        pausar()
        return

    print("\nSe cargarán propietarios, veterinarios, mascotas, medicamentos,")
    print("consultas y citas de ejemplo (pasan por las mismas validaciones).")
    if not pedir_confirmacion("¿Cargar los datos de demostración?"):
        pausar()
        return

    try:
        resumen = cargar_datos_demo(servicios)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print("\n[OK] Datos cargados:")
        for tipo, cantidad in resumen.items():
            print(f"   - {cantidad} {tipo}")
        print("\nSugerencia: en Consultas, atienda la N° 1 o complete la N° 3.")
        print("En Agenda, reciba a Pedro (RUT 11111111-1) o asigne la hora pendiente.")
    pausar()


def iniciar_menu_principal(
    servicios: ServiciosClinica, externos: ServiciosExternos
) -> None:
    """Bucle del menú principal: deriva a cada sección hasta elegir 0. Cada
    pantalla recibe solo el servicio que usa, no el grupo completo."""
    # Clima, dólar y feriado se piden UNA vez al iniciar; la opción 4
    # (auditoría) actualiza los tres y la opción 8, el dólar
    clima = consultar_clima_para_encabezado(externos.clima)
    dolar = consultar_dolar_para_encabezado(externos.dolar)
    feriado = consultar_feriado_para_encabezado(externos.feriados)
    while True:
        mostrar_menu_principal(
            externos.clima.comuna_sucursal, clima, dolar, feriado, servicios.citas
        )
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 10)

        if opcion == 0:
            limpiar_pantalla()
            print("Saliendo de VetCare... ¡Hasta pronto!")
            return  # vuelve a main.py, que termina

        # Si la BD falla al leer dentro de una opción, se avisa y se vuelve aquí
        try:
            if opcion == 1:
                ejecutar_submenu_farmacia(servicios.farmacia, externos.dolar)
            elif opcion == 2:
                ejecutar_submenu_propietarios(servicios.propietarios, externos.clima)
            elif opcion == 3:
                subflujo_citas_en_feriados(servicios.citas)
            elif opcion == 4:
                # El encabezado queda con lo último revisado (None = "no disponible")
                revision = subflujo_auditoria(externos.auditoria)
                clima = revision.valor_clima
                dolar = revision.valor_dolar
                feriado = revision.proximo_feriado
            elif opcion == 5:
                ejecutar_submenu_veterinarios(
                    servicios.veterinarios, servicios.catalogo
                )
            elif opcion == 6:
                ejecutar_submenu_mascotas(
                    servicios.mascotas, servicios.catalogo, servicios.propietarios
                )
            elif opcion == 7:
                ejecutar_submenu_consultas(servicios, externos.dolar)
            elif opcion == 8:
                dolar = subflujo_ver_dolar(externos.dolar)
            elif opcion == 9:
                subflujo_cargar_demo(servicios)
            elif opcion == 10:
                ejecutar_submenu_agenda(servicios)
        except VetCareError as error:
            print(f"\n[!] No se pudo continuar: {error}")
            print("    Vuelve al menú principal. Lo que ya decía [OK] quedó guardado.")
            pausar()
