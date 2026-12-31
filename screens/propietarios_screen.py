"""
Pantalla de PROPIETARIOS. Como todas: pide datos, llama al servicio y
muestra el resultado o el error (las reglas están en servicio y modelo).
"""

from exceptions import VetCareError
from models import Propietario
from services import ClimaService, PropietarioService
from screens.clima_screen import mostrar_clima_del_propietario
from screens.mascotas_screen import texto_edad, texto_especie
from utils import (
    formatear_pesos,
    formatear_rut,
    formatear_telefono,
    mostrar_error_negocio,
    mostrar_separador,
    mostrar_titulo,
    pausar,
    pedir_confirmacion,
    pedir_opcion,
    pedir_texto,
)
from utils.validaciones import SIN_EMAIL
from utils.mensajes import (
    CONFIRMAR_ELIMINAR,
    DATOS_GUARDADOS,
    ELIMINADO,
    INDICACION_EDITAR,
    NO_SE_ELIMINO,
    PEDIR_RUT,
    PEDIR_TELEFONO,
    PROPIETARIO_NO_EXISTE_RUT,
    SELECCIONE_OPCION,
    VOLVER_MENU_PRINCIPAL,
)

SECCION = "PROPIETARIOS"


def mostrar_menu_propietarios() -> None:
    """Muestra las opciones de la sección."""
    mostrar_titulo(SECCION)
    print("1. Listar propietarios")
    print("2. Registrar propietario")
    print("3. Ver ficha de un propietario (por RUT)")
    print("4. Editar datos (RUT, nombre, teléfono, comuna, email)")
    print("5. Eliminar propietario (solo sin mascotas)")
    print(VOLVER_MENU_PRINCIPAL)
    mostrar_separador()


# ----------------------------------------------------------------------
# SUBFLUJOS (uno por opción del menú)
# ----------------------------------------------------------------------
def subflujo_listar(servicio: PropietarioService) -> None:
    """Opción 1: tabla de propietarios."""
    mostrar_titulo(SECCION, "Listado de propietarios")
    propietarios = servicio.listar_propietarios()
    if not propietarios:
        print("\nNo hay propietarios registrados.")
    else:
        # :<5 = alinear a la izquierda en 5 espacios
        print(
            f"\n{'ID':<5} | {'RUT':<12} | {'NOMBRE':<28} | {'TELÉFONO':<10}"
            f" | {'COMUNA':<20}"
        )
        print("-" * 85)
        for p in propietarios:
            print(
                f"{p.id_propietario:<5} | {p.rut:<12} | "
                f"{p.nombre_completo:<28} | {p.telefono:<10} | {p.comuna:<20}"
            )
    pausar()


def pedir_comuna(servicio: PropietarioService, comuna_actual: str | None = None) -> str:
    """Pide la comuna hasta que sea una de Chile (con sugerencias si se
    escribió mal) y la devuelve con su nombre oficial. Al editar, Enter =
    mantener."""
    while True:
        if comuna_actual is None:
            texto = pedir_texto("Comuna (ej: Los Ángeles): ")
        else:
            texto = pedir_texto("Comuna", comuna_actual)
        try:
            return servicio.revisar_comuna(texto)
        except VetCareError as error:
            print(f"[!] {error}")  # no se guarda nada: se pide de nuevo

        parecidas = servicio.buscar_comunas_parecidas(texto)
        if not parecidas:
            continue
        print("Comunas parecidas:")
        for numero, comuna in enumerate(parecidas, start=1):
            print(f" {numero}. {comuna}")
        print(" 0. Escribir de nuevo")
        opcion = pedir_opcion("Seleccione: ", 0, len(parecidas))
        if opcion > 0:
            return parecidas[opcion - 1]


def pedir_email(al_editar: bool = False, email_actual: str = SIN_EMAIL) -> str:
    """Email opcional. Al registrar: Enter = sin email. Al editar: Enter =
    mantener y '-' = quitarlo. SIN_EMAIL ("") = sin email (el formato lo revisa
    el modelo)."""
    if not al_editar:
        return pedir_texto("Email (opcional, Enter = sin email): ")
    actual = email_actual or "(sin email)"
    texto = pedir_texto(f"Email [Enter = mantener '{actual}', '-' = quitar]: ")
    if texto == "":
        return email_actual
    if texto == "-":
        return SIN_EMAIL
    return texto


def registrar_propietario(
    servicio: PropietarioService, rut: str, telefono: str | None = None
) -> Propietario | None:
    """Pide los demás datos y registra (None = no se pudo, ya avisó). También la
    usa la agenda, que ya tiene el RUT y el teléfono de la reserva."""
    nombre = pedir_texto("Nombre: ")
    apellido = pedir_texto("Apellido: ")
    if telefono is None:
        telefono = pedir_texto(PEDIR_TELEFONO)
    else:
        telefono = pedir_texto("Teléfono", valor_actual=telefono)
    comuna = pedir_comuna(servicio)
    email = pedir_email()

    try:
        propietario = servicio.registrar_propietario(
            rut, nombre, apellido, telefono, comuna, email
        )
    except VetCareError as error:
        mostrar_error_negocio(error)  # datos inválidos, RUT duplicado...
        return None
    print(
        f"\n[OK] Propietario '{propietario.nombre_completo}' registrado "
        f"con ID {propietario.id_propietario} (RUT {propietario.rut})."
    )
    return propietario


