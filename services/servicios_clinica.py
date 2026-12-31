"""ServiciosClinica: los 7 servicios de la clínica, juntos para pasarlos."""

from dataclasses import dataclass

from services.catalogo_service import CatalogoService
from services.cita_service import CitaService
from services.consulta_service import ConsultaService
from services.farmacia_service import FarmaciaService
from services.mascota_service import MascotaService
from services.propietario_service import PropietarioService
from services.veterinario_service import VeterinarioService


@dataclass(frozen=True)
class ServiciosClinica:
    """Solo AGRUPA (sin lógica): main los arma una vez y el menú le entrega a
    cada pantalla el servicio que usa. frozen=True: no se cambian después."""

    catalogo: CatalogoService
    propietarios: PropietarioService
    veterinarios: VeterinarioService
    mascotas: MascotaService
    farmacia: FarmaciaService
    consultas: ConsultaService
    citas: CitaService
