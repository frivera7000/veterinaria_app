"""
Punto de entrada: arma las piezas y arranca el menú.
    .env -> configuración (si falta algo, no parte)
    conexión -> DAOs -> servicio -> menú
    conexión -> cliente HTTP + DivisaDAO -> servicio del dólar -> menú
    configuración -> cliente HTTP + clave -> servicio del clima -> menú
    cliente HTTP -> servicio de feriados -> servicio de la clínica y menú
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
    ConsultaDAO,
    DivisaDAO,
    EspecialidadDAO,
    EspecieDAO,
    MascotaDAO,
    MedicamentoDAO,
    PropietarioDAO,
    VeterinarioDAO,
)
from database import ConexionDB
from exceptions import VetCareError
from screens.menu_principal_screen import iniciar_menu_principal
from services import (
    AuditoriaService,
    ClimaService,
    ClinicaService,
    DolarService,
    FeriadoService,
)


def armar_servicio(
    conexion: ConexionDB, servicio_feriados: FeriadoService
) -> ClinicaService:
    """Crea los DAO y el servicio de la clínica (también lo usan los tests).

    El orden importa: una tabla con FOREIGN KEY va después de la que apunta.
    """
    especie_dao = EspecieDAO(conexion)
    especialidad_dao = EspecialidadDAO(conexion)
    propietario_dao = PropietarioDAO(conexion)
    veterinario_dao = VeterinarioDAO(conexion)
    mascota_dao = MascotaDAO(conexion)
    medicamento_dao = MedicamentoDAO(conexion)
    # ConsultaDAO arma veterinarios y medicamentos con SUS DAO
    consulta_dao = ConsultaDAO(conexion, veterinario_dao, medicamento_dao)
    return ClinicaService(
        propietario_dao=propietario_dao,
        veterinario_dao=veterinario_dao,
        especie_dao=especie_dao,
        especialidad_dao=especialidad_dao,
        mascota_dao=mascota_dao,
        medicamento_dao=medicamento_dao,
        consulta_dao=consulta_dao,
        feriado_service=servicio_feriados,
    )


def armar_servicio_dolar(conexion: ConexionDB) -> DolarService:
    """Crea las piezas del dólar (aparte: es otra responsabilidad, internet).

    Tiempos cortos (3 s, 2 intentos): el usuario espera frente a la pantalla.
    """
    cliente_http = ClienteHTTP(timeout_segundos=3, max_intentos=2)
    return DolarService(
        cliente=MindicadorCliente(cliente_http),
        divisa_dao=DivisaDAO(conexion),
    )


def armar_servicio_clima(configuracion: Configuracion) -> ClimaService:
    """Crea las piezas del clima: sin BD (el clima solo vive en memoria).
    La clave y la comuna vienen del .env, ya validadas por Configuracion."""
    cliente_http = ClienteHTTP(timeout_segundos=3, max_intentos=2)
    return ClimaService(
        cliente=WeatherApiCliente(cliente_http, configuracion.clave_api_clima),
        comuna_sucursal=configuracion.comuna_sucursal,
    )


def armar_servicio_feriados() -> FeriadoService:
    """Crea las piezas de los feriados: sin BD ni clave (API pública; los
    feriados quedan en memoria mientras el programa está abierto)."""
    cliente_http = ClienteHTTP(timeout_segundos=3, max_intentos=2)
    return FeriadoService(cliente=FeriadosCliente(cliente_http))


MENSAJE_SALIDA = "\n\nSaliendo de VetCare... Lo ya guardado se mantiene."
MENSAJE_ERROR_INESPERADO = (
    "\n[!] Ocurrió un error inesperado y VetCare se cerró.\n"
    "    Lo ya guardado se mantiene; lo que estaba a medias no se guardó."
)


def main() -> None:
    """Arranca VetCare; si algo falla, avisa sin mostrar el traceback."""
    try:
        # Primero el .env (fail-fast): sin configuración no se abre ni la BD
        configuracion = Configuracion.cargar()
        # Una sola conexión (database/clinica_vetcare.db) para los dos servicios
        conexion = ConexionDB()
        servicio_feriados = armar_servicio_feriados()
        servicio = armar_servicio(conexion, servicio_feriados)
        servicio_dolar = armar_servicio_dolar(conexion)
        servicio_clima = armar_servicio_clima(configuracion)
        # La auditoría revisa las MISMAS piezas que usa el programa
        servicio_auditoria = AuditoriaService(
            conexion, servicio_dolar, servicio_clima, servicio_feriados
        )
        iniciar_menu_principal(
            servicio,
            servicio_dolar,
            servicio_clima,
            servicio_feriados,
            servicio_auditoria,
        )
    except VetCareError as error:
        # Falla al iniciar (.env incompleto, BD bloqueada o dañada)
        print(f"[!] No se pudo iniciar VetCare: {error}")
    except (KeyboardInterrupt, EOFError):
        # Ctrl+C o fin de la entrada
        print(MENSAJE_SALIDA)
    except Exception:  # última barrera: solo en el punto de entrada
        # Un bug: sin traceback (rutas y líneas son información interna, CWE-209)
        print(MENSAJE_ERROR_INESPERADO)


if __name__ == "__main__":
    main()
