# Diagrama de Clases UML - VetCare

Diagrama de clases del sistema en notación **UML 2.5**, escrito en código
**PlantUML**. Se abre con la extensión **Draw.io Integration** de Visual Studio
Code. Antes de editarlo desde la interfaz visual, guardar una copia de respaldo
de este archivo, porque Draw.io modifica la sintaxis del código.

- **Incluye** las carpetas de código que se ejecutan: `models`, `dao`,
  `services`, `screens`, `clientes`, `exceptions`, `database`, `config` y `utils`.
- **Excluye** `tests/`, `audit/`, `docs/` y `main.py` (orquestador raíz).
- **Detalle completo** en `models`, `dao`, `services` y `screens`;
  **detalle resumido** (clase + estereotipo) en `clientes`, `exceptions`,
  `database`, `config` y `utils`.

## Explicación del diagrama

El sistema Vetcare, en nuestro diagrama UML esta agrupado en cuadros que corresponde cada uno a una carpeta, también llamados paquetes, esto refleja que nuestro sistema esta separado en capas y que cada una tiene una sola tarea que cumplir.

El recorrido que realiza va en orden desde arriba hacia abajo, comenzando con que el usuario usa los menús del paquete screens, estas pantallas no tocan la base de datos si no que trabajan con la carpeta services, que aquí es donde se encuentran las reglas de negocio previamente programadas, estos servicios utilizan los DAO para ejecutar el CRUD según corresponda en el motor de la base de datos, en este caso se utilizó SQLite.

En el centro se encuentra el paquete models, encargado de las clases del negocio, las capas lo usan, pero models no sabe que existe una base de datos.

Aparte está “clientes”, encargado de consultar las tres APIs incluidas en nuestro sistema (el dólar, clima y feriados), el paquete config lee la clave del clima desde el archivo .env y finalmente exceptions y utils son usados por todas las capas, exceptions tiene errores propios del sistema y utils validaciones principalmente que son reutilizadas en diferentes secciones de Vetcare.

Podemos encontrar en el UML las siguientes relaciones entre clases:

- **Herencia:** Se evidencia en Propietario y Veterinario que heredan de Persona, clase abstracta que nos ayuda a no repetir atributos que ambos comparten.
- **Asociación:** Muestran principalmente que un objeto tiene el conocimiento del otro con una flecha normal además de mostrarnos multiplicidad (1..*, quiere decir uno o más o 0..1, cero o uno), esto se ve representado en todo el diagrama y sus asociaciones.
- **Composición:** Se representa con un rombo relleno, que quiere decir que una parte no existe sin el todo, como ocurre en detalle consulta y receta, que en este caso la segunda no debería existir si no existe un detalle ni una consulta.
- **Agregación:** Se representa como un rombo vacío, en este caso es lo contrario a la composición y se evidencia en que una receta utiliza medicamentos, pero estos siguen presentes en el inventario, aunque la receta se anule.
- **Dependencia:** Existe cuando una clase utiliza a otra para alguna función en específico como medicamento usa divisa para calcular el precio en dólares, además de que las pantallas dependen de los servicios.

## Código PlantUML

