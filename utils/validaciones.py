"""
Reglas de FORMATO reutilizables (las usan los setters de los modelos).
Cada función devuelve el valor ya limpio o lanza DatosInvalidosError. Las reglas que
cruzan objetos (duplicados, exóticos...) van en el servicio.
"""

import re
from datetime import date, datetime, time
from decimal import Decimal

from exceptions import DatosInvalidosError
from utils.comunas import buscar_nombre_oficial

# Símbolos permitidos en nombres de persona, además de letras
# (María Paz, Pérez-Cotapos, O'Higgins)
_SIMBOLOS_NOMBRE_PERSONA = " -'"

# Lista BLANCA de símbolos en nombres de medicamentos, especies y
# especialidades. Ej: "AMOXICILINA + ACIDO CLAVULANICO 875/125MG", "SUERO 0,9%"
SIMBOLOS_NOMBRE_CATALOGO = " .,-/%()+"

# Email: usuario@dominio.cl. Usuario sin puntos al inicio, al final ni
# seguidos; dominio de partes separadas por punto y terminación de 2+ letras
_PATRON_EMAIL = re.compile(
    r"[a-z0-9_%+-]+(\.[a-z0-9_%+-]+)*@([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}",
    flags=re.ASCII,
)

# Fecha AAAA-MM-DD exacta: date.fromisoformat solo también acepta "20261225"
# y "2026-W52-5" (probado)
_PATRON_FECHA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}", flags=re.ASCII)

# Hora HH:MM exacta: time.fromisoformat solo también acepta "10" y "1030"
_PATRON_HORA = re.compile(r"\d{2}:\d{2}", flags=re.ASCII)

# ----------------------------------------------------------------------
# TOPES: solo aquí (no como CHECK en la BD): cambiar uno = cambiar una línea
# ----------------------------------------------------------------------
# Largo máximo de los textos (caracteres)
LARGO_NOMBRE_PERSONA = 50
LARGO_NOMBRE_MASCOTA = 40
LARGO_NOMBRE_CATALOGO = 60  # medicamentos, especies y especialidades
LARGO_COMUNA = 40  # sobra: "San Pedro de Atacama" tiene 20
LARGO_EMAIL = 254  # máximo de un correo según el estándar (RFC 5321)
SIN_EMAIL = ""  # el propietario no dejó correo (texto vacío, nunca None)
SIN_COMENTARIO = ""  # la cita no trae comentario (nunca None)
SIN_COBRAR = 0  # receta aún no cobrada (un precio real siempre es > 0)
LARGO_TEXTO_CORTO = 200  # motivo, indicaciones (y el máximo por defecto)
LARGO_COMENTARIO_CITA = 150  # menos: al llegar se suma al motivo de la consulta
LARGO_TEXTO_LARGO = 500  # diagnóstico, tratamiento
# Máximos de los números
PRECIO_MAXIMO = 10_000_000  # pesos, por unidad de medicamento
STOCK_MAXIMO = 100_000  # unidades de un medicamento
CANTIDAD_RECETA_MAXIMA = 1_000  # unidades en una línea de la receta
VALOR_BASE_MAXIMO = 5_000_000  # pesos, atención de una consulta
EDAD_GERIATRICA_MAXIMA = 30  # años
# Pesos por 1 unidad de moneda (el dólar ronda los 1.000): más es un dato dañado
VALOR_DIVISA_MAXIMO = 100_000
# Grados Celsius: fuera de este rango es un dato dañado de la API del clima
TEMPERATURA_MINIMA = -60
TEMPERATURA_MAXIMA = 60
HUMEDAD_MAXIMA = 100  # porcentaje


def _con_puntos(numero: int) -> str:
    """10000000 -> '10.000.000'."""
    return f"{numero:,}".replace(",", ".")


# ----------------------------------------------------------------------
# NÚMEROS
# ----------------------------------------------------------------------
def validar_entero_positivo(
    valor: object, campo: str, maximo: int | None = None
) -> int:
    """Entero mayor a 0 (y hasta 'maximo', si se indica)."""
    # Sin bool: en Python True es un int (vale 1)
    if not isinstance(valor, int) or isinstance(valor, bool):
        raise DatosInvalidosError(f"El campo '{campo}' debe ser un número entero.")
    if valor <= 0:
        raise DatosInvalidosError(f"El campo '{campo}' debe ser mayor a 0.")
    _revisar_maximo(valor, campo, maximo)
    return valor


