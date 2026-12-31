"""
Pantalla de MASCOTAS: el dueño se elige por RUT; la especie y la raza, del
catálogo.
"""

from exceptions import VetCareError
from models import Mascota, Propietario, Raza
from services import CatalogoService, MascotaService, PropietarioService
from screens.veterinarios_screen import mostrar_catalogo_especies
from utils import (
    formatear_fecha,
    mostrar_error_negocio,
    mostrar_separador,
    mostrar_titulo,
    pausar,
    pedir_confirmacion,
    pedir_entero,
    pedir_fecha,
    pedir_opcion,
    pedir_texto,
)
from utils.mensajes import (
    DATOS_GUARDADOS,
    ELIMINADA,
    INDICACION_EDITAR,
    NO_SE_ELIMINO,
    PEDIR_ID_MASCOTA,
    PROPIETARIO_NO_EXISTE_RUT,
    SELECCIONE_OPCION,
    VOLVER_MENU_PRINCIPAL,
)

SECCION = "MASCOTAS"


def mostrar_menu_mascotas() -> None:
    """Muestra las opciones de la sección."""
    mostrar_titulo(SECCION)
    print("1. Listar mascotas")
    print("2. Registrar mascota")
    print("3. Ver ficha de una mascota")
    print("4. Editar mascota (nombre, fecha, especie, raza)")
    print("5. Eliminar mascota (solo sin consultas)")
    print("6. Cambiar edad geriátrica de una especie")
    print(VOLVER_MENU_PRINCIPAL)
    mostrar_separador()


# ----------------------------------------------------------------------
# AYUDANTES DE ESTA PANTALLA (solo muestran datos)
# ----------------------------------------------------------------------
def texto_edad(mascota: Mascota) -> str:
    """'3 años', '1 año' o 'menos de 1 año', + aviso si es geriátrico."""
    edad = mascota.calcular_edad()
    if edad == 0:
        texto = "menos de 1 año"
    elif edad == 1:
        texto = "1 año"
    else:
        texto = f"{edad} años"
    if mascota.es_paciente_geriatrico():
        texto += " (GERIÁTRICO)"
    return texto


def texto_especie(mascota: Mascota) -> str:
    """'PERRO, PUG', o solo 'PERRO' si no se sabe la raza."""
    especie = mascota.especie.nombre_especie
    if not mascota.raza.esta_especificada():
        return especie
    return f"{especie}, {mascota.raza.nombre_raza}"


def pedir_raza(
    catalogo: CatalogoService, id_especie: int, actual: Raza | None = None
) -> Raza:
    """Lista numerada de razas de esa especie; 0 = no se sabe. Con 'actual',
    Enter la mantiene. Si la especie no tiene razas (conejo...), no pregunta."""
    # Sin razas o especie inexistente: esto entrega la única que hay o lanza
    no_especificada = catalogo.obtener_raza_no_especificada(id_especie)
    razas = [r for r in catalogo.listar_razas_de(id_especie) if r.esta_especificada()]
    if not razas:
        return no_especificada

    print(f"\nRazas de {no_especificada.especie.nombre_especie}:")
    print("    0. No se sabe / no está en la lista")
    # En 2 columnas: 23 razas de perro no caben hacia abajo
    mitad = (len(razas) + 1) // 2
    for fila in range(mitad):
        celdas = [
            f"{numero + 1:>5}. {razas[numero].nombre_raza:<28}"
            for numero in (fila, fila + mitad)
            if numero < len(razas)
        ]
        print("".join(celdas).rstrip())

    # El número en la lista, no el ID: se escribe 3 y no 103
    opciones = [no_especificada, *razas]
    if actual is None:
        return opciones[pedir_opcion("Número de raza: ", 0, len(razas))]
    ids = [r.id_raza for r in opciones]
    numero_actual = ids.index(actual.id_raza)
    print(f"Raza actual: {numero_actual}. {actual.nombre_raza}")
    numero = pedir_opcion("Número de raza", 0, len(razas), numero_actual)
    return opciones[numero]


