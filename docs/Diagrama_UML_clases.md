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
skinparam classAttributeIconSize 0
skinparam shadowing false
skinparam defaultFontName Arial
skinparam packageStyle folder
hide empty members
hide circle
skinparam linetype ortho
skinparam nodesep 60
skinparam ranksep 80



package models {
  abstract class Persona {
    - __rut: str
    - __nombre: str
    - __apellido: str
    - __telefono: str
    + {abstract} obtener_rol(): str
  }
  class Propietario {
    - __id_propietario: int
    - __comuna: str
    - __email: str
    - __mascotas: list[Mascota]
    + tiene_email(): bool
    + asociar_mascota(mascota: Mascota): None
    + obtener_historial_facturacion(): int
    + obtener_rol(): str
  }
  class Veterinario {
    - __id_veterinario: int
    - __especialidades: list[Especialidad]
    - __especies: list[Especie]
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
    - __id_especialidad: int
    - __nombre_especialidad: str
    - __es_quirurgica: bool
    - __atiende_exoticos: bool
  }
  class Especie {
    - __id_especie: int
    - __nombre_especie: str
    - __es_exotica: bool
    - __edad_geriatrica: int
  }
  class Mascota {
    - __id_mascota: int
    - __nombre: str
    - __fecha_nacimiento: date
    - __especie: Especie
    - __consultas: list[Consulta]
    + agregar_consulta(consulta: Consulta): None
    + calcular_edad(): int
    + es_paciente_geriatrico(): bool
  }
  class Consulta <<raíz del agregado>> {
    - __id_consulta: int
    - __fecha_consulta: date
    - __motivo: str
    - __valor_base: int
    - __veterinario: Veterinario
    - __detalles: tuple[DetalleConsulta, ...]
    - __estado: EstadoConsulta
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
  class DetalleConsulta {
    - __id_detalle: int
    - __diagnostico: str
    - __tratamiento: str
    - __recetas: list[RecetaMedica]
  }
  class RecetaMedica {
    - __id_receta_medica: int
    - __cantidad: int
    - __instrucciones: str
    - __medicamento: Medicamento
    - __precio_cobrado: int
    - __despachada: bool
    + calcular_subtotal(): int
  }
  class Medicamento {
    - __id_medicamento: int
    - __nombre_comercial: str
    - __precio: int
    - __stock: int
    + calcular_arancel_usd(dolar_actual: Divisa): Decimal
    + hay_stock_suficiente(cantidad: int): bool
    + descontar_stock(cantidad: int): None
  }
  class Divisa <<objeto de valor>> {
    - __codigo: str
    - __nombre: str
    - __valor: Decimal
    - __fecha: date
    + convertir_desde_pesos(monto_pesos: int): Decimal
  }
  class Clima <<objeto de valor>> {
    - __comuna: str
    - __temperatura_c: Decimal
    - __sensacion_termica_c: Decimal
    - __humedad: int
    - __condicion: str
    - __llueve: bool
    - __actualizado: datetime
    + es_riesgoso_para_braquicefalos(): bool
    + es_riesgoso_para_geriatricos(): bool
  }
  class Feriado <<objeto de valor>> {
    - __fecha: date
    - __nombre: str
    - __irrenunciable: bool
    + dias_que_faltan(hoy: date): int
  }
}

package dao {
  abstract class BaseDAO {
    - __conexion_db: ConexionDB
    + {abstract} crear_tabla(): None
  }
  class PropietarioDAO {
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
    + cargar_catalogo(especies: list[Especie]): None
    + listar_todas(): list[Especie]
    + obtener_por_id_estricto(id_especie: int): Especie
    + actualizar(especie: Especie): None
  }
  class EspecialidadDAO {
    + cargar_catalogo(especialidades: list[Especialidad]): None
    + listar_todas(): list[Especialidad]
    + obtener_por_id_estricto(id_especialidad: int): Especialidad
  }
  class MascotaDAO {
    + insertar(id_propietario: int, nombre: str, fecha_nacimiento: date, especie: Especie): Mascota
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
    + insertar(id_mascota: int, fecha_consulta: date, motivo: str, valor_base: int, veterinario: Veterinario): Consulta
    + listar_todas(): list[Consulta]
    + listar_por_mascota(id_mascota: int): list[Consulta]
    + listar_agendadas_desde(fecha: date): list[Consulta]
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
  }
  class DivisaDAO {
    + guardar(divisa: Divisa): None
    + obtener_por_codigo_estricto(codigo: str): Divisa
  }
}

package services {
  class BaseService
  class ServiciosClinica <<dataclass>> {
    + catalogo: CatalogoService
    + propietarios: PropietarioService
    + veterinarios: VeterinarioService
    + mascotas: MascotaService
    + farmacia: FarmaciaService
    + consultas: ConsultaService
  }
  class CatalogoService {
    + listar_especies(): list[Especie]
    + obtener_especie(id_especie: int): Especie
    + listar_especialidades(): list[Especialidad]
    + obtener_especialidad(id_especialidad: int): Especialidad
    + actualizar_edad_geriatrica_especie(id_especie: int, nueva_edad: int): Especie
  }
  class PropietarioService {
    + registrar_propietario(rut: str, nombre: str, apellido: str, telefono: str, comuna: str, email: str): Propietario
    + actualizar_propietario(id_propietario: int, rut: str, nombre: str, apellido: str, telefono: str, comuna: str, email: str): Propietario
    + eliminar_propietario(id_propietario: int): Propietario
    + listar_propietarios(): list[Propietario]
    + buscar_propietario_por_rut(rut: str): Propietario | None
    + obtener_historial_facturacion(id_propietario: int): int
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
  }
  class MascotaService {
    + registrar_mascota(nombre: str, fecha_nacimiento: date, id_especie: int, id_propietario: int): Mascota
    + actualizar_mascota(id_mascota: int, nombre: str, fecha_nacimiento: date, id_especie: int): Mascota
    + eliminar_mascota(id_mascota: int): Mascota
    + listar_mascotas(): list[Mascota]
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
  }
  class ConsultaService {
    + agendar_consulta(id_mascota: int, id_veterinario: int, fecha_consulta: date, motivo: str, valor_base: int, confirmar_feriado: bool): Consulta
    + agregar_detalle_consulta(id_consulta: int, diagnostico: str, tratamiento: str): DetalleConsulta
    + agregar_receta_a_consulta(id_consulta: int, id_medicamento: int, cantidad: int, instrucciones: str): RecetaMedica
    + modificar_receta_de_consulta(id_consulta: int, id_receta_medica: int, nueva_cantidad: int, nuevas_instrucciones: str): RecetaMedica
    + anular_receta_de_consulta(id_consulta: int, id_receta_medica: int): RecetaMedica
    + finalizar_consulta(id_consulta: int): Consulta
    + cancelar_consulta(id_consulta: int): Consulta
    + calcular_costo_consulta(id_consulta: int): int
    + listar_consultas(): list[Consulta]
    + revisar_consultas_en_feriados(): ConsultasEnFeriado
  }
  class DolarService {
    + obtener_dolar(): DolarObtenido
    + actualizar_dolar(): DolarObtenido
  }
  class ClimaService {
    + obtener_clima_sucursal(): Clima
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
  }
  class AlertasClima <<dataclass>> {
    + clima: Clima
    + posibles_braquicefalos: tuple[Mascota, ...]
    + geriatricos: tuple[Mascota, ...]
    + hay_alertas(): bool
  }
  class ConsultasEnFeriado <<dataclass>> {
    + en_feriado: tuple[tuple[Consulta, Feriado], ...]
    + sin_verificar: tuple[Consulta, ...]
  }
  class ResultadoAuditoria <<dataclass>> {
    + base_datos: EstadoServicio
    + dolar: EstadoServicio
    + clima: EstadoServicio
    + feriados: EstadoServicio
    + cantidad_operativos(): int
  }
  class EstadoServicio <<dataclass>> {
    + disponible: bool
    + milisegundos: int
  }
}

package clientes {
  class ClienteHTTP <<api externa>>
  class MindicadorCliente <<api externa>>
  class WeatherApiCliente <<api externa>>
  class FeriadosCliente <<api externa>>
}

package screens {
  class menu_principal_screen <<module>> {
    + iniciar_menu_principal(servicios: ServiciosClinica, servicio_dolar: DolarService, servicio_clima: ClimaService, servicio_feriados: FeriadoService, servicio_auditoria: AuditoriaService): None
    }
  class propietarios_screen <<module>> {
    + ejecutar_submenu_propietarios(servicio: PropietarioService, servicio_clima: ClimaService): None
    + subflujo_registrar / subflujo_ver_ficha / subflujo_editar / subflujo_eliminar
  }
  class veterinarios_screen <<module>> {
    + ejecutar_submenu_veterinarios(servicio: VeterinarioService, catalogo: CatalogoService): None
    + subflujo_registrar / subflujo_asignar_especie / subflujo_editar / subflujo_eliminar
  }
  class mascotas_screen <<module>> {
    + ejecutar_submenu_mascotas(servicio: MascotaService, catalogo: CatalogoService, propietarios: PropietarioService): None
    + subflujo_registrar / subflujo_ver_ficha / subflujo_editar / subflujo_eliminar
  }
  class farmacia_screen <<module>> {
    + ejecutar_submenu_farmacia(servicio: FarmaciaService, servicio_dolar: DolarService): None
    + subflujo_registrar / subflujo_actualizar_precio / subflujo_reponer_stock / subflujo_eliminar
  }
  class consultas_screen <<module>> {
    + ejecutar_submenu_consultas(servicios: ServiciosClinica, servicio_dolar: DolarService): None
    + subflujo_agendar / subflujo_iniciar_atencion / subflujo_recetas / subflujo_completar
  }
  class dolar_screen <<module>> {
    + subflujo_ver_dolar(servicio_dolar: DolarService): DolarObtenido | None
    + mostrar_total_en_dolares(servicio_dolar: DolarService, total_pesos: int): None
  }
  class clima_screen <<module>> {
    + mostrar_clima_del_propietario(servicio_clima: ClimaService, propietario: Propietario): None
  }
  class feriado_screen <<module>> {
    + subflujo_consultas_en_feriados(servicio: ConsultaService): None
  }
  class auditoria_screen <<module>> {
    + subflujo_auditoria(servicio_auditoria: AuditoriaService): ResultadoAuditoria
  }
}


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
  class ConfiguracionError <<exception>>
}
package utils {
  class validaciones <<utility>>
  class comunas <<utility>>
  class mensajes <<utility>>
  class utilidades <<utility>>
}

