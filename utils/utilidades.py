"""
Funciones de la consola: piden datos y muestran mensajes.

Solo revisan que lo ESCRITO se pueda convertir (número, fecha, opción) y
vuelven a preguntar si no. Las reglas de negocio (precio > 0, 9 dígitos...)
las aplican el modelo y el servicio: pedir_entero acepta -500 porque SÍ es
un número, y lo rechaza el modelo.

Funciones sueltas (no una clase) porque no guardan datos.
"""

import os
import subprocess
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from exceptions import VetCareError
from utils.mensajes import NO_SE_GUARDO

# Formato de fecha chileno: día-mes-año
FORMATO_FECHA = "%d-%m-%Y"

# Ancho de las pantallas (como el enunciado v3: líneas de 80 caracteres)
ANCHO_PANTALLA = 80


# ----------------------------------------------------------------------
# PEDIR DATOS
# ----------------------------------------------------------------------
def pedir_texto(mensaje: str, valor_actual: str | None = None) -> str:
    """Texto sin espacios en los bordes. Con valor_actual (al editar), Enter
    lo mantiene. Un texto vacío lo rechaza después el modelo."""
    if valor_actual is not None:
        mensaje = f"{mensaje} [Enter = mantener '{valor_actual}']: "
    texto = input(mensaje).strip()
    if texto == "" and valor_actual is not None:
        return valor_actual
    return texto


def pedir_entero(mensaje: str, valor_actual: int | None = None) -> int:
    """Número entero; repite con letras, decimales o nada. Con valor_actual,
    Enter lo mantiene."""
    if valor_actual is not None:
        mensaje = f"{mensaje} [Enter = mantener {valor_actual}]: "
    while True:
        texto = input(mensaje).strip()
        if texto == "" and valor_actual is not None:
            return valor_actual
        try:
            return int(texto)
        except ValueError:  # "abc", "5.5", ""...
            print("[!] Debe ingresar un número entero, sin puntos ni decimales.")


def pedir_fecha(mensaje: str, valor_actual: date | None = None) -> date:
    """Fecha DD-MM-AAAA (o DD/MM/AAAA); repite si no existe (31-02-2025).
    Si es futura o pasada lo decide el modelo/servicio. Con valor_actual,
    Enter la mantiene."""
    if valor_actual is not None:
        mensaje = f"{mensaje} [Enter = mantener {formatear_fecha(valor_actual)}]: "
    while True:
        texto = input(mensaje).strip().replace("/", "-")
        if texto == "" and valor_actual is not None:
            return valor_actual
        try:
            # strptime da un datetime; .date() le quita la hora
            return datetime.strptime(texto, FORMATO_FECHA).date()
        except ValueError:
            print("[!] Fecha inválida. Use el formato DD-MM-AAAA (ej: 25-12-2020).")


def formatear_fecha(fecha: date) -> str:
    """date(2020, 12, 25) -> '25-12-2020' (igual que se pide)."""
    return fecha.strftime(FORMATO_FECHA)


def formatear_rut(rut: str) -> str:
    """'12345678-5' -> '12.345.678-5' (solo para MOSTRAR: se guarda sin
    puntos). Un texto sin la forma CUERPO-DV se devuelve igual."""
    cuerpo, guion, dv = rut.partition("-")
    if not guion or not (cuerpo.isascii() and cuerpo.isdigit()):
        return rut
    return f"{int(cuerpo):,}".replace(",", ".") + f"-{dv}"


def formatear_telefono(telefono: str) -> str:
    """'912345678' -> '+56 9 1234 5678' (solo para MOSTRAR). Un texto que no
    tenga 9 dígitos se devuelve igual."""
    # isascii: isdigit() también acepta números de otros alfabetos ("٩")
    if len(telefono) != 9 or not (telefono.isascii() and telefono.isdigit()):
        return telefono
    return f"+56 {telefono[0]} {telefono[1:5]} {telefono[5:]}"


