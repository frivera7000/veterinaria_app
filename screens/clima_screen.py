"""
Pantalla del CLIMA (capa de presentación).

- Encabezado del menú principal: [SUCURSAL VETCARE] | [CLIMA EN VIVO] y una
  alerta general de una línea.
- Ficha del propietario: [MONITOREO CLIMÁTICO COMUNAL] con el clima de SU
  comuna y alertas con los nombres de sus mascotas (formato del enunciado).

Solo muestra: "¿hace calor o frío?" lo responde Clima y "¿a quién afecta?",
ClimaService. Si el clima no se puede obtener, se avisa y el programa sigue.
"""

import textwrap
from decimal import Decimal
from typing import Optional, Sequence

from exceptions import VetCareError
from models import Clima, Mascota, Propietario
from services import AlertasClima, ClimaService
from utils import formatear_decimal
from utils.utilidades import ANCHO_PANTALLA, FORMATO_FECHA

# Recomendaciones numeradas de cada alerta (las de calor, del enunciado)
RECOMENDACIONES_CALOR = (
    "Prohibir paseos en asfalto caliente y ejercicio intenso entre 11:00 y "
    "19:00 hrs.",
    "Disponer de agua fresca permanente y lugares ventilados con sombra.",
    "Ante respiración ruidosa o jadeo excesivo, aplicar paños tibios y acudir "
    "a urgencia.",
)
RECOMENDACIONES_FRIO = (
    "Mantener abrigo y una cama seca, lejos del suelo frío.",
    "Evitar paseos largos y bajo la lluvia.",
    "Ante cojera, rigidez o tos persistente, acudir a control veterinario.",
)


def texto_temperatura(grados: Decimal) -> str:
    """Decimal('31.25') -> '31,3°C'."""
    return f"{formatear_decimal(grados, 1)}°C"


def consultar_clima_para_encabezado(servicio_clima: ClimaService) -> Optional[Clima]:
    """Pide el clima de la sucursal UNA vez para el encabezado (None si
    falla). Como el dólar: si no, cada vuelta al menú iría a internet."""
    print("Consultando el clima de la sucursal...")
    try:
        return servicio_clima.obtener_clima_sucursal()
    except VetCareError:
        return None  # el encabezado dirá "no disponible"


def mostrar_clima_encabezado(comuna_sucursal: str, clima: Optional[Clima]) -> None:
    """Líneas [SUCURSAL VETCARE] | [CLIMA EN VIVO] y, si corresponde, la
    alerta general (sin nombres: el menú no mira a ningún dueño)."""
    if clima is None:
        texto_clima = "no disponible"
    else:
        texto_clima = f"{texto_temperatura(clima.temperatura_c)}, {clima.condicion}"

    sucursal = f" [SUCURSAL VETCARE] : {comuna_sucursal}"
    en_una_linea = f"{sucursal} | [CLIMA EN VIVO]: {texto_clima}"
    if len(en_una_linea) <= ANCHO_PANTALLA:
        print(en_una_linea)
    else:
        # Condición o comuna larga: el clima baja a su propia línea
        print(sucursal)
        print(f" [CLIMA EN VIVO]    : {texto_clima}")

    if clima is None:
        return
    if clima.es_riesgoso_para_braquicefalos():
        print(
            f" [!] ALERTA CALOR: más de {clima.UMBRAL_CALOR}°C. "
            "Cuidado con perros y gatos braquicéfalos."
        )
    if clima.es_riesgoso_para_geriatricos():
        print(" [!] ALERTA FRÍO/LLUVIA: cuidado con los pacientes geriátricos.")