Persona <|-- Propietario
Persona <|-- Veterinario
Propietario "1" --> "*" Mascota : tiene
Mascota "*" --> "1" Especie : es de
Mascota "1" --> "*" Consulta : historial
Veterinario "*" --> "1..*" Especialidad : tiene
Veterinario "*" --> "*" Especie : habilitado para
Veterinario "*" -- "*" Mascota : atiende
Consulta "*" --> "1" Veterinario : la atiende
Consulta --> EstadoConsulta
Consulta "1" *-- "0..1" DetalleConsulta : agregado
DetalleConsulta "1" *-- "*" RecetaMedica : líneas de la receta
RecetaMedica "*" o-- "1" Medicamento : agregación
Medicamento ..> Divisa : usa para el precio en USD


BaseDAO <|-- PropietarioDAO
BaseDAO <|-- VeterinarioDAO
BaseDAO <|-- EspecieDAO
BaseDAO <|-- EspecialidadDAO
BaseDAO <|-- MascotaDAO
BaseDAO <|-- MedicamentoDAO
BaseDAO <|-- ConsultaDAO
BaseDAO <|-- DivisaDAO
BaseDAO --> ConexionDB
ConsultaDAO --> VeterinarioDAO
ConsultaDAO --> MedicamentoDAO
MascotaDAO ..> EspecieDAO
VeterinarioDAO ..> EspecialidadDAO
VeterinarioDAO ..> EspecieDAO
dao ..> models
dao ..> exceptions

