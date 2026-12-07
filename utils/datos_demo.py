"""
Datos de demostración (menú principal, opción 6).

Se cargan con los métodos PÚBLICOS del servicio, como un usuario: pasan por
todas las validaciones (no es una puerta trasera).
"""

from datetime import date, timedelta
from typing import Dict

from services import ClinicaService

# IDs fijos de los catálogos precargados en el servicio
_PERRO, _GATO, _CONEJO, _HURON = 1, 2, 3, 8
_MEDICINA_GENERAL, _EXOTICOS = 1, 3


def hay_datos_cargados(servicio: ClinicaService) -> bool:
    """True si ya hay registros (el demo encima chocaría con duplicados)."""
    return bool(
        servicio.listar_propietarios()
        or servicio.listar_veterinarios()
        or servicio.listar_medicamentos()
    )


def cargar_datos_demo(servicio: ClinicaService) -> Dict[str, int]:
    """Carga los datos y devuelve cuántos hay de cada tipo."""
    hoy = date.today()

    # --- Propietarios ---
    ana = servicio.registrar_propietario(
        "12.345.678-5",
        "Ana",
        "Pérez",
        "912345678",
        "Los Ángeles",
        "ana.perez@gmail.com",
    )
    pedro = servicio.registrar_propietario(
        "11111111-1", "Pedro", "Díaz", "998877665", "Nacimiento"  # sin email
    )

    # --- Veterinarios y especies que atienden ---
    carlos = servicio.registrar_veterinario(
        "87654321-4", "Carlos", "Soto", "987654321", [_MEDICINA_GENERAL]
    )
    # Luisa tiene DOS especialidades
    luisa = servicio.registrar_veterinario(
        "7654321-6", "Luisa", "Mora", "922222222", [_MEDICINA_GENERAL, _EXOTICOS]
    )
    for especie in (_PERRO, _GATO):
        servicio.asignar_especie_a_veterinario(carlos.id_veterinario, especie)
    for especie in (_CONEJO, _HURON):
        servicio.asignar_especie_a_veterinario(luisa.id_veterinario, especie)

    # --- Mascotas (Firulais es geriátrico: perro de más de 7 años) ---
    firulais = servicio.registrar_mascota(
        "Firulais", date(2015, 3, 15), _PERRO, ana.id_propietario
    )
    servicio.registrar_mascota("Luna", date(2022, 6, 10), _GATO, ana.id_propietario)
    tambor = servicio.registrar_mascota(
        "Tambor", date(2025, 1, 1), _CONEJO, pedro.id_propietario
    )
    rocky = servicio.registrar_mascota(
        "Rocky", date(2020, 8, 20), _PERRO, pedro.id_propietario
    )

    # --- Farmacia (Ivermectina sin stock, para ver el aviso) ---
    servicio.registrar_medicamento("Amoxicilina 500mg", 5000, 20)
    meloxicam = servicio.registrar_medicamento("Meloxicam", 3000, 10)
    servicio.registrar_medicamento("Ivermectina", 8000, 0)

    # --- Consultas en distintos estados, listas para seguir el flujo ---
    # confirmar_feriado=True: si hoy o en una semana es feriado, la demo
    # asume que hay quien atienda (si no, fallaría justo en un feriado)
    # 1. AGENDADA hoy: para probar "Iniciar atención"
    servicio.agendar_consulta(
        firulais.id_mascota,
        carlos.id_veterinario,
        hoy,
        "Control geriátrico",
        20000,
        confirmar_feriado=True,
    )
    # 2. AGENDADA en una semana, con la veterinaria de exóticos
    servicio.agendar_consulta(
        tambor.id_mascota,
        luisa.id_veterinario,
        hoy + timedelta(days=7),
        "Revisión dental",
        25000,
        confirmar_feriado=True,
    )
    # 3. EN_ATENCION con receta: para probar "Receta" y "Completar"
    cojera = servicio.agendar_consulta(
        rocky.id_mascota,
        carlos.id_veterinario,
        hoy,
        "Cojera pata trasera",
        18000,
        confirmar_feriado=True,
    )
    servicio.agregar_detalle_consulta(
        cojera.id_consulta, "Esguince leve", "Reposo y antiinflamatorio"
    )
    servicio.agregar_receta_a_consulta(
        cojera.id_consulta, meloxicam.id_medicamento, 2, "1 al día por 2 días"
    )

    return {
        "propietarios": len(servicio.listar_propietarios()),
        "veterinarios": len(servicio.listar_veterinarios()),
        "mascotas": len(servicio.listar_mascotas()),
        "medicamentos": len(servicio.listar_medicamentos()),
        "consultas": len(servicio.listar_consultas()),
    }
