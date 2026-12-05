"""
Entidad: base de todo modelo con ID. Iguales = MISMA clase y MISMO ID.

Con la BD cada lectura arma objetos NUEVOS (dos lecturas del PERRO son dos
copias): sin esta clase, Python diría que no son iguales. Un objeto sin ID
(aún no guardado) solo es igual a sí mismo.
"""

from abc import ABC, abstractmethod
from typing import Optional


class Entidad(ABC):
    """Da igualdad por ID a todos los modelos que la heredan."""

    @abstractmethod
    def _id_entidad(self) -> Optional[int]:
        """El ID del objeto (None si aún no se guarda); cada modelo da el suyo."""

    def __eq__(self, otro: object) -> bool:
        """Compara por clase e ID (lo usan ==, 'in' y los diccionarios)."""
        if not isinstance(otro, Entidad):
            return NotImplemented  # Python prueba al revés; si no, False
        if type(self) is not type(otro):
            return False
        mi_id = self._id_entidad()
        su_id = otro._id_entidad()
        if mi_id is None or su_id is None:
            return self is otro
        return mi_id == su_id

    def __hash__(self) -> int:
        """Hash por (clase, ID) para usarlo en dict/set."""
        # Sin ID se avisa: recibiría uno después, el hash cambiaría y el objeto
        # se perdería dentro del dict
        mi_id = self._id_entidad()
        if mi_id is None:
            raise TypeError(
                f"Un {type(self).__name__} sin ID no se puede usar en un dict o set."
            )
        return hash((type(self).__name__, mi_id))
