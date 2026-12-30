"""Errores propios de VetCare: uno por tipo de problema."""


class VetCareError(Exception):
    """Base de todos los errores de VetCare: un solo except los atrapa todos."""

    pass


class ElementoDuplicadoError(VetCareError):
    """Algo que debe ser único ya existe (RUT, medicamento, mascota)."""

    pass


class ElementoNoEncontradoError(VetCareError):
    """El ID o RUT buscado no existe."""

    pass


class StockInsuficienteError(VetCareError):
    """No alcanza el stock para despachar una receta."""

    pass


class OperacionInvalidaError(VetCareError):
    """La regla de negocio no lo permite (ej: completar una consulta cancelada)."""

    pass


class DatosInvalidosError(VetCareError, ValueError):
    """El dato no cumple el formato o el rango (ej: teléfono de 8 dígitos).
    La lanzan los modelos y validaciones (excepción de dominio). También es
    ValueError: un 'except ValueError' la sigue atrapando."""

    pass


class PersistenciaError(VetCareError):
    """Falla de la BD. El mensaje no trae detalles técnicos; el error original
    de SQLite queda en __cause__."""

    pass


class ReferenciaIntegridadError(PersistenciaError):
    """Una llave foránea lo impide (ej: eliminar un medicamento recetado)."""

    pass


class ServicioExternoError(VetCareError):
    """Falla al consultar una API. Sus hijas dicen la causa; sola se usa para
    lo que no calza en ellas (ej: redirección no permitida)."""

    pass


class ErrorDeRed(ServicioExternoError):
    """No llegó la respuesta completa: sin conexión, demora o se cortó."""

    pass


class ErrorHTTP(ServicioExternoError):
    """El servicio respondió con un código de error (401, 404, 503...)."""

    def __init__(self, mensaje: str, codigo: int) -> None:
        """Guarda el mensaje (como toda excepción) y el código aparte."""
        super().__init__(mensaje)
        self.codigo = codigo


class DatosExternosInvalidosError(ServicioExternoError):
    """El servicio respondió bien, pero los datos no sirven: ilegibles,
    incompletos o fuera de rango."""

    pass


class ConfiguracionError(VetCareError):
    """Falta un dato del archivo .env o está mal escrito (el programa no
    inicia: fail-fast). El mensaje nunca muestra la clave."""

    pass
