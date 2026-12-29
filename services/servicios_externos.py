"""ServiciosExternos: los 4 servicios que dependen de internet, juntos para
pasarlos (como ServiciosClinica con los de la clínica)."""

from dataclasses import dataclass

from services.auditoria_service import AuditoriaService
from services.clima_service import ClimaService
from services.dolar_service import DolarService
from services.feriado_service import FeriadoService


@dataclass(frozen=True)
class ServiciosExternos:
    """Solo AGRUPA (sin lógica): una API nueva es un campo más aquí y no otro
    parámetro del menú. La auditoría va aquí porque revisa las 3 APIs."""

    dolar: DolarService
    clima: ClimaService
    feriados: FeriadoService
    auditoria: AuditoriaService