def subflujo_registrar(servicio: PropietarioService) -> None:
    """Opción 2: pide los datos y registra (el ID lo pone el sistema)."""
    mostrar_titulo(SECCION, "Registrar propietario")
    registrar_propietario(servicio, pedir_texto("\n" + PEDIR_RUT))
    pausar()


def subflujo_ver_ficha(
    servicio: PropietarioService, servicio_clima: ClimaService
) -> None:
    """Opción 3: ficha integral (datos, mascotas, total facturado y el clima
    de su comuna con alertas para sus mascotas)."""
    mostrar_titulo("FICHA INTEGRAL DEL PROPIETARIO")
    rut = pedir_texto("\nRUT del propietario: ")
    propietario = servicio.buscar_propietario_por_rut(rut)

    if propietario is None:
        print("\n" + PROPIETARIO_NO_EXISTE_RUT.format(rut=rut))
        pausar()
        return

    mostrar_separador("=")
    print(f" ID          : {propietario.id_propietario}")
    print(f" RUT Tutor   : {formatear_rut(propietario.rut)}")
    print(f" Nombre      : {propietario.nombre_completo}")
    print(f" Teléfono    : {formatear_telefono(propietario.telefono)}")
    print(f" Email       : {propietario.email or '(sin email)'}")
    print(f" Comuna      : {propietario.comuna}")
    mascotas = propietario.mascotas
    if not mascotas:
        print(" Paciente(s) : (sin mascotas registradas)")
    for numero, m in enumerate(mascotas):
        # La etiqueta solo en la primera línea; las demás quedan alineadas
        etiqueta = " Paciente(s) :" if numero == 0 else " " * 14
        especie = texto_especie(m).capitalize()  # "Perro, pug"
        print(
            f'{etiqueta} "{m.nombre}" - {especie} - {texto_edad(m)} '
            f"[ID {m.id_mascota}]"
        )
    total = servicio.obtener_historial_facturacion(propietario.id_propietario)
    print(f" Facturado   : {formatear_pesos(total)}")
    mostrar_separador()
    mostrar_clima_del_propietario(servicio_clima, propietario)
    mostrar_separador("=")
    pausar()


def elegir_propietario(servicio: PropietarioService) -> Propietario | None:
    """Pide el RUT y devuelve el propietario, o None (ya avisó)."""
    rut = pedir_texto("\nRUT del propietario: ")
    propietario = servicio.buscar_propietario_por_rut(rut)
    if propietario is None:
        print("\n" + PROPIETARIO_NO_EXISTE_RUT.format(rut=rut))
    return propietario


def subflujo_editar(servicio: PropietarioService) -> None:
    """Opción 4: edita sus datos (Enter = mantener)."""
    mostrar_titulo(SECCION, "Editar propietario")
    propietario = elegir_propietario(servicio)
    if propietario is None:
        pausar()
        return
    id_propietario = propietario.id_propietario

    print("\n" + INDICACION_EDITAR)
    rut = pedir_texto("RUT", propietario.rut)
    nombre = pedir_texto("Nombre", propietario.nombre)
    apellido = pedir_texto("Apellido", propietario.apellido)
    telefono = pedir_texto("Teléfono", propietario.telefono)
    comuna = pedir_comuna(servicio, propietario.comuna)
    email = pedir_email(al_editar=True, email_actual=propietario.email)

    try:
        actualizado = servicio.actualizar_propietario(
            id_propietario, rut, nombre, apellido, telefono, comuna, email
        )
    except VetCareError as error:
        # Ej: RUT de otro propietario, teléfono de 8 dígitos
        mostrar_error_negocio(error)
    else:
        print(
            f"\n{DATOS_GUARDADOS} {actualizado.nombre_completo}, "
            f"RUT {actualizado.rut}, teléfono {actualizado.telefono}, "
            f"comuna {actualizado.comuna}, "
            f"email {actualizado.email or '(sin email)'}."
        )
    pausar()


def subflujo_eliminar(servicio: PropietarioService) -> None:
    """Opción 5: elimina (pide confirmación s/n)."""
    mostrar_titulo(SECCION, "Eliminar propietario")
    propietario = elegir_propietario(servicio)
    if propietario is None:
        pausar()
        return
    id_propietario = propietario.id_propietario

    print(f"\nPropietario: {propietario.nombre_completo} (RUT {propietario.rut})")
    print("Solo se puede eliminar si no tiene mascotas registradas.")
    if not pedir_confirmacion(CONFIRMAR_ELIMINAR):
        print("\n" + NO_SE_ELIMINO)
        pausar()
        return

    try:
        borrado = servicio.eliminar_propietario(id_propietario)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(ELIMINADO.format(elemento="Propietario", nombre=borrado.nombre_completo))
    pausar()


# ----------------------------------------------------------------------
# BUCLE DEL MENÚ
# ----------------------------------------------------------------------
def ejecutar_submenu_propietarios(
    servicio: PropietarioService, servicio_clima: ClimaService
) -> None:
    """Bucle del menú de propietarios hasta elegir 0."""
    while True:
        mostrar_menu_propietarios()
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 5)

        if opcion == 1:
            subflujo_listar(servicio)
        elif opcion == 2:
            subflujo_registrar(servicio)
        elif opcion == 3:
            subflujo_ver_ficha(servicio, servicio_clima)
        elif opcion == 4:
            subflujo_editar(servicio)
        elif opcion == 5:
            subflujo_eliminar(servicio)
        else:  # 0: pedir_opcion ya garantizó que está entre 0 y 5
            return
