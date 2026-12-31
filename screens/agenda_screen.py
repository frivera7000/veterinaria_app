"""
Pantalla de AGENDA (mesón): reservar una hora, asignar veterinario, ver un día,
recibir al paciente y cambiar o cancelar. Solo muestra y pregunta: las reglas las aplica CitaService, el mismo que
usará la web.
"""

from datetime import date, time

from exceptions import DatosInvalidosError, OperacionInvalidaError, VetCareError
from models import Cita, Especie, Mascota, MotivoCita, Propietario
from services import CatalogoService, CitaService, HoraAgenda, ServiciosClinica
from screens.feriado_screen import DIAS_SEMANA, preguntar_si_es_feriado
from screens.mascotas_screen import registrar_mascota, texto_especie
from screens.propietarios_screen import registrar_propietario
from utils import (
    formatear_fecha,
    formatear_rut,
    formatear_telefono,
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
    PEDIR_TELEFONO,
    PEDIR_VALOR_BASE,
    SELECCIONE_OPCION,
    VOLVER_MENU_PRINCIPAL,
)

SECCION = "AGENDA"
HORAS_POR_FILA = 3


def mostrar_menu_agenda() -> None:
    """Muestra las opciones de la sección."""
    mostrar_titulo(SECCION)
    print("1. Reservar una hora")
    print("2. Asignar veterinario a una hora reservada")
    print("3. Ver la agenda de un día")
    print("4. Recibir a un paciente (llegó a su hora)")
    print("5. Cambiar el día o la hora")
    print("6. Cambiar el veterinario")
    print("7. Cancelar una hora")
    print(VOLVER_MENU_PRINCIPAL)
    mostrar_separador()


# ----------------------------------------------------------------------
# AVISO DEL MENÚ PRINCIPAL
# ----------------------------------------------------------------------
def mostrar_aviso_por_asignar(servicio: CitaService) -> None:
    """'[!] 3 horas por asignar'. Se cuenta en cada vuelta del menú; sin
    pendientes no muestra nada."""
    try:
        cantidad = servicio.contar_por_asignar()
    except VetCareError:
        print(" [!] No se pudo revisar si hay horas por asignar.")
        return
    if cantidad:
        horas = "hora" if cantidad == 1 else "horas"
        print(f" [!] {cantidad} {horas} por asignar (opción 10, Agenda)")


# ----------------------------------------------------------------------
# AYUDANTES (muestran o eligen datos)
# ----------------------------------------------------------------------
def texto_cuando_es(cita: Cita) -> str:
    """'martes 05-01-2027 a las 10:00'."""
    dia = DIAS_SEMANA[cita.fecha.weekday()]
    return f"{dia} {formatear_fecha(cita.fecha)} a las {cita.hora:%H:%M}"


def mostrar_cita(cita: Cita) -> None:
    """Una cita en la lista de pendientes."""
    print(f"\n[N° {cita.id_cita}] {texto_cuando_es(cita)}")
    print(f"   {cita.especie.nombre_especie} - {cita.describir_motivo()}")
    print(
        f"   RUT {formatear_rut(cita.rut)} - "
        f"Teléfono {formatear_telefono(cita.telefono)}"
    )


def pedir_especie(catalogo: CatalogoService) -> Especie | None:
    """Qué animal es, de la lista (None = no está)."""
    especies = catalogo.listar_especies()
    print("\n¿Qué animal es?")
    for numero, especie in enumerate(especies, start=1):
        print(f"   {numero:>2}. {especie.nombre_especie}")
    print("    0. No está en la lista")
    numero = pedir_opcion("Número de animal: ", 0, len(especies))
    return especies[numero - 1] if numero else None


def pedir_cita_activa(servicio: CitaService) -> Cita | None:
    """La hora pendiente de un RUT (None = no hay, ya avisó)."""
    rut = pedir_texto("RUT de quien reservó: ")
    try:
        cita = servicio.buscar_cita_activa(rut)
    except DatosInvalidosError as error:
        mostrar_error_negocio(error)
        return None
    if cita is None:
        print("\n[!] Ese RUT no tiene una hora reservada.")
    return cita


