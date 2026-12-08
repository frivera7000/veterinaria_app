"""
Pantalla de AUDITORÍA Y ESTADO DE CONECTIVIDAD (opción 4 del menú principal).

Muestra, revisado en el momento, si la base de datos y las 3 APIs responden
y cuánto se demoran. Solo muestra: la revisión la hace AuditoriaService.

Seguridad: de cada API se muestra solo el dominio, nunca la URL completa
(la del clima lleva la clave), y de la configuración solo que está cargada.
"""

import textwrap
from typing import Optional

from services import AuditoriaService, EstadoServicio, ResultadoAuditoria
from screens.clima_screen import texto_temperatura
from screens.dolar_screen import texto_valor_dolar
from screens.feriado_screen import DIAS_SEMANA
from utils import formatear_fecha, mostrar_separador, mostrar_titulo, pausar
from utils.utilidades import ANCHO_PANTALLA

# Ancho de la columna de nombres (el más largo: "API 3 Feriados (api.boostr.cl)")
ANCHO_ETIQUETA = 30
# Ancho de la columna del tiempo, a la derecha ("12.345 ms")
ANCHO_TIEMPO = 9


def subflujo_auditoria(servicio_auditoria: AuditoriaService) -> ResultadoAuditoria:
    """Opción 4: revisa y muestra el estado de cada servicio. Devuelve el
    resultado para que el menú actualice su encabezado con lo recién obtenido."""
    mostrar_titulo("AUDITORÍA Y ESTADO DE CONECTIVIDAD", "Servicios externos")
    print("Revisando la base de datos y las 3 APIs (puede tardar unos segundos)...")
    resultado = servicio_auditoria.revisar_conectividad()

    revisado = resultado.revisado
    dia = DIAS_SEMANA[revisado.weekday()]
    print(
        f" Revisado el {dia} {formatear_fecha(revisado.date())} "
        f"a las {revisado:%H:%M:%S}"
    )
    mostrar_separador()
    mostrar_base_datos(resultado.base_datos)
    # Si el .env faltara o estuviera malo, el programa no habría abierto
    mostrar_fila("[OK]", "Configuración (.env)", "validada al iniciar, clave oculta")
    mostrar_dolar(resultado)
    mostrar_clima(resultado)
    mostrar_feriados(resultado)
    mostrar_separador()
    mostrar_resumen(resultado)
    mostrar_separador("=")
    pausar()
    return resultado


def mostrar_base_datos(estado: EstadoServicio) -> None:
    """Fila de la base de datos."""
    detalle = "íntegra (revisión quick_check)" if estado.disponible else "con problemas"
    mostrar_estado(estado, "Base de datos (SQLite)", detalle)


def mostrar_dolar(resultado: ResultadoAuditoria) -> None:
    """Fila de la API 1; si falló pero hay uno guardado, se dice cuál se usa."""
    estado = resultado.dolar
    dolar = resultado.valor_dolar
    if estado.disponible and dolar is not None:
        detalle = texto_valor_dolar(dolar)
    else:
        detalle = "no responde"
    mostrar_estado(estado, "API 1 Dólar (mindicador.cl)", detalle)
    if not estado.disponible and dolar is not None:
        print(f"      Se usa el último guardado: {texto_valor_dolar(dolar)}")


def mostrar_clima(resultado: ResultadoAuditoria) -> None:
    """Fila de la API 2 (clima de la sucursal)."""
    clima = resultado.valor_clima
    if clima is None:
        detalle = "no responde"
    else:
        detalle = f"{texto_temperatura(clima.temperatura_c)}, {clima.condicion}"
    mostrar_estado(resultado.clima, "API 2 Clima (weatherapi.com)", detalle)


def mostrar_feriados(resultado: ResultadoAuditoria) -> None:
    """Fila de la API 3 (próximo feriado)."""
    feriado = resultado.proximo_feriado
    if feriado is None:
        detalle = "no responde"
    else:
        detalle = f"{feriado.fecha:%d-%m} {feriado.nombre}"
    mostrar_estado(resultado.feriados, "API 3 Feriados (api.boostr.cl)", detalle)


def mostrar_estado(estado: EstadoServicio, etiqueta: str, detalle: str) -> None:
    """Fila con [OK] o [!] y el tiempo; si falló, el motivo debajo."""
    marca = "[OK]" if estado.disponible else "[!] "
    mostrar_fila(marca, etiqueta, detalle, estado.milisegundos)
    if estado.motivo:
        # El motivo ya viene sin detalles técnicos ni la clave (ServicioExternoError)
        print(
            textwrap.fill(
                estado.motivo,
                width=ANCHO_PANTALLA,
                initial_indent="      Motivo: ",
                subsequent_indent=" " * 14,
            )
        )


def mostrar_fila(
    marca: str, etiqueta: str, detalle: str, milisegundos: Optional[int] = None
) -> None:
    """' [OK] Nombre ... : detalle            480 ms' en 80 columnas."""
    izquierda = f" {marca} {etiqueta:<{ANCHO_ETIQUETA}}: "
    if milisegundos is None:
        # Sin tiempo (configuración): el detalle usa también esa columna
        print(f"{izquierda}{detalle}")
        return
    # Separador de miles chileno: 3.012 ms
    tiempo = f"{milisegundos:,} ms".replace(",", ".")
    espacio = ANCHO_PANTALLA - len(izquierda) - ANCHO_TIEMPO
    # Un detalle largo (nombre de feriado) se corta con "..." para no romper
    # la columna
    detalle = textwrap.shorten(detalle, width=espacio, placeholder="...")
    print(f"{izquierda}{detalle:<{espacio}}{tiempo:>{ANCHO_TIEMPO}}".rstrip())


def mostrar_resumen(resultado: ResultadoAuditoria) -> None:
    """Cuántos servicios responden y qué hacer si alguno falla."""
    total = len(resultado.estados())
    operativos = resultado.cantidad_operativos()
    print(f" Resultado: {operativos} de {total} servicios operativos.")
    apis = (resultado.dolar, resultado.clima, resultado.feriados)
    if not any(api.disponible for api in apis):
        # Las 3 a la vez: lo más probable es que el problema sea de este equipo
        print(" [!] Ninguna API respondió: revise la conexión a internet del equipo.")
    elif operativos < total:
        print(" [!] Las secciones que usan un servicio caído avisan y siguen")
        print("     funcionando; vuelva a revisar en unos minutos.")
    print(" El encabezado del menú quedó actualizado con esta revisión.")
