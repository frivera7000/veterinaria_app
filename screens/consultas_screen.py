"""
Pantalla de CONSULTAS. Flujo de una atención:
  Agendar -> Iniciar atención (diagnóstico) -> Receta -> Completar (cobra)
                                          +-> Cancelar
"""

from datetime import date

from exceptions import ServicioExternoError, VetCareError
from models import Consulta, EstadoConsulta, Mascota, Propietario, RecetaMedica
from services import ClinicaService, DolarService
from screens.dolar_screen import mostrar_total_en_dolares
from screens.farmacia_screen import mostrar_tabla_medicamentos
from screens.veterinarios_screen import nombres_especialidades
from utils import (
    formatear_fecha,
    formatear_pesos,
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
    PEDIR_ID_MASCOTA,
    PEDIR_ID_MEDICAMENTO,
    PEDIR_ID_VETERINARIO,
    SELECCIONE_OPCION,
    VOLVER_MENU_PRINCIPAL,
)

SECCION = "CONSULTAS"


def mostrar_menu_consultas() -> None:
    """Muestra las opciones de la sección."""
    mostrar_titulo(SECCION)
    print("1. Listar consultas")
    print("2. Agendar consulta")
    print("3. Ver detalle de una consulta")
    print("4. Iniciar atención (registrar diagnóstico)")
    print("5. Receta (agregar o quitar medicamentos)")
    print("6. Completar consulta (cobrar)")
    print("7. Cancelar consulta")
    print(VOLVER_MENU_PRINCIPAL)
    mostrar_separador()


# ----------------------------------------------------------------------
# AYUDANTES DE ESTA PANTALLA (solo muestran o eligen datos)
# ----------------------------------------------------------------------
def duenos_y_mascotas_por_consulta(
    servicio: ClinicaService,
) -> dict[int, tuple[Propietario, Mascota]]:
    """{N° de consulta: (dueño, mascota)}, recorriendo desde el propietario
    (las relaciones van en un solo sentido)."""
    resultado: dict[int, tuple[Propietario, Mascota]] = {}
    for p in servicio.listar_propietarios():
        for m in p.mascotas:
            for c in m.consultas:
                if c.id_consulta is not None:
                    resultado[c.id_consulta] = (p, m)
    return resultado


def mostrar_tabla_consultas(
    servicio: ClinicaService, consultas: list[Consulta]
) -> None:
    """Tabla de consultas con mascota, veterinario y estado."""
    fichas = duenos_y_mascotas_por_consulta(servicio)
    print(
        f"\n{'N°':<4} | {'FECHA':<10} | {'MASCOTA':<12} | "
        f"{'VETERINARIO':<18} | {'ESTADO':<11}"
    )
    print("-" * 68)
    for c in consultas:
        ficha = fichas.get(c.id_consulta) if c.id_consulta else None
        nombre_mascota = ficha[1].nombre if ficha else "?"
        print(
            f"{c.id_consulta:<4} | {formatear_fecha(c.fecha_consulta):<10} | "
            f"{nombre_mascota:<12} | {c.veterinario.nombre_completo:<18} | "
            f"{c.estado.value:<11}"
        )


def elegir_consulta(
    servicio: ClinicaService, *estados: EstadoConsulta
) -> Consulta | None:
    """Muestra las consultas de esos estados, pide un N° y devuelve la
    consulta o None (ya avisó). El filtro es visual: el servicio igual revisa."""
    consultas = servicio.listar_consultas()
    if estados:
        consultas = [c for c in consultas if c.estado in estados]
    if not consultas:
        print("\nNo hay consultas para esta opción.")
        return None
    mostrar_tabla_consultas(servicio, consultas)
    id_consulta = pedir_entero("\nN° de consulta: ")
    consulta = servicio.buscar_consulta_por_id(id_consulta)
    if consulta is None:
        print(f"\n[!] No existe la consulta N° {id_consulta}.")
    return consulta