def formatear_pesos(monto: int) -> str:
    """15000 -> '$15.000' (Python usa coma para los miles; se cambia por punto)."""
    return f"${monto:,}".replace(",", ".")


def formatear_decimal(valor: Decimal, decimales: int = 2) -> str:
    """Decimal('1034.97') -> '1.034,97' (puntos de miles, coma decimal).
    Con decimales=1: Decimal('31.25') -> '31,3' (temperaturas).

    Primero redondea "como en el colegio" (0.005 -> 0.01): el formato de
    Python solo redondearía "al par" (0.005 -> 0.00, probado).
    """
    # Decimal(1).scaleb(-2) = 0.01 (la unidad más chica que se muestra)
    unidad = Decimal(1).scaleb(-decimales)
    redondeado = valor.quantize(unidad, rounding=ROUND_HALF_UP)
    if redondeado == 0:
        redondeado = abs(redondeado)  # -0.04 °C no se muestra como "-0,0"
    # Python escribe "1,034.97": se intercambian coma y punto
    texto = f"{redondeado:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def pedir_opcion(
    mensaje: str, minimo: int, maximo: int, valor_actual: int | None = None
) -> int:
    """Opción de menú entre minimo y maximo. Aquí SÍ se revisa el rango: es
    un error de la interfaz, no del negocio. Con valor_actual, Enter lo
    mantiene."""
    while True:
        opcion = pedir_entero(mensaje, valor_actual)
        if minimo <= opcion <= maximo:
            return opcion
        print(f"[!] Opción inválida. Elija un número entre {minimo} y {maximo}.")


def pedir_confirmacion(mensaje: str) -> bool:
    """Sí/no, para acciones que no se pueden deshacer."""
    while True:
        respuesta = input(f"{mensaje} (s/n): ").strip().lower()
        if respuesta in ("s", "si", "sí"):
            return True
        if respuesta in ("n", "no"):
            return False
        print("[!] Responda 's' (sí) o 'n' (no).")


# ----------------------------------------------------------------------
# PANTALLA
# ----------------------------------------------------------------------
def limpiar_pantalla() -> None:
    """Borra la consola. El comando va como LISTA y sin shell=True: así no
    hay inyección de comandos. Si el comando no existe, sigue sin borrar."""
    comando = ["cmd", "/c", "cls"] if os.name == "nt" else ["clear"]
    try:
        subprocess.run(comando, check=False)
    except OSError:
        pass  # es solo estético: no vale la pena cerrar el programa


def pausar(mensaje: str = "\nPresione [Enter] para continuar...") -> None:
    """Espera un Enter para que se alcance a leer el resultado."""
    input(mensaje)


def mostrar_separador(caracter: str = "-") -> None:
    """Una línea de lado a lado ('-' entre partes, '=' en bordes)."""
    print(caracter * ANCHO_PANTALLA)


def mostrar_titulo(seccion: str, subtitulo: str = "") -> None:
    """Limpia la pantalla y muestra el encabezado centrado, como el enunciado:
    'PROPIETARIOS', 'Listado' -> 'PROPIETARIOS - LISTADO'. La sección va tal
    cual (así 'VETCARE SYSTEM v3.0' conserva la v) y el subtítulo en
    mayúsculas."""
    limpiar_pantalla()
    titulo = f"{seccion} - {subtitulo.upper()}" if subtitulo else seccion
    mostrar_separador("=")
    print(titulo.center(ANCHO_PANTALLA).rstrip())
    mostrar_separador("=")


# ----------------------------------------------------------------------
# MOSTRAR MENSAJES
# ----------------------------------------------------------------------
def mostrar_error_negocio(error: VetCareError) -> None:
    """Muestra un VetCareError. El servicio revisa todo antes de guardar, así
    que un error nunca deja nada a medias. Solo VetCareError: el mensaje de
    un error de Python traería detalles internos."""
    print(f"\n[!] REGLA DE NEGOCIO: {error}")
    print("    " + NO_SE_GUARDO)
