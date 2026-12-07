"""
Pantalla de FERIADOS (API 3, capa de presentación).

- Encabezado del menú principal: [PRÓXIMO FERIADO].
- Opción 3 del menú principal (Pantalla 4 del enunciado): consultas
  agendadas que caen en feriado, para confirmar quién atiende.
  (La pregunta "¿agendar igual?" vive en consultas_screen, al agendar.)

Solo muestra: las reglas las aplica FeriadoService. Si la API falla, se
avisa y el programa sigue.
"""

import textwrap
from datetime import date
from typing import Dict, Optional, Tuple

from exceptions import VetCareError
from models import Consulta, Feriado, Mascota, Propietario
from services import ClinicaService, FeriadoService
from screens.consultas_screen import duenos_y_mascotas_por_consulta
from utils import (
    formatear_fecha,
    formatear_telefono,
    mostrar_separador,
    mostrar_titulo,
    pausar,
)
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
) -> Optional[Feriado]:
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


def mostrar_feriado_encabezado(feriado: Optional[Feriado], hoy: date) -> None:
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
# OPCIÓN 3: CONSULTAS AGENDADAS EN FERIADOS
# ----------------------------------------------------------------------
def subflujo_consultas_en_feriados(servicio: ClinicaService) -> None:
    """Consultas AGENDADAS que caen en feriado, agrupadas por día, con el
    teléfono del tutor para confirmar o cambiar la hora."""
    mostrar_titulo("AGENDA EN FERIADOS", "Consultas por confirmar")
    print("Revisando la agenda contra los feriados oficiales...")
    try:
        revision = servicio.revisar_consultas_en_feriados()
    except VetCareError as error:  # ej: la BD no responde
        print(f"\n[!] No se pudo revisar la agenda: {error}")
        pausar()
        return

    fichas = duenos_y_mascotas_por_consulta(servicio)
    mostrar_separador()
    if not revision.en_feriado and not revision.sin_verificar:
        print(" [OK] No hay consultas agendadas en días feriados.")
    elif revision.en_feriado:
        print(" [CONSULTAS AGENDADAS EN DÍAS FERIADOS]:")
        dia_anterior: Optional[date] = None
        for numero, (consulta, feriado) in enumerate(revision.en_feriado, start=1):
            # Encabezado del día una sola vez (varias consultas el mismo día)
            if feriado.fecha != dia_anterior:
                print(f"\n {texto_dia_feriado(feriado)}")
                dia_anterior = feriado.fecha
            mostrar_consulta_en_feriado(numero, consulta, fichas)

    # "No sé" se dice aparte: nunca como "[OK] no hay"
    if revision.sin_verificar:
        if revision.en_feriado:
            print()
        print(" [!] No se pudo revisar si estas consultas caen en feriado")
        print("     (sin conexión o año sin información de feriados):")
        for consulta in revision.sin_verificar:
            fecha = formatear_fecha(consulta.fecha_consulta)
            print(f"     - Consulta N° {consulta.id_consulta} del {fecha}")
    if revision.en_feriado:
        mostrar_separador()
        print(" Indicación: confirme que el veterinario atiende ese día; si no,")
        print(" llame al tutor para cambiar la hora (Consultas > Cancelar y agendar).")
    mostrar_separador("=")
    pausar()


def texto_dia_feriado(feriado: Feriado) -> str:
    """'martes 08-12-2026 - Inmaculada Concepción' (+ irrenunciable)."""
    dia = DIAS_SEMANA[feriado.fecha.weekday()]
    tipo = " (irrenunciable)" if feriado.irrenunciable else ""
    return f"{dia} {formatear_fecha(feriado.fecha)} - {feriado.nombre}{tipo}"


def mostrar_consulta_en_feriado(
    numero: int,
    consulta: Consulta,
    fichas: Dict[int, Tuple[Propietario, Mascota]],
) -> None:
    """Una consulta de la lista: mascota, veterinario, tutor y teléfono."""
    ficha = fichas.get(consulta.id_consulta or 0)  # leída de la BD: tiene ID
    veterinario = consulta.veterinario.nombre_completo
    if ficha is None:  # no debería pasar: toda consulta es de una mascota
        print(f" {numero}. Consulta N° {consulta.id_consulta} con {veterinario}")
        return
    dueno, mascota = ficha
    especie = mascota.especie.nombre_especie
    print(
        f" {numero}. Consulta N° {consulta.id_consulta}: {mascota.nombre} "
        f"({especie}) con {veterinario}"
    )
    print(f"    * Tutor    : {dueno.nombre_completo}")
    print(f"    * Teléfono : {formatear_telefono(dueno.telefono)}")
    motivo = textwrap.shorten(consulta.motivo, width=60, placeholder="...")
    print(f"    * Motivo   : {motivo}")
