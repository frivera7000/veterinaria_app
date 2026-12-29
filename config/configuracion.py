"""
Configuración de VetCare: lee el archivo .env UNA vez al iniciar y valida
todo (fail-fast: si falta algo, el programa no parte).
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from exceptions import ConfiguracionError
from utils.validaciones import validar_comuna, validar_entero_positivo
from utils.mensajes import AYUDA_CONFIGURACION

# Ruta absoluta: funciona aunque el programa se abra desde otra carpeta
RUTA_ENV_POR_DEFECTO = Path(__file__).resolve().parent.parent / ".env"

# Nombres de las variables (los mismos de .env.example)
VARIABLE_CLAVE_CLIMA = "WEATHER_API_KEY"
VARIABLE_COMUNA = "VETCARE_COMUNA_SUCURSAL"
VARIABLE_TIMEOUT = "VETCARE_TIMEOUT_SEGUNDOS"
VARIABLE_INTENTOS = "VETCARE_MAX_INTENTOS"

# Tiempos cortos: el usuario espera frente a la pantalla
TIMEOUT_POR_DEFECTO = 3
INTENTOS_POR_DEFECTO = 2
TIMEOUT_MAXIMO = 30
INTENTOS_MAXIMO = 5

# Lista blanca: la clave viaja en la URL, solo letras y números
_FORMATO_CLAVE = re.compile(r"[A-Za-z0-9]{16,64}")
_FORMATO_ENTERO = re.compile(r"[0-9]{1,9}")


@dataclass(frozen=True)
class Configuracion:
    """Datos del .env ya validados; inmutable (frozen)."""

    # repr=False: al imprimir el objeto, la clave no aparece
    clave_api_clima: str = field(repr=False)
    comuna_sucursal: str
    # Opcionales en el .env: a diferencia de la clave, tienen un valor razonable
    timeout_segundos: int = TIMEOUT_POR_DEFECTO
    max_intentos: int = INTENTOS_POR_DEFECTO

    def __post_init__(self) -> None:
        """Valida al crear (también si se crea sin cargar())."""
        _validar_clave(self.clave_api_clima)
        # frozen no deja asignar normal: así se guarda la comuna normalizada
        object.__setattr__(
            self, "comuna_sucursal", _validar_comuna(self.comuna_sucursal)
        )
        _validar_entero(self.timeout_segundos, VARIABLE_TIMEOUT, TIMEOUT_MAXIMO)
        _validar_entero(self.max_intentos, VARIABLE_INTENTOS, INTENTOS_MAXIMO)

    @classmethod
    def cargar(cls, ruta_env: str | Path = RUTA_ENV_POR_DEFECTO) -> "Configuracion":
        """Lee el .env y valida cada dato; si algo falla, ConfiguracionError."""
        # Una variable del sistema le gana al archivo (override=False)
        load_dotenv(ruta_env, encoding="utf-8")
        return cls(
            clave_api_clima=_leer_variable(VARIABLE_CLAVE_CLIMA),
            comuna_sucursal=_leer_variable(VARIABLE_COMUNA),
            timeout_segundos=_leer_entero(VARIABLE_TIMEOUT, TIMEOUT_POR_DEFECTO),
            max_intentos=_leer_entero(VARIABLE_INTENTOS, INTENTOS_POR_DEFECTO),
        )


def _leer_variable(nombre: str) -> str:
    """Valor de la variable, o ConfiguracionError si falta o está vacía."""
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        raise ConfiguracionError(
            f"Falta {nombre} en el archivo .env. {AYUDA_CONFIGURACION}"
        )
    return valor.strip()


def _leer_entero(nombre: str, por_defecto: int) -> int:
    """Variable opcional: si falta o está vacía, 'por_defecto'. Si está pero
    no es un número, ConfiguracionError (no se ignora un error de tipeo)."""
    texto = os.getenv(nombre, "").strip()
    if not texto:
        return por_defecto
    # Solo 0-9: int() también acepta "1_0" y dígitos de otros alfabetos
    if not _FORMATO_ENTERO.fullmatch(texto):
        raise ConfiguracionError(
            f"{nombre} en el archivo .env debe ser un número entero mayor a 0 "
            "(ej: 3)."
        )
    return int(texto)


def _validar_entero(valor: object, nombre: str, maximo: int) -> None:
    """Entero entre 1 y 'maximo'."""
    try:
        validar_entero_positivo(valor, nombre, maximo)
    except ValueError as error:
        raise ConfiguracionError(f"Archivo .env: {error}") from error


def _validar_clave(valor: object) -> None:
    """Solo letras y números (16 a 64). El mensaje NO muestra la clave."""
    if not isinstance(valor, str) or not _FORMATO_CLAVE.fullmatch(valor):
        raise ConfiguracionError(
            f"{VARIABLE_CLAVE_CLIMA} en el archivo .env no es válida (solo "
            "letras y números). Revise que la copió completa."
        )


def _validar_comuna(valor: object) -> str:
    """Misma regla que la comuna de un propietario."""
    try:
        return validar_comuna(valor)
    except ValueError as error:
        raise ConfiguracionError(
            f"{VARIABLE_COMUNA} en el archivo .env: {error}"
        ) from error