def mostrar_recetas(consulta: Consulta) -> None:
    """Muestra la receta: cada línea es un RecetaMedica y su N° es su ID."""
    lineas = consulta.detalle.recetas if consulta.detalle else []
    print(f"\nReceta ({len(lineas)} medicamento(s)):")
    if not lineas:
        print("   (sin medicamentos)")
    for r in lineas:
        # Cobrada: precio congelado; antes: el actual
        cobrado = " (cobrado)" if r.fue_despachada else ""
        print(
            f"   [N° {r.id_receta_medica}] {r.medicamento.nombre_comercial} x "
            f"{r.cantidad} = {formatear_pesos(r.calcular_subtotal())}{cobrado}"
        )
        print(f"          Indicación: {r.instrucciones}")


def mostrar_desglose(servicio: ClinicaService, consulta: Consulta) -> None:
    """Como una boleta: atención + medicamentos = total."""
    total = servicio.calcular_costo_consulta(consulta.id_consulta or 0)
    # Antes de completar, el total es un presupuesto
    completada = consulta.estado == EstadoConsulta.COMPLETADA
    etiqueta = "TOTAL COBRADO" if completada else "TOTAL (presupuesto)"
    print(f"\nAtención (valor base) : {formatear_pesos(consulta.valor_base)}")
    print(
        f"Medicamentos          : "
        f"{formatear_pesos(consulta.calcular_costo_medicamentos())}"
    )
    print(f"{etiqueta:<22}: {formatear_pesos(total)}")


def mostrar_ficha_consulta(servicio: ClinicaService, consulta: Consulta) -> None:
    """Ficha completa: dueño, mascota, diagnóstico, receta y total."""
    ficha = duenos_y_mascotas_por_consulta(servicio).get(consulta.id_consulta or 0)
    print(f"\nConsulta N° {consulta.id_consulta} - {consulta.estado.value}")
    print(f"Fecha        : {formatear_fecha(consulta.fecha_consulta)}")
    if ficha:
        dueno, mascota = ficha  # desempaqueta la tupla (dueño, mascota)
        print(f"Propietario  : {dueno.nombre_completo} (RUT {dueno.rut})")
        print(f"Teléfono     : {dueno.telefono}")
        print(f"Mascota      : {mascota.nombre} ({mascota.especie.nombre_especie})")
    print(f"Veterinario  : {consulta.veterinario.nombre_completo}")
    print(f"Motivo       : {consulta.motivo}")
    if consulta.detalle:
        print(f"Diagnóstico  : {consulta.detalle.diagnostico}")
        print(f"Tratamiento  : {consulta.detalle.tratamiento}")
        mostrar_recetas(consulta)
    mostrar_desglose(servicio, consulta)


def buscar_receta(consulta: Consulta, id_receta: int) -> RecetaMedica | None:
    """La línea de receta con ese N° (solo para MOSTRAR sus valores)."""
    if consulta.detalle:
        for r in consulta.detalle.recetas:
            if r.id_receta_medica == id_receta:
                return r
    return None


# ----------------------------------------------------------------------
# SUBFLUJOS DEL MENÚ DE CONSULTAS
# ----------------------------------------------------------------------
def subflujo_listar(servicio: ClinicaService) -> None:
    """Opción 1: tabla de todas las consultas."""
    mostrar_titulo(SECCION, "Listado de consultas")
    consultas = servicio.listar_consultas()
    if not consultas:
        print("\nNo hay consultas registradas.")
    else:
        mostrar_tabla_consultas(servicio, consultas)
    pausar()


