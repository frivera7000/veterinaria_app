"""
Datos de demostración (menú principal, opción 9).

Se cargan con los métodos PÚBLICOS de los servicios, como un usuario: pasan por
todas las validaciones (no es una puerta trasera).
"""

from datetime import date, timedelta

from services import ServiciosClinica

# IDs fijos de los catálogos precargados en el servicio
_PERRO, _GATO, _CONEJO, _HURON = 1, 2, 3, 8
_MEDICINA_GENERAL, _EXOTICOS = 1, 3
_BULLDOG_FRANCES, _GATO_MESTIZO = 102, 201
# NO ESPECIFICADA: tiene el mismo ID que su especie
_PERRO_SIN_RAZA, _CONEJO_SIN_RAZA = _PERRO, _CONEJO

# Feriados de Chile de fecha FIJA que no son irrenunciables (mes, día):
# Glorias Navales, Virgen del Carmen, Asunción, Todos los Santos, Inmaculada
_FERIADOS_FIJOS_NO_IRRENUNCIABLES = ((5, 21), (7, 16), (8, 15), (11, 1), (12, 8))


def fecha_feriado_de_demo(hoy: date) -> date:
    """El próximo feriado fijo NO irrenunciable desde hoy (incluido): sin
    internet, para que la demo siempre deje una consulta en feriado."""
    for anio in (hoy.year, hoy.year + 1):
        for mes, dia in _FERIADOS_FIJOS_NO_IRRENUNCIABLES:
            if date(anio, mes, dia) >= hoy:
                return date(anio, mes, dia)
    raise AssertionError("No se encontró un feriado")  # imposible: hay 5 por año


def hay_datos_cargados(servicios: ServiciosClinica) -> bool:
    """True si ya hay registros (el demo encima chocaría con duplicados)."""
    return bool(
        servicios.propietarios.listar_propietarios()
        or servicios.veterinarios.listar_veterinarios()
        or servicios.farmacia.listar_medicamentos()
    )


