"""
Datos de demostración (menú principal, opción 9).

Se cargan con los métodos PÚBLICOS de los servicios, como un usuario: pasan por
todas las validaciones (no es una puerta trasera).
"""

from datetime import date, timedelta

from models import Cita, MotivoCita
from services import ServiciosClinica
from services.cita_service import DOMINGO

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
    """El próximo feriado fijo NO irrenunciable DESPUÉS de hoy (hoy pueden no
    quedar horas) que no sea domingo. Sin internet."""
    # 3 años: alcanza aunque varios caigan en domingo
    for anio in range(hoy.year, hoy.year + 3):
        for mes, dia in _FERIADOS_FIJOS_NO_IRRENUNCIABLES:
            fecha = date(anio, mes, dia)
            if fecha > hoy and fecha.weekday() != DOMINGO:
                return fecha
    raise AssertionError("No se encontró un feriado")  # imposible: hay 5 por año


def reservar_de_demo(
    servicios: ServiciosClinica,
    rut: str,
    telefono: str,
    id_especie: int,
    motivo: MotivoCita,
    comentario: str,
    desde: date,
) -> Cita:
    """Reserva la primera hora libre desde ese día (si hoy ya cerró o es
    domingo, pasa al siguiente)."""
    fecha = desde
    while True:
        if fecha.weekday() != DOMINGO:
            for bloque in servicios.citas.horas_del_dia(fecha, id_especie):
                if bloque.disponible:
                    # confirmar_feriado: la demo asume que hay quien atienda
                    return servicios.citas.reservar(
                        rut,
                        telefono,
                        id_especie,
                        motivo,
                        comentario,
                        fecha,
                        bloque.hora,
                        confirmar_feriado=True,
                    )
        fecha += timedelta(days=1)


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
    # 1. AGENDADA (en espera): para probar "Iniciar atención"
    servicios.consultas.registrar_sin_hora(
        firulais.id_mascota, carlos.id_veterinario, "Control geriátrico", 20000
    )
    # 2. En espera, con la veterinaria de exóticos
    servicios.consultas.registrar_sin_hora(
        tambor.id_mascota, luisa.id_veterinario, "Revisión dental", 25000
    )
    # 3. EN_ATENCION con receta: para probar "Receta" y "Completar"
    cojera = servicios.consultas.registrar_sin_hora(
        rocky.id_mascota, carlos.id_veterinario, "Cojera pata trasera", 18000
    )
    servicios.consultas.agregar_detalle_consulta(
        cojera.id_consulta, "Esguince leve", "Reposo y antiinflamatorio"
    )
    servicios.consultas.agregar_receta_a_consulta(
        cojera.id_consulta, meloxicam.id_medicamento, 2, "1 al día por 2 días"
    )
    # 4. COMPLETADA con receta cobrada: la ficha de Ana muestra lo facturado,
    # el precio queda congelado y el stock de Amoxicilina baja (20 -> 18)
    otitis = servicios.consultas.registrar_sin_hora(
        firulais.id_mascota, carlos.id_veterinario, "Rasquido de orejas", 15000
    )
    servicios.consultas.agregar_detalle_consulta(
        otitis.id_consulta, "Otitis externa", "Limpieza y antibiótico"
    )
    servicios.consultas.agregar_receta_a_consulta(
        otitis.id_consulta, amoxicilina.id_medicamento, 2, "1 cada 12 horas"
    )
    servicios.consultas.finalizar_consulta(otitis.id_consulta)
    # 5. CANCELADA: así se ven los 4 estados de la consulta
    control = servicios.consultas.registrar_sin_hora(
        luna.id_mascota, carlos.id_veterinario, "Control de vacunas", 12000
    )
    servicios.consultas.cancelar_consulta(control.id_consulta)

    # --- Agenda (un RUT = una cita activa) ---
    # 1. Pedro, asignada, hoy si quedan horas: para probar "Recibir"
    de_pedro = reservar_de_demo(
        servicios, pedro.rut, pedro.telefono, _PERRO, MotivoCita.CONTROL, "", hoy
    )
    servicios.citas.asignar_veterinario(de_pedro.id_cita, carlos.id_veterinario)
    # 2. Alguien que nunca ha venido, por asignar: aviso del menú principal
    reservar_de_demo(
        servicios,
        "10000013-K",
        "944443333",
        _GATO,
        MotivoCita.ENFERMO,
        "No come hace dos días",
        hoy + timedelta(days=1),
    )
    # 3. Ana, en un feriado si hay uno antes del límite para reservar: aparece
    # en el menú 3 "Agenda en feriados". Si no, en un día cualquiera
    feriado = fecha_feriado_de_demo(hoy)
    if feriado > servicios.citas.ultima_fecha():
        feriado = hoy + timedelta(days=2)
    de_ana = reservar_de_demo(
        servicios,
        ana.rut,
        ana.telefono,
        _GATO,
        MotivoCita.VACUNA,
        "Antirrábica anual",
        feriado,
    )
    servicios.citas.asignar_veterinario(de_ana.id_cita, carlos.id_veterinario)

    return {
        "propietarios": len(servicios.propietarios.listar_propietarios()),
        "veterinarios": len(servicios.veterinarios.listar_veterinarios()),
        "mascotas": len(servicios.mascotas.listar_mascotas()),
        "medicamentos": len(servicios.farmacia.listar_medicamentos()),
        "consultas": len(servicios.consultas.listar_consultas()),
        "citas": 3,
    }
