"""
Pantalla del DÓLAR (capa de presentación).

- Encabezado del menú principal: [MERCADO CAMBIARIO].
- Opción 8 del menú principal: ver el dólar del día.
- Línea extra en la ficha de una consulta: el total en dólares.

Solo muestra: las reglas (internet, respaldo, "ya es de hoy") las aplica
DolarService. Si el dólar no se puede obtener, se avisa y el programa sigue.
"""

from typing import Optional

from exceptions import VetCareError
from services import DolarObtenido, DolarService
from utils import formatear_decimal, formatear_fecha, mostrar_titulo, pausar


def texto_valor_dolar(dolar: DolarObtenido) -> str:
    """El dólar como texto. Ejemplo: '$1.034,97 (del 01-12-2026)'."""
    divisa = dolar.divisa
    return f"${formatear_decimal(divisa.valor)} (del {formatear_fecha(divisa.fecha)})"


def mostrar_aviso_respaldo(dolar: DolarObtenido) -> None:
    """Si el valor es el guardado (internet falló), lo avisa con [!]."""
    # Transparencia: el usuario sabe que el valor puede no ser el de hoy
    if dolar.es_respaldo:
        print(f"[!] No se pudo actualizar: {dolar.motivo}")
        print("    Se muestra el último valor guardado.")


def consultar_dolar_para_encabezado(
    servicio_dolar: DolarService,
) -> Optional[DolarObtenido]:
    """Pide el dólar UNA vez para el encabezado del menú (None si no hay).
    El menú lo reutiliza en cada vuelta: sin esto, cada vez que se dibuja
    el menú podría ir a internet (fin de semana o API caída = esperar)."""
    print("Consultando el dólar del día...")
    try:
        return servicio_dolar.obtener_dolar()
    except VetCareError:
        return None  # el encabezado dirá "no disponible"


def mostrar_dolar_encabezado(dolar: Optional[DolarObtenido]) -> None:
    """Línea [MERCADO CAMBIARIO] del menú principal."""
    etiqueta = " [MERCADO CAMBIARIO]: Dólar Observado:"
    if dolar is None:
        print(f"{etiqueta} no disponible (sin conexión ni valor guardado)")
        return
    valor = formatear_decimal(dolar.divisa.valor)
    print(f"{etiqueta} ${valor} CLP (Fuente: mindicador.cl)")
    if dolar.es_respaldo:
        # Transparencia: puede no ser el valor de hoy
        fecha = formatear_fecha(dolar.divisa.fecha)
        print(f" [!] Valor guardado del {fecha}: no se pudo actualizar.")


def subflujo_ver_dolar(servicio_dolar: DolarService) -> Optional[DolarObtenido]:
    """Opción 8 del menú principal: muestra el dólar del día. Lo devuelve
    para que el menú actualice su encabezado (None si no se pudo)."""
    mostrar_titulo("DÓLAR DEL DÍA", "Dólar observado (fuente: mindicador.cl)")
    # Puede tardar unos segundos si hay que ir a internet
    print("\nConsultando el valor del dólar...")
    try:
        dolar = servicio_dolar.obtener_dolar()
    except VetCareError as error:
        print(f"\n[!] No se pudo obtener el dólar: {error}")
        pausar()
        return None
    print(f"\n1 dólar = {texto_valor_dolar(dolar)}")
    mostrar_aviso_respaldo(dolar)
    pausar()
    return dolar


def mostrar_total_en_dolares(servicio_dolar: DolarService, total_pesos: int) -> None:
    """Agrega a la ficha de la consulta el total en dólares (referencial:
    se cobra en pesos). Si falla, la ficha se muestra igual."""
    etiqueta = "En dólares (aprox.)"
    try:
        dolar = servicio_dolar.obtener_dolar()
    except VetCareError as error:
        print(f"{etiqueta:<22}: no disponible ({error})")
        return
    dolares = dolar.divisa.convertir_desde_pesos(total_pesos)
    print(f"{etiqueta:<22}: US$ {formatear_decimal(dolares)}")
    print(f"{'':<24}dólar a {texto_valor_dolar(dolar)}")
    mostrar_aviso_respaldo(dolar)
