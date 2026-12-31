"""
Punto de entrada: arma las piezas y arranca el menú.
    .env -> configuración (si falta algo, no parte)
    conexión -> crear_tablas (una vez, al iniciar)
    conexión -> DAOs -> 7 servicios de la clínica -> menú
    conexión -> cliente HTTP + DivisaDAO -> servicio del dólar -> menú
    configuración -> cliente HTTP + clave -> servicio del clima -> menú
    cliente HTTP -> servicio de feriados -> servicio de citas y menú
    conexión + servicios del dólar, clima y feriados -> auditoría -> menú
"""

from clientes import (
    ClienteHTTP,
    FeriadosCliente,
    MindicadorCliente,
    WeatherApiCliente,
)
from config import Configuracion
from dao import (
    CitaDAO,
    ConsultaDAO,
    DivisaDAO,
    EspecialidadDAO,
    EspecieDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    RazaDAO,
    VeterinarioDAO,
)
from database import ConexionDB
from exceptions import VetCareError
from screens.menu_principal_screen import iniciar_menu_principal
from services import (
    AuditoriaService,
    CatalogoService,
    CitaService,
    ClimaService,
    ConsultaService,
    DolarService,
    FarmaciaService,
    FeriadoService,
    MascotaService,
    PropietarioService,
    ServiciosClinica,
    ServiciosExternos,
    VeterinarioService,
)
from utils.mensajes import ERROR_INESPERADO, SALIDA


def crear_tablas(conexion: ConexionDB) -> None:
    """Crea las tablas que falten (UNA vez, al iniciar; también lo usan los
    tests). El SQL de cada tabla está en su DAO.

    El orden importa: una tabla con FOREIGN KEY va después de la que apunta.
    """
    veterinario_dao = VeterinarioDAO(conexion)
    medicamento_dao = MedicamentoDAO(conexion)
    EspecieDAO(conexion).crear_tabla()
    RazaDAO(conexion).crear_tabla()
    EspecialidadDAO(conexion).crear_tabla()
    PropietarioDAO(conexion).crear_tabla()
    veterinario_dao.crear_tabla()
    MascotaDAO(conexion).crear_tabla()
    medicamento_dao.crear_tabla()
    ConsultaDAO(conexion, veterinario_dao, medicamento_dao).crear_tabla()
    CitaDAO(conexion, veterinario_dao).crear_tabla()
    DivisaDAO(conexion).crear_tabla()


def armar_servicios(
    conexion: ConexionDB, servicio_feriados: FeriadoService
) -> ServiciosClinica:
    """Crea los DAO y los 7 servicios de la clínica (también lo usan los
    tests). Cada servicio recibe SOLO los DAO que usa.

    Las tablas ya deben existir (crear_tablas): aquí se cargan los catálogos.
    """
    especie_dao = EspecieDAO(conexion)
    especialidad_dao = EspecialidadDAO(conexion)
    raza_dao = RazaDAO(conexion)
    propietario_dao = PropietarioDAO(conexion)
    veterinario_dao = VeterinarioDAO(conexion)
    mascota_dao = MascotaDAO(conexion)
    medicamento_dao = MedicamentoDAO(conexion)
    # ConsultaDAO arma veterinarios y medicamentos con SUS DAO
    consulta_dao = ConsultaDAO(conexion, veterinario_dao, medicamento_dao)
    cita_dao = CitaDAO(conexion, veterinario_dao)
    # Primero el catálogo: carga especies, especialidades y razas si faltan
    catalogo = CatalogoService(especie_dao, especialidad_dao, raza_dao)
    return ServiciosClinica(
        catalogo=catalogo,
        propietarios=PropietarioService(propietario_dao, mascota_dao, consulta_dao),
        veterinarios=VeterinarioService(
            veterinario_dao, catalogo, consulta_dao, cita_dao
        ),
        mascotas=MascotaService(mascota_dao, propietario_dao, catalogo, consulta_dao),
        farmacia=FarmaciaService(medicamento_dao, consulta_dao),
        consultas=ConsultaService(
            consulta_dao,
            mascota_dao,
            veterinario_dao,
            medicamento_dao,
            propietario_dao,
            cita_dao,
        ),
        citas=CitaService(cita_dao, veterinario_dao, catalogo, servicio_feriados),
    )


def armar_servicio_dolar(
    conexion: ConexionDB, cliente_http: ClienteHTTP
) -> DolarService:
    """Crea las piezas del dólar (aparte: es otra responsabilidad, internet)."""
    return DolarService(
        cliente=MindicadorCliente(cliente_http),
        divisa_dao=DivisaDAO(conexion),
    )


def armar_servicio_clima(
    configuracion: Configuracion, cliente_http: ClienteHTTP
) -> ClimaService:
    """Crea las piezas del clima: sin BD (el clima solo vive en memoria).
    La clave y la comuna vienen del .env, ya validadas por Configuracion."""
    return ClimaService(
        cliente=WeatherApiCliente(cliente_http, configuracion.clave_api_clima),
        comuna_sucursal=configuracion.comuna_sucursal,
    )


def armar_servicio_feriados(cliente_http: ClienteHTTP) -> FeriadoService:
    """Crea las piezas de los feriados: sin BD ni clave (API pública; los
    feriados quedan en memoria mientras el programa está abierto)."""
    return FeriadoService(cliente=FeriadosCliente(cliente_http))


def armar_servicios_externos(
    conexion: ConexionDB, configuracion: Configuracion, cliente_http: ClienteHTTP
) -> ServiciosExternos:
    """Junta los 4 servicios que dependen de internet."""
    dolar = armar_servicio_dolar(conexion, cliente_http)
    clima = armar_servicio_clima(configuracion, cliente_http)
    feriados = armar_servicio_feriados(cliente_http)
    return ServiciosExternos(
        dolar=dolar,
        clima=clima,
        feriados=feriados,
        # La auditoría revisa las MISMAS piezas que usa el programa
        auditoria=AuditoriaService(conexion, dolar, clima, feriados),
    )


def main() -> None:
    """Arranca VetCare; si algo falla, avisa sin mostrar el traceback."""
    try:
        # Primero el .env (fail-fast): sin configuración no se abre ni la BD
        configuracion = Configuracion.cargar()
        # Una sola conexión (database/clinica_vetcare.db) para todos los servicios
        conexion = ConexionDB()
        crear_tablas(conexion)
        # Un solo cliente HTTP para las 3 APIs; el 'with' lo cierra al salir
        with ClienteHTTP(
            timeout_segundos=configuracion.timeout_segundos,
            max_intentos=configuracion.max_intentos,
        ) as cliente_http:
            externos = armar_servicios_externos(conexion, configuracion, cliente_http)
            # Los de la clínica van después: reservar revisa los feriados
            servicios = armar_servicios(conexion, externos.feriados)
            iniciar_menu_principal(servicios, externos)
    except VetCareError as error:
        # Falla al iniciar (.env incompleto, BD bloqueada o dañada)
        print(f"[!] No se pudo iniciar VetCare: {error}")
    except (KeyboardInterrupt, EOFError):
        # Ctrl+C o fin de la entrada
        print(SALIDA)
    except Exception:  # última barrera: solo en el punto de entrada
        # Un bug: sin traceback (rutas y líneas son información interna, CWE-209)
        print(ERROR_INESPERADO)


if __name__ == "__main__":
    main()