def _revisar_maximo(valor: int, campo: str, maximo: int | None) -> None:
    """Lanza DatosInvalidosError si el valor pasa el tope (sin tope, no revisa)."""
    if maximo is not None and valor > maximo:
        raise DatosInvalidosError(
            f"El campo '{campo}' no puede ser mayor a {_con_puntos(maximo)}."
        )


def validar_id(valor: object, campo: str) -> int:
    """ID de la BD: entero mayor a 0. Obligatorio: un objeto del dominio nace
    ya guardado (lo arma el DAO), nunca sin ID."""
    return validar_entero_positivo(valor, campo)


def validar_entero_no_negativo(
    valor: object, campo: str, maximo: int | None = None
) -> int:
    """Entero mayor o igual a 0 (y hasta 'maximo')."""
    if not isinstance(valor, int) or isinstance(valor, bool):
        raise DatosInvalidosError(f"El campo '{campo}' debe ser un número entero.")
    if valor < 0:
        raise DatosInvalidosError(f"El campo '{campo}' no puede ser negativo.")
    _revisar_maximo(valor, campo, maximo)
    return valor


def validar_decimal_positivo(
    valor: object, campo: str, maximo: int | None = None
) -> Decimal:
    """Decimal (o int) mayor a 0, ej: el dólar."""
    numero = _validar_decimal(valor, campo)
    if numero <= 0:
        raise DatosInvalidosError(f"El campo '{campo}' debe ser mayor a 0.")
    if maximo is not None and numero > maximo:
        raise DatosInvalidosError(
            f"El campo '{campo}' no puede ser mayor a {_con_puntos(maximo)}."
        )
    return numero


def validar_decimal_en_rango(
    valor: object, campo: str, minimo: int, maximo: int
) -> Decimal:
    """Decimal (o int) entre 'minimo' y 'maximo', incluidos (ej: -3.5 °C)."""
    numero = _validar_decimal(valor, campo)
    if not minimo <= numero <= maximo:
        raise DatosInvalidosError(
            f"El campo '{campo}' debe estar entre {minimo} y {maximo}."
        )
    return numero


def _validar_decimal(valor: object, campo: str) -> Decimal:
    """Decimal o int (sin bool) que sea un número real. float se rechaza: no
    es exacto (0.1 + 0.2 da 0.30000000000000004)."""
    if isinstance(valor, bool) or not isinstance(valor, (Decimal, int)):
        raise DatosInvalidosError(
            f"El campo '{campo}' debe ser un número exacto (Decimal o entero)."
        )
    numero = Decimal(valor)
    # Primero NaN/Infinity: comparar NaN con <= lanza InvalidOperation (probado)
    if not numero.is_finite():
        raise DatosInvalidosError(f"El campo '{campo}' debe ser un número real.")
    return numero


# ----------------------------------------------------------------------
# SÍ / NO
# ----------------------------------------------------------------------
def validar_booleano(valor: object, campo: str) -> bool:
    """Solo True o False (no 1, 0, "si", "no")."""
    if not isinstance(valor, bool):
        raise DatosInvalidosError(f"El campo '{campo}' debe ser verdadero o falso.")
    return valor


# ----------------------------------------------------------------------
# TEXTOS
# ----------------------------------------------------------------------
def validar_texto(
    valor: object, campo: str, largo_maximo: int = LARGO_TEXTO_CORTO
) -> str:
    """Texto obligatorio, sin espacios en los bordes ni invisibles, con largo
    máximo. TODOS los textos pasan por aquí."""
    # Primero el tipo y después si está vacío: el mensaje dice el problema real
    if not isinstance(valor, str):
        raise DatosInvalidosError(f"El campo '{campo}' debe ser texto.")
    texto = valor.strip()
    if not texto:
        raise DatosInvalidosError(f"El campo '{campo}' no puede estar vacío.")
    # Invisibles/de control: "\x1b[2J" borra la consola y puede pintar un
    # "[OK]" falso (CWE-150)
    if not texto.isprintable():
        raise DatosInvalidosError(
            f"El campo '{campo}' tiene caracteres no válidos (invisibles o "
            "de control). Escríbalo de nuevo."
        )
    if len(texto) > largo_maximo:
        raise DatosInvalidosError(
            f"El campo '{campo}' no puede tener más de {largo_maximo} "
            f"caracteres (tiene {len(texto)})."
        )
    return texto


