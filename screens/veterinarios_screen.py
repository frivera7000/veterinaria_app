"""
Pantalla de VETERINARIOS: registrar, especialidades, especies, editar y
eliminar. La regla de exóticos la aplica el servicio.
"""

from exceptions import VetCareError
from models import Veterinario
from services import CatalogoService, VeterinarioService
from utils import (
    mostrar_error_negocio,
    mostrar_separador,
    mostrar_titulo,
    pausar,
    pedir_confirmacion,
    pedir_entero,
    pedir_opcion,
    pedir_texto,
)
from utils.mensajes import (
    CONFIRMAR_ELIMINAR,
    DATOS_GUARDADOS,
    ELIMINADO,
    INDICACION_EDITAR,
    NO_SE_ELIMINO,
    PEDIR_ID_VETERINARIO,
    PEDIR_RUT,
    PEDIR_TELEFONO,
    REGISTRADO_CON_ID,
    SELECCIONE_OPCION,
    VOLVER_MENU_PRINCIPAL,
)

SECCION = "VETERINARIOS"


def mostrar_menu_veterinarios() -> None:
    """Muestra las opciones de la sección."""
    mostrar_titulo(SECCION)
    print("1. Listar veterinarios")
    print("2. Registrar veterinario")
    print("3. Asignar especie a un veterinario")
    print("4. Agregar especialidad a un veterinario")
    print("5. Quitar especialidad a un veterinario")
    print("6. Editar datos (RUT, nombre, teléfono)")
    print("7. Eliminar veterinario (solo sin consultas)")
    print(VOLVER_MENU_PRINCIPAL)
    mostrar_separador()


# ----------------------------------------------------------------------
# AYUDANTES DE ESTA PANTALLA (solo muestran datos)
# ----------------------------------------------------------------------
def nombres_especies(veterinario: Veterinario) -> str:
    """'Perro, Gato' o '(ninguna)' si todavía no tiene especies."""
    nombres = [e.nombre_especie for e in veterinario.especies]
    return ", ".join(nombres) if nombres else "(ninguna)"


def nombres_especialidades(veterinario: Veterinario) -> str:
    """'MEDICINA GENERAL, CIRUGIA' (siempre tiene al menos una)."""
    return ", ".join(e.nombre_especialidad for e in veterinario.especialidades)


def mostrar_tabla_veterinarios(veterinarios: list[Veterinario]) -> None:
    """Tabla de veterinarios; especialidades y especies en líneas aparte."""
    print(f"\n{'ID':<4} | {'RUT':<11} | {'NOMBRE':<25}")
    print("-" * 72)
    for v in veterinarios:
        print(f"{v.id_veterinario:<4} | {v.rut:<11} | {v.nombre_completo:<25}")
        print(f"{'':<4}   Especialidades: {nombres_especialidades(v)}")
        print(f"{'':<4}   Atiende: {nombres_especies(v)}")


def mostrar_catalogo_especialidades(catalogo: CatalogoService) -> None:
    """Lista numerada de especialidades (marca las de exóticos)."""
    print("\nEspecialidades disponibles:")
    for e in catalogo.listar_especialidades():
        marca = "  <- habilitada para EXÓTICOS" if e.atiende_exoticos else ""
        print(f"   {e.id_especialidad}. {e.nombre_especialidad}{marca}")


def mostrar_catalogo_especies(catalogo: CatalogoService) -> None:
    """Lista numerada de especies (tradicional o exótica)."""
    print("\nEspecies del catálogo:")
    for e in catalogo.listar_especies():
        tipo = "exótica" if e.es_exotica else "tradicional"
        print(f"   {e.id_especie:>2}. {e.nombre_especie} ({tipo})")


