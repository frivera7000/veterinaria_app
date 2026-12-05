"""
Configuración de VetCare: lee el archivo .env UNA vez al iniciar y valida
todo (fail-fast: si falta algo, el programa no parte).
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Union

from dotenv import load_dotenv

from exceptions import ConfiguracionError
from models.validaciones import validar_comuna

# Ruta absoluta: funciona aunque el programa se abra desde otra carpeta
RUTA_ENV_POR_DEFECTO = Path(__file__).resolve().parent.parent / ".env"

# Nombres de las variables (los mismos de .env.example)
VARIABLE_CLAVE_CLIMA = "WEATHER_API_KEY"
VARIABLE_COMUNA = "VETCARE_COMUNA_SUCURSAL"

# Lista blanca: la clave viaja en la URL, solo letras y números
_FORMATO_CLAVE = re.compile(r"[A-Za-z0-9]{16,64}")

_AYUDA = "Copie .env.example como .env y complete sus datos."


@dataclass(frozen=True)
class Configuracion:
    """Datos del .env ya validados; inmutable (frozen)."""

    # repr=False: al imprimir el objeto, la clave no aparece
    clave_api_clima: str = field(repr=False)
    comuna_sucursal: str

    def __post_init__(self) -> None:
        """Valida al crear (también si se crea sin cargar())."""
        _validar_clave(self.clave_api_clima)
        # frozen no deja asignar normal: así se guarda la comuna normalizada
        object.__setattr__(
            self, "comuna_sucursal", _validar_comuna(self.comuna_sucursal)
        )

    @classmethod
    def cargar(
        cls, ruta_env: Union[str, Path] = RUTA_ENV_POR_DEFECTO
    ) -> "Configuracion":
        """Lee el .env y valida cada dato; si algo falla, ConfiguracionError."""
        # Una variable del sistema le gana al archivo (override=False)
        load_dotenv(ruta_env, encoding="utf-8")
        return cls(
            clave_api_clima=_leer_variable(VARIABLE_CLAVE_CLIMA),
            comuna_sucursal=_leer_variable(VARIABLE_COMUNA),
        )


def _leer_variable(nombre: str) -> str:
    """Valor de la variable, o ConfiguracionError si falta o está vacía."""
    valor = os.getenv(nombre)
    if valor is None or not valor.strip():
        raise ConfiguracionError(f"Falta {nombre} en el archivo .env. {_AYUDA}")
    return valor.strip()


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