# ----------------------------------------------------------------------
# SUBFLUJOS (uno por opción del menú)
# ----------------------------------------------------------------------
def subflujo_listar(propietarios: PropietarioService) -> None:
    """Opción 1: mascotas agrupadas por dueño."""
    mostrar_titulo(SECCION, "Listado de mascotas")
    # La mascota no conoce a su dueño: se recorre desde los propietarios
    hay_mascotas = False
    for p in propietarios.listar_propietarios():
        if not p.mascotas:
            continue  # dueño sin mascotas: no se muestra
        hay_mascotas = True
        print(f"\nDueño: {p.nombre_completo} (RUT {p.rut})")
        for m in p.mascotas:
            print(
                f"   [ID {m.id_mascota}] {m.nombre} - {texto_especie(m)} - "
                f"{texto_edad(m)}"
            )
    if not hay_mascotas:
        print("\nNo hay mascotas registradas.")
    pausar()


def subflujo_registrar(
    servicio: MascotaService,
    catalogo: CatalogoService,
    propietarios: PropietarioService,
) -> None:
    """Opción 2: dueño por RUT, luego nombre, especie, raza y nacimiento."""
    mostrar_titulo(SECCION, "Registrar mascota")

    # 1. Primero el dueño: si no existe, no se pide lo demás
    rut = pedir_texto("\nRUT del dueño: ")
    propietario = propietarios.buscar_propietario_por_rut(rut)
    if propietario is None:
        print("\n" + PROPIETARIO_NO_EXISTE_RUT.format(rut=rut))
        print("    Regístrelo primero en el menú Propietarios.")
        pausar()
        return
    print(f"Dueño: {propietario.nombre_completo}")

    # 2. Datos de la mascota
    nombre = pedir_texto("\nNombre de la mascota: ")
    mostrar_catalogo_especies(catalogo)  # reutilizado de veterinarios (DRY)
    id_especie = pedir_entero("Número de especie: ")
    registrar_mascota(servicio, catalogo, propietario, nombre, id_especie)
    pausar()


