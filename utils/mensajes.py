"""
Mensajes que se repiten en varios archivos, escritos UNA sola vez: cambiar un
texto = cambiar una línea. Los que llevan {nombre} son plantillas y se usan
con .format(nombre=...). Un mensaje que se usa una sola vez se queda junto al
código que lo usa (así se lee sin saltar de archivo).
"""

# ----------------------------------------------------------------------
# PANTALLAS: menús y formularios
# ----------------------------------------------------------------------
SELECCIONE_OPCION = "Seleccione una opción: "
VOLVER_MENU_PRINCIPAL = "0. Volver al menú principal"
INDICACION_EDITAR = "Escriba el dato nuevo o presione Enter para mantenerlo."
PEDIR_RUT = "RUT (ej: 12.345.678-5): "
PEDIR_TELEFONO = "Teléfono (9 dígitos, ej: 912345678): "
PEDIR_ID_MASCOTA = "ID de la mascota: "
PEDIR_ID_VETERINARIO = "ID del veterinario: "
PEDIR_VALOR_BASE = "Valor base de la consulta en pesos (ej: 20000): "
PEDIR_ID_MEDICAMENTO = "ID del medicamento: "

# ----------------------------------------------------------------------
# PANTALLAS: resultados y avisos
# ----------------------------------------------------------------------
DATOS_GUARDADOS = "[OK] Datos guardados:"
CONFIRMAR_ELIMINAR = "¿Eliminarlo? No se puede deshacer"
NO_SE_ELIMINO = "No se eliminó nada."
NO_SE_GUARDO = "No se guardó ningún cambio. Intente nuevamente."
PROPIETARIO_NO_EXISTE_RUT = "[!] No existe un propietario con el RUT '{rut}'."
REGISTRADO_CON_ID = "\n[OK] {elemento} '{nombre}' registrado con ID {id}"
ELIMINADO = "\n[OK] {elemento} '{nombre}' eliminado."
ELIMINADA = "\n[OK] {elemento} '{nombre}' eliminada."

# ----------------------------------------------------------------------
# REGLAS DEL NEGOCIO (servicios y modelos)
# ----------------------------------------------------------------------
NO_SE_PUEDE_ELIMINAR = "No se puede eliminar a {nombre}: tiene {detalle}."
VETERINARIO_SIN_ESA_ESPECIALIDAD = "El veterinario no tiene esa especialidad."
TIPO_FERIADO = "feriado"
TIPO_FERIADO_IRRENUNCIABLE = "feriado irrenunciable"

# ----------------------------------------------------------------------
# PROGRAMA PRINCIPAL (main.py)
# ----------------------------------------------------------------------
SALIDA = "\n\nSaliendo de VetCare... Lo ya guardado se mantiene."
ERROR_INESPERADO = (
    "\n[!] Ocurrió un error inesperado y VetCare se cerró.\n"
    "    Lo ya guardado se mantiene; lo que estaba a medias no se guardó."
)

# ----------------------------------------------------------------------
# BASE DE DATOS (DAO y servicio). Sin detalles técnicos (CWE-209)
# ----------------------------------------------------------------------
NO_EXISTE_CON_ID = "{elemento} con ID {id} no existe."
ID_NO_ENTREGADO = "La base de datos no entregó el ID."
DATO_DANADO = "Hay un registro con datos dañados en la base de datos."
CITA_CAMBIO_EN_OTRA_VENTANA = "La cita cambió en otra ventana. Vuelva a abrirla."
HORA_NO_DISPONIBLE = "Las {hora:%H:%M} ya no están disponibles. Elija otra hora."
CONSULTA_CAMBIO_EN_OTRA_VENTANA = (
    "La consulta cambió en otra ventana. Vuelva a abrirla e intente de nuevo."
)
MASCOTA_DUPLICADA = "El propietario ya tiene una mascota con ese nombre y especie."
MEDICAMENTO_DUPLICADO = "Ya existe un medicamento con ese nombre."
PROPIETARIO_RUT_DUPLICADO = "Ya existe un propietario con ese RUT."
VETERINARIO_RUT_DUPLICADO = "Ya existe un veterinario con ese RUT."

# ----------------------------------------------------------------------
# APIS EXTERNAS Y CONFIGURACIÓN
# ----------------------------------------------------------------------
DATOS_MALOS_DE_SERVICIO = (
    "El servicio {servicio} respondió con datos incompletos o no válidos."
)
AYUDA_CONFIGURACION = "Copie .env.example como .env y complete sus datos."

# Recomendaciones numeradas de cada alerta climática
RAZA_NO_REGISTRADA = "raza no registrada. Si es bulldog, pug o persa, también."
RECOMENDACIONES_CALOR = (
    "Prohibir paseos en asfalto caliente y ejercicio intenso entre 11:00 y "
    "19:00 hrs.",
    "Disponer de agua fresca permanente y lugares ventilados con sombra.",
    "Ante respiración ruidosa o jadeo excesivo, aplicar paños tibios y acudir "
    "a urgencia.",
)
RECOMENDACIONES_FRIO = (
    "Mantener abrigo y una cama seca, lejos del suelo frío.",
    "Evitar paseos largos y bajo la lluvia.",
    "Ante cojera, rigidez o tos persistente, acudir a control veterinario.",
)
