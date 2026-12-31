"""
Pantalla de FERIADOS (API 3, capa de presentación).

- Encabezado del menú principal: [PRÓXIMO FERIADO].
- Opción 3 del menú principal: horas reservadas que caen en feriado, para
  confirmar quién atiende.
- La pregunta "¿agendar igual?" al reservar (la usa agenda_screen).

Solo muestra: las reglas las aplican FeriadoService y CitaService. Si la API
falla, se avisa y el programa sigue.
"""

import textwrap
from datetime import date

from exceptions import ServicioExternoError, VetCareError
from models import Cita, Feriado
from services import CitaService, FeriadoService
from utils import (
    formatear_fecha,
    formatear_rut,
    formatear_telefono,
    mostrar_separador,
    mostrar_titulo,
    pausar,
    pedir_confirmacion,
)
from utils.mensajes import TIPO_FERIADO, TIPO_FERIADO_IRRENUNCIABLE
from utils.utilidades import ANCHO_PANTALLA

# A mano y no con strftime("%A"): ese depende del idioma de Windows
DIAS_SEMANA = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)
ETIQUETA = " [PRÓXIMO FERIADO]  :"  # 2 espacios: alinea con las otras líneas


def consultar_feriado_para_encabezado(
    servicio_feriados: FeriadoService,
) -> Feriado | None:
    """Pide el próximo feriado UNA vez para el encabezado (None si falla),
    como el clima y el dólar."""
    print("Consultando los feriados...")
    try:
        return servicio_feriados.proximo_feriado()
    except VetCareError:
        return None  # el encabezado dirá "no disponible"


def texto_cuando(feriado: Feriado, hoy: date) -> str:
    """'martes 08-12 (en 2 días)'; 'hoy' y 'mañana' en vez de 0 y 1 días."""
    dias = feriado.dias_que_faltan(hoy)
    if dias == 0:
        falta = "hoy"
    elif dias == 1:
        falta = "mañana"
    else:
        falta = f"en {dias} días"
    dia_semana = DIAS_SEMANA[feriado.fecha.weekday()]  # 0 = lunes
    return f"{dia_semana} {feriado.fecha:%d-%m} ({falta})"


def mostrar_feriado_encabezado(feriado: Feriado | None, hoy: date) -> None:
    """Línea [PRÓXIMO FERIADO] del menú principal."""
    if feriado is None:
        print(f"{ETIQUETA} no disponible (sin conexión)")
        return
    nombre = feriado.nombre
    if feriado.irrenunciable:
        nombre += " (irrenunciable)"
    cuando = texto_cuando(feriado, hoy)
    en_una_linea = f"{ETIQUETA} {nombre}, {cuando}"
    if len(en_una_linea) <= ANCHO_PANTALLA:
        print(en_una_linea)
    else:
        # Nombre largo ("Día de las Iglesias Evangélicas..."): la fecha baja
        print(f"{ETIQUETA} {nombre}")
        print(f"{' ' * len(ETIQUETA)} {cuando}")


# ----------------------------------------------------------------------
# OPCIÓN 3: CITAS EN FERIADOS
# ----------------------------------------------------------------------
def subflujo_citas_en_feriados(servicio: CitaService) -> None:
    """Horas reservadas que caen en feriado, agrupadas por día, con el teléfono
    de quien reservó para confirmar o cambiar la hora."""
    mostrar_titulo("AGENDA EN FERIADOS", "Horas por confirmar")
    print("Revisando la agenda contra los feriados oficiales...")
    try:
        revision = servicio.revisar_citas_en_feriados()
    except VetCareError as error:  # ej: la BD no responde
        print(f"\n[!] No se pudo revisar la agenda: {error}")
        pausar()
        return

    mostrar_separador()
    if not revision.en_feriado and not revision.sin_verificar:
        print(" [OK] No hay horas reservadas en días feriados.")
    elif revision.en_feriado:
        print(" [HORAS RESERVADAS EN DÍAS FERIADOS]:")
        dia_anterior: date | None = None
        for cita, feriado in revision.en_feriado:
            # Encabezado del día una sola vez (varias citas el mismo día)
            if feriado.fecha != dia_anterior:
                print(f"\n {texto_dia_feriado(feriado)}")
                dia_anterior = feriado.fecha
            mostrar_cita_en_feriado(cita)

    # "No sé" se dice aparte: nunca como "[OK] no hay"
    if revision.sin_verificar:
        if revision.en_feriado:
            print()
        print(" [!] No se pudo revisar si estas horas caen en feriado")
        print("     (sin conexión o año sin información de feriados):")
        for cita in revision.sin_verificar:
            fecha = formatear_fecha(cita.fecha)
            print(f"     - Hora N° {cita.id_cita} del {fecha}")
    if revision.en_feriado:
        mostrar_separador()
        print(" Indicación: confirme que el veterinario atiende ese día; si no,")
        print(" llame a quien reservó para cambiar la hora (Agenda, opción 5).")
    mostrar_separador("=")
    pausar()


def texto_dia_feriado(feriado: Feriado) -> str:
    """'martes 08-12-2026 - Inmaculada Concepción' (+ irrenunciable)."""
    dia = DIAS_SEMANA[feriado.fecha.weekday()]
    tipo = " (irrenunciable)" if feriado.irrenunciable else ""
    return f"{dia} {formatear_fecha(feriado.fecha)} - {feriado.nombre}{tipo}"


def mostrar_cita_en_feriado(cita: Cita) -> None:
    """Una cita de la lista: hora, animal, veterinario, teléfono y motivo."""
    veterinario = (
        f"con {cita.veterinario.nombre_completo}"
        if cita.tiene_veterinario()
        else "(sin asignar)"
    )
    print(
        f" {cita.hora:%H:%M} - Hora N° {cita.id_cita}: "
        f"{cita.especie.nombre_especie} {veterinario}"
    )
    print(f"    * RUT      : {formatear_rut(cita.rut)}")
    print(f"    * Teléfono : {formatear_telefono(cita.telefono)}")
    motivo = textwrap.shorten(cita.describir_motivo(), width=60, placeholder="...")
    print(f"    * Motivo   : {motivo}")


# ----------------------------------------------------------------------
# AL RESERVAR
# ----------------------------------------------------------------------
def preguntar_si_es_feriado(servicio: CitaService, fecha: date) -> bool | None:
    """Si la fecha es feriado, pregunta si se reserva igual (API 3).
    Devuelve True = sí (confirmado), False = no es feriado o no se pudo
    revisar, None = el usuario dijo que no."""
    try:
        feriado = servicio.consultar_feriado(fecha)
    except ServicioExternoError:
        # Decidido con Fer: sin internet se reserva igual, avisando
        print("\n[!] No se pudo verificar si la fecha es feriado (sin conexión).")
        print("    La hora se puede reservar igual.")
        return False
    if feriado is None:
        return False
    tipo = TIPO_FERIADO_IRRENUNCIABLE if feriado.irrenunciable else TIPO_FERIADO
    print(f"\n[!] El {formatear_fecha(fecha)} es {tipo}: {feriado.nombre}.")
    if pedir_confirmacion("¿Hay quien atienda ese día? ¿Agendar igual?"):
        return True
    return None