def registrar_mascota(
    servicio: MascotaService,
    catalogo: CatalogoService,
    propietario: Propietario,
    nombre: str,
    id_especie: int,
) -> Mascota | None:
    """Pide raza y nacimiento y registra (None = no se pudo, ya avisó). También
    la usa la agenda, que ya sabe qué animal es."""
    try:
        raza = pedir_raza(catalogo, id_especie)  # lanza si la especie no existe
        fecha_nacimiento = pedir_fecha("\nFecha de nacimiento (DD-MM-AAAA): ")
        mascota = servicio.registrar_mascota(
            nombre, fecha_nacimiento, raza.id_raza, propietario.id_propietario
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
        return None
    print(
        f"\n[OK] Mascota '{mascota.nombre}' ({texto_especie(mascota)}) "
        f"registrada con ID {mascota.id_mascota}. Edad: {texto_edad(mascota)}."
    )
    return mascota


def subflujo_ver_ficha(servicio: MascotaService) -> None:
    """Opción 3: datos, edad e historial de consultas de una mascota."""
    mostrar_titulo(SECCION, "Ficha de mascota")
    id_mascota = pedir_entero("\n" + PEDIR_ID_MASCOTA)
    mascota = servicio.buscar_mascota_por_id(id_mascota)

    if mascota is None:
        print(f"\n[!] No existe una mascota con ID {id_mascota}.")
    else:
        print(f"\nID           : {mascota.id_mascota}")
        print(f"Nombre       : {mascota.nombre}")
        print(f"Especie      : {mascota.especie.nombre_especie}")
        print(f"Raza         : {mascota.raza.nombre_raza}")
        print(f"Nacimiento   : {formatear_fecha(mascota.fecha_nacimiento)}")
        print(f"Edad         : {texto_edad(mascota)}")

        consultas = mascota.consultas
        print(f"\nConsultas ({len(consultas)}):")
        if not consultas:
            print("   (sin consultas)")
        for c in consultas:
            print(
                f"   [N° {c.id_consulta}] {formatear_fecha(c.fecha_consulta)} - "
                f"{c.motivo} - {c.estado.value}"
            )
    pausar()


def elegir_mascota(servicio: MascotaService) -> Mascota | None:
    """Pide el ID y devuelve la mascota (con sus consultas) o None (ya avisó)."""
    id_mascota = pedir_entero("\nID de la mascota (ver opción 1): ")
    mascota = servicio.buscar_mascota_por_id(id_mascota)
    if mascota is None:
        print(f"\n[!] No existe una mascota con ID {id_mascota}.")
    return mascota


def subflujo_editar(servicio: MascotaService, catalogo: CatalogoService) -> None:
    """Opción 4: edita nombre, fecha, raza y (sin consultas) especie."""
    mostrar_titulo(SECCION, "Editar mascota")
    mascota = elegir_mascota(servicio)
    if mascota is None:
        pausar()
        return
    id_mascota = mascota.id_mascota

    print(f"\n{mascota.nombre} ({texto_especie(mascota)})")
    print(INDICACION_EDITAR)
    nombre = pedir_texto("Nombre", mascota.nombre)
    fecha_nacimiento = pedir_fecha(
        "Fecha de nacimiento (DD-MM-AAAA)", mascota.fecha_nacimiento
    )
    # La especie solo se ofrece sin consultas (el servicio igual lo revisa)
    id_especie = mascota.especie.id_especie
    if mascota.consultas:
        print("(La especie no se puede cambiar: ya tiene consultas.)")
    else:
        mostrar_catalogo_especies(catalogo)
        id_especie = pedir_entero("Número de especie", id_especie)

    try:
        # Al cambiar de especie, la raza anterior ya no sirve de "actual"
        misma_especie = id_especie == mascota.especie.id_especie
        raza = pedir_raza(
            catalogo, id_especie, mascota.raza if misma_especie else None
        )
        actualizada = servicio.actualizar_mascota(
            id_mascota, nombre, fecha_nacimiento, raza.id_raza
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(
            f"\n{DATOS_GUARDADOS} {actualizada.nombre} "
            f"({texto_especie(actualizada)}), {texto_edad(actualizada)}."
        )
    pausar()


def subflujo_eliminar(servicio: MascotaService) -> None:
    """Opción 5: elimina (pide confirmación s/n)."""
    mostrar_titulo(SECCION, "Eliminar mascota")
    mascota = elegir_mascota(servicio)
    if mascota is None:
        pausar()
        return
    id_mascota = mascota.id_mascota

    print(f"\nMascota: {mascota.nombre} ({texto_especie(mascota)})")
    print("Solo se puede eliminar si no tiene consultas (historial clínico).")
    if not pedir_confirmacion("¿Eliminarla? No se puede deshacer"):
        print("\n" + NO_SE_ELIMINO)
        pausar()
        return

    try:
        borrada = servicio.eliminar_mascota(id_mascota)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(ELIMINADA.format(elemento="Mascota", nombre=borrada.nombre))
    pausar()


def subflujo_edad_geriatrica(catalogo: CatalogoService) -> None:
    """Opción 6: cambia desde qué edad una especie es geriátrica."""
    mostrar_titulo(SECCION, "Edad geriátrica de una especie")
    print("\nDesde esta edad (en años) la mascota se considera geriátrica:")
    for e in catalogo.listar_especies():
        print(f"   {e.id_especie:>2}. {e.nombre_especie:<24} {e.edad_geriatrica} años")
    id_especie = pedir_entero("\nNúmero de especie: ")
    especie = catalogo.buscar_especie_por_id(id_especie)
    if especie is None:
        print(f"\n[!] No existe una especie con número {id_especie}.")
        pausar()
        return

    nueva_edad = pedir_entero("Nueva edad geriátrica", especie.edad_geriatrica)
    try:
        actualizada = catalogo.actualizar_edad_geriatrica_especie(
            id_especie, nueva_edad
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(
            f"\n[OK] {actualizada.nombre_especie}: geriátrico desde los "
            f"{actualizada.edad_geriatrica} años."
        )
    pausar()


# ----------------------------------------------------------------------
# BUCLE DEL MENÚ
# ----------------------------------------------------------------------
def ejecutar_submenu_mascotas(
    servicio: MascotaService,
    catalogo: CatalogoService,
    propietarios: PropietarioService,
) -> None:
    """Bucle del menú de mascotas hasta elegir 0."""
    while True:
        mostrar_menu_mascotas()
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 6)

        if opcion == 1:
            subflujo_listar(propietarios)
        elif opcion == 2:
            subflujo_registrar(servicio, catalogo, propietarios)
        elif opcion == 3:
            subflujo_ver_ficha(servicio)
        elif opcion == 4:
            subflujo_editar(servicio, catalogo)
        elif opcion == 5:
            subflujo_eliminar(servicio)
        elif opcion == 6:
            subflujo_edad_geriatrica(catalogo)
        else:
            return
