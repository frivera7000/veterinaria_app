"""
Pantalla de FARMACIA: registrar, precio, reponer, corregir nombre, eliminar
y ver el detalle con el precio en dólares (calculado, no guardado).
No hay "descontar stock": eso ocurre SOLO al completar una consulta.
"""

from exceptions import VetCareError
from models import Medicamento
from services import FarmaciaService, DolarService
from screens.dolar_screen import mostrar_aviso_respaldo
from utils import (
    formatear_decimal,
    formatear_pesos,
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
    ELIMINADO,
    NO_SE_ELIMINO,
    PEDIR_ID_MEDICAMENTO,
    REGISTRADO_CON_ID,
    SELECCIONE_OPCION,
    VOLVER_MENU_PRINCIPAL,
)

SECCION = "FARMACIA"


def mostrar_menu_farmacia() -> None:
    """Muestra las opciones de la sección."""
    mostrar_titulo(SECCION)
    print("1. Listar inventario")
    print("2. Registrar medicamento")
    print("3. Actualizar precio")
    print("4. Reponer stock")
    print("5. Eliminar medicamento (solo si no está en recetas)")
    print("6. Corregir nombre (solo si no está en recetas)")
    print("7. Ver detalle de un medicamento (con precio en USD)")
    print(VOLVER_MENU_PRINCIPAL)
    mostrar_separador()


# ----------------------------------------------------------------------
# AYUDANTES DE ESTA PANTALLA (solo muestran datos)
# ----------------------------------------------------------------------
def mostrar_tabla_medicamentos(medicamentos: list[Medicamento]) -> None:
    """Tabla del inventario (marca los SIN STOCK)."""
    print(f"\n{'ID':<4} | {'NOMBRE COMERCIAL':<28} | {'PRECIO':>10} | {'STOCK':>6}")
    print("-" * 58)
    for m in medicamentos:
        aviso = "  <- SIN STOCK" if m.stock == 0 else ""
        print(
            f"{m.id_medicamento:<4} | {m.nombre_comercial:<28} | "
            f"{formatear_pesos(m.precio):>10} | {m.stock:>6}{aviso}"
        )


def elegir_medicamento(servicio: FarmaciaService) -> Medicamento | None:
    """Muestra el inventario, pide un ID y devuelve el medicamento o None (ya
    avisó)."""
    medicamentos = servicio.listar_medicamentos()
    if not medicamentos:
        print("\nNo hay medicamentos registrados.")
        return None
    mostrar_tabla_medicamentos(medicamentos)
    id_medicamento = pedir_entero("\n" + PEDIR_ID_MEDICAMENTO)
    medicamento = servicio.buscar_medicamento_por_id(id_medicamento)
    if medicamento is None:
        print(f"\n[!] No existe un medicamento con ID {id_medicamento}.")
    return medicamento


# ----------------------------------------------------------------------
# SUBFLUJOS (uno por opción del menú)
# ----------------------------------------------------------------------
def subflujo_listar(servicio: FarmaciaService) -> None:
    """Opción 1: muestra el inventario."""
    mostrar_titulo(SECCION, "Inventario")
    medicamentos = servicio.listar_medicamentos()
    if not medicamentos:
        print("\nNo hay medicamentos registrados.")
    else:
        mostrar_tabla_medicamentos(medicamentos)
    pausar()


def pedir_nombre_medicamento(servicio: FarmaciaService) -> str | None:
    """Pide el nombre y lo revisa al tiro (con avisos de parecidos y
    unidades); devuelve el nombre limpio, o None si se cancela."""
    while True:
        nombre = pedir_texto(
            "\nNombre comercial, sin tildes (ej: AMOXICILINA 500MG)"
            "\n(Enter vacío = cancelar): "
        )
        if nombre == "":
            return None
        try:
            limpio = servicio.revisar_nombre_medicamento(nombre)
        except VetCareError as error:
            # Ej: tilde, símbolo no permitido o ya existe -> se pide de nuevo
            print(f"[!] {error}")
            continue

        # Avisos que NO bloquean: el usuario decide
        parecidos = servicio.buscar_medicamentos_parecidos(limpio)
        if parecidos:
            nombres = ", ".join(m.nombre_comercial for m in parecidos)
            print(f"[!] Ya hay medicamentos con nombre parecido: {nombres}")
            if not pedir_confirmacion(f"¿Registrar igual '{limpio}'?"):
                continue
        raras = servicio.unidades_desconocidas(limpio)
        if raras:
            print(
                f"[!] Unidad no reconocida en: {', '.join(raras)} "
                "(las conocidas son MG, MCG, G, KG, ML, L, UI y %)."
            )
            if not pedir_confirmacion(f"¿Registrar igual '{limpio}'?"):
                continue
        return limpio


def subflujo_registrar(servicio: FarmaciaService) -> None:
    """Opción 2: nombre (revisado al tiro), precio y stock inicial."""
    mostrar_titulo(SECCION, "Registrar medicamento")
    nombre = pedir_nombre_medicamento(servicio)
    if nombre is None:
        print("\nNo se registró nada.")
        pausar()
        return
    print(f"Nombre: {nombre}")
    precio = pedir_entero("Precio unitario en pesos (ej: 5000): ")
    stock = pedir_entero("Stock inicial (puede ser 0): ")

    try:
        medicamento = servicio.registrar_medicamento(nombre, precio, stock)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        registrado = REGISTRADO_CON_ID.format(
            elemento="Medicamento",
            nombre=medicamento.nombre_comercial,
            id=medicamento.id_medicamento,
        )
        print(
            f"{registrado} "
            f"({formatear_pesos(medicamento.precio)}, stock {medicamento.stock})."
        )
    pausar()