# ----------------------------------------------------------------------
# SUBFLUJOS (uno por opción del menú)
# ----------------------------------------------------------------------
def subflujo_listar(servicio: VeterinarioService) -> None:
    """Opción 1: tabla de veterinarios."""
    mostrar_titulo(SECCION, "Listado de veterinarios")
    veterinarios = servicio.listar_veterinarios()
    if not veterinarios:
        print("\nNo hay veterinarios registrados.")
    else:
        mostrar_tabla_veterinarios(veterinarios)
    pausar()


def subflujo_registrar(servicio: VeterinarioService, catalogo: CatalogoService) -> None:
    """Opción 2: pide los datos y una o más especialidades."""
    mostrar_titulo(SECCION, "Registrar veterinario")
    rut = pedir_texto("\n" + PEDIR_RUT)
    nombre = pedir_texto("Nombre: ")
    apellido = pedir_texto("Apellido: ")
    telefono = pedir_texto(PEDIR_TELEFONO)

    # Repetidos o inexistentes los rechaza el servicio
    mostrar_catalogo_especialidades(catalogo)
    ids_especialidades = [pedir_entero("Número de especialidad: ")]
    while pedir_confirmacion("¿Agregar otra especialidad?"):
        ids_especialidades.append(pedir_entero("Número de especialidad: "))

    try:
        veterinario = servicio.registrar_veterinario(
            rut, nombre, apellido, telefono, ids_especialidades
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        registrado = REGISTRADO_CON_ID.format(
            elemento="Veterinario",
            nombre=veterinario.nombre_completo,
            id=veterinario.id_veterinario,
        )
        print(f"{registrado} ({nombres_especialidades(veterinario)}).")
        print("   Recuerde asignarle las especies que atiende (opción 3).")
    pausar()


def elegir_veterinario(servicio: VeterinarioService) -> Veterinario | None:
    """Muestra la tabla, pide un ID y devuelve el veterinario o None (ya avisó)."""
    veterinarios = servicio.listar_veterinarios()
    if not veterinarios:
        print("\nPrimero debe registrar un veterinario.")
        return None
    mostrar_tabla_veterinarios(veterinarios)
    id_veterinario = pedir_entero("\n" + PEDIR_ID_VETERINARIO)
    veterinario = servicio.buscar_veterinario_por_id(id_veterinario)
    if veterinario is None:
        print(f"\n[!] No existe un veterinario con ID {id_veterinario}.")
    return veterinario


def subflujo_asignar_especie(
    servicio: VeterinarioService, catalogo: CatalogoService
) -> None:
    """Opción 3: le asigna una especie que atiende."""
    mostrar_titulo(SECCION, "Asignar especie a un veterinario")
    veterinario = elegir_veterinario(servicio)
    if veterinario is None:
        pausar()
        return
    id_veterinario = veterinario.id_veterinario

    print(f"\n{veterinario.nombre_completo} atiende hoy: ", end="")
    print(nombres_especies(veterinario))
    mostrar_catalogo_especies(catalogo)
    id_especie = pedir_entero("Número de especie a asignar: ")

    try:
        # Se muestra el que DEVUELVE el servicio (ya con el cambio)
        actualizado = servicio.asignar_especie_a_veterinario(id_veterinario, id_especie)
    except VetCareError as error:
        # Ej: especie exótica a un veterinario no habilitado, o ya asignada
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Ahora atiende: {nombres_especies(actualizado)}")
    pausar()


def subflujo_agregar_especialidad(
    servicio: VeterinarioService, catalogo: CatalogoService
) -> None:
    """Opción 4: le agrega una especialidad."""
    mostrar_titulo(SECCION, "Agregar especialidad a un veterinario")
    veterinario = elegir_veterinario(servicio)
    if veterinario is None:
        pausar()
        return
    id_veterinario = veterinario.id_veterinario

    print(f"\nEspecialidades actuales: {nombres_especialidades(veterinario)}")
    mostrar_catalogo_especialidades(catalogo)
    id_especialidad = pedir_entero("Número de especialidad a agregar: ")

    try:
        actualizado = servicio.agregar_especialidad_a_veterinario(
            id_veterinario, id_especialidad
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Especialidades: {nombres_especialidades(actualizado)}")
    pausar()


def subflujo_quitar_especialidad(servicio: VeterinarioService) -> None:
    """Opción 5: le quita una especialidad."""
    mostrar_titulo(SECCION, "Quitar especialidad a un veterinario")
    veterinario = elegir_veterinario(servicio)
    if veterinario is None:
        pausar()
        return
    id_veterinario = veterinario.id_veterinario

    # Solo se muestran SUS especialidades (ayuda visual)
    print(f"\nEspecialidades de {veterinario.nombre_completo}:")
    for e in veterinario.especialidades:
        print(f"   {e.id_especialidad}. {e.nombre_especialidad}")
    id_especialidad = pedir_entero("Número de especialidad a quitar: ")

    try:
        # Ej: es la única que tiene, o es la que lo habilita para sus exóticos
        actualizado = servicio.quitar_especialidad_a_veterinario(
            id_veterinario, id_especialidad
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Especialidades: {nombres_especialidades(actualizado)}")
    pausar()


def subflujo_editar(servicio: VeterinarioService) -> None:
    """Opción 6: edita sus datos personales (Enter = mantener)."""
    mostrar_titulo(SECCION, "Editar datos de un veterinario")
    veterinario = elegir_veterinario(servicio)
    if veterinario is None:
        pausar()
        return
    id_veterinario = veterinario.id_veterinario

    print("\n" + INDICACION_EDITAR)
    rut = pedir_texto("RUT", veterinario.rut)
    nombre = pedir_texto("Nombre", veterinario.nombre)
    apellido = pedir_texto("Apellido", veterinario.apellido)
    telefono = pedir_texto("Teléfono", veterinario.telefono)

    try:
        actualizado = servicio.actualizar_veterinario(
            id_veterinario, rut, nombre, apellido, telefono
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(
            f"\n{DATOS_GUARDADOS} {actualizado.nombre_completo}, "
            f"RUT {actualizado.rut}, teléfono {actualizado.telefono}."
        )
    pausar()


def subflujo_eliminar(servicio: VeterinarioService) -> None:
    """Opción 7: elimina (pide confirmación s/n)."""
    mostrar_titulo(SECCION, "Eliminar veterinario")
    veterinario = elegir_veterinario(servicio)
    if veterinario is None:
        pausar()
        return
    id_veterinario = veterinario.id_veterinario

    print(f"\nVeterinario: {veterinario.nombre_completo} (RUT {veterinario.rut})")
    print("Solo se puede eliminar si no tiene consultas ni citas (tampoco canceladas).")
    if not pedir_confirmacion(CONFIRMAR_ELIMINAR):
        print("\n" + NO_SE_ELIMINO)
        pausar()
        return

    try:
        borrado = servicio.eliminar_veterinario(id_veterinario)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(ELIMINADO.format(elemento="Veterinario", nombre=borrado.nombre_completo))
    pausar()


# ----------------------------------------------------------------------
# BUCLE DEL MENÚ
# ----------------------------------------------------------------------
def ejecutar_submenu_veterinarios(
    servicio: VeterinarioService, catalogo: CatalogoService
) -> None:
    """Bucle del menú de veterinarios hasta elegir 0."""
    while True:
        mostrar_menu_veterinarios()
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 7)

        if opcion == 1:
            subflujo_listar(servicio)
        elif opcion == 2:
            subflujo_registrar(servicio, catalogo)
        elif opcion == 3:
            subflujo_asignar_especie(servicio, catalogo)
        elif opcion == 4:
            subflujo_agregar_especialidad(servicio, catalogo)
        elif opcion == 5:
            subflujo_quitar_especialidad(servicio)
        elif opcion == 6:
            subflujo_editar(servicio)
        elif opcion == 7:
            subflujo_eliminar(servicio)
        else:
            return