def validar_nombre(
    valor: object, campo: str, largo_maximo: int = LARGO_TEXTO_CORTO
) -> str:
    """Nombre de una COSA: al menos una letra ("Vitamina B12" sí, "12345" no)."""
    texto = validar_texto(valor, campo, largo_maximo)
    # isalpha() cuenta tildes y ñ como letras
    if not any(caracter.isalpha() for caracter in texto):
        raise DatosInvalidosError(
            f"El campo '{campo}' debe contener al menos una letra."
        )
    return texto


def validar_nombre_en_mayusculas(valor: object, campo: str) -> str:
    """Nombre de medicamento, especie o especialidad: MAYÚSCULAS, sin tildes
    ni ñ, solo símbolos de la lista blanca. 'paracetamol' -> 'PARACETAMOL'."""
    texto = validar_nombre(valor, campo, LARGO_NOMBRE_CATALOGO)
    # isascii(): sin á, ñ, ü, β, ®...
    if not texto.isascii():
        raise DatosInvalidosError(
            f"El campo '{campo}' no puede llevar tildes, ñ ni símbolos "
            "especiales. Escríbalo de nuevo sin ellos."
        )
    # Lista blanca: decir qué SÍ se acepta es más seguro que adivinar lo
    # peligroso ("X'); DROP TABLE..." no es un nombre)
    for caracter in texto:
        if not caracter.isalnum() and caracter not in SIMBOLOS_NOMBRE_CATALOGO:
            raise DatosInvalidosError(
                f"El campo '{campo}' tiene el símbolo '{caracter}' no permitido. "
                "Use solo letras, números, espacios y . , - / % ( ) +"
            )
    # Junta los espacios repetidos: "VITAMINA   C" -> "VITAMINA C"
    return " ".join(texto.split()).upper()


def validar_nombre_mascota(valor: object, campo: str) -> str:
    """Nombre de mascota (con tildes y ñ) de una sola forma: "ÑOÑO" -> "Ñoño".
    Así la BD compara EXACTO (su lower() no entiende la ñ)."""
    texto = validar_nombre(valor, campo, LARGO_NOMBRE_MASCOTA)
    return " ".join(palabra.capitalize() for palabra in texto.split())


def validar_nombre_persona(valor: object, campo: str) -> str:
    """Nombre o apellido: solo letras, espacios, - y '."""
    texto = validar_nombre(valor, campo, LARGO_NOMBRE_PERSONA)
    for caracter in texto:
        if not caracter.isalpha() and caracter not in _SIMBOLOS_NOMBRE_PERSONA:
            raise DatosInvalidosError(
                f"El campo '{campo}' solo puede contener letras, espacios, "
                "guiones (-) y apóstrofes (')."
            )
    return texto


# ----------------------------------------------------------------------
# DATOS CHILENOS: RUT Y TELÉFONO
# ----------------------------------------------------------------------
def validar_rut(valor: object) -> str:
    """RUT con dígito verificador, devuelto siempre como '12345678-5'
    (acepta puntos, sin guion y k minúscula)."""
    rut = validar_texto(valor, "RUT").upper().replace(".", "")

    if " " in rut:
        raise DatosInvalidosError("El campo 'RUT' no debe contener espacios.")

    # 7 u 8 dígitos + guion opcional + DV. re.ASCII: sin él, \d acepta
    # dígitos de otros alfabetos
    if not re.fullmatch(r"\d{7,8}-?[0-9K]", rut, flags=re.ASCII):
        raise DatosInvalidosError(
            f"RUT inválido '{valor}': use el formato 12345678-5 "
            "(7 u 8 dígitos + dígito verificador)."
        )

    sin_guion = rut.replace("-", "")
    cuerpo, dv = sin_guion[:-1], sin_guion[-1]

    if _calcular_dv_rut(cuerpo) != dv:
        raise DatosInvalidosError(
            f"RUT inválido '{valor}': el dígito verificador no corresponde."
        )

    return f"{cuerpo}-{dv}"


def _calcular_dv_rut(cuerpo: str) -> str:
    """Dígito verificador del RUT (algoritmo módulo 11)."""
    suma = 0
    factor = 2
    for digito in reversed(cuerpo):  # de derecha a izquierda
        suma += int(digito) * factor
        factor = 2 if factor == 7 else factor + 1  # serie 2,3,4,5,6,7,2,3...
    resultado = 11 - (suma % 11)
    if resultado == 11:
        return "0"
    if resultado == 10:
        return "K"
    return str(resultado)