def subflujo_actualizar_precio(servicio: FarmaciaService) -> None:
    """Opción 3: cambia el precio de un medicamento."""
    mostrar_titulo(SECCION, "Actualizar precio")
    medicamento = elegir_medicamento(servicio)
    if medicamento is None:
        pausar()
        return

    print(f"\n{medicamento.nombre_comercial}")
    print(f"Precio actual: {formatear_pesos(medicamento.precio)}")
    print("(Las consultas ya cobradas mantienen el precio de ese momento.)")
    nuevo_precio = pedir_entero("Nuevo precio: ")

    try:
        # Se muestra lo que DEVUELVE el servicio (lo guardado)
        actualizado = servicio.actualizar_precio_medicamento(
            medicamento.id_medicamento, nuevo_precio
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Nuevo precio: {formatear_pesos(actualizado.precio)}.")
    pausar()


def subflujo_reponer_stock(servicio: FarmaciaService) -> None:
    """Opción 4: suma unidades que llegaron."""
    mostrar_titulo(SECCION, "Reponer stock")
    medicamento = elegir_medicamento(servicio)
    if medicamento is None:
        pausar()
        return

    print(f"\n{medicamento.nombre_comercial}")
    print(f"Stock actual: {medicamento.stock}")
    cantidad = pedir_entero("Cantidad que llegó: ")

    try:
        # Trae el stock REAL de la BD (con lo que haya repuesto otra ventana)
        actualizado = servicio.reponer_stock_medicamento(
            medicamento.id_medicamento, cantidad
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Stock actualizado: {actualizado.stock} unidades.")
    pausar()


def subflujo_corregir_nombre(servicio: FarmaciaService) -> None:
    """Opción 6: corrige un nombre mal escrito (si no está en recetas)."""
    mostrar_titulo(SECCION, "Corregir nombre")
    medicamento = elegir_medicamento(servicio)
    if medicamento is None:
        pausar()
        return
    id_medicamento = medicamento.id_medicamento

    print(f"\nNombre actual: {medicamento.nombre_comercial}")
    print("Solo se puede corregir si no está en ninguna receta.")
    nuevo = pedir_texto("Nombre corregido", medicamento.nombre_comercial)
    try:
        corregido = servicio.corregir_nombre_medicamento(id_medicamento, nuevo)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Nombre corregido: {corregido.nombre_comercial}.")
    pausar()


def subflujo_eliminar(servicio: FarmaciaService) -> None:
    """Opción 5: elimina (pide confirmación s/n)."""
    mostrar_titulo(SECCION, "Eliminar medicamento")
    medicamento = elegir_medicamento(servicio)
    if medicamento is None:
        pausar()
        return
    id_medicamento = medicamento.id_medicamento

    print(f"\n{medicamento.nombre_comercial} (stock {medicamento.stock})")
    print("Solo se puede eliminar si no está en ninguna receta.")
    if not pedir_confirmacion(CONFIRMAR_ELIMINAR):
        print("\n" + NO_SE_ELIMINO)
        pausar()
        return

    try:
        borrado = servicio.eliminar_medicamento(id_medicamento)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(
            ELIMINADO.format(elemento="Medicamento", nombre=borrado.nombre_comercial)
        )
    pausar()


def subflujo_ver_detalle(
    servicio: FarmaciaService, servicio_dolar: DolarService
) -> None:
    """Opción 7: detalle del producto; el USD se calcula al vuelo."""
    mostrar_titulo("CATÁLOGO DE FARMACIA", "Detalle de producto")
    # El servicio lo lee de SQLite y lo entrega como objeto (hidratado)
    medicamento = elegir_medicamento(servicio)
    if medicamento is None:
        pausar()
        return

    mostrar_separador("=")
    print(f" ID Medicamento : #{medicamento.id_medicamento}")
    print(f" Nombre         : {medicamento.nombre_comercial}")
    print(f" Stock en Bodega: {medicamento.stock} unidades")
    mostrar_separador()
    print(
        f" PRECIO LOCAL   : {formatear_pesos(medicamento.precio)} CLP "
        "(Persistido en SQLite)"
    )
    try:
        dolar = servicio_dolar.obtener_dolar()
        # Método del modelo: calcula en memoria, no toca la BD
        usd = medicamento.calcular_arancel_usd(dolar.divisa)
    except VetCareError as error:
        print(f" ARANCEL EN USD : no disponible ({error})")
    else:
        print(
            f" ARANCEL EN USD : US$ {formatear_decimal(usd)} "
            "(Calculado al vuelo en memoria RAM)"
        )
        mostrar_separador()
        valor = formatear_decimal(dolar.divisa.valor)
        print(f" [INFO]: Tipo de cambio aplicado: 1 USD = ${valor} CLP.")
        print("         Valor en USD no persistido en BD.")
        mostrar_aviso_respaldo(dolar)
    mostrar_separador("=")
    pausar()


# ----------------------------------------------------------------------
# BUCLE DEL MENÚ
# ----------------------------------------------------------------------
def ejecutar_submenu_farmacia(
    servicio: FarmaciaService, servicio_dolar: DolarService
) -> None:
    """Bucle del menú de farmacia hasta elegir 0."""
    while True:
        mostrar_menu_farmacia()
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 7)

        if opcion == 1:
            subflujo_listar(servicio)
        elif opcion == 2:
            subflujo_registrar(servicio)
        elif opcion == 3:
            subflujo_actualizar_precio(servicio)
        elif opcion == 4:
            subflujo_reponer_stock(servicio)
        elif opcion == 5:
            subflujo_eliminar(servicio)
        elif opcion == 6:
            subflujo_corregir_nombre(servicio)
        elif opcion == 7:
            subflujo_ver_detalle(servicio, servicio_dolar)
        else:
            return