def pedir_motivo() -> tuple[MotivoCita, str]:
    """Motivo de la lista y comentario (solo OTRO lo exige: lo revisa Cita)."""
    motivos = list(MotivoCita)
    print("\nMotivo:")
    for numero, motivo in enumerate(motivos, start=1):
        print(f"   {numero}. {motivo.texto}")
    motivo = motivos[pedir_opcion("Número de motivo: ", 1, len(motivos)) - 1]
    if motivo == MotivoCita.OTRO:
        return motivo, pedir_texto("¿Cuál es el motivo?: ")
    return motivo, pedir_texto("Comentario (Enter = sin comentario): ")


def pedir_hora(horas: list[HoraAgenda]) -> time | None:
    """Muestra TODAS las horas; solo las disponibles tienen número (las otras
    son el "gris" de la web). None = elegir otra fecha."""
    libres: list[time] = []
    celdas = []
    for bloque in horas:
        if bloque.disponible:
            libres.append(bloque.hora)
            celdas.append(f"{len(libres):>3}. {bloque.hora:%H:%M}")
        else:
            celdas.append(f"  -  {bloque.hora:%H:%M} (no disponible)")
    for inicio in range(0, len(celdas), HORAS_POR_FILA):
        fila = celdas[inicio : inicio + HORAS_POR_FILA]
        print("".join(f"{celda:<26}" for celda in fila).rstrip())
    if not libres:
        print("\n[!] No quedan horas ese día para ese animal.")
        return None
    print("  0. Elegir otra fecha")
    numero = pedir_opcion("Número de hora: ", 0, len(libres))
    return libres[numero - 1] if numero else None


def pedir_fecha_y_hora(
    servicios: ServiciosClinica, especie: Especie
) -> tuple[date, time, bool] | None:
    """Repite hasta elegir una hora libre: (fecha, hora, feriado confirmado).
    None = el usuario no quiso probar otra fecha."""
    limite = formatear_fecha(servicios.citas.ultima_fecha())
    while True:
        fecha = pedir_fecha(f"\nFecha (DD-MM-AAAA, hasta el {limite}): ")
        try:
            horas = servicios.citas.horas_del_dia(fecha, especie.id_especie)
        except OperacionInvalidaError as error:  # domingo, pasada o muy lejos
            print(f"\n[!] {error}")
        else:
            confirmado = preguntar_si_es_feriado(servicios.citas, fecha)
            if confirmado is not None:
                dia = DIAS_SEMANA[fecha.weekday()]
                print(
                    f"\n{dia.capitalize()} {formatear_fecha(fecha)} - "
                    f"{especie.nombre_especie}"
                )
                hora = pedir_hora(horas)
                if hora is not None:
                    return fecha, hora, confirmado
        if not pedir_confirmacion("¿Probar con otra fecha?"):
            return None