' --- services
BaseService <|-- CatalogoService
BaseService <|-- PropietarioService
BaseService <|-- VeterinarioService
BaseService <|-- MascotaService
BaseService <|-- FarmaciaService
BaseService <|-- ConsultaService
ServiciosClinica o-- CatalogoService
ServiciosClinica o-- PropietarioService
ServiciosClinica o-- VeterinarioService
ServiciosClinica o-- MascotaService
ServiciosClinica o-- FarmaciaService
ServiciosClinica o-- ConsultaService
CatalogoService o-- EspecieDAO
CatalogoService o-- EspecialidadDAO
PropietarioService o-- PropietarioDAO
PropietarioService o-- MascotaDAO
PropietarioService o-- ConsultaDAO
VeterinarioService o-- VeterinarioDAO
VeterinarioService o-- CatalogoService
VeterinarioService o-- ConsultaDAO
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
ConsultaService o-- FeriadoService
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

' --- clientes (APIs externas)
MindicadorCliente o-- ClienteHTTP
WeatherApiCliente o-- ClienteHTTP
FeriadosCliente o-- ClienteHTTP
MindicadorCliente ..> Divisa
WeatherApiCliente ..> Clima
FeriadosCliente ..> Feriado
clientes ..> exceptions


menu_principal_screen ..> ServiciosClinica
menu_principal_screen ..> AuditoriaService
menu_principal_screen ..> propietarios_screen
menu_principal_screen ..> veterinarios_screen
menu_principal_screen ..> mascotas_screen
menu_principal_screen ..> farmacia_screen
menu_principal_screen ..> consultas_screen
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
dolar_screen ..> DolarService
clima_screen ..> ClimaService
feriado_screen ..> ConsultaService
feriado_screen ..> FeriadoService
auditoria_screen ..> AuditoriaService
screens ..> utilidades
screens ..> exceptions


VetCareError <|-- DatosInvalidosError
VetCareError <|-- ElementoDuplicadoError
VetCareError <|-- ElementoNoEncontradoError
VetCareError <|-- StockInsuficienteError
VetCareError <|-- OperacionInvalidaError
VetCareError <|-- PersistenciaError
PersistenciaError <|-- ReferenciaIntegridadError
VetCareError <|-- ServicioExternoError
VetCareError <|-- ConfiguracionError
models ..> validaciones
validaciones ..> comunas
Configuracion ..> validaciones
Configuracion ..> ConfiguracionError
@enduml
```