def validar_telefono(valor: object) -> str:
    """Exactamente 9 dígitos (ej: 912345678)."""
    telefono = validar_texto(valor, "teléfono")
    # isascii(): isdigit() sola también acepta "²" o dígitos de otros alfabetos
    if not (telefono.isascii() and telefono.isdigit()) or len(telefono) != 9:
        raise DatosInvalidosError(
            "El campo 'teléfono' debe contener solo números "
            "y tener exactamente 9 dígitos."
        )
    return telefono


def validar_comuna(valor: object) -> str:
    """Una de las 346 comunas de Chile, devuelta con su nombre OFICIAL:
    "LOS ANGELES" -> "Los Ángeles", "nunoa" -> "Ñuñoa"."""
    texto = validar_nombre(valor, "comuna", LARGO_COMUNA)
    # Lista blanca primero: la comparación ignora símbolos ("Los/Angeles"
    # sería Los Ángeles) y la comuna viaja en la URL del clima
    for caracter in texto:
        if not caracter.isalpha() and caracter not in _SIMBOLOS_NOMBRE_PERSONA:
            raise DatosInvalidosError(
                "El campo 'comuna' solo puede contener letras, espacios, "
                "guiones (-) y apóstrofes (')."
            )
    oficial = buscar_nombre_oficial(texto)
    if oficial is None:
        raise DatosInvalidosError(
            f"El campo 'comuna' no es una comuna de Chile: '{texto}'."
        )
    return oficial


def validar_email(valor: object) -> str:
    """Correo con forma usuario@dominio.cl, guardado en minúsculas. Solo
    ASCII: "ñ@x.cl" se rechaza (casi ningún servidor de correo lo acepta)."""
    email = validar_texto(valor, "email", LARGO_EMAIL).lower()
    if not _PATRON_EMAIL.fullmatch(email):
        raise DatosInvalidosError(
            f"Email inválido '{email}': use el formato nombre@dominio.cl."
        )
    return email


# ----------------------------------------------------------------------
# FECHAS Y HORAS
# ----------------------------------------------------------------------
def validar_fecha(valor: object, campo: str) -> date:
    """Una fecha (date) SIN hora."""
    # Sin datetime: es un date, pero compararlo con date.today() da TypeError
    if not isinstance(valor, date) or isinstance(valor, datetime):
        raise DatosInvalidosError(
            f"El campo '{campo}' debe ser una fecha (año-mes-día)."
        )
    return valor


def convertir_fecha_iso(texto: object) -> date:
    """"2026-12-25" -> date(2026, 12, 25). La usan los DAO y el cliente de
    feriados: primero la FORMA exacta, después que el día exista."""
    if not isinstance(texto, str) or not _PATRON_FECHA_ISO.fullmatch(texto):
        raise DatosInvalidosError("La fecha debe venir como AAAA-MM-DD.")
    try:
        return date.fromisoformat(texto)
    except ValueError as error:  # 31-02
        raise DatosInvalidosError(f"La fecha {texto} no existe.") from error


def validar_hora(valor: object, campo: str) -> time:
    """Hora y minutos exactos (sin segundos ni zona horaria)."""
    if not isinstance(valor, time):
        raise DatosInvalidosError(f"El campo '{campo}' debe ser una hora (HH:MM).")
    if valor.second or valor.microsecond or valor.tzinfo is not None:
        raise DatosInvalidosError(
            f"El campo '{campo}' debe tener solo hora y minutos (HH:MM)."
        )
    return valor


def convertir_hora(texto: object) -> time:
    """"09:30" -> time(9, 30): primero la FORMA exacta, después que exista."""
    if not isinstance(texto, str) or not _PATRON_HORA.fullmatch(texto):
        raise DatosInvalidosError("La hora debe venir como HH:MM.")
    try:
        return time.fromisoformat(texto)
    except ValueError as error:  # 25:00
        raise DatosInvalidosError(f"La hora {texto} no existe.") from error


def validar_fecha_no_futura(valor: object, campo: str) -> date:
    """Fecha de hoy o del pasado (ej: fecha de nacimiento)."""
    fecha = validar_fecha(valor, campo)
    if fecha > date.today():
        raise DatosInvalidosError(f"El campo '{campo}' no puede ser una fecha futura.")
    return fecha