# ----------------------------------------------------------------------
# OPCIÓN 1: RESERVAR
# ----------------------------------------------------------------------
def subflujo_reservar(servicios: ServiciosClinica) -> None:
    """RUT, teléfono, animal, motivo, fecha y hora. No pide datos de la
    mascota: eso se ve cuando llega."""
    mostrar_titulo(SECCION, "Reservar una hora")
    rut = pedir_texto("RUT de quien reserva (ej: 12.345.678-5): ")
    try:
        activa = servicios.citas.buscar_cita_activa(rut)
    except DatosInvalidosError as error:
        mostrar_error_negocio(error)
        pausar()
        return
    dueno = servicios.propietarios.buscar_propietario_por_rut(rut)
    quien = dueno.nombre_completo if dueno else "Este RUT"
    if activa is not None:
        # Con fecha y hora porque es el mesón; la web no debe mostrarlas
        print(f"\n[!] {quien} ya tiene una cita activa: {texto_cuando_es(activa)}.")
        pausar()
        return

    # Si ya es cliente, Enter usa el teléfono de su ficha
    if dueno:
        print(f"\nCliente registrado: {quien}")
        telefono = pedir_texto("Teléfono", valor_actual=dueno.telefono)
    else:
        telefono = pedir_texto(PEDIR_TELEFONO)
    especie = pedir_especie(servicios.catalogo)
    if especie is None:
        print("\n[!] La clínica no atiende ese animal. No se reservó nada.")
        pausar()
        return
    # Se avisa aquí: con otra fecha tampoco habría quien lo atienda
    if not servicios.veterinarios.listar_veterinarios_que_atienden(especie.id_especie):
        print(f"\n[!] Ningún veterinario atiende {especie.nombre_especie}.")
        print("    Asigne esa especie en el menú Veterinarios.")
        pausar()
        return
    motivo, comentario = pedir_motivo()
    eleccion = pedir_fecha_y_hora(servicios, especie)
    if eleccion is None:
        print("\nNo se reservó nada.")
        pausar()
        return
    fecha, hora, confirmar_feriado = eleccion

    try:
        cita = servicios.citas.reservar(
            rut,
            telefono,
            especie.id_especie,
            motivo,
            comentario,
            fecha,
            hora,
            confirmar_feriado=confirmar_feriado,
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
        pausar()
        return
    print(f"\n[OK] Hora N° {cita.id_cita} reservada: {texto_cuando_es(cita)}.")
    if pedir_confirmacion("¿Asignar el veterinario ahora?"):
        elegir_veterinario(servicios.citas, cita)
    else:
        print("\nQueda por asignar (opción 2).")
    pausar()


# ----------------------------------------------------------------------
# OPCIÓN 2: ASIGNAR VETERINARIO
# ----------------------------------------------------------------------
def subflujo_asignar(servicio: CitaService) -> None:
    """Lista las horas sin veterinario y le asigna uno a la elegida."""
    mostrar_titulo(SECCION, "Horas por asignar")
    pendientes = {c.id_cita: c for c in servicio.listar_por_asignar()}
    if not pendientes:
        print("\n[OK] No hay horas por asignar.")
        pausar()
        return
    for cita in pendientes.values():
        mostrar_cita(cita)
    numero = pedir_entero("\nN° de la hora a asignar (0 = volver): ")
    if numero in pendientes:
        elegir_veterinario(servicio, pendientes[numero])
    elif numero != 0:
        print(f"\n[!] La hora N° {numero} no está en la lista.")
    pausar()


def elegir_veterinario(servicio: CitaService, cita: Cita) -> Cita | None:
    """Lista de los que atienden ese animal y están libres: un número y listo.
    Devuelve la cita ya asignada (None = quedó sin veterinario)."""
    libres = servicio.listar_veterinarios_libres(cita.id_cita)
    if not libres:
        print(
            f"\n[!] Ningún veterinario que atienda {cita.especie.nombre_especie} "
            "está libre a esa hora."
        )
        print(f"    Llame al {formatear_telefono(cita.telefono)} para cambiar la hora.")
        return None
    print(f"\nVeterinarios libres el {texto_cuando_es(cita)}:")
    for numero, veterinario in enumerate(libres, start=1):
        print(f"   {numero}. {veterinario.nombre_completo}")
    print("   0. Dejar como está")
    numero = pedir_opcion("Número de veterinario: ", 0, len(libres))
    if numero == 0:
        print("\nNo se asignó otro veterinario.")
        return None
    try:
        asignada = servicio.asignar_veterinario(
            cita.id_cita, libres[numero - 1].id_veterinario
        )
    except VetCareError as error:  # ej: otra ventana lo ocupó recién
        mostrar_error_negocio(error)
        return None
    print(
        f"\n[OK] Hora N° {asignada.id_cita} asignada a "
        f"{asignada.veterinario.nombre_completo}."
    )
    return asignada


# ----------------------------------------------------------------------
# OPCIÓN 3: VER UN DÍA
# ----------------------------------------------------------------------
def subflujo_ver_dia(servicio: CitaService) -> None:
    """Tabla con las citas de un día, también las canceladas."""
    mostrar_titulo(SECCION, "Agenda de un día")
    fecha = pedir_fecha("Fecha (DD-MM-AAAA): ")
    citas = servicio.listar_citas_del_dia(fecha)
    print(f"\n{DIAS_SEMANA[fecha.weekday()].capitalize()} {formatear_fecha(fecha)}")
    if not citas:
        print("No hay horas reservadas.")
        pausar()
        return
    print(
        f"\n{'N°':<4} | {'HORA':<5} | {'ANIMAL':<14} | {'RUT':<12} | "
        f"{'VETERINARIO':<18} | {'ESTADO':<11}"
    )
    mostrar_separador()
    for c in citas:
        veterinario = (
            c.veterinario.nombre_completo if c.tiene_veterinario() else "(sin asignar)"
        )
        print(
            f"{c.id_cita:<4} | {c.hora:%H:%M} | {c.especie.nombre_especie[:14]:<14} | "
            f"{formatear_rut(c.rut):<12} | {veterinario[:18]:<18} | {c.estado.value}"
        )
    pausar()


# ----------------------------------------------------------------------
# OPCIÓN 4: RECIBIR AL PACIENTE
# ----------------------------------------------------------------------
def subflujo_recibir(servicios: ServiciosClinica) -> None:
    """RUT -> su hora de hoy -> dueño y mascota (se registran si es la primera
    visita) -> nace la consulta."""
    mostrar_titulo(SECCION, "Recibir a un paciente")
    cita = pedir_cita_activa(servicios.citas)
    if cita is None:
        print("    Si es una urgencia: menú Consultas, 'Atención sin hora'.")
        pausar()
        return
    # El servicio también lo revisa; aquí evita pedir datos de más
    if cita.fecha != date.today():
        print(f"\n[!] Su hora no es hoy: es el {texto_cuando_es(cita)}.")
        pausar()
        return
    mostrar_cita(cita)
    if not recibir_cita(servicios, cita):
        print("\nNo se recibió al paciente. La hora sigue reservada.")
    pausar()


def recibir_cita(servicios: ServiciosClinica, cita: Cita) -> bool:
    """Completa lo que falte y crea la consulta. False = no se recibió."""
    if not cita.tiene_veterinario():
        asignada = elegir_veterinario(servicios.citas, cita)
        if asignada is None:
            return False
        cita = asignada
    dueno = servicios.propietarios.buscar_propietario_por_rut(cita.rut)
    if dueno is None:
        print("\nPrimera visita. Registre a quien reservó:")
        dueno = registrar_propietario(servicios.propietarios, cita.rut, cita.telefono)
        if dueno is None:
            return False
    mascota = elegir_mascota(servicios, dueno, cita)
    if mascota is None:
        return False
    valor_base = pedir_entero("\n" + PEDIR_VALOR_BASE)
    try:
        consulta = servicios.consultas.recibir_cita(
            cita.id_cita, mascota.id_mascota, valor_base
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
        return False
    print(
        f"\n[OK] Consulta N° {consulta.id_consulta}: {mascota.nombre} con "
        f"{consulta.veterinario.nombre_completo}."
    )
    print("    Siga en el menú Consultas, 'Iniciar atención'.")
    return True


def elegir_mascota(
    servicios: ServiciosClinica, dueno: Propietario, cita: Cita
) -> Mascota | None:
    """Las mascotas del dueño que ese veterinario atiende, o registrar otra del
    animal reservado (None = no se eligió)."""
    mascotas = [
        m for m in dueno.mascotas if cita.veterinario.puede_atender_especie(m.especie)
    ]
    print(
        f"\nMascotas de {dueno.nombre_completo} que atiende "
        f"{cita.veterinario.nombre_completo}:"
    )
    for numero, mascota in enumerate(mascotas, start=1):
        print(f"   {numero}. {mascota.nombre} ({texto_especie(mascota)})")
    otra = len(mascotas) + 1
    print(f"   {otra}. Registrar una mascota nueva ({cita.especie.nombre_especie})")
    print("   0. Volver sin recibir")
    numero = pedir_opcion("Número de mascota: ", 0, otra)
    if numero == 0:
        return None
    if numero < otra:
        return mascotas[numero - 1]
    nombre = pedir_texto("\nNombre de la mascota: ")
    return registrar_mascota(
        servicios.mascotas, servicios.catalogo, dueno, nombre, cita.especie.id_especie
    )


# ----------------------------------------------------------------------
# OPCIONES 5, 6 Y 7: CAMBIAR O CANCELAR
# ----------------------------------------------------------------------
def subflujo_cambiar_hora(servicios: ServiciosClinica) -> None:
    """Otro día u hora, con la misma lista de horas que al reservar."""
    mostrar_titulo(SECCION, "Cambiar el día o la hora")
    cita = pedir_cita_activa(servicios.citas)
    if cita is None:
        pausar()
        return
    mostrar_cita(cita)
    eleccion = pedir_fecha_y_hora(servicios, cita.especie)
    if eleccion is None:
        print("\nNo se cambió nada.")
        pausar()
        return
    fecha, hora, confirmar_feriado = eleccion
    try:
        cambiada = servicios.citas.cambiar_hora(
            cita.id_cita, fecha, hora, confirmar_feriado=confirmar_feriado
        )
    except VetCareError as error:
        mostrar_error_negocio(error)
        pausar()
        return
    print(f"\n[OK] Hora N° {cambiada.id_cita} cambiada: {texto_cuando_es(cambiada)}.")
    if cambiada.tiene_veterinario():
        print(f"     Sigue con {cambiada.veterinario.nombre_completo}.")
    else:
        if cita.tiene_veterinario():
            print(f"[!] {cita.veterinario.nombre_completo} está ocupado a esa hora.")
        elegir_veterinario(servicios.citas, cambiada)
    pausar()


def subflujo_cambiar_veterinario(servicio: CitaService) -> None:
    """Misma hora, otro veterinario (ej: el asignado no puede ir)."""
    mostrar_titulo(SECCION, "Cambiar el veterinario")
    cita = pedir_cita_activa(servicio)
    if cita is not None:
        mostrar_cita(cita)
        if cita.tiene_veterinario():
            print(f"   Veterinario: {cita.veterinario.nombre_completo}")
        elegir_veterinario(servicio, cita)
    pausar()


def subflujo_cancelar(servicio: CitaService) -> None:
    """Cancela la hora de un RUT (pide confirmación)."""
    mostrar_titulo(SECCION, "Cancelar una hora")
    cita = pedir_cita_activa(servicio)
    if cita is None:
        pausar()
        return
    mostrar_cita(cita)
    if not pedir_confirmacion("\n¿Cancelar esta hora?"):
        print("\nNo se canceló.")
        pausar()
        return
    try:
        servicio.cancelar(cita.id_cita)
    except VetCareError as error:  # ej: otra ventana la recibió recién
        mostrar_error_negocio(error)
    else:
        print(f"\n[OK] Hora N° {cita.id_cita} cancelada. Quedó libre para otro.")
    pausar()


# ----------------------------------------------------------------------
# BUCLE DEL MENÚ
# ----------------------------------------------------------------------
def ejecutar_submenu_agenda(servicios: ServiciosClinica) -> None:
    """Bucle del menú de la agenda hasta elegir 0. Reservar y recibir
    usan también otros servicios (catálogo, propietarios, mascotas...)."""
    while True:
        mostrar_menu_agenda()
        opcion = pedir_opcion(SELECCIONE_OPCION, 0, 7)
        if opcion == 0:
            return
        if opcion == 1:
            subflujo_reservar(servicios)
        elif opcion == 2:
            subflujo_asignar(servicios.citas)
        elif opcion == 3:
            subflujo_ver_dia(servicios.citas)
        elif opcion == 4:
            subflujo_recibir(servicios)
        elif opcion == 5:
            subflujo_cambiar_hora(servicios)
        elif opcion == 6:
            subflujo_cambiar_veterinario(servicios.citas)
        else:
            subflujo_cancelar(servicios.citas)