```plantuml
@startuml diagrama_clases_vetcare
title VetCare - Diagrama de Clases UML 2.5
' --- estilo del dibujo
skinparam classAttributeIconSize 0
skinparam shadowing false
skinparam defaultFontName Arial
skinparam packageStyle folder
hide empty members
hide circle
skinparam linetype ortho
skinparam nodesep 60
skinparam ranksep 80

' === models: dominio (clases del negocio, con sus atributos privados y su lógica)
package models {
  abstract class Persona <<abstract>> {
    - rut: str
    - nombre: str
    - apellido: str
    - telefono: str
    + {abstract} obtener_rol(): str
  }
  class Propietario {
    - id_propietario: int
    - comuna: str
    - email: str
    - mascotas: list[Mascota]
    + tiene_email(): bool
    + asociar_mascota(mascota: Mascota): None
    + obtener_historial_facturacion(): int
    + obtener_rol(): str
  }
  class Veterinario {
    - id_veterinario: int
    - especialidades: list[Especialidad]
    - especies: list[Especie]
    + tiene_especialidad(especialidad: Especialidad): bool
    + atiende_exoticos(): bool
    + agregar_especialidad(especialidad: Especialidad): None
    + quitar_especialidad(especialidad: Especialidad): None
    + agregar_especie_atendida(especie: Especie): None
    + puede_atender_especie(especie: Especie): bool
    + tiene_especies_exoticas(): bool
    + obtener_rol(): str
  }
  class Especialidad {
    - id_especialidad: int
    - nombre_especialidad: str
    - es_quirurgica: bool
    - atiende_exoticos: bool
  }
  class Especie {
    - id_especie: int
    - nombre_especie: str
    - es_exotica: bool
    - edad_geriatrica: int
  }
  class Raza {
    - id_raza: int
    - nombre_raza: str
    - especie: Especie
    - es_braquicefala: bool
    + esta_especificada(): bool
  }
  class Mascota {
    - id_mascota: int
    - nombre: str
    - fecha_nacimiento: date
    - raza: Raza
    + especie(): Especie
    - consultas: list[Consulta]
    + agregar_consulta(consulta: Consulta): None
    + calcular_edad(): int
    + es_paciente_geriatrico(): bool
  }
  class Consulta <<raíz del agregado>> {
    - id_consulta: int
    - fecha_consulta: date
    - motivo: str
    - valor_base: int
    - veterinario: Veterinario
    - detalles: list[DetalleConsulta]
    - estado: EstadoConsulta
    + tiene_detalle(): bool
    + puede_cambiar_a(nuevo_estado: EstadoConsulta): bool
    + puede_registrar_detalle(): bool
    + puede_modificar_recetas(): bool
    + medicamentos_sin_stock(): list[tuple[Medicamento, int]]
    + hay_stock_para_todas_las_recetas(): bool
    + cambiar_estado(nuevo_estado: EstadoConsulta): None
    + registrar_detalle(detalle: DetalleConsulta): None
    + agregar_receta(receta: RecetaMedica): None
    + modificar_receta(receta: RecetaMedica, nueva_cantidad: int, nuevas_instrucciones: str): None
    + anular_receta(receta: RecetaMedica): None
    + calcular_costo_medicamentos(): int
    + calcular_costo_total_consulta(): int
  }
  enum EstadoConsulta {
    AGENDADA
    EN_ATENCION
    COMPLETADA
    CANCELADA
  }
  class Cita {
    - id_cita: int
    - rut: str
    - telefono: str
    - especie: Especie
    - motivo: MotivoCita
    - comentario: str
    - fecha: date
    - hora: time
    - veterinarios: tuple[Veterinario, ...]
    - estado: EstadoCita
    + tiene_veterinario(): bool
    + describir_motivo(): str
  }
  enum EstadoCita {
    POR_ASIGNAR
    ASIGNADA
    RECIBIDA
    CANCELADA
  }
  enum MotivoCita {
    CONTROL
    VACUNA
    ENFERMO
    OTRO
  }
  class DetalleConsulta {
    - id_detalle: int
    - diagnostico: str
    - tratamiento: str
    - recetas: list[RecetaMedica]
  }
  class RecetaMedica {
    - id_receta_medica: int
    - cantidad: int
    - instrucciones: str
    - medicamento: Medicamento
    - precio_cobrado: int
    - despachada: bool
    + calcular_subtotal(): int
  }
  class Medicamento {
    - id_medicamento: int
    - nombre_comercial: str
    - precio: int
    - stock: int
    + calcular_arancel_usd(dolar_actual: Divisa): Decimal
    + hay_stock_suficiente(cantidad: int): bool
    + descontar_stock(cantidad: int): None
  }
  class Divisa <<objeto de valor>> {
    - codigo: str
    - nombre: str
    - valor: Decimal
    - fecha: date
    + convertir_desde_pesos(monto_pesos: int): Decimal
  }
  class Clima <<objeto de valor>> {
    - comuna: str
    - temperatura_c: Decimal
    - sensacion_termica_c: Decimal
    - humedad: int
    - condicion: str
    - llueve: bool
    - actualizado: datetime
    + es_riesgoso_para_braquicefalos(): bool
    + es_riesgoso_para_geriatricos(): bool
  }
  class Feriado <<objeto de valor>> {
    - fecha: date
    - nombre: str
    - irrenunciable: bool
    + dias_que_faltan(hoy: date): int
  }
}

' === dao: acceso a la base de datos (un DAO por tabla o agregado)
package dao {
  class "ayudantes" as ayudantes_dao <<utility>> {
    + {static} traducir_error(error: Exception, accion: str, duplicado: str | None, referencia: str | None): VetCareError
    + {static} construir(clase: type[T], valores: Any, datos: Any): T
    + {static} texto_a_fecha(texto: object): date
    + {static} texto_a_hora(texto: object): time
    + {static} es_id_posible(id_buscado: object): bool
    + {static} ids_en_json(ids: Iterable[object]): str
  }
  class PropietarioDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + insertar(rut: str, nombre: str, apellido: str, telefono: str, comuna: str, email: str): Propietario
    + listar_todos(): list[Propietario]
    + listar_por_ids(ids: Iterable[int]): list[Propietario]
    + obtener_por_id_estricto(id_propietario: int): Propietario
    + obtener_por_rut_estricto(rut: str): Propietario
    + existe_rut(rut: str): bool
    + actualizar(propietario: Propietario): None
    + eliminar(id_propietario: int): None
  }
  class VeterinarioDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + insertar(rut: str, nombre: str, apellido: str, telefono: str, especialidades: list[Especialidad]): Veterinario
    + agregar_especialidad(id_veterinario: int, id_especialidad: int): None
    + quitar_especialidad(id_veterinario: int, id_especialidad: int): None
    + asignar_especie(id_veterinario: int, id_especie: int): None
    + listar_todos(): list[Veterinario]
    + listar_por_ids(ids: Iterable[int]): list[Veterinario]
    + listar_por_especie(id_especie: int): list[Veterinario]
    + obtener_por_id_estricto(id_veterinario: int): Veterinario
    + obtener_por_rut_estricto(rut: str): Veterinario
    + existe_rut(rut: str): bool
    + actualizar(veterinario: Veterinario): None
    + eliminar(id_veterinario: int): None
  }
  class EspecieDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + cargar_catalogo(especies: list[Especie]): None
    + listar_todas(): list[Especie]
    + obtener_por_id_estricto(id_especie: int): Especie
    + actualizar(especie: Especie): None
  }
  class EspecialidadDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + cargar_catalogo(especialidades: list[Especialidad]): None
    + listar_todas(): list[Especialidad]
    + obtener_por_id_estricto(id_especialidad: int): Especialidad
  }
  class RazaDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + cargar_catalogo(razas: list[Raza]): None
    + listar_por_especie(id_especie: int): list[Raza]
    + obtener_por_id_estricto(id_raza: int): Raza
  }
  class MascotaDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + insertar(id_propietario: int, nombre: str, fecha_nacimiento: date, raza: Raza): Mascota
    + listar_todas(): list[Mascota]
    + listar_por_propietario(id_propietario: int): list[Mascota]
    + agrupar_por_propietario(): dict[int, list[Mascota]]
    + agrupar_por_consulta(ids_consulta: Iterable[int]): dict[int, tuple[int, Mascota]]
    + obtener_por_id_estricto(id_mascota: int): Mascota
    + obtener_id_propietario(id_mascota: int): int
    + existe_igual(id_propietario: int, nombre: str, id_especie: int): bool
    + actualizar(mascota: Mascota): None
    + eliminar(id_mascota: int): None
  }
  class MedicamentoDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + insertar(nombre_comercial: str, precio: int, stock: int): Medicamento
    + listar_todos(): list[Medicamento]
    + listar_por_ids(ids: Iterable[int]): list[Medicamento]
    + obtener_por_id_estricto(id_medicamento: int): Medicamento
    + obtener_por_nombre_estricto(nombre: str): Medicamento
    + existe_nombre(nombre: str): bool
    + buscar_por_termino(termino: str): list[Medicamento]
    + actualizar_precio(id_medicamento: int, precio: int): None
    + actualizar_nombre(id_medicamento: int, nombre: str): None
    + reponer_stock(id_medicamento: int, cantidad: int): None
    + eliminar(id_medicamento: int): None
  }
  class ConsultaDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + insertar(id_mascota: int, fecha_consulta: date, motivo: str, valor_base: int, veterinario: Veterinario): Consulta
    + insertar_de_cita(cita: Cita, id_mascota: int, valor_base: int): Consulta
    + listar_todas(): list[Consulta]
    + listar_por_mascota(id_mascota: int): list[Consulta]
    + listar_por_estados(estados: Iterable[EstadoConsulta]): list[Consulta]
    + agrupar_por_mascota_del_propietario(id_propietario: int): dict[int, list[Consulta]]
    + obtener_por_id_estricto(id_consulta: int): Consulta
    + contar_por_veterinario(id_veterinario: int): int
    + contar_recetas_con_medicamento(id_medicamento: int): int
    + registrar_detalle(id_consulta: int, diagnostico: str, tratamiento: str): DetalleConsulta
    + insertar_receta(id_detalle: int, cantidad: int, instrucciones: str, medicamento: Medicamento): RecetaMedica
    + actualizar_receta(receta: RecetaMedica): None
    + eliminar_receta(id_receta_medica: int): None
    + completar(consulta: Consulta): None
    + cancelar(id_consulta: int): None
    + agrupar_por_mascota(): dict[int, list[Consulta]]
  }
  class CitaDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + insertar(rut: str, telefono: str, especie: Especie, motivo: MotivoCita, comentario: str, fecha: date, hora: time, hoy: date): Cita
    + listar_por_fecha(fecha: date): list[Cita]
    + listar_por_asignar(desde: date): list[Cita]
    + listar_activas_por_rut(rut: str, desde: date): list[Cita]
    + listar_activas_desde(desde: date): list[Cita]
    + obtener_por_id_estricto(id_cita: int): Cita
    + listar_horas_llenas(fecha: date, id_especie: int): list[time]
    + listar_veterinarios_libres(cita: Cita): list[Veterinario]
    + contar_por_asignar(desde: date): int
    + contar_por_veterinario(id_veterinario: int): int
    + asignar_veterinario(id_cita: int, id_veterinario: int): None
    + cambiar_hora(id_cita: int, fecha: date, hora: time): None
    + cancelar(id_cita: int): None
  }
  class DivisaDAO {
    - conexion_db: ConexionDB
    + crear_tabla(): None
    + guardar(divisa: Divisa): None
    + obtener_por_codigo_estricto(codigo: str): Divisa
  }
}

' === services: reglas de negocio y casos de uso
package services {
  class ayudantes <<utility>> {
    + {static} buscar_o_none(leer: Callable, id_buscado: int): T | None
    + {static} obtener(leer: Callable, id_buscado: int, mensaje: str): T
    + {static} exigir_confirmacion_feriado(feriados: FeriadoService, fecha: date, confirmado: bool): None
    + {static} cambiar_datos_persona(persona: Persona, rut: str, nombre: str, apellido: str, telefono: str): None
  }
  class ServiciosClinica <<dataclass>> {
    + catalogo: CatalogoService
    + propietarios: PropietarioService
    + veterinarios: VeterinarioService
    + mascotas: MascotaService
    + farmacia: FarmaciaService
    + consultas: ConsultaService
    + citas: CitaService
  }
  class ServiciosExternos <<dataclass>> {
    + dolar: DolarService
    + clima: ClimaService
    + feriados: FeriadoService
    + auditoria: AuditoriaService
  }
  class CatalogoService {
    + listar_especies(): list[Especie]
    + obtener_especie(id_especie: int): Especie
    + listar_especialidades(): list[Especialidad]
    + obtener_especialidad(id_especialidad: int): Especialidad
    + actualizar_edad_geriatrica_especie(id_especie: int, nueva_edad: int): Especie
    + buscar_especie_por_id(id_especie: int): Especie | None
    + buscar_especialidad_por_id(id_especialidad: int): Especialidad | None
    + {static} crear_catalogo_especies(): list[Especie]
    + {static} crear_catalogo_especialidades(): list[Especialidad]
    + {static} crear_catalogo_razas(): list[Raza]
    + listar_razas_de(id_especie: int): list[Raza]
    + obtener_raza(id_raza: int): Raza
    + obtener_raza_no_especificada(id_especie: int): Raza
  }
  class PropietarioService {
    + registrar_propietario(rut: str, nombre: str, apellido: str, telefono: str, comuna: str, email: str): Propietario
    + actualizar_propietario(id_propietario: int, rut: str, nombre: str, apellido: str, telefono: str, comuna: str, email: str): Propietario
    + eliminar_propietario(id_propietario: int): Propietario
    + listar_propietarios(): list[Propietario]
    + buscar_propietario_por_rut(rut: str): Propietario | None
    + obtener_historial_facturacion(id_propietario: int): int
    + buscar_propietario_por_id(id_propietario: int): Propietario | None
    + {static} revisar_comuna(comuna: str): str
    + {static} buscar_comunas_parecidas(comuna: str): list[str]
  }
  class VeterinarioService {
    + registrar_veterinario(rut: str, nombre: str, apellido: str, telefono: str, ids_especialidades: list[int]): Veterinario
    + actualizar_veterinario(id_veterinario: int, rut: str, nombre: str, apellido: str, telefono: str): Veterinario
    + eliminar_veterinario(id_veterinario: int): Veterinario
    + listar_veterinarios(): list[Veterinario]
    + listar_veterinarios_que_atienden(id_especie: int): list[Veterinario]
    + agregar_especialidad_a_veterinario(id_veterinario: int, id_especialidad: int): Veterinario
    + quitar_especialidad_a_veterinario(id_veterinario: int, id_especialidad: int): Veterinario
    + asignar_especie_a_veterinario(id_veterinario: int, id_especie: int): Veterinario
    + buscar_veterinario_por_id(id_veterinario: int): Veterinario | None
    + buscar_veterinario_por_rut(rut: str): Veterinario | None
  }
  class MascotaService {
    + registrar_mascota(nombre: str, fecha_nacimiento: date, id_raza: int, id_propietario: int): Mascota
    + actualizar_mascota(id_mascota: int, nombre: str, fecha_nacimiento: date, id_raza: int): Mascota
    + eliminar_mascota(id_mascota: int): Mascota
    + listar_mascotas(): list[Mascota]
    + buscar_mascota_por_id(id_mascota: int): Mascota | None
  }
  class FarmaciaService {
    + registrar_medicamento(nombre_comercial: str, precio: int, stock: int): Medicamento
    + actualizar_precio_medicamento(id_medicamento: int, nuevo_precio: int): Medicamento
    + reponer_stock_medicamento(id_medicamento: int, cantidad: int): Medicamento
    + corregir_nombre_medicamento(id_medicamento: int, nuevo_nombre: str): Medicamento
    + eliminar_medicamento(id_medicamento: int): Medicamento
    + listar_medicamentos(): list[Medicamento]
    + buscar_medicamentos_parecidos(nombre: str): list[Medicamento]
    + {static} unidades_desconocidas(nombre: str): list[str]
    + buscar_medicamento_por_id(id_medicamento: int): Medicamento | None
    + buscar_medicamento_por_nombre(nombre: str): Medicamento | None
    + revisar_nombre_medicamento(nombre: str): str
  }
  class ConsultaService {
    + recibir_cita(id_cita: int, id_mascota: int, valor_base: int): Consulta
    + registrar_sin_hora(id_mascota: int, id_veterinario: int, motivo: str, valor_base: int): Consulta
    + agregar_detalle_consulta(id_consulta: int, diagnostico: str, tratamiento: str): DetalleConsulta
    + agregar_receta_a_consulta(id_consulta: int, id_medicamento: int, cantidad: int, instrucciones: str): RecetaMedica
    + modificar_receta_de_consulta(id_consulta: int, id_receta_medica: int, nueva_cantidad: int, nuevas_instrucciones: str): RecetaMedica
    + anular_receta_de_consulta(id_consulta: int, id_receta_medica: int): RecetaMedica
    + finalizar_consulta(id_consulta: int): Consulta
    + cancelar_consulta(id_consulta: int): Consulta
    + calcular_costo_consulta(id_consulta: int): int
    + listar_consultas(): list[Consulta]
    + buscar_consulta_por_id(id_consulta: int): Consulta | None
    + duenos_y_mascotas_de(consultas: list[Consulta]): dict[int, tuple[Propietario, Mascota]]
  }
  class CitaService {
    + ultima_fecha(): date
    + horas_del_dia(fecha: date, id_especie: int): list[HoraAgenda]
    + reservar(rut: str, telefono: str, id_especie: int, motivo: MotivoCita, comentario: str, fecha: date, hora: time, confirmar_feriado: bool): Cita
    + buscar_cita_activa(rut: str): Cita | None
    + listar_citas_del_dia(fecha: date): list[Cita]
    + consultar_feriado(fecha: date): Feriado | None
    + revisar_citas_en_feriados(): CitasEnFeriado
    + contar_por_asignar(): int
    + listar_por_asignar(): list[Cita]
    + listar_veterinarios_libres(id_cita: int): list[Veterinario]
    + asignar_veterinario(id_cita: int, id_veterinario: int): Cita
    + cambiar_hora(id_cita: int, fecha: date, hora: time, confirmar_feriado: bool): Cita
    + cancelar(id_cita: int): None
  }
  class DolarService {
    + obtener_dolar(): DolarObtenido
    + actualizar_dolar(): DolarObtenido
  }
  class ClimaService {
    + obtener_clima_sucursal(): Clima
    + actualizar_clima_sucursal(): Clima
    + revisar_clima_de(propietario: Propietario): AlertasClima
  }
  class FeriadoService {
    + feriados_del_anio(anio: int): list[Feriado]
    + proximo_feriado(): Feriado
    + actualizar_proximo_feriado(): Feriado
    + buscar_feriado(fecha: date): Feriado | None
  }
  class AuditoriaService {
    + revisar_conectividad(): ResultadoAuditoria
  }
  class DolarObtenido <<dataclass>> {
    + divisa: Divisa
    + es_respaldo: bool
    + motivo: str | None
  }
  class AlertasClima <<dataclass>> {
    + clima: Clima
    + riesgo_calor: tuple[Mascota, ...]
    + geriatricos: tuple[Mascota, ...]
    + hay_alertas(): bool
  }
  class HoraAgenda <<dataclass>> {
    + hora: time
    + disponible: bool
  }
  class CitasEnFeriado <<dataclass>> {
    + en_feriado: tuple[tuple[Cita, Feriado], ...]
    + sin_verificar: tuple[Cita, ...]
  }
  class ResultadoAuditoria <<dataclass>> {
    + revisado: datetime
    + base_datos: EstadoServicio
    + dolar: EstadoServicio
    + clima: EstadoServicio
    + feriados: EstadoServicio
    + valor_dolar: DolarObtenido | None
    + valor_clima: Clima | None
    + proximo_feriado: Feriado | None
    + estados(): tuple[EstadoServicio, ...]
    + cantidad_operativos(): int
  }
  class EstadoServicio <<dataclass>> {
    + disponible: bool
    + milisegundos: int
    + motivo: str | None
  }
}

' === clientes: consumo de las 3 APIs externas
package clientes {
  class ClienteHTTP <<api externa>>
  class MindicadorCliente <<api externa>> {
    + obtener_dolar(): Divisa
  }
  class WeatherApiCliente <<api externa>> {
    + obtener_clima(comuna: str): Clima
  }
  class FeriadosCliente <<api externa>> {
    + obtener_feriados(anio: int): list[Feriado]
  }
}

' === screens: menús de consola (módulos con funciones, no clases)
package screens {
  class menu_principal_screen <<module>> {
    + iniciar_menu_principal(servicios: ServiciosClinica, externos: ServiciosExternos): None
  }
  class propietarios_screen <<module>> {
    + ejecutar_submenu_propietarios(servicio: PropietarioService, servicio_clima: ClimaService): None
    + subflujo_registrar(servicio: PropietarioService): None
    + subflujo_ver_ficha(servicio: PropietarioService, servicio_clima: ClimaService): None
    + subflujo_editar(servicio: PropietarioService): None
    + subflujo_eliminar(servicio: PropietarioService): None
  }
  class veterinarios_screen <<module>> {
    + ejecutar_submenu_veterinarios(servicio: VeterinarioService, catalogo: CatalogoService): None
    + subflujo_registrar(servicio: VeterinarioService, catalogo: CatalogoService): None
    + subflujo_asignar_especie(servicio: VeterinarioService, catalogo: CatalogoService): None
    + subflujo_editar(servicio: VeterinarioService): None
    + subflujo_eliminar(servicio: VeterinarioService): None
  }
  class mascotas_screen <<module>> {
    + ejecutar_submenu_mascotas(servicio: MascotaService, catalogo: CatalogoService, propietarios: PropietarioService): None
    + subflujo_registrar(servicio: MascotaService, catalogo: CatalogoService, propietarios: PropietarioService): None
    + subflujo_ver_ficha(servicio: MascotaService): None
    + subflujo_editar(servicio: MascotaService, catalogo: CatalogoService): None
    + subflujo_eliminar(servicio: MascotaService): None
  }
  class farmacia_screen <<module>> {
    + ejecutar_submenu_farmacia(servicio: FarmaciaService, servicio_dolar: DolarService): None
    + subflujo_registrar(servicio: FarmaciaService): None
    + subflujo_actualizar_precio(servicio: FarmaciaService): None
    + subflujo_reponer_stock(servicio: FarmaciaService): None
    + subflujo_eliminar(servicio: FarmaciaService): None
  }
  class consultas_screen <<module>> {
    + ejecutar_submenu_consultas(servicios: ServiciosClinica, servicio_dolar: DolarService): None
    + subflujo_sin_hora(servicio: ConsultaService, mascotas_srv: MascotaService, veterinarios: VeterinarioService): None
    + subflujo_iniciar_atencion(servicio: ConsultaService): None
    + subflujo_recetas(servicio: ConsultaService, farmacia: FarmaciaService): None
    + subflujo_completar(servicio: ConsultaService): None
  }
  class agenda_screen <<module>> {
    + ejecutar_submenu_agenda(servicios: ServiciosClinica): None
    + subflujo_reservar(servicios: ServiciosClinica): None
    + subflujo_asignar(servicio: CitaService): None
    + subflujo_ver_dia(servicio: CitaService): None
    + subflujo_recibir(servicios: ServiciosClinica): None
    + subflujo_cambiar_hora(servicios: ServiciosClinica): None
    + subflujo_cambiar_veterinario(servicio: CitaService): None
    + subflujo_cancelar(servicio: CitaService): None
  }
  class dolar_screen <<module>> {
    + subflujo_ver_dolar(servicio_dolar: DolarService): DolarObtenido | None
    + mostrar_total_en_dolares(servicio_dolar: DolarService, total_pesos: int): None
  }
  class clima_screen <<module>> {
    + mostrar_clima_del_propietario(servicio_clima: ClimaService, propietario: Propietario): None
  }
  class feriado_screen <<module>> {
    + subflujo_citas_en_feriados(servicio: CitaService): None
    + preguntar_si_es_feriado(servicio: CitaService, fecha: date): bool | None
  }
  class auditoria_screen <<module>> {
    + subflujo_auditoria(servicio_auditoria: AuditoriaService): ResultadoAuditoria
  }
}

' === paquetes transversales (detalle resumido)
package database {
  class ConexionDB <<infraestructura>>
}
package config {
  class Configuracion <<configuración>>
}
package exceptions {
  class VetCareError <<exception>>
  class DatosInvalidosError <<exception>>
  class ElementoDuplicadoError <<exception>>
  class ElementoNoEncontradoError <<exception>>
  class StockInsuficienteError <<exception>>
  class OperacionInvalidaError <<exception>>
  class PersistenciaError <<exception>>
  class ReferenciaIntegridadError <<exception>>
  class ServicioExternoError <<exception>>
  class ErrorDeRed <<exception>>
  class ErrorHTTP <<exception>> {
    +codigo: int
  }
  class DatosExternosInvalidosError <<exception>>
  class ConfiguracionError <<exception>>
}
package utils {
  class validaciones <<utility>>
  class comunas <<utility>>
  class mensajes <<utility>>
  class utilidades <<utility>>
}

' --- relaciones del dominio (models)
Persona <|-- Propietario
Persona <|-- Veterinario
Propietario "1" --> "*" Mascota : tiene
Mascota "*" --> "1" Raza : es de
Raza "*" --> "1" Especie : pertenece a
Mascota "1" --> "*" Consulta : historial
Veterinario "*" --> "1..*" Especialidad : tiene
Veterinario "*" --> "*" Especie : habilitado para
Veterinario "*" -- "*" Mascota : /atiende (vía Consulta)
Consulta "*" --> "1" Veterinario : la atiende
Consulta "*" --> "1" EstadoConsulta : estado
Consulta "1" *-- "0..1" DetalleConsulta : contiene (raíz del agregado)
DetalleConsulta "1" *-- "*" RecetaMedica : líneas de la receta
RecetaMedica "*" o-- "1" Medicamento : usa
Medicamento ..> Divisa : usa para el precio en USD
Cita "*" --> "1" Especie : animal que viene
Cita "*" --> "0..1" Veterinario : asignado a
Cita "*" --> "1" EstadoCita : estado
Cita "*" --> "1" MotivoCita : motivo

' --- relaciones de la capa dao
PropietarioDAO --> ConexionDB
PropietarioDAO ..> ayudantes_dao
VeterinarioDAO --> ConexionDB
VeterinarioDAO ..> ayudantes_dao
EspecieDAO --> ConexionDB
EspecieDAO ..> ayudantes_dao
EspecialidadDAO --> ConexionDB
EspecialidadDAO ..> ayudantes_dao
RazaDAO --> ConexionDB
RazaDAO ..> ayudantes_dao
RazaDAO ..> EspecieDAO
MascotaDAO --> ConexionDB
MascotaDAO ..> ayudantes_dao
MedicamentoDAO --> ConexionDB
MedicamentoDAO ..> ayudantes_dao
ConsultaDAO --> ConexionDB
ConsultaDAO ..> ayudantes_dao
CitaDAO --> ConexionDB
CitaDAO ..> ayudantes_dao
CitaDAO --> VeterinarioDAO
CitaDAO ..> EspecieDAO
DivisaDAO --> ConexionDB
DivisaDAO ..> ayudantes_dao
ConsultaDAO --> VeterinarioDAO
ConsultaDAO --> MedicamentoDAO
MascotaDAO ..> EspecieDAO
MascotaDAO ..> RazaDAO
VeterinarioDAO ..> EspecialidadDAO
VeterinarioDAO ..> EspecieDAO
dao ..> models
dao ..> exceptions

' --- relaciones de la capa services
CatalogoService ..> ayudantes
PropietarioService ..> ayudantes
VeterinarioService ..> ayudantes
MascotaService ..> ayudantes
FarmaciaService ..> ayudantes
ConsultaService ..> ayudantes
CitaService ..> ayudantes
ServiciosClinica o-- CatalogoService
ServiciosClinica o-- PropietarioService
ServiciosClinica o-- VeterinarioService
ServiciosClinica o-- MascotaService
ServiciosClinica o-- FarmaciaService
ServiciosClinica o-- ConsultaService
ServiciosClinica o-- CitaService
ServiciosExternos o-- DolarService
ServiciosExternos o-- ClimaService
ServiciosExternos o-- FeriadoService
ServiciosExternos o-- AuditoriaService
CatalogoService o-- EspecieDAO
CatalogoService o-- EspecialidadDAO
CatalogoService o-- RazaDAO
PropietarioService o-- PropietarioDAO
PropietarioService o-- MascotaDAO
PropietarioService o-- ConsultaDAO
VeterinarioService o-- VeterinarioDAO
VeterinarioService o-- CatalogoService
VeterinarioService o-- ConsultaDAO
VeterinarioService o-- CitaDAO
MascotaService o-- MascotaDAO
MascotaService o-- CatalogoService
MascotaService o-- PropietarioDAO
MascotaService o-- ConsultaDAO
FarmaciaService o-- MedicamentoDAO
FarmaciaService o-- ConsultaDAO
ConsultaService o-- ConsultaDAO
ConsultaService o-- MascotaDAO
ConsultaService o-- VeterinarioDAO
ConsultaService o-- MedicamentoDAO
ConsultaService o-- PropietarioDAO
ConsultaService o-- CitaDAO
CitaService o-- CitaDAO
CitaService o-- VeterinarioDAO
CitaService o-- CatalogoService
CitaService o-- FeriadoService
DolarService o-- MindicadorCliente
DolarService o-- DivisaDAO
ClimaService o-- WeatherApiCliente
FeriadoService o-- FeriadosCliente
AuditoriaService --> ConexionDB
AuditoriaService o-- DolarService
AuditoriaService o-- ClimaService
AuditoriaService o-- FeriadoService
services ..> models
services ..> exceptions

' --- relaciones de la capa clientes (APIs externas)
MindicadorCliente o-- ClienteHTTP
WeatherApiCliente o-- ClienteHTTP
FeriadosCliente o-- ClienteHTTP
MindicadorCliente ..> Divisa
WeatherApiCliente ..> Clima
FeriadosCliente ..> Feriado
clientes ..> exceptions

' --- relaciones de la capa screens
menu_principal_screen ..> ServiciosClinica
menu_principal_screen ..> ServiciosExternos
menu_principal_screen ..> propietarios_screen
menu_principal_screen ..> veterinarios_screen
menu_principal_screen ..> mascotas_screen
menu_principal_screen ..> farmacia_screen
menu_principal_screen ..> consultas_screen
menu_principal_screen ..> agenda_screen
menu_principal_screen ..> feriado_screen
menu_principal_screen ..> auditoria_screen
menu_principal_screen ..> dolar_screen
menu_principal_screen ..> clima_screen
propietarios_screen ..> PropietarioService
propietarios_screen ..> clima_screen
veterinarios_screen ..> VeterinarioService
veterinarios_screen ..> CatalogoService
mascotas_screen ..> MascotaService
mascotas_screen ..> CatalogoService
mascotas_screen ..> PropietarioService
farmacia_screen ..> FarmaciaService
farmacia_screen ..> DolarService
consultas_screen ..> ServiciosClinica
consultas_screen ..> DolarService
agenda_screen ..> ServiciosClinica
agenda_screen ..> CitaService
agenda_screen ..> feriado_screen
agenda_screen ..> mascotas_screen
agenda_screen ..> propietarios_screen
dolar_screen ..> DolarService
clima_screen ..> ClimaService
feriado_screen ..> CitaService
feriado_screen ..> FeriadoService
auditoria_screen ..> AuditoriaService
screens ..> utilidades
screens ..> exceptions

' --- jerarquía de excepciones (ValueError es la excepción estándar de Python)
class ValueError <<excepción de Python>>
VetCareError <|-- DatosInvalidosError
ValueError <|-- DatosInvalidosError
VetCareError <|-- ElementoDuplicadoError
VetCareError <|-- ElementoNoEncontradoError
VetCareError <|-- StockInsuficienteError
VetCareError <|-- OperacionInvalidaError
VetCareError <|-- PersistenciaError
PersistenciaError <|-- ReferenciaIntegridadError
VetCareError <|-- ServicioExternoError
ServicioExternoError <|-- ErrorDeRed
ServicioExternoError <|-- ErrorHTTP
ServicioExternoError <|-- DatosExternosInvalidosError
VetCareError <|-- ConfiguracionError

' --- uso de utils y config
models ..> validaciones
validaciones ..> comunas
Configuracion ..> validaciones
Configuracion ..> ConfiguracionError

' --- dependencias entre paquetes (según los import del código)
screens ..> models
services ..> utils
dao ..> utils
clientes ..> utils
database ..> exceptions
utils ..> exceptions
@enduml
```