# ----------------------------------------------------------------------
# FICHA DEL PROPIETARIO
# ----------------------------------------------------------------------
def mostrar_clima_del_propietario(
    servicio_clima: ClimaService, propietario: Propietario
) -> None:
    """Panel [MONITOREO CLIMÁTICO COMUNAL] de la ficha. Si el clima falla,
    lo avisa y la ficha se muestra igual."""
    print(" [MONITOREO CLIMÁTICO COMUNAL]:")
    print(f" Localidad consultada : {propietario.comuna}")
    try:
        alertas = servicio_clima.revisar_clima_de(propietario)
    except VetCareError as error:
        print(
            textwrap.fill(
                f"[!] Clima no disponible: {error}",
                width=ANCHO_PANTALLA,
                initial_indent=" ",
                subsequent_indent="     ",  # alineado bajo el texto, no bajo [!]
            )
        )
        return

    clima = alertas.clima
    temperatura = texto_temperatura(clima.temperatura_c)
    sensacion = texto_temperatura(clima.sensacion_termica_c)
    medicion = clima.actualizado.strftime(f"{FORMATO_FECHA} %H:%M")
    print(f" Temperatura Actual   : {temperatura} (Sensación Térmica: {sensacion})")
    print(f" Condición            : {clima.condicion} (Humedad: {clima.humedad}%)")
    print(f" Última medición      : {medicion}")
    print()
    mostrar_alertas(alertas)


def mostrar_alertas(alertas: AlertasClima) -> None:
    """Las alertas con nombres; si no hay ninguna, el [OK]. Con calor y
    lluvia el mismo día salen las dos."""
    if not alertas.hay_alertas():
        print(" [OK] Sin alertas climáticas para sus pacientes.")
        return
    clima = alertas.clima
    if alertas.posibles_braquicefalos:
        nombres = unir_nombres([m.nombre for m in alertas.posibles_braquicefalos])
        verbo = "es" if len(alertas.posibles_braquicefalos) == 1 else "son"
        # "Si ... es/son": aún no sabemos la raza (se decide con la API 3)
        mostrar_alerta(
            "RIESGO DE GOLPE DE CALOR",
            f"La temperatura en {clima.comuna} supera los {clima.UMBRAL_CALOR}°C. "
            f"Si {nombres} {verbo} de raza braquicéfala como bulldog, pug o "
            "persa, tener especial consideración:",
            RECOMENDACIONES_CALOR,
        )
    if alertas.geriatricos:
        if alertas.posibles_braquicefalos:
            print()  # separa las dos alertas
        # "y": aquí SÍ sabemos que lo son (la edad está en la BD)
        nombres = unir_nombres([con_edad(m) for m in alertas.geriatricos], "y")
        sujeto = (
            "es paciente geriátrico"
            if len(alertas.geriatricos) == 1
            else "son pacientes geriátricos"
        )
        mostrar_alerta(
            "RIESGO PARA PACIENTES GERIÁTRICOS",
            f"En {clima.comuna} hay {texto_temperatura(clima.temperatura_c)}, "
            f"{clima.condicion.lower()}. {nombres} {sujeto}, tener especial "
            "consideración:",
            RECOMENDACIONES_FRIO,
        )


def mostrar_alerta(titulo: str, atencion: str, recomendaciones: Sequence[str]) -> None:
    """Una alerta con el formato del enunciado, cortada a 80 columnas.

    textwrap corta en palabras completas; subsequent_indent alinea las
    líneas que siguen bajo el texto (no bajo el número).
    """
    print(f" >>> ALERTA PREVENTIVA VETCARE: {titulo} <<<")
    print(
        textwrap.fill(
            f"ATENCIÓN: {atencion}",
            width=ANCHO_PANTALLA,
            initial_indent=" ",
            subsequent_indent=" ",
        )
    )
    for numero, texto in enumerate(recomendaciones, start=1):
        print(
            textwrap.fill(
                f"{numero}. {texto}",
                width=ANCHO_PANTALLA,
                initial_indent=" ",
                subsequent_indent="    ",
            )
        )


def unir_nombres(nombres: Sequence[str], conector: str = "o") -> str:
    """['A'] -> 'A'; ['A', 'B'] -> 'A o B'; ['A', 'B', 'C'] -> 'A, B o C'."""
    if len(nombres) == 1:
        return nombres[0]
    return f"{', '.join(nombres[:-1])} {conector} {nombres[-1]}"


def con_edad(mascota: Mascota) -> str:
    """'Firulais de 12 años' (o 'de 1 año')."""
    edad = mascota.calcular_edad()
    return f"{mascota.nombre} de {edad} {'año' if edad == 1 else 'años'}"