def cargar_datos_demo(servicios: ServiciosClinica) -> dict[str, int]:
    """Carga los datos y devuelve cuántos hay de cada tipo."""
    hoy = date.today()

    # --- Propietarios ---
    ana = servicios.propietarios.registrar_propietario(
        "12.345.678-5",
        "Ana",
        "Pérez",
        "912345678",
        "Los Ángeles",
        "ana.perez@example.com",
    )
    pedro = servicios.propietarios.registrar_propietario(
        "11111111-1", "Pedro", "Díaz", "998877665", "Nacimiento"  # sin email
    )

    # --- Veterinarios y especies que atienden ---
    carlos = servicios.veterinarios.registrar_veterinario(
        "87654321-4", "Carlos", "Soto", "987654321", [_MEDICINA_GENERAL]
    )
    # Luisa tiene DOS especialidades
    luisa = servicios.veterinarios.registrar_veterinario(
        "7654321-6", "Luisa", "Mora", "922222222", [_MEDICINA_GENERAL, _EXOTICOS]
    )
    for especie in (_PERRO, _GATO):
        servicios.veterinarios.asignar_especie_a_veterinario(
            carlos.id_veterinario, especie
        )
    for especie in (_CONEJO, _HURON):
        servicios.veterinarios.asignar_especie_a_veterinario(
            luisa.id_veterinario, especie
        )

    # --- Mascotas (Firulais es geriátrico: perro de más de 7 años) ---
    firulais = servicios.mascotas.registrar_mascota(
        "Firulais", date(2015, 3, 15), _BULLDOG_FRANCES, ana.id_propietario
    )
    luna = servicios.mascotas.registrar_mascota(
        "Luna", date(2022, 6, 10), _GATO_MESTIZO, ana.id_propietario
    )
    tambor = servicios.mascotas.registrar_mascota(
        "Tambor", date(2025, 1, 1), _CONEJO_SIN_RAZA, pedro.id_propietario
    )
    rocky = servicios.mascotas.registrar_mascota(
        "Rocky", date(2020, 8, 20), _PERRO_SIN_RAZA, pedro.id_propietario
    )

    # --- Farmacia (Ivermectina sin stock, para ver el aviso) ---
    amoxicilina = servicios.farmacia.registrar_medicamento(
        "Amoxicilina 500mg", 5000, 20
    )
    meloxicam = servicios.farmacia.registrar_medicamento("Meloxicam", 3000, 10)
    servicios.farmacia.registrar_medicamento("Ivermectina", 8000, 0)

    # --- Consultas en distintos estados, listas para seguir el flujo ---
    # confirmar_feriado=True: si hoy o en una semana es feriado, la demo
    # asume que hay quien atienda (si no, fallaría justo en un feriado)
    # 1. AGENDADA hoy: para probar "Iniciar atención"
    servicios.consultas.agendar_consulta(
        firulais.id_mascota,
        carlos.id_veterinario,
        hoy,
        "Control geriátrico",
        20000,
        confirmar_feriado=True,
    )
    # 2. AGENDADA en una semana, con la veterinaria de exóticos
    servicios.consultas.agendar_consulta(
        tambor.id_mascota,
        luisa.id_veterinario,
        hoy + timedelta(days=7),
        "Revisión dental",
        25000,
        confirmar_feriado=True,
    )
    # 3. EN_ATENCION con receta: para probar "Receta" y "Completar"
    cojera = servicios.consultas.agendar_consulta(
        rocky.id_mascota,
        carlos.id_veterinario,
        hoy,
        "Cojera pata trasera",
        18000,
        confirmar_feriado=True,
    )
    servicios.consultas.agregar_detalle_consulta(
        cojera.id_consulta, "Esguince leve", "Reposo y antiinflamatorio"
    )
    servicios.consultas.agregar_receta_a_consulta(
        cojera.id_consulta, meloxicam.id_medicamento, 2, "1 al día por 2 días"
    )
    # 4. AGENDADA en un feriado NO irrenunciable: aparece en el menú 3
    # "Agenda en feriados" para confirmar que hay quien atienda
    servicios.consultas.agendar_consulta(
        luna.id_mascota,
        carlos.id_veterinario,
        fecha_feriado_de_demo(hoy),
        "Vacuna antirrábica anual",
        15000,
        confirmar_feriado=True,
    )
    # 5. COMPLETADA con receta cobrada: la ficha de Ana muestra lo facturado,
    # el precio queda congelado y el stock de Amoxicilina baja (20 -> 18)
    otitis = servicios.consultas.agendar_consulta(
        firulais.id_mascota,
        carlos.id_veterinario,
        hoy,
        "Rasquido de orejas",
        15000,
        confirmar_feriado=True,
    )
    servicios.consultas.agregar_detalle_consulta(
        otitis.id_consulta, "Otitis externa", "Limpieza y antibiótico"
    )
    servicios.consultas.agregar_receta_a_consulta(
        otitis.id_consulta, amoxicilina.id_medicamento, 2, "1 cada 12 horas"
    )
    servicios.consultas.finalizar_consulta(otitis.id_consulta)
    # 6. CANCELADA: así se ven los 4 estados de la consulta
    control = servicios.consultas.agendar_consulta(
        rocky.id_mascota,
        carlos.id_veterinario,
        hoy + timedelta(days=3),
        "Control de vacunas",
        12000,
        confirmar_feriado=True,
    )
    servicios.consultas.cancelar_consulta(control.id_consulta)

    return {
        "propietarios": len(servicios.propietarios.listar_propietarios()),
        "veterinarios": len(servicios.veterinarios.listar_veterinarios()),
        "mascotas": len(servicios.mascotas.listar_mascotas()),
        "medicamentos": len(servicios.farmacia.listar_medicamentos()),
        "consultas": len(servicios.consultas.listar_consultas()),
    }