def subflujo_agendar(servicio: ClinicaService) -> None:
    """Opción 2: mascota, veterinario que la atiende, fecha, motivo y valor."""
    mostrar_titulo(SECCION, "Agendar consulta")

    # 1. Mascota
    mascotas = servicio.listar_mascotas()
    if not mascotas:
        print("\nPrimero debe registrar una mascota.")
        pausar()
        return
    print("\nMascotas:")
    for m in mascotas:
        print(f"   [ID {m.id_mascota}] {m.nombre} ({m.especie.nombre_especie})")
    mascota = servicio.buscar_mascota_por_id(pedir_entero(PEDIR_ID_MASCOTA))
    if mascota is None:
        print("\n[!] No existe esa mascota.")
        pausar()
        return

    # 2. Solo los vets que atienden esa especie (ayuda visual)
    especie = mascota.especie
    aptos = [
        v for v in servicio.listar_veterinarios() if v.puede_atender_especie(especie)
    ]
    if not aptos:
        print(f"\n[!] Ningún veterinario atiende la especie {especie.nombre_especie}.")
        print("    Asígnela primero en el menú Veterinarios.")
        pausar()
        return
    print(f"\nVeterinarios que atienden {especie.nombre_especie}:")
    for v in aptos:
        print(
            f"   [ID {v.id_veterinario}] {v.nombre_completo} "
            f"({nombres_especialidades(v)})"
        )
    id_veterinario = pedir_entero(PEDIR_ID_VETERINARIO)

    # 3. Datos de la consulta (si es feriado se pregunta apenas se escribe)
    fecha = pedir_fecha("Fecha de la consulta (DD-MM-AAAA): ")
    confirmar_feriado = preguntar_si_es_feriado(servicio, fecha)
    if confirmar_feriado is None:
        print("\nNo se agendó la consulta.")
        pausar()
        return
    motivo = pedir_texto("Motivo: ")
    valor_base = pedir_entero("Valor base de la consulta en pesos (ej: 20000): ")

    try:
        consulta = servicio.agendar_consulta(
            mascota.id_mascota,
            id_veterinario,
            fecha,
            motivo,
            valor_base,
            confirmar_feriado=confirmar_feriado,
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(
            f"\n[OK] Consulta N° {consulta.id_consulta} agendada para "
            f"{mascota.nombre} el {formatear_fecha(consulta.fecha_consulta)}."
        )
    pausar()


def preguntar_si_es_feriado(
    servicio: ClinicaService, fecha: date
) -> bool | None:
    """Si la fecha es feriado, pregunta si se agenda igual (API 3).
    Devuelve True = sí (confirmado), False = no es feriado o no se pudo
    revisar, None = el usuario dijo que no."""
    try:
        feriado = servicio.consultar_feriado(fecha)
    except ServicioExternoError:
        # Decidido con Fer: sin internet se agenda igual, avisando
        print("\n[!] No se pudo verificar si la fecha es feriado (sin conexión).")
        print("    La consulta se puede agendar igual.")
        return False
    if feriado is None:
        return False
    tipo = "feriado irrenunciable" if feriado.irrenunciable else "feriado"
    print(f"\n[!] El {formatear_fecha(fecha)} es {tipo}: {feriado.nombre}.")
    if pedir_confirmacion("¿Hay quien atienda ese día? ¿Agendar igual?"):
        return True
    return None


def subflujo_ver_detalle(
    servicio: ClinicaService, servicio_dolar: DolarService
) -> None:
    """Opción 3: ficha de la consulta + total en dólares."""
    mostrar_titulo(SECCION, "Detalle de consulta")
    consulta = elegir_consulta(servicio)
    if consulta is not None:
        mostrar_ficha_consulta(servicio, consulta)
        # Dólares solo aquí (no en el submenú de receta, que se redibuja en
        # cada cambio y pediría el dólar de más)
        total = servicio.calcular_costo_consulta(consulta.id_consulta or 0)
        mostrar_total_en_dolares(servicio_dolar, total)
    pausar()


def subflujo_iniciar_atencion(servicio: ClinicaService) -> None:
    """Opción 4: registra el diagnóstico y pasa a EN_ATENCION."""
    mostrar_titulo(SECCION, "Iniciar atención")
    consulta = elegir_consulta(servicio, EstadoConsulta.AGENDADA)
    if consulta is None:
        pausar()
        return

    diagnostico = pedir_texto("Diagnóstico: ")
    tratamiento = pedir_texto("Tratamiento: ")
    try:
        servicio.agregar_detalle_consulta(
            consulta.id_consulta, diagnostico, tratamiento
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Consulta N° {consulta.id_consulta} ahora está EN_ATENCION.")
        print("    Ya puede agregar medicamentos a la receta (opción 5).")
    pausar()


def subflujo_completar(servicio: ClinicaService) -> None:
    """Opción 6: muestra la ficha y, confirmando, cobra y descuenta stock."""
    mostrar_titulo(SECCION, "Completar consulta")
    consulta = elegir_consulta(servicio, EstadoConsulta.EN_ATENCION)
    if consulta is None:
        pausar()
        return

    mostrar_ficha_consulta(servicio, consulta)
    print("\nAl completar se descuenta el stock y se cobra. No se puede deshacer.")
    if not pedir_confirmacion("¿Completar la consulta?"):
        print("\nOperación cancelada. La consulta sigue EN_ATENCION.")
        pausar()
        return

    try:
        servicio.finalizar_consulta(consulta.id_consulta)
    except VetCareError as error:
        # Ej: falta stock (el mensaje dice de qué y cuánto)
        mostrar_error_negocio(error)
        print("    Puede reponer stock en Farmacia o corregir la receta.")
    else:
        total = servicio.calcular_costo_consulta(consulta.id_consulta)
        print(f"\n[OK] Consulta completada. Total cobrado: {formatear_pesos(total)}.")
    pausar()


def subflujo_cancelar(servicio: ClinicaService) -> None:
    """Opción 7: cancela una consulta AGENDADA o EN_ATENCION."""
    mostrar_titulo(SECCION, "Cancelar consulta")
    consulta = elegir_consulta(
        servicio, EstadoConsulta.AGENDADA, EstadoConsulta.EN_ATENCION
    )
    if consulta is None:
        pausar()
        return

    if not pedir_confirmacion(f"¿Cancelar la consulta N° {consulta.id_consulta}?"):
        print("\nNo se canceló.")
        pausar()
        return

    try:
        servicio.cancelar_consulta(consulta.id_consulta)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Consulta N° {consulta.id_consulta} cancelada (no se cobra).")
    pausar()


# ----------------------------------------------------------------------
# SUBMENÚ DE LA RECETA (de UNA consulta EN_ATENCION)
# ----------------------------------------------------------------------
def receta_agregar(servicio: ClinicaService, consulta: Consulta) -> None:
    """Agrega un medicamento a la receta (avisa si hoy falta stock)."""
    medicamentos = servicio.listar_medicamentos()
    if not medicamentos:
        print("\nNo hay medicamentos registrados (menú Farmacia).")
        return
    mostrar_tabla_medicamentos(medicamentos)  # reutilizado de farmacia (DRY)
    id_medicamento = pedir_entero("\n" + PEDIR_ID_MEDICAMENTO)
    cantidad = pedir_entero("Cantidad: ")
    instrucciones = pedir_texto("Indicaciones (ej: 1 cada 12 horas por 7 días): ")

    try:
        receta = servicio.agregar_receta_a_consulta(
            consulta.id_consulta, id_medicamento, cantidad, instrucciones
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
        return
    print(
        f"\n[OK] {receta.medicamento.nombre_comercial} agregado a la receta "
        f"(línea N° {receta.id_receta_medica})."
    )
    # Solo un aviso: el stock se revisa al completar
    stock = receta.medicamento.stock
    if not receta.medicamento.hay_stock_suficiente(receta.cantidad):
        print(f"[!] Aviso: hoy hay {stock} en stock. Reponga antes de completar.")


def receta_modificar(servicio: ClinicaService, consulta: Consulta) -> None:
    """Cambia cantidad o indicación de una línea (Enter = mantener)."""
    id_receta = pedir_entero("\nN° de la línea a modificar: ")
    receta = buscar_receta(consulta, id_receta)
    if receta is None:
        print(f"\n[!] La línea N° {id_receta} no está en esta receta.")
        return

    cantidad = pedir_entero("Cantidad", valor_actual=receta.cantidad)
    instrucciones = pedir_texto("Indicaciones", valor_actual=receta.instrucciones)
    try:
        servicio.modificar_receta_de_consulta(
            consulta.id_consulta, id_receta, cantidad, instrucciones
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Línea N° {id_receta} modificada.")


def receta_anular(servicio: ClinicaService, consulta: Consulta) -> None:
    """Quita una línea de la receta (pide confirmación)."""
    id_receta = pedir_entero("\nN° de la línea a quitar: ")
    receta = buscar_receta(consulta, id_receta)
    if receta is None:
        print(f"\n[!] La línea N° {id_receta} no está en esta receta.")
        return
    nombre = receta.medicamento.nombre_comercial
    if not pedir_confirmacion(f"¿Quitar {nombre} de la receta?"):
        return
    try:
        servicio.anular_receta_de_consulta(consulta.id_consulta, id_receta)
    except VetCareError as error:
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] {nombre} quitado de la receta.")


def subflujo_recetas(servicio: ClinicaService) -> None:
    """Opción 5: submenú para agregar, modificar o quitar medicamentos."""
    mostrar_titulo(SECCION, "Receta de una consulta")
    consulta = elegir_consulta(servicio, EstadoConsulta.EN_ATENCION)
    if consulta is None:
        pausar()
        return
    # Se le pregunta al modelo (la regla no se repite aquí)
    if not consulta.puede_modificar_recetas():
        print(
            f"\n[!] La consulta N° {consulta.id_consulta} está "
            f"{consulta.estado.value}: la receta solo se cambia EN_ATENCION."
        )
        pausar()
        return

    id_consulta = consulta.id_consulta
    while True:
        # Se relee en cada vuelta: muestra el último cambio (y el de otra ventana)
        leida = servicio.buscar_consulta_por_id(id_consulta or 0)
        if leida is None or not leida.puede_modificar_recetas():
            print("\n[!] La consulta ya no está EN_ATENCION (cambió en otra ventana).")
            pausar()
            return
        consulta = leida
        mostrar_titulo(SECCION, f"Receta de la consulta N° {consulta.id_consulta}")
        mostrar_recetas(consulta)
        mostrar_desglose(servicio, consulta)
        mostrar_separador()
        print("1. Agregar medicamento a la receta")
        print("2. Modificar un medicamento (cantidad o indicación)")
        print("3. Quitar un medicamento")
        print("0. Volver")
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 3)

        if opcion == 0:
            return
        if opcion == 1:
            receta_agregar(servicio, consulta)
        elif opcion == 2:
            receta_modificar(servicio, consulta)
        else:
            receta_anular(servicio, consulta)
        pausar()


# ----------------------------------------------------------------------
# BUCLE DEL MENÚ
# ----------------------------------------------------------------------
def ejecutar_submenu_consultas(
    servicio: ClinicaService, servicio_dolar: DolarService
) -> None:
    """Bucle del menú de consultas hasta elegir 0."""
    while True:
        mostrar_menu_consultas()
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 7)

        if opcion == 1:
            subflujo_listar(servicio)
        elif opcion == 2:
            subflujo_agendar(servicio)
        elif opcion == 3:
            subflujo_ver_detalle(servicio, servicio_dolar)
        elif opcion == 4:
            subflujo_iniciar_atencion(servicio)
        elif opcion == 5:
            subflujo_recetas(servicio)
        elif opcion == 6:
            subflujo_completar(servicio)
        elif opcion == 7:
            subflujo_cancelar(servicio)
        else:
            return
