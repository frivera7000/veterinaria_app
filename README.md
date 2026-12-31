# VetCare — Sistema de Gestión de Clínica Veterinaria (CLI)

Sistema de consola en **Python** para administrar una clínica veterinaria:
propietarios, veterinarios, mascotas, **agenda de horas**, farmacia, consultas
médicas con diagnóstico y receta, y facturación. Está construido con **arquitectura en
capas** (Presentación, Servicio, Acceso a Datos, Modelo y Persistencia), usa
**SQLite3** como base de datos relacional y aplica **POO estricta**
(encapsulamiento, herencia, clases abstractas, invariantes en los setters),
**transacciones atómicas**, **traducción de excepciones por capa** y
**defensa en profundidad contra la inyección SQL** y otras entradas maliciosas.

Además consume **tres APIs externas** con `requests`: el **dólar del día**
(mindicador.cl), para mostrar precios y totales en dólares; el **clima en
vivo** (WeatherAPI.com) de la sucursal y de la comuna de cada propietario,
con **alertas preventivas** para sus mascotas; y los **feriados oficiales de
Chile** (api.boostr.cl), para avisar al reservar en un feriado y listar las
horas que hay que confirmar. Si internet falla, el programa sigue
funcionando, y la opción **Auditoría y estado de conectividad** revisa en el
momento si la base de datos y las tres APIs responden.

El código pasó por una **auditoría de seguridad estática (SAST)** contra el
OWASP Top 10:2021; el informe está en
[`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md).

> Dependencias externas: `requests` y `python-dotenv`; el resto es la
> biblioteca estándar de Python.

---

## Índice

- [Requerimientos Funcionales y No Funcionales (FURPS+)](#requerimientos-funcionales-y-no-funcionales-furps)
   - [Requerimientos Funcionales (RF)](#requerimientos-funcionales-rf)
   - [Requerimientos No Funcionales (FURPS+)](#requerimientos-no-funcionales-furps)
   - [Matriz de Auditoría Crítica de Respuestas de IA](#matriz-de-auditoría-crítica-de-respuestas-de-ia)
- [Metodología de Trabajo](#metodología-de-trabajo)
   - [Roles del Equipo](#roles-del-equipo)
   - [Planificación de Sprints (Sprint Backlog)](#planificación-de-sprints-sprint-backlog)
   - [Product Backlog (Historias de Usuario)](#product-backlog-historias-de-usuario)
   - [Matriz de trazabilidad](#matriz-de-trazabilidad)
   - [Correcciones después de la revisión](#correcciones-después-de-la-revisión)
- [Reglas de Negocio, Invariantes y Decisiones de Diseño](#reglas-de-negocio-invariantes-y-decisiones-de-diseño)
   - [Reglas de negocio](#reglas-de-negocio)
   - [Encapsulamiento y reutilización](#encapsulamiento-y-reutilización)
   - [Decisiones de diseño (y por qué)](#decisiones-de-diseño-y-por-qué)
- [Diagramas de Procesos (BPMN 2.0)](#diagramas-de-procesos-bpmn-20)
1. [Arquitectura del Proyecto](#1-arquitectura-del-proyecto)
   - [Integración con APIs externas](#integración-con-apis-externas)
   - [Alertas climáticas preventivas](#alertas-climáticas-preventivas)
   - [Catálogo de comunas](#catálogo-de-comunas)
   - [Agenda de horas](#agenda-de-horas)
   - [Feriados oficiales (API 3)](#feriados-oficiales-api-3)
   - [Auditoría y estado de conectividad (opción 4)](#auditoría-y-estado-de-conectividad-opción-4)
2. [Seguridad y Prevención de SQL Injection (OWASP A03)](#2-seguridad-y-prevención-de-sql-injection-owasp-a03)
   - [El riesgo: inyección SQL por concatenación (f-strings)](#el-riesgo-inyección-sql-por-concatenación-f-strings)
   - [La solución: consultas parametrizadas](#la-solución-consultas-parametrizadas)
   - [Búsquedas parciales seguras (`LIKE ? ESCAPE`)](#búsquedas-parciales-seguras-like--escape)
   - [Cómo se comprueba](#cómo-se-comprueba)
   - [Otras medidas de seguridad](#otras-medidas-de-seguridad)
   - [Auditoría de seguridad del código (`audit/`)](#auditoría-de-seguridad-del-código-audit)
3. [Flujo y Manejo de Excepciones por Capas](#3-flujo-y-manejo-de-excepciones-por-capas)
4. [Requisitos e Importaciones](#4-requisitos-e-importaciones)
5. [Estructura del Repositorio](#5-estructura-del-repositorio)
6. [Diagramas UML (PlantUML)](#6-diagramas-uml-plantuml)
7. [Módulos, Clases y Funciones](#7-módulos-clases-y-funciones)
8. [Guía de Uso y Ejecución](#8-guía-de-uso-y-ejecución)
9. [Mejoras Futuras](#9-mejoras-futuras)
10. [Soporte de Inteligencia Artificial](#10-soporte-de-inteligencia-artificial)

---

## Requerimientos Funcionales y No Funcionales (FURPS+)

Antes del sistema, la clínica registraba fichas y cobros de forma manual,
sin control del stock de medicamentos ni trazabilidad de las consultas.
Tampoco contaba con información del clima para prevenir riesgos en mascotas
sensibles, ni con el valor del dólar para informar precios, ni con un aviso
al reservar en días feriados. Además, los datos de los clientes debían
protegerse frente a entradas maliciosas.

A partir de ese análisis se definieron los requerimientos del sistema. Cada
requerimiento se redactó para ser **medible y verificable**: indica qué debe
ocurrir, qué ocurre si algo falla y con qué **prueba automatizada** del
proyecto se comprueba. De esta forma, cada requerimiento puede rastrearse
hasta el código que lo implementa (columna *Módulos / Clases*) y hasta el
test que lo valida (columna *Criterio de medición*).

**Necesidades de la clínica y requerimientos que las resuelven:**

| Necesidad detectada en el análisis | Requerimientos que la resuelven | Historias de usuario |
|---|---|---|
| Fichas de propietarios, veterinarios y mascotas llevadas a mano (datos repetidos o mal escritos) | RF-01, RF-04, RF-06, RF-07 | HU-01, HU-02, HU-03 |
| Cobros hechos a mano: no se sabía cuánto costaba una consulta ni cuánto había pagado cada cliente | RF-03, RF-17 | HU-01, HU-06 |
| Sin control del stock de medicamentos | RF-08, RF-09, RF-10, RF-16 | HU-04, HU-06 |
| Sin trazabilidad de las consultas (quién atendió, qué se diagnosticó y qué se recetó) | RF-02, RF-05, RF-15, RF-21 | HU-01, HU-02, HU-06, HU-11 |
| Horas anotadas a mano: dos pacientes a la misma hora, o un veterinario que no atiende ese animal | RF-13, RF-20, RF-22 | HU-05, HU-11 |
| Sin información del clima para prevenir riesgos en mascotas sensibles | RF-18 | HU-08 |
| Sin el valor del dólar para informar precios | RF-11, RF-12 | HU-07 |
| Sin aviso al reservar en días feriados | RF-14 | HU-09 |
| Datos de los clientes expuestos a entradas maliciosas | RNF-F01, RNF-F02, RNF-F03, RNF-F04 | — |
| Dependencia de servicios externos (APIs) que pueden fallar | RF-19, RNF-R03 | HU-10 |

Cada uno de los 22 RF responde al menos a una de estas necesidades, y cada
necesidad queda cubierta por al menos un requerimiento.

**Prioridad:** **Alta** = sin esto la clínica no puede operar (CRUD, agenda y consultas);
**Media** = agrega valor, pero el sistema funciona sin él (APIs, ayudas);
**Baja** = apoyo (diagnóstico).

### Requerimientos Funcionales (RF)

| ID | Área | Requerimiento funcional medible y verificable | Criterio de medición objetiva | Prioridad | Módulos / Clases |
|---|---|---|---|---|---|
| RF-01 | Registro de propietarios | Al registrar un propietario, el sistema debe validar que el RUT tenga dígito verificador correcto (módulo 11) y sin espacios internos, que el teléfono tenga 9 dígitos y que la comuna sea una de las 346 comunas de Chile. Si un dato falla, debe lanzar `DatosInvalidosError` sin guardar nada ni gastar un ID. | **Transaccional:** `test_rut_invalido` rechaza el 100 % de los casos incompletos o maliciosos (`"12345678-9"`, `"1234-5"`, `"12 345 678-5"`, dígitos árabes o de ancho completo) y `test_registro_fallido_no_guarda_ni_gasta_id` comprueba que la BD queda intacta. | Alta | `Propietario`, `utils/validaciones.py`, `utils/comunas.py`, `PropietarioService`, `PropietarioDAO`, `propietarios_screen.py` |
| RF-02 | Eliminar propietarios | Al eliminar un propietario, el sistema debe impedirlo si tiene mascotas registradas e indicar cuáles son. | **Booleano:** `test_no_se_elimina_con_mascotas`: el error nombra a la mascota "Luna" y el propietario sigue existiendo. | Alta | `PropietarioService`, `PropietarioDAO` (FK como segunda barrera) |
| RF-03 | Ficha integral y facturación del propietario | Al ver la ficha de un propietario, el sistema debe mostrar sus datos, sus mascotas y el total facturado, sumando **solo** las consultas COMPLETADAS de todas sus mascotas. | **Numérico:** `test_historial_suma_solo_consultas_completadas`: con consultas completadas de $25.000 y $10.000, una cancelada de $99.000 y una en espera de $50.000, el total es exactamente **$35.000**. | Alta | `Propietario`, `PropietarioService.obtener_historial_facturacion`, `propietarios_screen.py` |
| RF-04 | Registro de veterinarios | Al registrar un veterinario, el sistema debe exigir al menos una especialidad del catálogo y un RUT que no esté repetido entre veterinarios. | **Transaccional:** `test_lista_de_especialidades_invalida`, `test_rut_duplicado` y `test_registro_fallido_no_gasta_id`. | Alta | `Veterinario`, `Especialidad`, `VeterinarioService`, `VeterinarioDAO`, `veterinarios_screen.py` |
| RF-05 | Especies exóticas | Al asignar una especie exótica (por ejemplo, conejo) a un veterinario, el sistema debe exigir que tenga al menos una especialidad habilitada para exóticos; si no la tiene, debe rechazar la asignación sin modificar al veterinario. | **Booleano:** `test_especie_exotica_a_veterinario_general_se_rechaza`: lanza `OperacionInvalidaError` y la lista de especies del veterinario sigue vacía. | Alta | `Veterinario.atiende_exoticos`, `Especie`, `VeterinarioService`, `CatalogoService` |
| RF-06 | Registro de mascotas | Al registrar una mascota, el sistema debe rechazar que un mismo dueño tenga dos mascotas con el mismo nombre y la misma especie (sin importar mayúsculas ni espacios) y rechazar una fecha de nacimiento futura. | **Transaccional:** `test_mismo_dueno_misma_especie_mismo_nombre`, `test_duplicado_con_ene_y_espacios_al_medio` y `test_fecha_nacimiento_invalida`. | Alta | `Mascota`, `MascotaService`, `MascotaDAO`, `mascotas_screen.py` |
| RF-07 | Paciente geriátrico | Al consultar una mascota, el sistema debe calcular su edad e indicar si es geriátrica según la edad definida para su especie (perro: desde los 7 años), la cual se puede modificar. | **Numérico:** `test_paciente_geriatrico`: perro de 6 años → `False`, de 7 → `True`; `test_cambiar_edad_cambia_quien_es_geriatrico`: con el umbral en 3, un perro de 3 años pasa a ser geriátrico. | Media | `Mascota.es_paciente_geriatrico`, `Especie`, `CatalogoService`, `EspecieDAO` |
| RF-08 | Registro de medicamentos | Al registrar un medicamento, el sistema debe guardar su nombre en MAYÚSCULAS y rechazarlo si ya existe, aunque esté escrito con otras mayúsculas o espacios. | **Transaccional:** `test_nombre_duplicado`: "Amoxicilina", "AMOXICILINA" y "  amoxicilina  " se rechazan y queda **1** solo registro. | Alta | `Medicamento`, `FarmaciaService`, `MedicamentoDAO`, `farmacia_screen.py` |
| RF-09 | Nombres de medicamentos mal escritos | Al escribir el nombre de un medicamento, el sistema debe sugerir los nombres parecidos ya registrados (similitud ≥ 0,8) y avisar si una unidad de medida no es conocida. | **Booleano:** `test_sugiere_parecidos_pero_no_iguales_ni_distintos`: "AMOXISILINA" sugiere "AMOXICILINA" e "IBUPROFENO" no sugiere nada; `test_avisa_unidades_desconocidas`: "500M" genera aviso y "500MG" no. | Media | `FarmaciaService.buscar_medicamentos_parecidos`, `FarmaciaService.unidades_desconocidas`, `farmacia_screen.py` |
| RF-10 | Proteger el historial de farmacia | Al eliminar un medicamento o corregir su nombre, el sistema debe impedirlo si el medicamento aparece en alguna receta. | **Booleano:** `test_no_se_elimina_si_esta_recetado`, `test_no_se_elimina_si_ya_se_cobro` y `test_no_se_corrige_si_esta_en_una_receta`. | Alta | `FarmaciaService`, `ConsultaDAO.contar_recetas_con_medicamento`, `MedicamentoDAO` (FK) |
| RF-11 | Conversión de fármacos a dólares (API 1) | Al ver el detalle de un medicamento, el sistema debe obtener el dólar desde mindicador.cl y calcular **en memoria** el precio en USD (precio en pesos ÷ dólar, redondeado a 2 decimales), sin guardar ese valor en la BD. | **Métrico:** `test_precio_en_dolares_exacto`: un fármaco de $14.200 con dólar a $946,80 da exactamente **US$ 15,00**; `test_camino_completo_sqlite_objeto_usd` y `test_no_cambia_el_precio_en_pesos`: la tabla MEDICAMENTO conserva solo el precio en pesos. | Media | `Medicamento.calcular_arancel_usd`, `Divisa`, `MindicadorCliente`, `DolarService`, `farmacia_screen.py` |
| RF-12 | Dólar sin conexión (API 1) | Si mindicador.cl no responde, el sistema debe usar el último valor del dólar guardado en la BD y avisar que es un respaldo. | **Booleano:** `test_sin_internet_usa_el_guardado_y_avisa`: `es_respaldo = True` con el valor guardado ($1.000 del 01-12). | Media | `DolarService`, `DivisaDAO`, `dolar_screen.py` |
| RF-13 | Reservar una hora | Al reservar, el sistema debe pedir solo RUT, teléfono, animal y motivo (quien reserva puede no estar registrado) y ofrecer bloques de 30 minutos, de lunes a sábado de 9:00 a 19:00, dentro de este mes y los dos siguientes. Una hora sin cupo, según cuántos veterinarios atienden ese animal, no se puede elegir, y un RUT solo puede tener una hora activa. Si algo falla, no debe guardar nada. | **Numérico / Transaccional:** `test_dos_veterinarios_dos_cupos` (con 2 veterinarios, la tercera reserva a la misma hora se rechaza), `test_domingo_y_fechas_pasadas_no_se_atienden`, `test_se_reserva_este_mes_y_los_dos_siguientes`, `test_un_rut_solo_tiene_una_cita_activa` y `test_datos_invalidos_no_guardan_nada`. | Alta | `Cita`, `CitaService.reservar`, `CitaDAO`, `agenda_screen.py` |
| RF-14 | Feriados al reservar (API 3) | Al reservar o cambiar una hora a una fecha que es feriado según api.boostr.cl, el sistema debe pedir confirmación; si no se confirma, no debe guardar nada. Sin internet, debe reservar igual mostrando un aviso. | **Transaccional:** `test_feriado_pide_confirmacion` y `test_sin_internet_se_reserva_igual`. | Media | `FeriadoService`, `FeriadosCliente`, `CitaService`, `agenda_screen.py`, `feriado_screen.py` |
| RF-15 | Atención y receta | Al iniciar la atención, el sistema debe registrar el diagnóstico una sola vez y pasar la consulta a EN_ATENCION; solo en ese estado se pueden agregar, modificar o quitar medicamentos de la receta. | **Booleano:** `test_registrar_detalle_inicia_la_atencion`, `test_detalle_se_registra_una_sola_vez`, `test_no_se_receta_en_consulta_agendada` y `test_tabla_completa_de_transiciones`. | Alta | `Consulta`, `DetalleConsulta`, `RecetaMedica`, `EstadoConsulta`, `ConsultaService` |
| RF-16 | Gestión de stock | Al completar una consulta, el sistema debe descontar el stock de todas las recetas en **una sola transacción SQL**; si falta stock de un medicamento, debe abortar sin descontar ninguno e indicar qué falta. | **Numérico:** `test_completar_descuenta_stock`: con stock 10 y 4, al recetar 3 y 1 el stock queda en **7 y 3**; `test_sin_stock_no_completa_ni_descuenta_nada`: al pedir 50 con stock 10, el error dice "AMOXICILINA (se piden 50, hay 10)" y los stocks siguen en (10, 4). | Alta | `Consulta.medicamentos_sin_stock`, `ConsultaService.finalizar_consulta`, `ConsultaDAO.completar` |
| RF-17 | Facturación de la consulta | Al calcular el costo de una consulta, el sistema debe sumar el valor de la atención más los medicamentos recetados y, al completarla, congelar el precio cobrado. | **Numérico:** `test_costo_total_consulta`: 20.000 + 2 × 5.000 + 1 × 3.000 = **$33.000**; `test_precio_queda_congelado_al_completar`: si después el precio sube a $9.000, el costo sigue en $30.000. | Alta | `Consulta.calcular_costo_total_consulta`, `RecetaMedica`, `ConsultaService` |
| RF-18 | Monitoreo climático y alertas (API 2) | Al ver la ficha de un propietario, el sistema debe consultar el clima de su comuna en WeatherAPI; si la temperatura supera los 28 °C, debe alertar por sus mascotas de raza braquicéfala y por sus perros y gatos sin raza registrada, y si baja de 8 °C o llueve, por sus mascotas geriátricas. | **Booleano / Condicional:** `test_calor_segun_la_raza_registrada` (31,2 °C → alerta al pug, al persa y al gato sin raza; no al labrador), `test_frio_alerta_geriatricos_de_cualquier_especie` (6 °C → perro de 12 años y conejo de 6) y `test_clima_normal_no_alerta`. | Media | `Clima`, `WeatherApiCliente`, `ClimaService.revisar_clima_de`, `clima_screen.py` |
| RF-19 | Auditoría de conectividad | Al elegir la opción 4 del menú, el sistema debe revisar la BD y las 3 APIs y mostrar si están disponibles y su tiempo de respuesta; si una falla, debe seguir revisando las demás. | **Booleano:** `test_una_falla_no_detiene_las_demas` (3 de 4 operativas) y `test_todas_las_apis_caidas` (la BD sigue disponible: 1 de 4). | Baja | `AuditoriaService`, `ConexionDB.revisar_integridad`, `auditoria_screen.py` |
| RF-20 | Asignar veterinario | Al asignar un veterinario a una hora reservada, el sistema debe ofrecer solo a los que atienden ese animal y no tienen otra cita a esa hora, y avisar en el menú principal cuántas horas esperan veterinario. | **Booleano:** `test_solo_ofrece_a_los_que_atienden_y_estan_libres`, `test_no_asigna_a_uno_ocupado_ni_a_quien_no_atiende` y `test_cuenta_solo_las_pendientes`. | Alta | `CitaService.asignar_veterinario`, `CitaDAO`, `agenda_screen.py`, `menu_principal_screen.py` |
| RF-21 | Recibir al paciente | Cuando el paciente llega a su hora, el sistema debe crear la consulta con el veterinario y el motivo de la cita y dejar la cita RECIBIDA, las dos cosas o ninguna. Una urgencia sin hora se atiende el mismo día sin ocupar cupo. | **Transaccional:** `test_crea_la_consulta_con_los_datos_de_la_cita`, `test_si_falla_la_consulta_la_cita_no_queda_recibida` y `test_la_urgencia_es_para_hoy_y_no_ocupa_cupo`. | Alta | `ConsultaService.recibir_cita`, `ConsultaService.registrar_sin_hora`, `ConsultaDAO.insertar_de_cita` |
| RF-22 | Cambiar o cancelar una hora | Al cambiar el día o la hora, el sistema debe aplicar las mismas reglas que al reservar y mantener al veterinario si está libre; si no, la cita vuelve a esperar veterinario. Al cancelar, debe liberar la hora y permitir que ese RUT reserve otra. | **Booleano:** `test_mantiene_al_veterinario_libre_y_suelta_la_hora`, `test_si_el_veterinario_esta_ocupado_vuelve_a_por_asignar` y `test_cancelar_libera_la_hora_y_el_rut`. | Alta | `CitaService.cambiar_hora`, `CitaService.cancelar`, `CitaDAO`, `agenda_screen.py` |

### Requerimientos No Funcionales (FURPS+)

Se clasificaron con el modelo **FURPS+** (*Functionality, Usability,
Reliability, Performance, Supportability* + restricciones). Cada uno tiene una
cifra o una condición que se puede comprobar, no un adjetivo como "rápido" o
"seguro".

| Categoría FURPS+ | ID | Requerimiento no funcional | Implementación / Evidencia |
|---|---|---|---|
| **F — Funcionalidad** (seguridad) | RNF-F01 | **Inyección SQL (OWASP A03 / CWE-89):** el 100 % de las sentencias SQL deben usar parámetros `?`; un ataque como `' OR '1'='1` o `1 OR 1=1` debe devolver 0 registros sin cerrar el programa. | Todos los DAO. `test_ningun_sql_se_arma_pegando_texto` (revisa con `ast` cada archivo de `dao/`) y `test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa` (sección 2). |
| | RNF-F02 | **Credenciales (CWE-798):** la clave de la API debe cargarse solo desde `.env`, validarse al iniciar (`[A-Za-z0-9]{16,64}`) y no mostrarse nunca; sin `.env` el programa no debe iniciar. | `config/configuracion.py`. `test_la_clave_no_aparece_al_imprimir`, `test_la_clave_no_aparece_en_los_mensajes_de_error`, `test_sin_env_no_inicia_ni_abre_la_bd`, `test_gitignore_excluye_el_env`. |
| | RNF-F03 | **Validación de entradas:** todo texto con caracteres de control o invisibles debe rechazarse (CWE-150), y todo dato debe respetar sus topes: nombre de persona ≤ 50, motivo ≤ 200, diagnóstico ≤ 500 caracteres; precio ≤ $10.000.000; stock ≤ 100.000. | `utils/validaciones.py` (sección TOPES). `test_invisibles_y_de_control_se_rechazan_en_todos_los_textos`, `test_largo_maximo_justo_si_y_uno_mas_no`, `test_maximos_de_los_numeros`. |
| | RNF-F04 | **Comunicación cifrada (CWE-319):** toda petición a una API debe usar `https://`, también después de una redirección. | `ClienteHTTP`. `test_solo_acepta_https`, `test_h04_redireccion_a_http_se_rechaza`. |
| **U — Usabilidad** | RNF-U01 | **Ergonomía de consola:** cualquier operación debe alcanzarse con un máximo de **3 opciones numéricas** desde el menú principal (ejemplo: agregar un medicamento a una receta = `7` Consultas → `5` Receta → `1` Agregar), y la opción `0` siempre vuelve al menú anterior. | `screens/`; menús de la sección 8. |
| | RNF-U02 | Los datos deben mostrarse en formato chileno: fechas `DD-MM-AAAA`, pesos `$15.000`, RUT con puntos y teléfono `+56 9 1234 5678`. | `utils/utilidades.py`. `TestPedirFecha`, `test_formatear_pesos_con_punto_de_miles`, `test_formatear_rut_con_puntos`, `test_formatear_telefono_chileno`. |
| | RNF-U03 | Los errores deben mostrarse con un mensaje claro (`[!] REGLA DE NEGOCIO: ...`), sin traceback (CWE-209); Ctrl+C debe cerrar el programa con un mensaje. | `main.py`, `mostrar_error_negocio`. `test_mostrar_error_negocio`, `test_error_inesperado_no_muestra_detalles_internos`, `test_ctrl_c_o_fin_de_entrada_salen_con_un_mensaje`. |
| **R — Confiabilidad** | RNF-R01 | **Transacciones atómicas:** si una operación falla a mitad, se debe deshacer completa (todo o nada). | `ConexionDB`, `ConsultaDAO.completar`. `test_rollback_de_todo_el_bloque_si_hay_error`, `test_sin_stock_no_completa_ni_descuenta_nada`. |
| | RNF-R02 | **Concurrencia:** dos ventanas abiertas no deben poder despachar el mismo stock (sin "actualización perdida") ni tomar el mismo último cupo de la agenda. | `stock = stock - ? WHERE stock >= ?`; `BEGIN IMMEDIATE` en `CitaDAO`. `test_otra_ventana_no_puede_despachar_el_stock_que_ya_salio`, `test_dos_ventanas_no_toman_el_mismo_ultimo_cupo`. |
| | RNF-R03 | **Tolerancia a fallas de red:** solo se reintentan las fallas pasajeras (timeout, sin conexión, 429 y 5xx), con una pausa que se duplica; si una API cae, el sistema debe seguir funcionando (respaldo del dólar, clima "no disponible", reserva con aviso). | `ClienteHTTP`, servicios de las APIs. `test_falla_pasajera_y_luego_responde`, `test_pausa_crece_al_doble`, `test_errores_4xx_no_se_reintentan`, `test_una_falla_no_detiene_las_demas`. |
| | RNF-R04 | **Integridad de la BD:** claves foráneas activadas, tablas `STRICT` con `CHECK` y `UNIQUE` como segunda barrera. | `ConexionDB`, cada DAO. `test_llaves_foraneas_activadas`, `test_fk_rechaza_hijo_con_padre_inexistente`, `test_bd_con_una_pagina_danada_responde_false`. |
| **P — Rendimiento** | RNF-P01 | Cada petición a una API debe tener un **timeout de 3 s** y **máximo 2 intentos** (ajustables en el `.env`), un **plazo total de 3 veces el timeout** (9 s) para recibir la respuesta y un tamaño **máximo de 1 MB**. | `Configuracion` (valores por defecto y máximos), `ClienteHTTP`. `test_h07_respuesta_que_llega_de_a_poco_se_corta`, `test_h03_respuesta_demasiado_grande_se_corta`. |
| | RNF-P02 | Listar propietarios con sus mascotas y consultas debe usar una **cantidad fija** de consultas SQL, sin importar cuántos registros haya (sin problema N+1). | `PropietarioService`, DAO con `JOIN` y `json_each`. `test_listar_propietarios_no_tiene_problema_n_mas_1`. |
| | RNF-P03 | Las APIs solo deben consultarse cuando hace falta: si el dólar guardado es de hoy, no se va a internet; los feriados de cada año se piden una sola vez. | `DolarService`, `FeriadoService`. `test_si_el_guardado_es_de_hoy_no_va_a_internet`, `test_cada_anio_se_pide_una_sola_vez`. |
| **S — Soporte** (mantenibilidad) | RNF-S01 | El código debe separarse en capas (`screens` → `services` → `dao` → `database`, con `models` y `clientes`), con 7 servicios por tema y un DAO por tabla principal. | Sección 1 y 5 de este README; diagramas de la sección 6. |
| | RNF-S02 | El sistema debe tener pruebas automáticas que pasen al 100 %: **853 tests** con `unittest` (~50 s), comprobados con pruebas de mutación. | `py -m unittest -v`; evidencia en `tests/image/`. |
| | RNF-S03 | Las dependencias deben estar revisadas y sin vulnerabilidades conocidas (CWE-1104). | `pip-audit` sin hallazgos; hallazgo #6 de `audit/informe_auditoria_ia.md`. |
| **+ Restricciones** | RNF-+01 | **Diseño:** POO pura en Python 3.11 o superior (probado con 3.14), con tipado estático moderno (`list[...]`, `X \| None`) revisado por Pylance. | `models/`, `services/`; sección 4. |
| | RNF-+02 | **Implementación:** solo dos librerías externas, `requests` y `python-dotenv`; acceso a datos con `sqlite3` directo, sin ORM. | `requirements.txt`, `dao/`. |
| | RNF-+03 | **Interfaz externa:** consumo de 3 APIs REST con respuestas JSON por HTTPS (mindicador.cl, WeatherAPI, api.boostr.cl). | `clientes/`. |
| | RNF-+04 | **Físicas:** almacenamiento embebido en SQLite (`database/clinica_vetcare.db`), ejecución en consola (CLI) de Windows 10 con PowerShell; el `.env`, el `venv/` y los `.db` no se suben al repositorio. | `database/`, `.gitignore`, `.env.example`. |

### Matriz de Auditoría Crítica de Respuestas de IA

Las respuestas de la IA no se aceptaron tal cual. Esta matriz resume las
fallas típicas que se detectaron en sus salidas y cómo se corrigieron (más
detalle en la sección 10).

| Salida habitual de la IA | Falla de diseño o sesgo detectado | Corrección aplicada | Evidencia |
|---|---|---|---|
| **Criterios de aceptación vagos:** la primera versión de los RF decía, por ejemplo, "el sistema debe permitir registrar propietarios validando el RUT". | No es verificable ni cuantificable: no dice qué casos se rechazan ni qué pasa con la BD si falla. | Cada RF se reescribió con su condición de error y un criterio de medición atado a un test con valores exactos. | Tabla de RF (RF-01 a RF-22). |
| **Omisión de restricciones técnicas:** el ejemplo "seguro" de consumo de APIs imprimía el error de `requests` al fallar la conexión. | Solo cubre el camino feliz: el mensaje de `ConnectionError` incluye la URL con `?key=...`, por lo que se filtra la clave (CWE-532/209). | `ClienteHTTP` nunca muestra los mensajes de `requests` y la clave solo se carga desde `.env`. | `test_la_clave_no_aparece_en_los_mensajes_de_error`. |
| **Supuesto sin probar:** "con `timeout=5` la petición nunca demora más de 5 segundos". | El `timeout` de `requests` vale por cada lectura, no por la respuesta completa: un servidor de prueba que enviaba la respuesta de a poco tardó 4 s con `timeout=1`. | Plazo total (timeout × 3) medido con `time.monotonic()` (hallazgo #7 de la auditoría). | `test_h07_respuesta_que_llega_de_a_poco_se_corta`. |
| **Validación débil de datos externos:** leer la fecha de una API con `texto[:10]` o con `datetime.fromisoformat`. | Deja pasar fechas con basura al final y formatos como `"20261225"` o `"2026-W52-5"`. | Se exige primero el formato `AAAA-MM-DD` con una expresión regular y después se convierte. | `test_fecha_con_otro_formato_o_imposible` (feriados) y `test_fecha_invalida` (dólar). |
| **Atajo de SQL:** `INSERT OR IGNORE` para cargar los catálogos. | Se probó que se salta en silencio una fila que rompe un `CHECK`. | `ON CONFLICT (id) DO NOTHING`, que solo ignora el ID repetido. | `test_dato_invalido_en_el_catalogo_no_se_salta_en_silencio`. |
| **BPMN monolítico:** la IA describe el flujo como una sola secuencia, sin decir qué rol ejecuta cada tarea. | No se distinguen los carriles (*lanes*) de responsabilidad. | Un carril por rol que ejecuta tareas en ese proceso; el Tutor y las APIs como pools externos; sin carriles vacíos. Los procesos de atención (Consultas) y de ficha (Propietarios) incluyen los 4 roles: **Tutor**, **Recepcionista**, **Veterinario** y **Sistema**. | Archivos `docs/bpmn/01_…` a `08_….drawio`. |

---

## Metodología de Trabajo

El proyecto se desarrolló con un enfoque **ágil (Scrum + tablero Kanban en Trello)**: el trabajo se dividió en sprints cortos con un objetivo y resultados claros, y cada requerimiento se convirtió en una **historia de usuario (HU)** del Product Backlog, con sus criterios de aceptación y sus tareas técnicas asignadas a un responsable. Los sprints 1 a 4 los hicieron dos personas; desde el 23-12-2026 el proyecto lo continúa Fernando Rivera.

### Roles del Equipo

| Rol | Integrante | Justificación y responsabilidades ejecutadas en el proyecto |
|---|---|---|
| **Líder de Proyecto** | Fernando Rivera | Coordinó al equipo. Definió el alcance de los sprints ([Planificación de Sprints](#planificación-de-sprints-sprint-backlog)) y qué quedaba para después (login, traspaso de mascotas), registrado en la columna *Product Backlog* y en [Mejoras Futuras](#9-mejoras-futuras). |
| **Product Owner** | Fernando Rivera | Levantó y priorizó los requerimientos: 22 RF con prioridad Alta, Media o Baja, RNF con FURPS+ y 11 historias de usuario con criterios de aceptación atados a un test. Aceptó cada historia según esos criterios antes de pasarla a *Terminado*. Evidencia: tablas de esta sección, [Product Backlog](#product-backlog-historias-de-usuario) y [`docs/tablero_kanban/01_Product_Backlog/`](docs/tablero_kanban/01_Product_Backlog/). |
| **Scrum Master** | Luis Torres | Organizó la planificación y la revisión de cada sprint y mantuvo el tablero de Trello al día (5 columnas, límite WIP de 2 en *In progress*). Toda tarjeta pasó por *Code review/Revision* antes de *Terminado*. Evidencia: [Tablero Kanban](#tablero-kanban-y-definición-de-terminado) y las capturas de `docs/tablero_kanban/01_Product_Backlog/` a `05_Terminado/`. |
| **Developer** | Fernando Rivera y Luis Torres | Implementaron las historias en la arquitectura en capas ([sección 1](#1-arquitectura-del-proyecto)), según el diagrama [`docs/Diagrama_UML_clases.md`](docs/Diagrama_UML_clases.md). **Fernando:** HU-01, HU-02, HU-03, HU-05, HU-06 y HU-11 (propietarios, veterinarios, mascotas, agenda, consultas, receta y cobro). **Luis:** HU-04, HU-07, HU-08, HU-09 y HU-10 (farmacia, `clientes/` de las 3 APIs, `config/` y auditoría de conectividad). |
| **QA (aseguramiento de calidad)** | Luis Torres | Revisó que cada historia cumpliera la Definición de Terminado: tests en `tests/` al 100 % (hoy son **853**), auditoría de inyección SQL (`test_seguridad_sqli.py`), pruebas de mutación, sesiones simuladas de consola, informe de auditoría SAST en [`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md) y `pip-audit` sin vulnerabilidades. |

### Tablero Kanban y Definición de Terminado

El tablero de Trello, que se usó en los sprints 1 a 4, tiene 5 columnas: **Product Backlog → To Do → In progress (WIP 2) → Code review/Revision → Terminado**. El *Product Backlog* guarda lo que aún no está planificado (por ejemplo, las mejoras futuras); *To Do* tiene lo comprometido para el sprint actual que nadie ha tomado. Cada historia de usuario es una tarjeta con su narrativa, un checklist de *Criterios de Aceptación*, un checklist de *Tareas Técnicas de Implementación*, su responsable (*Members*), sus etiquetas de prioridad y sprint y una fecha límite (*Due Date*) igual al cierre de su sprint. Las tareas de documentación del Sprint 4 también tienen su tarjeta. El tablero está compartido en el *Espacio de Trabajo* de Trello para que ambos integrantes muevan sus tarjetas, y tiene un **límite WIP de 2 tarjetas en *In progress*** (una por integrante): no se empieza una tarea nueva sin terminar o pasar a revisión la anterior.

Las evidencias están en `docs/tablero_kanban/`, en una carpeta numerada por columna: [`01_Product_Backlog`](docs/tablero_kanban/01_Product_Backlog/), [`02_To_Do`](docs/tablero_kanban/02_To_Do/), [`03_In_Progress`](docs/tablero_kanban/03_In_Progress/), [`04_Code_Review`](docs/tablero_kanban/04_Code_Review/) y [`05_Terminado`](docs/tablero_kanban/05_Terminado/). Cada una tiene la captura de la columna completa (`00_columna.png`) y una captura de cada tarjeta abierta con sus detalles.

Una historia pasa a **Terminado** solo si cumple la **Definición de Terminado**:

- Todos los criterios de aceptación de la historia están marcados.
- `py -m unittest` pasa al 100 % y el panel Problemas de VS Code queda en 0.
- Si la historia cambia pantallas, se probó con una sesión simulada de consola.
- El README (y el diagrama UML, si corresponde) está actualizado.
- La tarjeta pasó por la columna *Code review/Revision* antes de ir a *Terminado*.

### Planificación de Sprints (Sprint Backlog)

Cada fila es el Sprint Backlog de esa iteración: las historias elegidas del Product Backlog para ese sprint. Las tareas técnicas de cada historia, con su responsable, están en el [Product Backlog](#product-backlog-historias-de-usuario) de más abajo y en las tarjetas del tablero.

| Sprint | Fechas | Objetivo | Resultado | Historias |
|---|---|---|---|---|
| **Sprint 1** | 02-11-2026 al 16-11-2026 | Núcleo del dominio, orientado a objetos | Modelos con encapsulamiento y validaciones, servicio, pantallas de consola y primeros tests. | HU-01, HU-02, HU-03, HU-04 |
| **Sprint 2** | 17-11-2026 al 29-11-2026 | Guardar todo en una base de datos | Conexión SQLite, DAO con SQL parametrizado, transacciones, consultas con receta y cobro, tests de inyección SQL y README con UML. | HU-05 (primera versión, sin horas), HU-06 |
| **Sprint 3** | 30-11-2026 al 09-12-2026 | Integrar las 3 APIs externas | Cliente HTTP resiliente, dólar (mindicador.cl), clima (WeatherAPI), feriados (api.boostr.cl), auditoría de conectividad, informe de auditoría con IA y correcciones posteriores (servicios por tema, dominio sin nulos, re-auditoría). | HU-07, HU-08, HU-09, HU-10 |
| **Sprint 4** | 14-12-2026 al 21-12-2026 | Documentación | BPMN por opción del menú principal, diagrama de clases en PlantUML, RF, RNF (FURPS+), historias de usuario y tablero Kanban. | Documentación |
| **Sprint 5** | 23-12-2026 al 30-12-2026 | Corregir lo que encontró la revisión | Clave de la API protegida en los errores, lista blanca de sitios, sin clases base innecesarias, raza de la mascota, clima en memoria, errores de red separados. | [Correcciones](#correcciones-después-de-la-revisión) |
| **Sprint 6** | 30-12-2026 al 31-12-2026 | Agenda de horas | Reservar con RUT, asignar veterinario, recibir al paciente, cambiar, cancelar y atender urgencias sin hora. | HU-05, HU-09, HU-11 |

### Product Backlog (Historias de Usuario)

Priorizado por valor para la clínica (Alta → Media → Baja). Cada historia indica los RF que cubre, para mantener la trazabilidad con la tabla de requerimientos.

| ID | Historia | Prioridad | RF | Sprint | Responsable |
|---|---|---|---|---|---|
| HU-01 | Gestión de propietarios | Alta | RF-01, RF-02, RF-03 | Sprint 1 | Fernando Rivera |
| HU-02 | Gestión de veterinarios y especialidades | Alta | RF-04, RF-05 | Sprint 1 | Fernando Rivera |
| HU-03 | Registro de mascotas y pacientes geriátricos | Alta | RF-06, RF-07 | Sprint 1 | Fernando Rivera |
| HU-04 | Inventario de farmacia | Alta | RF-08, RF-09, RF-10 | Sprint 1 | Luis Torres |
| HU-05 | Reservar una hora y asignar veterinario | Alta | RF-13, RF-20 | Sprint 6 | Fernando Rivera |
| HU-06 | Atención, receta, stock y cobro | Alta | RF-15, RF-16, RF-17 | Sprint 2 | Fernando Rivera |
| HU-07 | Precio de fármacos en dólares | Media | RF-11, RF-12 | Sprint 3 | Luis Torres |
| HU-08 | Alertas climáticas preventivas | Media | RF-18 | Sprint 3 | Luis Torres |
| HU-09 | Feriados al reservar | Media | RF-14 | Sprint 3 | Luis Torres |
| HU-10 | Auditoría de conectividad | Baja | RF-19 | Sprint 3 | Luis Torres |
| HU-11 | Recibir, cambiar y cancelar horas | Alta | RF-21, RF-22 | Sprint 6 | Fernando Rivera |

#### [HU-01] Gestión de propietarios

**Prioridad:** Alta · **RF:** RF-01, RF-02, RF-03 · **Sprint 1** · **Responsable:** Fernando Rivera

```text
Como:   Recepcionista de VetCare
Quiero: registrar, editar, eliminar y consultar la ficha de los propietarios
Para:   tener los datos de contacto correctos y saber cuánto ha pagado cada cliente
```

**Criterios de Aceptación:**

- [x] RUT con dígito verificador válido y teléfono de 9 dígitos (`test_rut_invalido`).
- [x] Comuna validada contra las 346 comunas de Chile.
- [x] No se elimina un propietario con mascotas (`test_no_se_elimina_con_mascotas`).
- [x] El total facturado suma solo consultas COMPLETADAS (`test_historial_suma_solo_consultas_completadas`).

**Tareas Técnicas de Implementación:**

- [x] Crear `models/propietario.py` con `@property` y validación en setters. (Responsable: Fernando Rivera)
- [x] Crear `dao/propietario_dao.py` con SQL parametrizado. (Responsable: Fernando Rivera)
- [x] Crear `services/propietario_service.py`. (Responsable: Fernando Rivera)
- [x] Conectar `screens/propietarios_screen.py`. (Responsable: Fernando Rivera)

#### [HU-02] Gestión de veterinarios y especialidades

**Prioridad:** Alta · **RF:** RF-04, RF-05 · **Sprint 1** · **Responsable:** Fernando Rivera

```text
Como:   Administrador de la clínica
Quiero: registrar veterinarios con una o más especialidades y asignarles las especies que atienden
Para:   dar cada hora solo a un profesional habilitado para esa especie
```

**Criterios de Aceptación:**

- [x] Al menos una especialidad del catálogo y RUT no repetido.
- [x] Una especie exótica solo se asigna si alguna especialidad atiende exóticos (`test_especie_exotica_a_veterinario_general_se_rechaza`).
- [x] No se elimina un veterinario con consultas.

**Tareas Técnicas de Implementación:**

- [x] Crear `models/veterinario.py`, `especialidad.py` y `especie.py`. (Responsable: Fernando Rivera)
- [x] Crear `dao/veterinario_dao.py` con las 2 tablas intermedias. (Responsable: Fernando Rivera)
- [x] Crear `services/veterinario_service.py` y `catalogo_service.py`. (Responsable: Fernando Rivera)
- [x] Conectar `screens/veterinarios_screen.py`. (Responsable: Fernando Rivera)

#### [HU-03] Registro de mascotas y pacientes geriátricos

**Prioridad:** Alta · **RF:** RF-06, RF-07 · **Sprint 1** · **Responsable:** Fernando Rivera

```text
Como:   Recepcionista de VetCare
Quiero: registrar las mascotas de cada propietario y ver si son pacientes geriátricos
Para:   dar una atención adecuada a la edad de cada paciente
```

**Criterios de Aceptación:**

- [x] Un dueño no puede tener dos mascotas con el mismo nombre y especie.
- [x] Fecha de nacimiento no futura.
- [x] Perro de 7 años o más es geriátrico (`test_paciente_geriatrico`).

**Tareas Técnicas de Implementación:**

- [x] Crear `models/mascota.py` con `calcular_edad` y `es_paciente_geriatrico`. (Responsable: Fernando Rivera)
- [x] Crear `dao/mascota_dao.py`. (Responsable: Fernando Rivera)
- [x] Crear `services/mascota_service.py`. (Responsable: Fernando Rivera)
- [x] Conectar `screens/mascotas_screen.py`. (Responsable: Fernando Rivera)

#### [HU-04] Inventario de farmacia

**Prioridad:** Alta · **RF:** RF-08, RF-09, RF-10 · **Sprint 1** · **Responsable:** Luis Torres

```text
Como:   Auxiliar de Farmacia de VetCare
Quiero: registrar medicamentos, actualizar precios, reponer stock y corregir nombres mal escritos
Para:   mantener un inventario confiable y sin duplicados
```

**Criterios de Aceptación:**

- [x] Nombre en MAYÚSCULAS y sin duplicados aunque cambien espacios (`test_nombre_duplicado`).
- [x] Sugiere nombres parecidos y avisa unidades desconocidas.
- [x] No se elimina ni corrige un medicamento que esté en una receta.

**Tareas Técnicas de Implementación:**

- [x] Crear `models/medicamento.py`. (Responsable: Luis Torres)
- [x] Crear `dao/medicamento_dao.py`. (Responsable: Luis Torres)
- [x] Crear `services/farmacia_service.py` con `difflib`. (Responsable: Luis Torres)
- [x] Conectar `screens/farmacia_screen.py`. (Responsable: Luis Torres)

#### [HU-05] Reservar una hora y asignar veterinario

**Prioridad:** Alta · **RF:** RF-13, RF-20 · **Sprint 6** · **Responsable:** Fernando Rivera

```text
Como:   Recepcionista de VetCare
Quiero: reservar una hora con el RUT del dueño y asignarle después un veterinario
Para:   que no se junten más pacientes de los que el equipo puede atender
```

**Criterios de Aceptación:**

- [x] Las horas sin cupo se ven, pero no se pueden elegir (`test_las_no_disponibles_no_tienen_numero`).
- [x] El cupo depende de cuántos veterinarios atienden ese animal (`test_dos_veterinarios_dos_cupos`).
- [x] Un RUT solo tiene una hora activa (`test_un_rut_solo_tiene_una_cita_activa`).
- [x] Solo se asigna a quien atiende el animal y está libre (`test_no_asigna_a_uno_ocupado_ni_a_quien_no_atiende`).

**Tareas Técnicas de Implementación:**

- [x] Crear `models/cita.py`, `estadocita.py` y `motivocita.py`. (Responsable: Fernando Rivera)
- [x] Crear `dao/cita_dao.py`, con el cupo calculado en SQL. (Responsable: Fernando Rivera)
- [x] Crear `services/cita_service.py`. (Responsable: Fernando Rivera)
- [x] Crear `screens/agenda_screen.py` y el aviso del menú principal. (Responsable: Fernando Rivera)

#### [HU-06] Atención, receta, stock y cobro

**Prioridad:** Alta · **RF:** RF-15, RF-16, RF-17 · **Sprint 2** · **Responsable:** Fernando Rivera

```text
Como:   Veterinario de VetCare
Quiero: registrar el diagnóstico, recetar medicamentos y completar la consulta
Para:   que el stock se descuente y la consulta se cobre automáticamente
```

**Criterios de Aceptación:**

- [x] El diagnóstico se registra una vez y pasa la consulta a EN_ATENCION.
- [x] Completar descuenta todo el stock en una transacción o nada (`test_sin_stock_no_completa_ni_descuenta_nada`).
- [x] Costo = atención + medicamentos, con el precio congelado al cobrar (`test_costo_total_consulta`).

**Tareas Técnicas de Implementación:**

- [x] Crear `models/detalleconsulta.py` y `recetamedica.py`. (Responsable: Fernando Rivera)
- [x] Agregar `completar` transaccional en `dao/consulta_dao.py`. (Responsable: Fernando Rivera)
- [x] Agregar el submenú de receta en `screens/consultas_screen.py`. (Responsable: Fernando Rivera)
- [x] Escribir `tests/test_seguridad_sqli.py`. (Responsable: Fernando Rivera)

#### [HU-07] Precio de fármacos en dólares

**Prioridad:** Media · **RF:** RF-11, RF-12 · **Sprint 3** · **Responsable:** Luis Torres

```text
Como:   Auxiliar de Farmacia de VetCare
Quiero: ver el costo de los medicamentos convertido a dólares con el valor del día
Para:   informar precios a clientes extranjeros
```

**Criterios de Aceptación:**

- [x] Consume mindicador.cl sin valores escritos a mano en el código.
- [x] Cálculo en memoria; la tabla MEDICAMENTO no tiene columna en dólares (`test_precio_en_dolares_exacto`).
- [x] Sin internet usa el último valor guardado en la tabla DIVISA y avisa (`test_sin_internet_usa_el_guardado_y_avisa`).

**Tareas Técnicas de Implementación:**

- [x] Crear `models/divisa.py`. (Responsable: Luis Torres)
- [x] Crear `clientes/cliente_http.py` y `clientes/mindicador_cliente.py`. (Responsable: Luis Torres)
- [x] Crear `dao/divisa_dao.py` y `services/dolar_service.py`. (Responsable: Luis Torres)
- [x] Conectar `screens/dolar_screen.py` y el detalle de farmacia. (Responsable: Luis Torres)

#### [HU-08] Alertas climáticas preventivas

**Prioridad:** Media · **RF:** RF-18 · **Sprint 3** · **Responsable:** Luis Torres

```text
Como:   Recepcionista de VetCare
Quiero: ver el clima de la comuna del tutor al abrir su ficha, con alertas para sus mascotas
Para:   prevenir golpes de calor en razas braquicéfalas y riesgos de frío en pacientes geriátricos
```

**Criterios de Aceptación:**

- [x] Clave de WeatherAPI solo desde `.env`, nunca visible.
- [x] Más de 28 °C: alerta según la raza (`test_calor_segun_la_raza_registrada`).
- [x] Menos de 8 °C o lluvia: alerta para geriátricos.
- [x] Si la API falla, la ficha se muestra igual con "clima no disponible".

**Tareas Técnicas de Implementación:**

- [x] Crear `config/configuracion.py` con `python-dotenv`. (Responsable: Luis Torres)
- [x] Crear `models/clima.py` y `clientes/weatherapi_cliente.py`. (Responsable: Luis Torres)
- [x] Crear `services/clima_service.py`. (Responsable: Luis Torres)
- [x] Conectar `screens/clima_screen.py`. (Responsable: Luis Torres)

#### [HU-09] Feriados al reservar

**Prioridad:** Media · **RF:** RF-14 · **Sprint 3** · **Responsable:** Luis Torres

```text
Como:   Recepcionista de VetCare
Quiero: saber si una fecha es feriado al reservar y ver las horas reservadas en feriados
Para:   confirmar que habrá alguien para atender esos días
```

**Criterios de Aceptación:**

- [x] Si la fecha es feriado, pide confirmación; sin confirmar no guarda nada (`test_feriado_pide_confirmacion`).
- [x] Sin internet se reserva igual con aviso (`test_sin_internet_se_reserva_igual`).
- [x] El menú muestra el próximo feriado.

**Tareas Técnicas de Implementación:**

- [x] Crear `models/feriado.py` y `clientes/feriados_cliente.py`. (Responsable: Luis Torres)
- [x] Crear `services/feriado_service.py`. (Responsable: Luis Torres)
- [x] Conectar `screens/feriado_screen.py`. (Responsable: Luis Torres)
- [x] Pasar la regla del feriado de las consultas a la agenda (Sprint 6). (Responsable: Fernando Rivera)

#### [HU-10] Auditoría de conectividad

**Prioridad:** Baja · **RF:** RF-19 · **Sprint 3** · **Responsable:** Luis Torres

```text
Como:   Administrador de la clínica
Quiero: revisar si la base de datos y las APIs responden
Para:   detectar fallas a tiempo
```

**Criterios de Aceptación:**

- [x] Muestra estado y tiempo de la BD y las 3 APIs; una falla no detiene las demás (`test_una_falla_no_detiene_las_demas`).

**Tareas Técnicas de Implementación:**

- [x] Crear `services/auditoria_service.py`. (Responsable: Luis Torres)
- [x] Agregar `revisar_integridad` en `database/conexion.py`. (Responsable: Luis Torres)
- [x] Crear `screens/auditoria_screen.py`. (Responsable: Luis Torres)

#### [HU-11] Recibir, cambiar y cancelar horas

**Prioridad:** Alta · **RF:** RF-21, RF-22 · **Sprint 6** · **Responsable:** Fernando Rivera

```text
Como:   Recepcionista de VetCare
Quiero: recibir al paciente que llega a su hora, y mover o cancelar una hora si me llaman
Para:   que la agenda muestre siempre lo que de verdad va a pasar
```

**Criterios de Aceptación:**

- [x] Al recibir se crea la consulta y la cita queda RECIBIDA, las dos o ninguna (`test_si_falla_la_consulta_la_cita_no_queda_recibida`).
- [x] Solo se recibe el día de la cita (`test_solo_el_dia_de_la_cita`).
- [x] Cambiar la hora sigue las mismas reglas que reservar (`test_mismas_reglas_que_al_reservar`).
- [x] Cancelar libera la hora y el RUT (`test_cancelar_libera_la_hora_y_el_rut`).
- [x] Una urgencia se atiende sin hora y no ocupa cupo (`test_la_urgencia_es_para_hoy_y_no_ocupa_cupo`).

**Tareas Técnicas de Implementación:**

- [x] Agregar `recibir_cita` y `registrar_sin_hora` en `services/consulta_service.py`. (Responsable: Fernando Rivera)
- [x] Agregar `insertar_de_cita` en `dao/consulta_dao.py` (una transacción). (Responsable: Fernando Rivera)
- [x] Agregar `cambiar_hora` y `cancelar` en `services/cita_service.py` y `dao/cita_dao.py`. (Responsable: Fernando Rivera)
- [x] Agregar las opciones 4 a 7 en `screens/agenda_screen.py`. (Responsable: Fernando Rivera)

---

### Matriz de trazabilidad

Une cada requerimiento con la historia de usuario que lo entrega, el BPMN que
modela su proceso, las clases del [diagrama de clases](docs/Diagrama_UML_clases.md)
que lo implementan y el test que lo comprueba. Hay un BPMN por cada opción del 1 al 8
del menú principal, por eso algunos RF no tienen uno propio (su proceso ocurre dentro de
otra opción).

| RF | Historia | BPMN (opción) | Clases del diagrama UML | Test que lo comprueba |
|---|---|---|---|---|
| RF-01 | HU-01 | — | `Propietario`, `PropietarioService`, `PropietarioDAO` | `test_rut_invalido` |
| RF-02 | HU-01 | — | `PropietarioService`, `PropietarioDAO` | `test_no_se_elimina_con_mascotas` |
| RF-03 | HU-01 | [2](docs/bpmn/02_submenu_propietarios.drawio) | `Propietario`, `PropietarioService.obtener_historial_facturacion` | `test_historial_suma_solo_consultas_completadas` |
| RF-04 | HU-02 | [5](docs/bpmn/05_submenu_veterinarios.drawio) | `Veterinario`, `Especialidad`, `VeterinarioService`, `VeterinarioDAO` | `test_lista_de_especialidades_invalida` |
| RF-05 | HU-02 | — | `Veterinario.atiende_exoticos`, `Especie`, `VeterinarioService`, `CatalogoService` | `test_especie_exotica_a_veterinario_general_se_rechaza` |
| RF-06 | HU-03 | — | `Mascota`, `MascotaService`, `MascotaDAO` | `test_mismo_dueno_misma_especie_mismo_nombre` |
| RF-07 | HU-03 | — | `Mascota.es_paciente_geriatrico`, `Especie`, `CatalogoService`, `EspecieDAO` | `test_paciente_geriatrico` |
| RF-08 | HU-04 | [1](docs/bpmn/01_submenu_farmacia.drawio) | `Medicamento`, `FarmaciaService`, `MedicamentoDAO` | `test_nombre_duplicado` |
| RF-09 | HU-04 | [1](docs/bpmn/01_submenu_farmacia.drawio) | `FarmaciaService.buscar_medicamentos_parecidos`, `FarmaciaService.unidades_desconocidas` | `test_sugiere_parecidos_pero_no_iguales_ni_distintos` |
| RF-10 | HU-04 | — | `FarmaciaService`, `ConsultaDAO.contar_recetas_con_medicamento`, `MedicamentoDAO` | `test_no_se_elimina_si_esta_recetado` |
| RF-11 | HU-07 | [8](docs/bpmn/08_dolar_del_dia.drawio) | `Medicamento.calcular_arancel_usd`, `Divisa`, `MindicadorCliente`, `DolarService` | `test_precio_en_dolares_exacto` |
| RF-12 | HU-07 | [8](docs/bpmn/08_dolar_del_dia.drawio) | `DolarService`, `DivisaDAO` | `test_sin_internet_usa_el_guardado_y_avisa` |
| RF-13 | HU-05 | — | `Cita`, `EstadoCita`, `MotivoCita`, `CitaService.reservar`, `CitaDAO` | `test_dos_veterinarios_dos_cupos` |
| RF-14 | HU-09 | [3](docs/bpmn/03_agenda_feriados.drawio) | `FeriadoService`, `FeriadosCliente`, `CitaService` | `test_feriado_pide_confirmacion` |
| RF-15 | HU-06 | [7](docs/bpmn/07_submenu_consultas.drawio) | `Consulta`, `DetalleConsulta`, `RecetaMedica`, `EstadoConsulta`, `ConsultaService` | `test_registrar_detalle_inicia_la_atencion` |
| RF-16 | HU-06 | — | `Consulta.medicamentos_sin_stock`, `ConsultaService.finalizar_consulta`, `ConsultaDAO.completar` | `test_completar_descuenta_stock` |
| RF-17 | HU-06 | — | `Consulta.calcular_costo_total_consulta`, `RecetaMedica`, `ConsultaService` | `test_costo_total_consulta` |
| RF-18 | HU-08 | [2](docs/bpmn/02_submenu_propietarios.drawio) | `Clima`, `WeatherApiCliente`, `ClimaService.revisar_clima_de` | `test_calor_segun_la_raza_registrada` |
| RF-19 | HU-10 | [4](docs/bpmn/04_auditoria_conectividad.drawio) | `AuditoriaService`, `ConexionDB.revisar_integridad` | `test_una_falla_no_detiene_las_demas` |
| RF-20 | HU-05 | — | `CitaService.asignar_veterinario`, `CitaDAO.listar_veterinarios_libres` | `test_solo_ofrece_a_los_que_atienden_y_estan_libres` |
| RF-21 | HU-11 | — | `ConsultaService.recibir_cita`, `ConsultaService.registrar_sin_hora`, `ConsultaDAO.insertar_de_cita` | `test_crea_la_consulta_con_los_datos_de_la_cita` |
| RF-22 | HU-11 | — | `CitaService.cambiar_hora`, `CitaService.cancelar`, `CitaDAO` | `test_mantiene_al_veterinario_libre_y_suelta_la_hora` |

El BPMN de la opción 6 (eliminar mascota) modela la regla de no borrar una
mascota con historial clínico, que se apoya en la integridad de la base de
datos (RNF-R04) y pertenece a la HU-03.

---

### Correcciones después de la revisión

Una revisión del código (diciembre de 2026) dejó observaciones que se
registraron como tarjetas del Product Backlog (capturas en
[`docs/tablero_kanban/01_Product_Backlog/`](docs/tablero_kanban/01_Product_Backlog/)).
**Todas están aplicadas**, cada una con sus tests:

| Observación | Qué se hizo |
|---|---|
| El error de `requests` trae la URL con la clave, y quedaba guardado dentro del nuestro (CWE-209) | `ClienteHTTP` lanza su error fuera del `except`: no conserva el original |
| Tres sesiones HTTP que nadie cerraba | Un solo `ClienteHTTP` para las 3 APIs, que se cierra al salir |
| Sin lista blanca de sitios; el JSON aceptaba `NaN` e `Infinity` | `SITIOS_PERMITIDOS`, revisada también al redirigir; esos valores se rechazan |
| Timeout e intentos fijos en el código | Opcionales en el `.env`, con un máximo |
| Clases base usadas solo para compartir funciones | Funciones en `dao/ayudantes.py` y `services/ayudantes.py`; las tablas se crean una vez, al iniciar |
| Fechas sin un formato estricto y `None` internos | `convertir_fecha_iso` exige `AAAA-MM-DD`; se quitaron los `None` internos de los DAO y servicios |
| Dólar, clima, feriados y auditoría sueltos en el menú | Agrupados en `ServiciosExternos` |
| Respaldo del dólar: `CHECK` permisivo y sin tolerar una falla de la BD | `CHECK` estricto; si la BD falla, se muestra igual el dólar que llegó de internet |
| La alerta de calor no sabía la raza | Catálogo de razas y raza en cada mascota |
| El clima se pedía en cada ficha | Queda en memoria 10 minutos |
| Un solo error para todas las fallas de las APIs | `ErrorDeRed`, `ErrorHTTP` y `DatosExternosInvalidosError` |
| Detalles de las utilidades de consola | Teléfono solo con dígitos ASCII; limpiar la pantalla no cierra el programa si falla |

---

## Reglas de Negocio, Invariantes y Decisiones de Diseño

### Reglas de negocio

1. **Separación de código y datos (OWASP A03):** ningún dato del usuario se
   pega en un SQL; siempre `?`. Un test lee el código de los DAO y lo vigila.
2. **IDs automáticos:** los asigna la base de datos (`AUTOINCREMENT`); el
   usuario nunca los escribe y un ID borrado no se reutiliza. Todo objeto del
   dominio nace ya guardado, con su ID (no existen objetos "sin ID todavía").
3. **RUT chileno** con dígito verificador (módulo 11), guardado siempre como
   `12345678-5` (acepta puntos, sin guion o K minúscula; rechaza espacios).
   Único por rol: no hay dos propietarios ni dos veterinarios con el mismo RUT.
4. **Teléfono:** exactamente 9 dígitos.
   **Comuna** del propietario obligatoria (con ella se consulta su clima):
   una de las 346 comunas de Chile, guardada con su nombre oficial
   ("los angeles" → "Los Ángeles"). **Email** opcional, formato
   `nombre@dominio.cl`, guardado en minúsculas (sin email se guarda vacío,
   nunca `NULL`).
5. **Mascotas:** el dueño y la especie deben existir; fecha de nacimiento no
   futura; un dueño no puede tener dos mascotas con el mismo nombre y la
   misma especie. El nombre se guarda de una sola forma (`"ÑOÑO"` → `"Ñoño"`).
6. **Regla de exóticos:** una especie exótica solo se asigna a un veterinario
   que tenga alguna especialidad habilitada para exóticos; no se le puede
   quitar esa especialidad mientras atienda exóticos, ni su única especialidad.
7. **Reservar una hora:** bloques de 30 minutos, de lunes a sábado de 9:00 a
   19:00, desde hoy hasta el último día del mes subsiguiente. En cada bloque
   caben tantos pacientes como veterinarios atienden ese animal. **Un RUT
   tiene una sola hora activa** (pendiente, de hoy en adelante). El motivo se
   elige de una lista; "Otro" exige un comentario. Si la fecha es **feriado**
   (irrenunciable o no), solo se reserva con confirmación explícita (hay
   quien atienda); si no se puede saber porque la API no responde, se reserva
   igual avisando.
8. **Estados de la consulta:** nace AGENDADA (en espera) cuando el paciente
   llega; el diagnóstico se registra una sola vez y pasa
   la consulta a EN_ATENCION; la receta solo se cambia EN_ATENCION;
   COMPLETADA y CANCELADA son finales.
9. **Stock:** solo baja al **completar** una consulta, y **todo o nada**: si
   falta stock de un medicamento, no se descuenta ninguno y se informa
   exactamente cuál falta. Recetar no descuenta.
10. **Precio congelado:** al cobrar se guarda el precio de ese momento; subir
    el precio después no cambia lo ya cobrado.
11. **Facturación:** total de la consulta = valor base (atención) + subtotal de
    medicamentos; el historial de un propietario suma solo consultas
    COMPLETADAS.
12. **Nombres de medicamentos:** en MAYÚSCULAS, sin tildes ni ñ, solo letras,
    números, espacio y `. , - / % ( ) +`; duplicado si coincide sin contar
    espacios (`500MG` = `500 MG`). Al registrar se avisa si se parece a otro o
    si trae una unidad desconocida (`500M`), sin bloquear.
13. **Integridad del historial:** no se elimina un propietario con mascotas,
    una mascota o un veterinario con consultas, ni un medicamento que esté en
    una receta (tampoco se le corrige el nombre). Las consultas no se
    eliminan: se cancelan.
14. **Topes:** textos de 40 a 500 caracteres según el campo; precio hasta
    $10.000.000; stock hasta 100.000; cantidad por línea de receta hasta
    1.000; valor base hasta $5.000.000; edad geriátrica hasta 30 años.
15. **Dólar:** se consulta como máximo una vez al día; los montos en dólares
    son referenciales (se cobra en pesos), se calculan en memoria con 2
    decimales y nunca se guardan. Sin internet se usa el último valor
    guardado, avisando su fecha.
16. **Alertas climáticas:** más de 28 °C → alerta de golpe de calor para las
    mascotas de raza braquicéfala y para los perros y gatos sin raza
    registrada (con un mensaje que lo aclara); menos de 8 °C o
    lluvia → alerta para sus pacientes geriátricos de cualquier especie. Se
    usa la temperatura real, no la sensación térmica.
17. **Horas en feriados:** la opción 3 lista solo las horas pendientes de hoy
    en adelante que caen en feriado (las canceladas o ya recibidas no hay que
    confirmarlas). Una que no se puede revisar (sin internet o año que la API aún no publica) se muestra
    aparte y no impide revisar las demás.
18. **Auditoría de conectividad:** cada revisión va siempre a internet (nunca
    responde con lo guardado) y revisa todas las piezas aunque alguna falle.
19. **Estados de la cita:** POR_ASIGNAR → ASIGNADA → RECIBIDA, o CANCELADA.
    Recepción asigna al veterinario a mano, solo entre los que atienden ese
    animal y están libres. Solo se cambia o cancela una pendiente que no haya
    pasado; las citas no se borran (historial) y su ID no se reutiliza.
20. **Recibir al paciente:** solo una cita ASIGNADA y de hoy; la mascota debe
    ser del RUT que reservó y el veterinario debe atender su especie. Una
    **urgencia sin hora** se registra siempre para hoy y no ocupa cupo.
21. **Veterinario con citas:** no se elimina, igual que con consultas.

### Encapsulamiento y reutilización

**Técnicas de encapsulamiento** (cómo se protege el acceso a los datos):

- **Atributos privados `self.__x`:** Python les cambia el nombre por dentro
  (*name mangling*), así que `medicamento.__precio` desde afuera da error.
  Ningún dato se toca directamente.
- **`@property` para leer y setter que valida para escribir:** el constructor
  asigna con `self.precio = precio`, así que también pasa por el setter. Un
  dato inválido nunca llega a guardarse en el objeto; el modelo lanza
  `DatosInvalidosError`.
- **Sin setter a propósito:** el ID, el estado de la consulta, el detalle y
  el precio cobrado solo cambian con **métodos que aplican la regla**
  (`cambiar_estado`, `registrar_detalle`, el despacho al completar). Así no se
  puede, por ejemplo, saltar de AGENDADA a COMPLETADA sin pasar por la
  máquina de estados.
- **Listas protegidas:** las properties que entregan listas (`mascotas`,
  `consultas`, `recetas`...) devuelven una **copia**; agregar o quitar solo
  se hace con el método del dueño, que revisa repetidos y tipos.
- **Métodos internos `_x`:** de uso interno (`_despachar`,
  `_agregar_receta_interna`); el público revisa la condición y luego lo
  llama.
- **Objetos de valor inmutables:** `Divisa`, `Clima` y `Feriado` no tienen
  setters, y los resultados de los servicios son `@dataclass(frozen=True)`.
- **Datos sensibles:** la clave de la API vive en `Configuracion` con
  `repr=False` (al imprimir el objeto no aparece) y nunca en el código.

**Cómo se evita la duplicación de código:**

- **Herencia + abstracción:** `Persona` (abstracta) reúne RUT, nombre,
  apellido y teléfono con sus validaciones; `Propietario` y `Veterinario` las
  heredan y cada uno implementa `obtener_rol()`.
- **Ayudantes por capa:** funciones sueltas, sin clase base porque no guardan
  datos: `dao/ayudantes.py` (traducir errores de SQLite, armar objetos,
  revisar IDs) y `services/ayudantes.py` (buscar o lanzar).
- **Reglas en un solo lugar:** `utils/validaciones.py` (formato de RUT,
  teléfono, textos, topes...) la usan todos los modelos; `utils/mensajes.py`
  guarda los textos que se repetían.
- **Una sola pieza para internet:** `ClienteHTTP` (https, timeout,
  reintentos, tope de tamaño) lo usan los tres clientes de APIs.

### Decisiones de diseño (y por qué)

- **Persona abstracta + herencia** (Propietario, Veterinario): sin código
  repetido y cada rol obligado a implementar `obtener_rol()`.
- **Validaciones centralizadas** en `utils/validaciones.py` (las usan los
  modelos); las reglas que cruzan objetos, en los servicios; las pantallas
  solo convierten lo escrito. Cada pregunta se responde en un solo lugar. Se
  movió de `models/` a `utils/` junto con `comunas.py` y los textos repetidos
  (`mensajes.py`), porque no son clases del dominio sino herramientas que
  usan varias capas.
- **Consulta como raíz del agregado** y **un DAO por agregado**
  (`ConsultaDAO` guarda la consulta, su detalle y su receta en una
  transacción): con tres DAO separados, cada uno sería una transacción
  aparte y una consulta podría quedar COMPLETADA sin sus precios.
- **Máquina de estados como tabla** de transiciones permitidas.
- **Comparar por ID a la vista, sin clase base de igualdad:** con la BD cada
  lectura es un objeto nuevo (una "fotocopia"). Antes una clase `Entidad`
  redefinía `__eq__` y `__hash__` para todos los modelos; se quitó porque
  escondía la comparación (un `==` que en realidad comparaba IDs) y no
  resolvía nada que la BD no resolviera ya. Ahora quien compara lo hace a la
  vista (`e.id_especie == especie.id_especie`) y los conteos los hace la BD
  (`COUNT`). Los vínculos entre registros se resuelven en la BD: tablas
  intermedias (`VETERINARIO_ESPECIALIDAD`, `VETERINARIO_ESPECIE`) y consultas
  con `JOIN`. Un test revisa que ningún modelo redefina la igualdad.
- **Dominio sin `None`:** el ID es obligatorio en el constructor (el objeto
  lo arma el DAO después del `INSERT`), el detalle de una consulta es una
  lista de 0 o 1, el email vacío es `""` y la receta sin cobrar tiene precio
  `0` y `despachada=False`. Así ningún método tiene que preguntar "¿y si es
  `None`?", y la base de datos tampoco guarda `NULL` en los datos.
- **Excepción de dominio:** si a un constructor **o a un método** de un
  modelo le llega un `None` o un tipo equivocado, lanza `DatosInvalidosError`
  (nuestra), nunca un `ValueError`, `AttributeError` o `TypeError` de Python
  ni un `False` en silencio (por ejemplo, `puede_cambiar_a("X")` o
  `tiene_especialidad(None)`). Lo vigilan
  `test_none_o_tipo_invalido_lanzan_excepcion_de_dominio` y
  `test_metodos_del_dominio_rechazan_none_o_tipo_invalido`. Hereda también de `ValueError` para no romper los `except
  ValueError` que ya existían (por ejemplo, el del DAO que marca una fila
  dañada).
- **Servicios separados por tema** (antes un solo `ClinicaService` de 1.200
  líneas con los 7 DAO): cada servicio tiene una responsabilidad y solo puede
  tocar las tablas de su tema (mínimo privilegio: Farmacia no puede leer
  propietarios). Los catálogos van en su propio servicio porque los usan
  tanto Veterinarios como Mascotas. Los ayudantes comunes son
  funciones (`services/ayudantes.py`), sin herencia: no guardan datos.
- **La base de datos filtra, Python no:** para saber qué veterinarios
  atienden una especie, cuántas recetas tiene un medicamento o qué horas del
  día están llenas se usa `WHERE`, `JOIN` y `COUNT`, en vez de traer todas las
  filas y recorrerlas. Traer listados completos solo se hace cuando la
  pantalla los muestra completos.
- **`@contextmanager` solo en `ConexionDB`:** la transacción (commit,
  rollback, close) se escribe una vez; cada método del DAO la usa con `with`
  y traduce sus errores en su propio `try/except`, a la vista.
- **Anotaciones de tipos modernas** (`list[int]`, `X | None`): la
  documentación de Python marca `typing.List`, `Optional`... como alias
  obsoletos desde 3.9 (PEP 585) y 3.10 (PEP 604).
- **Los servicios no guardan nada en memoria:** la BD es la única fuente de
  verdad; dos ventanas abiertas ven los cambios de la otra en la siguiente
  operación.
- **Defensa en profundidad:** cada regla importante se revisa en el modelo o
  el servicio **y** en la BD (`CHECK`, `UNIQUE`, `FOREIGN KEY`, condiciones
  en el `WHERE`), por si otra ventana cambió algo justo antes.
- **Tests con los DAO reales y una BD temporal** (no con DAO falsos): si un
  DAO falso se portara distinto al real, el test pasaría y el programa
  fallaría.
- **Datos de demostración por los servicios**, no con SQL directo: pasan por
  las mismas validaciones que un usuario.
- **Carpeta `clientes/` aparte de `services/`**, porque "hablar con internet" (URL, JSON, reintentos) y "decidir
  qué hacer" (respaldo, a quién alertar) son responsabilidades distintas. Es
  la misma separación que hay con la base de datos: un cliente es a una API
  lo que un DAO es a SQLite. No repite al servicio: `MindicadorCliente` sabe
  **cómo** se pide el dólar y `DolarService` decide **cuándo** pedirlo y qué
  hacer si falla. Si mañana cambia la API del clima, solo cambia
  `WeatherApiCliente`; las reglas y las pantallas quedan iguales.
- **`ServiciosClinica` y `ServiciosExternos`** solo agrupan (sin lógica): el
  menú recibe 2 objetos en vez de uno por servicio, y una API nueva no agrega
  otro parámetro. Cada pantalla recibe **solo** los servicios que usa.
- **Servicios aparte para el dólar y el clima** (no dentro de los servicios
  de la clínica): responsabilidad única; además las reglas de la clínica no
  tienen que saber que existe internet.
- **`Divisa` y `Clima` como objetos de valor inmutables** (sin ID ni
  setters): se validan una sola vez al crearse y nadie los altera después.
- **`Decimal` en vez de `float`** para el dólar, los montos en USD y las
  temperaturas: `float` no representa exacto `0.1`, y un umbral de 28 °C debe
  compararse sin errores de redondeo.
- **El dólar se guarda (respaldo); el clima no**: un dólar de ayer sigue
  siendo útil con su fecha a la vista, pero un clima viejo daría alertas
  equivocadas.
- **Alerta de calor para perros y gatos**, no solo perros: hay razas de gato
  braquicéfalas (persa, himalayo). Quién es braquicéfalo lo dice la **raza
  guardada** (`RAZA.es_braquicefala`); si no se sabe la raza, la alerta lo
  dice con un mensaje fijo en vez de afirmarlo o de callarlo.
- **Raza como catálogo** (igual que las especies), no como texto libre: con
  texto libre "pug" y "pugg" serían distintas y no se sabría cuál es
  braquicéfala. Cada especie tiene su raza `NO ESPECIFICADA`, así una mascota
  nunca queda con la raza vacía (`NULL`).
- **Comunas como catálogo en el código**, no como tabla: son datos fijos que
  casi nunca cambian, y también los necesitan la configuración y el clima,
  que no usan la base de datos. Se aceptan las 346 y no solo las cercanas a
  la clínica: los clientes pueden venir de otras
  comunas, y la sucursal se puede cambiar en el `.env` sin tocar el código.
- **API 3 = feriados**, elegida tras probar también
  Farmacias de Turno MINSAL (datos sucios: farmacias con fechas de meses
  atrás y nombres dañados como `�U�OA`), TheDogAPI (exige clave y no dice
  qué razas son braquicéfalas) y QR Server (devuelve una imagen, no JSON).
  Los feriados se integran con una regla real de la clínica (reservar).
- **Feriado: preguntar, no bloquear**, ni siquiera en los irrenunciables: si
  hay un veterinario disponible, la hora debe poder reservarse.
- **La regla del feriado en el servicio** (`confirmar_feriado`), aunque la
  pregunta la hace la pantalla: la regla no depende de que cada pantalla se
  acuerde de preguntar.
- **`FeriadoService` inyectado en `CitaService`** (igual que los DAO): en
  los tests se reemplaza por uno simulado, sin internet, con los feriados que
  cada prueba necesita.
- **Feriados en memoria, sin tabla:** cambian muy poco y se piden una vez por
  año y sesión; guardarlos agregaría una tabla y un DAO sin una ganancia clara.
- **El año de los feriados no va en el `.env`:** sale de la fecha (hoy, o la
  fecha de la reserva). En el `.env` habría que cambiarlo a mano cada 1 de
  enero.
- **Opción 3 = horas por confirmar** y no un calendario: un calendario
  solo informa; la lista sirve para una tarea concreta de recepción.
- **Cita y consulta, en tablas distintas:** la cita es una promesa (alguien
  dice que vendrá) y la consulta es lo que pasó. Quien reserva puede no estar
  registrado, así que `CITA` guarda un RUT y no apunta a `PROPIETARIO`; los
  datos del dueño y de la mascota se piden cuando llegan.
- **El veterinario lo asigna una persona**, no el sistema: recepción sabe
  quién está operando o de vacaciones. El sistema solo impide lo imposible
  (que no atienda ese animal o que ya esté ocupado).
- **Una sola consulta SQL decide el cupo** (`SQL_HORAS_LLENAS`): la misma que
  marca una hora como no disponible la revisa al guardar, dentro de la
  transacción. Es prudente: si dos equipos comparten veterinarios puede
  marcar llena una hora que todavía cabría, pero nunca promete de más.
- **El horario son constantes de `CitaService`**, no reglas de la tabla: si
  la clínica cambia su horario, las citas antiguas se siguen leyendo.
- **La auditoría siempre va a internet:** responder con el dólar guardado o
  los feriados en memoria daría un `[OK]` aunque no hubiera conexión, la misma
  trampa de "no sé ≠ sí" que se evitó con los feriados.
- **`AuditoriaService` aparte e inyectado**, y no la revisión dentro de la
  pantalla: así se prueba con servicios simulados y tiempos fijos, sin
  internet ni esperas.
- **`quick_check` y no `integrity_check`:** revisa la estructura del archivo
  sin leer cada fila, así la opción 4 responde rápido aunque la base crezca.
- **`audit/` solo con el informe**, sobre el código real del proyecto, sin un
  script vulnerable de demostración (como en todo el proyecto: ningún código
  inseguro, ni de ejemplo).

---

## Diagramas de Procesos (BPMN 2.0)

Hay un diagrama BPMN por cada opción del 1 al 8 del menú principal. La 9
(datos de demostración) no es un proceso de la clínica, y la 10 (agenda)
todavía no tiene el suyo.
Los archivos están en [`docs/bpmn/`](docs/bpmn/) y se abren en VS Code con la
extensión **Draw.io Integration**.

| N° | Archivo | Proceso modelado | Participantes |
|---|---|---|---|
| 1 | [`01_submenu_farmacia.drawio`](docs/bpmn/01_submenu_farmacia.drawio) | Registrar medicamento | Auxiliar de Farmacia, Sistema |
| 2 | [`02_submenu_propietarios.drawio`](docs/bpmn/02_submenu_propietarios.drawio) | Ver ficha del propietario con alertas del clima | Tutor, Recepcionista, Veterinario, Sistema, API WeatherAPI |
| 3 | [`03_agenda_feriados.drawio`](docs/bpmn/03_agenda_feriados.drawio) | Revisar horas reservadas en feriado | Tutor, Recepcionista, Sistema, API Feriados |
| 4 | [`04_auditoria_conectividad.drawio`](docs/bpmn/04_auditoria_conectividad.drawio) | Revisar base de datos y las 3 APIs | Administrador, Sistema, APIs externas |
| 5 | [`05_submenu_veterinarios.drawio`](docs/bpmn/05_submenu_veterinarios.drawio) | Registrar veterinario | Administrador, Sistema |
| 6 | [`06_submenu_mascotas.drawio`](docs/bpmn/06_submenu_mascotas.drawio) | Eliminar mascota | Tutor, Recepcionista, Sistema |
| 7 | [`07_submenu_consultas.drawio`](docs/bpmn/07_submenu_consultas.drawio) | Iniciar atención (registrar diagnóstico) | Tutor, Recepcionista, Veterinario, Sistema |
| 8 | [`08_dolar_del_dia.drawio`](docs/bpmn/08_dolar_del_dia.drawio) | Ver dólar del día | Recepcionista, Sistema, API mindicador |

**Convenciones usadas**

- **Pools y carriles:** la clínica es un pool con un carril por rol que ejecuta
  tareas en ese proceso (no se dibujan carriles vacíos). El Tutor y las APIs son
  pools externos de caja negra: se comunican solo con flujos de mensaje
  (línea punteada).
- **Tipos de tarea:** de usuario (persona que usa el sistema), manual (persona
  fuera del sistema, por ejemplo examinar a la mascota) y de servicio (el sistema
  solo).
- **Compuertas exclusivas (XOR):** cada rama lleva su condición entre corchetes y
  cada error tiene su propio evento de fin.

### Opción 1: Registrar medicamento

Diagrama: [`docs/bpmn/01_submenu_farmacia.drawio`](docs/bpmn/01_submenu_farmacia.drawio)

**Trazabilidad:** RF-08, RF-09 · HU-04

**Explicación:**

El diagrama muestra el proceso de cómo se registra un medicamento en nuestro sistema, existen dos carriles el auxiliar de farmacia que ingresa los datos y el sistema de veterinaria.

El flujo comienza cuando el auxiliar escribe el nombre del medicamento, si este queda vacío el registro se cancela, si escribió algo el sistema revisa el formato correcto, si no sirve, muestra error y el auxiliar tiene que volver a escribir el nombre.

Con el formato correcto, el sistema busca en la DB si el medicamento ya existe, en caso de que no busca coincidencias de nombre, de haber alguna se lo recomienda para evitar errores de tipeo, además se revisa que la unidad de medida sea una conocida, si no se pregunta si se quiere registrar igual.

Una vez el nombre haya pasado por este proceso se ingresa el precio y el stock, que sea mayor a cero y que no sea negativo, respectivamente, de no cumplir esto se rechaza el registro, si está bien se guarda el medicamento en la base de datos.

### Opción 2: Ver ficha del propietario con alertas del clima

Diagrama: [`docs/bpmn/02_submenu_propietarios.drawio`](docs/bpmn/02_submenu_propietarios.drawio)

**Trazabilidad:** RF-03, RF-18 · HU-01, HU-08

**Explicación:** En este diagrama hay tres participantes,

- El tutor (propietario), dueño de las mascotas y participante externo.
- Pool de clínica Vetcare con sus tres carriles: Recepcionista, Veterinario y Sistema.
- Api WeatherAPI, servicio externo que entrega el clima.

El flujo comienza cuando el tutor pregunta por su mascota, por Rut la recepcionista busca al propietario, si este no existe el proceso se termina, de no ser así muestra sus datos, sus mascotas y total facturado.

Después el sistema pide a la API el clima de la comuna del tutor, en caso de no estar disponible se muestra la ficha igual, si responde, el sistema revisa si existe alguna alerta, Con más de 28 °C se alerta por las mascotas de razas braquicéfalas, sensibles al calor, y por los perros y gatos sin raza registrada. Con menos de 8 °C o con lluvia se alerta por los pacientes geriátricos.

En caso de existir alguna, el sistema muestra en pantalla las mismas que son comunicadas por la recepcionista al propietario que luego el veterinario revisa las alertas e indica los cuidados profesionales según corresponda.

El proceso culmina independientemente con la ficha revisada.

### Opción 3: Revisar horas reservadas en feriado

Diagrama: [`docs/bpmn/03_agenda_feriados.drawio`](docs/bpmn/03_agenda_feriados.drawio)

**Trazabilidad:** RF-14 · HU-09

**Explicación:**

**Participantes:**

- Tutor – Externo, recibe la llamada de la clínica
- Clínica VetCare, pool con dos carriles: Recepcionista y sistema
- Api de feriados- Externo, entrega los feriados oficiales de Chile.

El proceso comienza cuando la recepcionista abre la agenda en feriados desde el menú, el sistema busca si existen horas reservadas donde el día corresponda, en caso de que no se avisa que no tiene pendientes y el proceso termina.

Si existen horas en feriado, el sistema las agrupa por días y las muestra con el nombre del feriado y los detalles de la reserva, con esto la recepcionista puede llamar a cada tutor, siendo una tarea manual para confirmar la hora en la situación que el veterinario no esté disponible se cambie la misma.

### Opción 4: Revisar base de datos y las 3 APIs

Diagrama: [`docs/bpmn/04_auditoria_conectividad.drawio`](docs/bpmn/04_auditoria_conectividad.drawio)

**Trazabilidad:** RF-19 · HU-10

**Explicación:**

**Participantes:**

- Pool de la Clínica VetCare y sus dos carriles: Administrador y Sistema.
- Apis externas.

El proceso empieza cuando el administrador abre la auditoría desde el menú, donde el sistema revisa la base de datos y confirma que el archivo se pueda leer, después se consultan las 3 APIs externas una tras otra, de cada una se anota si respondió y cuanto tiempo tardó, en milisegundos (ms).

La falla no detiene la revisión, estas se anotan y se continúa con la siguiente, dando recomendaciones de cómo actuar en caso de error y actualizando el encabezado según corresponda.

Esto sirve para conocer en segundos qué anda mal en el sistema y detectar fallas a tiempo.

### Opción 5: Registrar veterinario

Diagrama: [`docs/bpmn/05_submenu_veterinarios.drawio`](docs/bpmn/05_submenu_veterinarios.drawio)

**Trazabilidad:** RF-04 · HU-02

**Explicación:**

**Participantes:**

- Pool de la Clínica VetCare y sus dos carriles: Administrador de la clínica y Sistema.

El proceso empieza cuando el administrador ingresa los datos personales del veterinario. Luego el sistema muestra el catálogo de especialidades y el administrador elige una. Puede agregar todas las que quiera, respondiendo "s" para seguir o "n" para terminar.

El sistema valida que las especialidades no estén repetidas y que existan en el catálogo. Después valida los datos del veterinario y si alguna validación falla, muestra un error de negocio y rechaza el registro sin guardar nada. Si todo está correcto, guarda al veterinario junto con sus especialidades y termina el registro.

Las especies que atiende el veterinario se pueden asignar luego, con la opción habilitada en el menú.

### Opción 6: Eliminar mascota

Diagrama: [`docs/bpmn/06_submenu_mascotas.drawio`](docs/bpmn/06_submenu_mascotas.drawio)

**Trazabilidad:** RNF-R04 (integridad de la BD) · HU-03

**Explicación:**

**Participantes:**

- Tutor - participante externo.
- Pool de la Clínica VetCare y sus dos carriles: Recepcionista y Sistema.

El proceso comienza cuando el propietario requiere eliminar su mascota del registro del sistema, la recepcionista ingresa el ID de la mascota y el sistema la busca en la base de datos, si no existe el proceso termina con que no se encontró la mascota, de lo contrario el sistema muestra sus datos y una confirmación de la eliminación, si se responde que no, se cancela y si la respuesta es sí, el sistema revisa el historial clínico y en el caso que la mascota tenga una o mas consultas, se muestra un error de negocio porque no se puede perder este historial. Si no tiene consultas el sistema elimina de la base de datos al paciente.

Además, la llave foránea de la base de datos funciona como una segunda barrera. Aunque otra ventana agregara una consulta justo antes, la base de datos igual impediría borrar la mascota.

### Opción 7: Iniciar atención (registrar diagnóstico)

Diagrama: [`docs/bpmn/07_submenu_consultas.drawio`](docs/bpmn/07_submenu_consultas.drawio)

**Trazabilidad:** RF-15 · HU-06

**Explicación:**

**Participantes:**

- Tutor (participante externo).
- Pool de la Clínica VetCare y sus tres carriles: Recepcionista, Veterinario y Sistema.

El proceso empieza cuando el tutor llega con su mascota a la hora agendada, la recepcionista confirma su llegada (Agenda, opción 4, que crea la consulta) y el veterinario atiende a la mascota.

Luego el veterinario abre la opción "iniciar atención" y el sistema lista las consultas agendadas que hay en la base de datos. Si no hay ninguna, el proceso termina sin consultas para atender.

En caso de existir el veterinario elige la consulta ingresa el diagnóstico y el tratamiento en una AGENDADA que no tenga un diagnóstico previo, solo así la consulta pasa al estado EN_ATENCION, donde se explica el diagnóstico y tratamiento manualmente, donde en esta etapa se puede agregar medicamentos a la receta así finalmente pasar a una cita COMPLETADA.

### Opción 8: Ver dólar del día

Diagrama: [`docs/bpmn/08_dolar_del_dia.drawio`](docs/bpmn/08_dolar_del_dia.drawio)

**Trazabilidad:** RF-11, RF-12 · HU-07

**Explicación:**

**Participantes:**

- Pool de la Clínica VetCare y sus dos carriles: Recepcionista y Sistema.
- API mindicador (participante externo).

El proceso empieza cuando la recepcionista abre la opción 8, donde el sistema lee el último valor guardado en la base de datos, en caso de existir uno de hoy, se usa directamente y evita una consulta innecesaria a internet.

En caso de no existir uno, el sistema pide el dólar a la API, si logra responder con datos correctos el sistema guarda el valor nuevo en la DB, si no responde por falla de conexión, timeout o datos sucios, la aplicación busca igualmente el último valor guardado como respaldo, si no hay uno, aparece el mensaje que no está disponible el valor del dólar.

Cuando hay un valor el sistema lo muestra con fecha y si es un respaldo también se indica con sus datos, para que el recepcionista sepa que el valor no es del día de hoy, finalmente se actualiza el encabezado del menú con su respectiva información

---

## 1. Arquitectura del Proyecto

```
[ .env ] ──► [ config/ ]  clave de la API del clima y comuna de la sucursal
                 │        (se valida al iniciar: fail-fast)
                 ▼
[ main.py ]  arma las piezas: conexión -> DAO -> servicios -> menú
     │
     ▼
[ Presentación (screens/) ] ──► [ utils/ ]  (pedir datos, mostrar avisos)
     │  solo habla con los servicios
     ▼
[ Servicios (services/) ] ─────────────► [ Modelos de dominio (models/) ]
     │  7 de la clínica (uno por tema),            ▲          ▲
     │  DolarService, ClimaService,                │          │ (JSON -> objeto)
     │  FeriadoService, AuditoriaService           │          │
     ├──► [ Clientes de APIs (clientes/) ] ────────┼──────────┘
     │      requests: https, timeout, reintentos   │
     ▼                                             │ (hidratación)
[ Acceso a Datos / DAO (dao/) ] ───────────────────┘
     │  SQL parametrizado, traducción de errores
     ▼
[ Persistencia (database/) ]  conexión, transacción, PRAGMA foreign_keys
     │
     ▼
[ database/clinica_vetcare.db ]  (si falta, se crea sola)
```

- **Presentación (`screens/`)**: menús de consola. Pide datos, llama a los
  servicios y muestra el resultado o el error. **No tiene reglas de negocio**
  y nunca habla con un DAO, con la base de datos ni con internet.
- **Servicios (`services/`)**: las reglas de la clínica están repartidas en
  **siete servicios, uno por tema** (responsabilidad única): `CatalogoService`
  (especies, especialidades y razas), `PropietarioService` (incluye la facturación),
  `VeterinarioService` (regla de exóticos), `MascotaService`,
  `FarmaciaService` (inventario), `CitaService` (agenda de horas y feriados) y
  `ConsultaService` (recibir al paciente, receta y cobro). Importan los ayudantes de `services/ayudantes.py` y cada uno
  recibe **solo los DAO de su tema** (Farmacia no puede leer propietarios).
  `ServiciosClinica` solo los agrupa para que `main.py` los entregue al menú.
  No guardan listas en memoria: **la base de datos es la única fuente de
  verdad**. Cada operación: *leer con el DAO → aplicar reglas en memoria →
  guardar con el DAO*. `DolarService`, `ClimaService` y
  `FeriadoService` son servicios **aparte** (responsabilidad única): deciden
  de dónde sale el dólar, a qué mascotas alertar según el clima y qué días
  son feriado. `AuditoriaService` revisa si la base de datos y las APIs
  responden (opción 4). `ServiciosExternos` agrupa estos cuatro.
- **Clientes (`clientes/`)**: las únicas piezas que hablan con internet.
  `ClienteHTTP` hace las peticiones; `MindicadorCliente`, `WeatherApiCliente`
  y `FeriadosCliente` traducen el JSON de cada API a un objeto del dominio
  (`Divisa`, `Clima`, `Feriado`).
- **Configuración (`config/`)**: `Configuracion` lee el `.env` una vez al
  iniciar y valida cada dato.
- **DAO (`dao/`)**: un DAO por entidad (y uno por agregado: `ConsultaDAO`
  maneja la consulta, su detalle y su receta). Tiene el SQL de su tabla, convierte filas
  en objetos (*hidratación*) y traduce los errores de SQLite a errores propios.
- **Modelos (`models/`)**: entidades del dominio con atributos privados,
  `@property` y setters que validan. Los modelos **no saben que existe una
  base de datos**.
- **Persistencia (`database/`)**: `ConexionDB` entrega conexiones con un
  *context manager*: `commit()` si todo sale bien, `rollback()` si algo falla,
  y siempre `close()`.

**Regla de dependencias (Clean Architecture):** `models/`, `dao/` y
`services/` nunca importan `screens/` ni piden datos por consola (no hay
`input()` ni `print()` en ellos). De `utils/` solo usan tres módulos sin
consola: `validaciones` (reglas de formato), `comunas` (catálogo oficial) y
`mensajes` (textos que se repetían en varios archivos). Las dependencias se
**inyectan** por el constructor (cada servicio recibe sus DAO; `CitaService`
también el `FeriadoService`; cada DAO recibe la `ConexionDB`). Así, los
tests usan exactamente las mismas clases con una base de datos temporal, sin tocar la real. Lo mismo con internet: los clientes
reciben el `ClienteHTTP` y este recibe la sesión de `requests`, así los tests
usan una sesión simulada (sin internet y sin esperar segundos reales).

### Integración con APIs externas

| API | Qué entrega | Dónde se ve | Si falla |
|---|---|---|---|
| **1. mindicador.cl** (dólar observado, sin clave) | Pesos por 1 dólar y su fecha | Encabezado del menú, opción 8, detalle de un medicamento (Farmacia 7) y total de una consulta (Consultas 3) | Se muestra el **último valor guardado** (tabla `DIVISA`) con el aviso `[!] Valor guardado del ...`; si no hay ninguno, "no disponible" |
| **2. WeatherAPI.com** (clima actual, con clave en `.env`) | Temperatura, sensación térmica, humedad, condición y si llueve | Encabezado del menú (clima de la sucursal) y ficha del propietario (clima de **su** comuna, con alertas) | `[!] Clima no disponible: ...` y la pantalla se muestra igual |
| **3. api.boostr.cl** (feriados de Chile, sin clave) | Fecha, nombre y si es irrenunciable de cada feriado del año | Encabezado del menú (próximo feriado), al reservar una hora ("¿Agendar igual?") y opción 3 (horas reservadas en feriados) | Encabezado "no disponible"; al reservar, aviso `[!] No se pudo verificar...` y se reserva igual; en la opción 3, las horas que no se pudieron revisar se listan aparte |

Cada API pasa por las mismas cuatro piezas, cada una con una sola tarea:

```
ClienteHTTP        GET con https, timeout y reintentos  ──► JSON (dict)
      │
      ▼
MindicadorCliente / WeatherApiCliente / FeriadosCliente
                   JSON -> Divisa / Clima / Feriado (deserialización)
      │
      ▼
DolarService / ClimaService / FeriadoService
                   reglas: respaldo, "ya es de hoy", a quién alertar, ¿es feriado?
      │
      ▼
dolar_screen / clima_screen / feriado_screen   solo muestran (y avisan si algo falló)
```

**Por qué la API 1 y la API 3 no usan clave:** mindicador.cl y api.boostr.cl
son **servicios públicos de solo lectura**: entregan datos que ya son públicos
(el dólar observado que publica el Banco Central y los feriados que fija la
ley) y no piden registrarse ni identificarse, así que no hay ninguna
credencial que proteger. Las tres medidas de seguridad que sí aplican se
mantienen igual que en la API 2: solo `https://` (los datos no viajan sin
cifrar), timeout y reintentos acotados (no se abusa del servicio) y la
respuesta se valida como **entrada no confiable** (si la API fuera
suplantada o respondiera algo dañado, no entra al sistema). Solo WeatherAPI
exige clave, y por eso es la única que va en el `.env`.

**Deserialización en 3 capas** (el JSON de una API es una entrada no
confiable, igual que lo que escribe un usuario):

1. **Estructura:** ¿llegó un `dict` con las llaves esperadas (`serie`,
   `location`, `current`, `status`, `data`...)? Si no,
   `DatosExternosInvalidosError`.
2. **Mapeo a mano:** cada dato se toma con `.get("llave")` y se entrega al
   constructor con su nombre. Nunca `Divisa(**datos)`: eso sería
   *asignación masiva* (la API decidiría qué atributos llenar).
3. **Contenido:** lo valida el modelo (`Divisa`, `Clima`, `Feriado`) con las
   mismas reglas de siempre (rango de temperatura, valor positivo, fecha
   válida...).

Los números con decimales se leen como `Decimal` (`parse_float=Decimal`), no
como `float`, que no es exacto (`0.1 + 0.2` da `0.30000000000000004`).

**Resiliencia de red (`ClienteHTTP`):**

- **Timeout** en toda petición (3 segundos): el programa nunca queda colgado.
- **Reintentos** solo ante fallas **pasajeras** (sin conexión, demora, código
  429 "demasiadas peticiones" o 5xx "falla del servidor"), con una pausa que
  se duplica (1 s, 2 s...). Las fallas **permanentes** (400, 401, 404) no se
  reintentan: insistir no las arregla.
- **Degradación elegante:** si una API falla, se avisa con `[!]` y el resto
  del programa sigue. El dólar tiene **respaldo** en la base de datos.
- **No pedir de más:** el dólar, el clima y el próximo feriado del encabezado
  se consultan una vez al iniciar; si el dólar guardado ya es de hoy, no se va
  a internet; los feriados de cada año se piden una sola vez por sesión.

**Controles de flujo para consumir las APIs** (quién puede llegar a
internet, cuándo y con qué datos):

1. **Una sola puerta:** solo `ClienteHTTP` hace peticiones. Las pantallas
   nunca llaman a una API; piden el dato a un servicio, y el servicio a su
   cliente.
2. **Destinos fijos:** las 3 URLs son constantes del código; ningún dato del
   usuario decide a qué servidor se conecta el programa (evita SSRF,
   OWASP A10).
3. **Datos revisados antes de salir:** la comuna sale del catálogo oficial,
   el año de los feriados debe ser un entero de 2000 a 2100 y todo viaja en
   `params={}`. Un dato inválido se rechaza **sin** ir a internet.
4. **Sin configuración válida no hay consumo:** si el `.env` falta o la
   clave tiene mal formato, el programa no inicia (fail-fast) y no se
   envía ninguna petición.
5. **Consumo acotado:** se consulta solo lo necesario (dólar guardado de hoy
   = no se pide; feriados una vez por año; clima de cada comuna, como mucho
   una vez cada 10 minutos), con máximo 2 intentos (ajustable en el `.env`) y pausa entre ellos.

**Configuración (`.env`, fail-fast):** la clave de WeatherAPI
(`WEATHER_API_KEY`) y la comuna de la sucursal (`VETCARE_COMUNA_SUCURSAL`)
se leen del archivo `.env` con `python-dotenv`. Si falta un dato o está mal
escrito, el programa **avisa y no inicia** (es mejor fallar al partir que a
mitad de una atención). El `.env` **no se sube al repositorio**: se sube
`.env.example`, la plantilla sin clave. Los tiempos de espera
(`VETCARE_TIMEOUT_SEGUNDOS` y `VETCARE_MAX_INTENTOS`) son **opcionales**: si
faltan se usan 3 s y 2 intentos, pero mal escritos tampoco dejan iniciar.

**Mañas de WeatherAPI** (probadas con la API real):

- No entiende tildes ni ñ (`"Ñuñoa, Chile"` devolvía Colombia): se envía la
  comuna sin tildes (`"Nunoa, Chile"`).
- Si no encuentra el lugar **no da error**: devuelve otro parecido
  (`"Hualpen, Chile"` devolvía Honduras). Por eso `WeatherApiCliente` revisa
  que la respuesta sea **de Chile y con el mismo nombre** de la comuna
  pedida; si no, informa "no encontró la comuna".
- Algunas comunas reales no las conoce por nombre (Hualpén, San Pedro de la
  Paz, Alto Biobío, Independencia). Se probó agregar la región a la búsqueda:
  arregla algunos casos, pero empeora otros (con "Biobio" mandó Los Ángeles a
  la Región de Los Lagos) y no resuelve esas comunas. Por eso no se usa; la
  solución completa (coordenadas) queda en [Mejoras Futuras](#9-mejoras-futuras).

### Alertas climáticas preventivas

`Clima` responde **qué riesgo hay** y `ClimaService` decide **a qué mascotas
del propietario afecta** (`revisar_clima_de(propietario)` devuelve un
`AlertasClima` inmutable):

| Condición (temperatura real, no la sensación térmica) | Mascotas nombradas | Por qué |
|---|---|---|
| **Más de 28 °C** | Las de **raza braquicéfala** (`raza.es_braquicefala`) y los **perros y gatos sin raza registrada**, con un mensaje fijo que lo aclara | Es común hablar solo de razas caninas, pero los gatos persa e himalayo también son braquicéfalos (hocico corto) y sufren el calor igual. Una raza conocida que no es braquicéfala (labrador, siamés...) no genera alerta |
| **Menos de 8 °C o lluvia** | Los **pacientes geriátricos** de cualquier especie, con su edad | La edad geriátrica ya está en el catálogo de especies (perro desde 7 años, conejo desde 5...) |

Si hay calor y lluvia el mismo día, salen las dos alertas. Ejemplo de la
ficha de un propietario de Los Ángeles un día de calor:

```
 [MONITOREO CLIMÁTICO COMUNAL]:
 Localidad consultada : Los Ángeles
 Temperatura Actual   : 31,2°C (Sensación Térmica: 33,0°C)
 Condición            : Soleado (Humedad: 38%)
 Última medición      : 04-12-2026 15:30

 >>> ALERTA PREVENTIVA VETCARE: RIESGO DE GOLPE DE CALOR <<<
 ATENCIÓN: La temperatura en Los Ángeles supera los 28°C. Tener especial
 consideración con:
   - Firulais: raza braquicéfala (BULLDOG FRANCES).
   - Luna: raza no registrada. Si es bulldog, pug o persa, también.
 1. Prohibir paseos en asfalto caliente y ejercicio intenso entre 11:00 y 19:00
    hrs.
 2. Disponer de agua fresca permanente y lugares ventilados con sombra.
 3. Ante respiración ruidosa o jadeo excesivo, aplicar paños tibios y acudir a
    urgencia.
```

Sin riesgo se muestra `[OK] Sin alertas climáticas para sus pacientes.` El
encabezado del menú principal muestra una alerta **general** de una línea
(sin nombres, porque no mira a ningún propietario). El clima **no se guarda**
en la base de datos (solo 10 minutos en memoria, para no pedirlo en cada
ficha de la misma comuna): cambia a cada rato y un clima viejo daría alertas
equivocadas.

### Catálogo de comunas

El clima se consulta por la comuna del propietario, así que la comuna debe
existir de verdad. `utils/comunas.py` tiene las **346 comunas de Chile**
(fuente: anexo "Comunas de Chile" de Wikipedia, con los códigos CUT oficiales
de SUBDERE/INE; se revisó que fueran 346, sin repetidas y con el conteo
oficial por región).

- Es un **catálogo de datos, no una clase**: una comuna no tiene ID, no
  cambia y no tiene comportamiento; solo se consulta.
- Se compara **sin tildes, mayúsculas, espacios ni guiones**: `"los angeles"`,
  `"LOS ÁNGELES"` y `"nunoa"` se guardan como `"Los Ángeles"` y `"Ñuñoa"`
  (siempre el nombre oficial).
- Si no existe, se sugieren hasta 3 parecidas con `difflib`:

```
Comuna (ej: Los Ángeles): Concepsion
[!] El campo 'comuna' no es una comuna de Chile: 'Concepsion'.
Comunas parecidas:
 1. Concepción
 2. Concón
 0. Escribir de nuevo
```

- Se aplica en un solo lugar (`validar_comuna`), así protege a la vez al
  propietario, a la comuna de la sucursal del `.env`, al clima y al cliente
  de WeatherAPI.

### Agenda de horas

La opción 10 del menú principal. Una **cita** (`CITA`) es la hora reservada; la
**consulta** (`CONSULTA`) nace cuando el paciente llega.

```
Reservar (RUT, teléfono, animal, motivo, día y hora)
   │
   ▼
POR_ASIGNAR ──► recepción elige veterinario ──► ASIGNADA ──► llega el paciente ──► RECIBIDA
   │                                               │                              (+ consulta)
   └───────────────────────┬───────────────────────┘
                           └──► CANCELADA (libera la hora)
```

- **Reservar es corto:** quien llama puede no estar registrado, así que no se
  piden los datos de la mascota. Si el RUT ya es de un propietario, Enter
  mantiene su teléfono. Si ese RUT ya tiene una hora pendiente, se muestra y
  no se reserva otra.
- **Las horas sin cupo se ven, pero no tienen número** para elegirlas. El cupo
  de cada bloque de 30 minutos es la cantidad de veterinarios que atienden ese
  animal; una cita de otro animal también cuenta si la atendería alguno de
  ellos.
- **Dos ventanas a la vez:** el cupo se revisa otra vez al guardar, dentro de
  una transacción `BEGIN IMMEDIATE` (la segunda ventana espera a la primera),
  y un índice `UNIQUE` impide que un veterinario tenga dos citas a la misma
  hora.
- **Aviso en el menú principal:** cuántas horas esperan veterinario.
- **Al recibir** se registran el dueño y la mascota si es su primera visita, y
  se crea la consulta con el veterinario y el motivo de la cita.
- **Cambiar el día o la hora** mantiene al veterinario si está libre; si no,
  la cita vuelve a POR_ASIGNAR y se ofrece elegir otro.
- **Una urgencia** se registra en Consultas, opción 2, sin hora y sin ocupar
  cupo.

### Feriados oficiales (API 3)

API: **Feriados Oficiales de Chile**
(`https://api.boostr.cl/holidays/{año}.json`). Se usa en tres lugares:

1. **Encabezado del menú:** el próximo feriado y cuánto falta.

```
 [PRÓXIMO FERIADO]  : Inmaculada Concepción, martes 08-12 (en 2 días)
```

2. **Al reservar o cambiar una hora:** si la fecha es feriado (irrenunciable o no),
   el sistema pregunta si hay quien atienda. La clínica puede abrir en un
   feriado si hay personal, así que **no se bloquea**: se pide confirmar.

```
[!] El 25-12-2026 es feriado irrenunciable: Navidad.
¿Hay quien atienda ese día? ¿Agendar igual? (s/n):
```

   La regla vive en el **servicio**, no solo en la pantalla:
   `CitaService.reservar(..., confirmar_feriado=False)` rechaza un feriado que
   no venga confirmado con `True`. Así, aunque una pantalla se olvide de
   preguntar, nunca se reserva en un feriado sin confirmación.

3. **Opción 3 del menú, "Agenda en Feriados: Horas por Confirmar"**: las horas
   reservadas que caen en un feriado, agrupadas por día, con el teléfono de
   quien reservó, para que recepción confirme quién atiende o llame para
   cambiar la hora (Agenda, opción 5).

**Mañas de la API** (probadas con la API real):

- Un año que **no conoce** (1990, 2030) responde `"status": "success"` con la
  lista **vacía**. Eso no significa "ese año no hay feriados" sino "no sé":
  `FeriadosCliente` lo trata como error.
- Un año **inválido** (`/holidays/abc.json`) devuelve los feriados del año
  actual **sin avisar**. Por eso el año se valida antes de salir a internet
  (entero entre 2000 y 2100, lo único variable de la URL) y se revisa que
  cada feriado recibido sea del año pedido.
- El parámetro `?year=2027` no funciona (lo ignora): el año va en la ruta.

**"No sé" no es "no":** si la API no responde, `FeriadoService.buscar_feriado`
lanza `ServicioExternoError` en vez de devolver `None` ("no es feriado").
Así la pantalla dice "no se pudo verificar" y la opción 3 lista esas
horas aparte, en vez de mostrar un `[OK]` falso. Los feriados **no se
guardan** en la base de datos: se piden por año y quedan en memoria mientras
el programa está abierto (si la API falló, se vuelve a intentar en la
siguiente pregunta).

### Auditoría y estado de conectividad (opción 4)

La opción 4 del menú principal revisa **en ese momento** las cuatro piezas de
las que depende el programa y cuánto se demora cada una:

```
 Revisado el lunes 07-12-2026 a las 15:31:09
--------------------------------------------------------------------------------
 [OK] Base de datos (SQLite)        : íntegra (revisión quick_check)        1 ms
 [OK] Configuración (.env)          : validada al iniciar, clave oculta
 [!]  API 1 Dólar (mindicador.cl)   : no responde                       5.133 ms
      Motivo: El servicio externo no respondió a tiempo. Se intentó 2 veces.
 [OK] API 2 Clima (weatherapi.com)  : 24,9°C, Nublado                      77 ms
 [OK] API 3 Feriados (api.boostr.cl): 08-12 Inmaculada Concepción          97 ms
--------------------------------------------------------------------------------
 Resultado: 3 de 4 servicios operativos.
```

- **Base de datos:** `ConexionDB.revisar_integridad()` ejecuta
  `PRAGMA quick_check`, que revisa la estructura del archivo `.db` sin leer
  cada fila. Si el archivo está dañado o ni siquiera es una base de datos, se
  informa sin detalles técnicos.
- **Configuración:** si el `.env` faltara o estuviera mal, el programa no
  habría abierto (fail-fast), así que solo se informa que está validada. La
  clave **nunca** se muestra, ni siquiera en parte.
- **Las 3 APIs, siempre por internet:** la auditoría usa métodos que **no**
  miran lo guardado (`DolarService.actualizar_dolar()`,
  `FeriadoService.actualizar_proximo_feriado()` y el clima, que nunca se
  guarda). Si usara el dólar guardado de hoy, diría `[OK]` aunque no hubiera
  conexión: un "sí" falso. Si el dólar no responde pero hay uno guardado, la
  fila marca `[!]` y además dice qué valor guardado se usará.
- **Una falla no detiene la revisión:** se revisan las cuatro aunque alguna
  falle. Si fallan las tres APIs a la vez, el problema más probable es la
  conexión del equipo, y la pantalla lo dice.
- **El tiempo** se mide con `time.perf_counter` (un cronómetro que no salta
  si alguien cambia la hora del equipo).
- **Actualiza el encabezado:** al volver al menú, el clima, el dólar y el
  próximo feriado del encabezado quedan con lo recién revisado, sin volver a
  preguntar a internet.
- **Seguridad:** de cada API se muestra solo el dominio, nunca la URL completa
  (la del clima lleva la clave), y los motivos son los mensajes propios de
  `ServicioExternoError`, que no incluyen la URL.

La revisión la hace `AuditoriaService` (servicio aparte, con sus piezas
**inyectadas**: la conexión y los servicios del dólar, el clima y los
feriados). Devuelve un `ResultadoAuditoria` inmutable con un `EstadoServicio`
por pieza (`disponible`, `milisegundos`, `motivo`). Solo atrapa los errores de
VetCare (red, base de datos): un error de programación sube y no se disfraza
de "sin conexión".

---

## 2. Seguridad y Prevención de SQL Injection (OWASP A03)

La **inyección SQL** ocurre cuando lo que escribe el usuario se pega dentro
del texto de una sentencia SQL: el usuario deja de entregar *datos* y pasa a
escribir *código* que la base de datos ejecuta.

> **Decisión del proyecto:** VetCare **no contiene ningún DAO inseguro**, ni
> siquiera como demostración. El ejemplo vulnerable aparece **solo como texto
> en esta sección**; los tests atacan a los DAO reales y prueban que resisten.

### El riesgo: inyección SQL por concatenación (f-strings)

Así se vería un DAO vulnerable (**este código NO existe en el proyecto**):

```python
# INSEGURO: el texto del usuario se pega dentro del SQL
sql = f"SELECT * FROM MEDICAMENTO WHERE nombre_comercial LIKE '%{termino}%';"
conn.execute(sql)
```

Si el usuario escribe `' OR '1'='1`, la sentencia que recibe SQLite es:

```sql
SELECT * FROM MEDICAMENTO WHERE nombre_comercial LIKE '%' OR '1'='1%';
```

`'1'='1'` siempre es verdadero, así que la búsqueda devuelve **toda la
tabla** (fuga de datos). Con `'; DROP TABLE MEDICAMENTO; --` el atacante
intentaría además borrar la tabla.

### La solución: consultas parametrizadas

En todos los DAO el SQL es **fijo** y los datos viajan aparte, en la tupla de
parámetros, reemplazando a los `?` (`dao/medicamento_dao.py`):

```python
sql = "SELECT ... FROM MEDICAMENTO WHERE id_medicamento = ?;"
conn.execute(sql, (id_medicamento,))
```

SQLite compila primero la sentencia y después recibe el valor por un canal
separado: `' OR '1'='1` se trata como **un texto más**, no como código. La
búsqueda no encuentra ningún medicamento con ese nombre y devuelve 0 filas.

### Búsquedas parciales seguras (`LIKE ? ESCAPE`)

Los comodines `%` se agregan **al dato en Python**, nunca al SQL. Además se
*escapan* los comodines que escriba el usuario: sin eso, buscar `%` o `_`
traería todos los medicamentos.

```python
sql = r"""
    SELECT id_medicamento, nombre_comercial, precio, stock
    FROM MEDICAMENTO
    WHERE nombre_comercial LIKE ? ESCAPE '\'
    ORDER BY nombre_comercial;
"""
patron = f"%{self._escapar_comodines(termino.strip())}%"
conn.execute(sql, (patron,))
```

### Cómo se comprueba

`tests/test_seguridad_sqli.py` revisa **los 10 DAO** a la vez (los 9 de la
clínica y `DivisaDAO`; este último se busca por código y no por ID, así que
sus ataques están en `test_divisa_dao.py`):

| Test | Qué prueba |
|---|---|
| `test_ningun_sql_se_arma_pegando_texto` | Lee el código de cada archivo de `dao/` con `ast` (el "árbol" que arma Python al leer un archivo) y falla si encuentra un f-string, `+`, `%` o `.format()` con SQL, o un `execute()` sin un SQL fijo. Si alguien agrega un DAO inseguro en el futuro, este test lo detecta. |
| `test_el_revisor_detecta_un_dao_inseguro` | Le entrega código inseguro **escrito como texto** (nunca se ejecuta ni queda en el proyecto) y comprueba que el revisor lo detecta. |
| `test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa` | Con una BD de demostración, ataca `obtener_por_id_estricto` de los 9 DAO con `"1 OR 1=1"`, `"' OR '1'='1"`, `True`, `1.0`, `None`... Todos responden "no existe", sin traer datos ni cerrar el programa. |

Además, cada `tests/test_*_dao.py` ataca las búsquedas de su propia tabla con
`' OR '1'='1`, `' OR 1=1 --`, `'; DROP TABLE ...; --` y
`' UNION SELECT ... FROM sqlite_master --`: todas devuelven 0 filas y la tabla
sigue intacta.

**Resultado obtenido:**

![Evidencia - Auditoría de seguridad SQL Injection](tests/image/resultado_test_seguridad_sqli.png)

### Otras medidas de seguridad

| Medida | Dónde | Qué evita |
|---|---|---|
| **Validación de entradas en el modelo** (lista blanca de símbolos en nombres de medicamentos, solo letras en nombres de personas, RUT con dígito verificador, teléfono de 9 dígitos) | `utils/validaciones.py` | Datos basura o con forma de ataque (`X'); DROP TABLE...` no es un nombre válido) |
| **Rechazo de caracteres de control e invisibles** en todos los textos | `validar_texto` | *Inyección en la terminal* (CWE-150): un motivo con `\x1b[2J` borraría la consola y podría pintar un `[OK]` falso |
| **Topes máximos** de largo de texto y de números (precio, stock, cantidad, valor base, edad) | sección `TOPES` de `utils/validaciones.py` | Textos de un millón de letras, precios absurdos, números que no caben en la BD |
| **IDs revisados en el DAO** (`es_id_posible`: solo `int` de 1 a 2⁶³−1, nunca `bool`) | `dao/ayudantes.py` | Que un texto como ID cierre el programa, o que `True`/`1.0` traigan el registro 1 |
| **Mensajes de error sin detalles técnicos** (tablas, SQL, rutas) y error original guardado con `raise ... from error` | `traducir_error` (`dao/ayudantes.py`) | Darle pistas a un atacante sobre la estructura interna |
| **Sin traceback para el usuario**: `main()` atrapa Ctrl+C y los errores inesperados y muestra un mensaje genérico | `main.py` | Exponer rutas, funciones y líneas del código (CWE-209) |
| **Tablas `STRICT` + `CHECK` + `FOREIGN KEY` + índices `UNIQUE`** | cada DAO | Que un dato inválido llegue a la BD aunque alguien se salte el programa (segunda barrera) |
| **Listas de IDs como UN solo parámetro** (`WHERE id IN (SELECT value FROM json_each(?))`): el SQL queda fijo aunque la lista cambie de largo | `ids_en_json` (`dao/ayudantes.py`), `listar_por_ids`, `listar_por_estados` | Armar `IN (?, ?, ?...)` pegando texto según el largo de la lista (lo que el revisor `ast` prohíbe) |
| **Datos validados ANTES del INSERT** (`validar_datos` del modelo) y objeto armado por el DAO con el ID de la BD, dentro de la transacción | `models/`, cada `insertar` | Objetos a medias o sin ID; un ID gastado por un registro que falló |
| **Transacciones atómicas** (todo o nada) | `ConexionDB` y `ConsultaDAO.completar` | Consultas cobradas a medias, stock descontado sin cobrar |
| **Cupo de la agenda revisado al guardar**, en una transacción `BEGIN IMMEDIATE`, más un índice `UNIQUE` veterinario + día + hora | `CitaDAO` | Que dos ventanas tomen el mismo último cupo, o que un veterinario quede con dos pacientes a la misma hora |
| **Operaciones en SQL contra "actualización perdida"** (`stock = stock - ? WHERE stock >= ?`, `stock + ? <= ?`) | `ConsultaDAO`, `MedicamentoDAO` | Que dos ventanas abiertas descuenten o repongan el mismo stock y una pise a la otra |
| **`subprocess` sin `shell=True`** para limpiar la pantalla | `utils/utilidades.py` | Inyección de comandos del sistema operativo |
| **Sin usuarios ni contraseñas escritos en el código** (no hay "superadmin" oculto) | todo el proyecto | Puertas traseras (CWE-798) |
| **Clave de la API fuera del código**: en el `.env` (no se sube al repositorio), validada al iniciar y **nunca mostrada** (no sale en `repr` ni en los mensajes de error; un test lo revisa) | `config/configuracion.py`, `WeatherApiCliente` | Filtrar la credencial en el código publicado o en pantalla (CWE-798) |
| **Solo `https://`** y **timeout** en toda petición | `ClienteHTTP` | Datos viajando sin cifrar (CWE-319); programa colgado esperando a un servidor |
| **https y lista blanca de sitios, también después de redirigir**: se revisa cada paso y la dirección final, no solo la inicial | `ClienteHTTP._revisar_redirecciones` | Que una redirección lleve la consulta (y la clave) a `http://` sin cifrar (CWE-319; hallazgo #4 de la auditoría) |
| **Tope de 1 MB por respuesta**, leída por partes (`stream=True` + `iter_content`), y conexión cerrada siempre | `ClienteHTTP._leer_json` | Que una respuesta gigante o comprimida agote la memoria (CWE-770; hallazgo #3) |
| **Plazo total (timeout × 3, 9 s por defecto) para recibir una respuesta**, medido con `time.monotonic()` (el `timeout` de requests vale por cada lectura, no por toda la respuesta) | `ClienteHTTP._leer_json` | Que un servidor que envía la respuesta de a poco deje el menú congelado (CWE-400; hallazgo #7) |
| **Dependencias revisadas con `pip-audit`** (sin vulnerabilidades conocidas, 07-12-2026) | `requirements.txt` | Usar una librería con una vulnerabilidad publicada (CWE-1104; hallazgo #6) |
| **Parámetros de la URL con `params={}`** (requests los codifica) + **lista blanca** en lo que viaja en la URL (comuna: letras, espacio, `-`, `'`; código de divisa: `a-z` y `_`) | `ClienteHTTP`, `validar_comuna`, `Divisa` | *Inyección de parámetros*: una comuna `Temuco&key=otra` agregaría otro parámetro |
| **Respuestas de las APIs validadas como entrada no confiable** (estructura, mapeo a mano sin asignación masiva, contenido validado por el modelo) | `clientes/` | Que una respuesta alterada o dañada meta datos inválidos al sistema |
| **Comuna solo del catálogo oficial** (346 comunas) | `utils/comunas.py` | Comunas inventadas o mal escritas que la API del clima confundiría con otro lugar |
| **Año de los feriados validado antes de armar la URL** (solo un entero de 2000 a 2100) y **cada feriado revisado contra el año pedido** | `FeriadosCliente` | Que algo como `2026/../otra` viaje en la ruta; aceptar los feriados de otro año que la API devuelve sin avisar |
| **Confirmación explícita para reservar en feriado** (`confirmar_feriado is True`, no basta `"s"` ni `1`) revisada en el servicio | `CitaService.reservar`, `CitaService.cambiar_hora` | Que una pantalla mal hecha reserve en un feriado sin preguntar |

### Auditoría de seguridad del código (`audit/`)

El informe [`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md)
es una **auditoría estática (SAST)** de todo el código, excepto `venv/`,
`.vscode/`, `audit/` y `tests/`, contra el **OWASP Top 10:2021** y la
clasificación **CWE**. Se hizo con 2 prompts: uno de SAST sobre el
consumo de las APIs y otro de auditoría SAST para todo el código. Tiene tabla
resumen, análisis de
cada hallazgo, código de refactorización completo, matriz antes/después y
dictamen. En anexos van la bitácora con los prompts, los controles que ya
existían (cada uno con el test que lo vigila) y la **verificación humana** de
cada hallazgo.

| ID | Hallazgo | Severidad | Estado |
|---|---|---|---|
| #1 | Sin autenticación ni roles (A01/A07, CWE-306) | Media | Aceptado: sistema de un solo puesto; mejora futura |
| #2 | Sin registro de operaciones (A09, CWE-778) | Media | Aceptado: se hará junto con los usuarios, porque el registro debe decir **quién** |
| #3 | Respuesta de la API sin tope de tamaño (A05, CWE-770) | Baja | **Corregido** (tope de 1 MB) |
| #4 | https solo en la dirección inicial (A02, CWE-319) | Baja | **Corregido** (https también al final) |
| #5 | Datos personales sin cifrar en el `.db` (A02, CWE-312) | Baja | Aceptado: el `.db` no se sube al repositorio y los datos de demostración son ficticios; mejora futura |
| #6 | Dependencias sin escaneo de vulnerabilidades (A06, CWE-1104) | Baja | **Resuelto** (`pip-audit`, sin vulnerabilidades) |
| #7 | Sin plazo total para recibir una respuesta lenta (A05, CWE-400) | Baja | **Corregido** (plazo total de 3 veces el timeout) |

No hubo hallazgos críticos ni altos. Después de las últimas correcciones
se repitió la auditoría sobre el código que cambió (**re-auditoría del
09-12**, Anexo E del informe): no aparecieron vulnerabilidades nuevas. La
agenda de horas es posterior a esa auditoría: la cubren los tests, pero falta
revisarla con el mismo método.

---

## 3. Flujo y Manejo de Excepciones por Capas

Cada capa lanza **sus** errores y los traduce al subir; el usuario nunca ve un
traceback de Python.

```
[ Usuario intenta eliminar a una propietaria que tiene mascotas ]
                     │
                     ▼
[ Pantalla: propietarios_screen.subflujo_eliminar ]  pide confirmación (s/n)
                     │
                     ▼
[ Servicio: PropietarioService.eliminar_propietario ]
   ──► Revisa ANTES con el DAO: ¿tiene mascotas?
   ──► Sí ──► Lanza OperacionInvalidaError(
                "No se puede eliminar a Ana Pérez: tiene 2 mascota(s) (Firulais, Luna).")
                     │
   (Si otra ventana le registró una mascota justo ahora, la 2a barrera es la BD:)
[ DAO: PropietarioDAO.eliminar ]
   ──► SQLite lanza sqlite3.IntegrityError (FOREIGN KEY)
   ──► el except del DAO la traduce con traducir_error:
       raise ReferenciaIntegridadError("...tiene mascotas registradas.") from error
                     │
                     ▼
[ Pantalla ]
   ──► except VetCareError as error: mostrar_error_negocio(error)
   ──► "[!] REGLA DE NEGOCIO: ...  No se guardó ningún cambio."
   ──► El menú sigue funcionando.
```

**Cómo se ve un método del DAO** (todos siguen el mismo patrón):
el `with` abre la transacción que entrega `ConexionDB` (el único
`@contextmanager` del proyecto: hace `commit`, `rollback` y `close`), y el
`except` del propio método traduce el error de SQLite:

```python
def eliminar(self, id_propietario: int) -> None:
    sql = "DELETE FROM PROPIETARIO WHERE id_propietario = ?;"
    try:
        with self.__conexion_db.obtener_conexion() as conn:  # transacción
            cursor = conn.execute(sql, (id_propietario,))
    except ERRORES_BD as error:                              # sqlite3.Error, OverflowError
        raise traducir_error(
            error,
            "eliminar el propietario",
            referencia="No se puede eliminar el propietario: tiene mascotas registradas.",
        ) from error
    if cursor.rowcount == 0:
        raise ElementoNoEncontradoError(...)
```

`traducir_error` (en `dao/ayudantes.py`) solo **devuelve** el error propio según el
tipo (UNIQUE, FOREIGN KEY u otro); el `raise ... from error` lo hace el método,
a la vista.

**Traducciones principales:**

| Origen | Se traduce a | Dónde |
|---|---|---|
| `None`, tipo equivocado o dato mal escrito, en `validar_datos`, el constructor o un setter | `DatosInvalidosError`, **lanzada por el propio modelo** (excepción de dominio) | `utils/validaciones.py` y `models/` |
| `sqlite3.IntegrityError` UNIQUE / PRIMARY KEY | `ElementoDuplicadoError` | `traducir_error` (`dao/ayudantes.py`) |
| `sqlite3.IntegrityError` FOREIGN KEY | `ReferenciaIntegridadError` | `traducir_error` (`dao/ayudantes.py`) |
| `sqlite3.IntegrityError` CHECK / NOT NULL, `sqlite3.Error`, `OverflowError` | `PersistenciaError` | `traducir_error` (`dao/ayudantes.py`) |
| Fila que el modelo rechaza al leer (archivo modificado a mano) | `PersistenciaError` ("dato dañado") | `construir` (`dao/ayudantes.py`) |
| ID que no existe | `ElementoNoEncontradoError` | DAO (`obtener_por_id_estricto`) |
| `requests.Timeout` / `ConnectionError` (tras reintentar), conexión cortada a mitad de la respuesta o plazo total vencido | `ErrorDeRed` | `ClienteHTTP` |
| Código HTTP de error (401, 404, 503...) | `ErrorHTTP`, con el número en `.codigo` | `ClienteHTTP` |
| JSON ilegible o respuesta de más de 1 MB | `DatosExternosInvalidosError` ("no se pueden leer", "datos demasiado grandes") | `ClienteHTTP` |
| JSON con llaves faltantes o datos que el modelo rechaza, feriados de otro año | `DatosExternosInvalidosError` ("datos incompletos o no válidos") | `MindicadorCliente`, `WeatherApiCliente`, `FeriadosCliente` |
| Lugar equivocado del clima o lista de feriados vacía | `ServicioExternoError` ("no encontró la comuna", "aún no tiene los del año ...") | `WeatherApiCliente`, `FeriadosCliente` |
| Redirección a `http://` o a un sitio fuera de la lista | `ServicioExternoError` ("dirección no segura", "sitio no permitido") | `ClienteHTTP` |
| Archivo `.db` dañado o que no se puede abrir, al revisar la integridad | `PersistenciaError` (sin detalles técnicos) | `ConexionDB.revisar_integridad` |
| Fecha de feriado sin confirmar al reservar | `OperacionInvalidaError` ("Confirme que hay quien atienda...") | `exigir_confirmacion_feriado` (`services/ayudantes.py`) |
| Falta un dato del `.env` o está mal escrito | `ConfiguracionError` (el programa no inicia) | `Configuracion.cargar` |
| Ctrl+C / error inesperado | Mensaje genérico, sin traceback | `main.py` |

Los errores de las APIs **no cortan la pantalla**: el encabezado muestra "no
disponible", la ficha del propietario muestra `[!] Clima no disponible: ...`,
el dólar usa su respaldo guardado y, sin los feriados, la hora se reserva
igual con un aviso, y la auditoría (opción 4) muestra cada falla con su
motivo y sigue con las demás. Solo un `.env` incompleto detiene el inicio
(fail-fast).

En todas las traducciones se usa `raise NuevoError(...) from error`: el
mensaje es para el usuario y el error original queda en `__cause__` para
quien depura (los tests lo revisan). La excepción es la red en
`ClienteHTTP`: el error de `requests` trae la URL con la clave, así que no se
conserva.

**Jerarquía (`exceptions/clinica_exceptions.py`):**

`DatosInvalidosError` es la **excepción de dominio**: los modelos y
`utils/validaciones.py` la lanzan ante un `None`, un tipo equivocado o un
dato mal escrito (un test lo exige: `test_none_o_tipo_invalido_lanzan_excepcion_de_dominio`).
También hereda de `ValueError`, así que un `except ValueError` la sigue
atrapando.

```
VetCareError
├── DatosInvalidosError        None, tipo, formato o rango inválido (la lanza el dominio)
├── ElementoDuplicadoError     RUT, medicamento o mascota repetidos
├── ElementoNoEncontradoError  ID o RUT que no existe
├── StockInsuficienteError     no alcanza el stock al completar una consulta
├── OperacionInvalidaError     la regla no lo permite (estado, exóticos, eliminar con historial)
├── PersistenciaError          falla de la BD (mensaje sin detalles técnicos)
│   └── ReferenciaIntegridadError  una llave foránea lo impide
├── ServicioExternoError       falla al consultar una API (las hijas dicen la causa)
│   ├── ErrorDeRed                   sin conexión, demora o respuesta cortada
│   ├── ErrorHTTP                    respondió con un código de error (.codigo)
│   └── DatosExternosInvalidosError  respondió bien, pero los datos no sirven
└── ConfiguracionError         falta o está mal un dato del .env (nunca muestra la clave)
```

---

## 4. Requisitos e Importaciones

### Requisitos

- **Python 3.11 o superior** (desarrollado y probado con Python 3.14 en
  Windows 10). Se necesita 3.11+ por `sqlite3.IntegrityError.sqlite_errorname`
  y por las tablas `STRICT` de SQLite 3.37+, que trae Python.
- **Dependencias externas** (en `requirements.txt`): `requests` (consumir las
  APIs) y `python-dotenv` (leer el archivo `.env`).
- **Archivo `.env`** con la configuración (ver sección 8). Sin él el programa
  no inicia (*fail-fast*).

### Librerías estándar empleadas

| Módulo | Para qué |
|---|---|
| `sqlite3` | Base de datos relacional y transacciones (`json_each` para listas de IDs) |
| `json` | Lista de IDs como un solo parámetro SQL (`'[2, 7]'`) |
| `contextlib.contextmanager` | Conexión y transacción con `with` (commit/rollback/close) |
| `abc` (`ABC`, `abstractmethod`) | Clase abstracta: `Persona` |
| `enum` | `EstadoConsulta`, `EstadoCita` y `MotivoCita` |
| `datetime` | Fechas de nacimiento, de consulta y de feriados; horas de la agenda |
| `pathlib` | Ruta absoluta de la BD (funciona desde cualquier carpeta) |
| `typing`, `collections.abc` | Anotaciones de tipos. Se usa la forma moderna: `list[int]`, `dict[str, int]`, `X \| None` (PEP 585 y 604); `typing.List`, `Optional`... están marcados como *deprecated alias* en la documentación de Python desde 3.9. De `typing` solo quedan `Any`, `TypeVar` y `TYPE_CHECKING`; `Callable` e `Iterable` vienen de `collections.abc`. `ConexionDB.obtener_conexion` no lleva tipo de retorno (`@contextmanager` ya lo define) |
| `re` | RUT, email, unidades de medicamentos, código de divisa, clave de la API, fecha de un feriado |
| `difflib` | "¿Quiso decir...?" con medicamentos y comunas parecidas |
| `decimal` | Dólar, montos en USD y temperaturas exactos (`float` no lo es) |
| `dataclasses` | Resultados inmutables: `DolarObtenido`, `AlertasClima`, `HoraAgenda`, `CitasEnFeriado`, `Configuracion`, `ServiciosClinica`, `ServiciosExternos` |
| `unicodedata` | Comparar comunas sin tildes (`"Ñuñoa"` -> `"nunoa"`) |
| `textwrap` | Cortar las alertas a 80 columnas sin partir palabras; acortar el motivo en las listas |
| `time` | Pausa entre reintentos de una petición |
| `subprocess`, `os` | Limpiar la pantalla (sin `shell=True`); leer variables del `.env` |
| `unittest`, `unittest.mock`, `tempfile`, `ast` | Pruebas automatizadas |

### Librerías externas (`requirements.txt`)

| Paquete | Para qué |
|---|---|
| `requests` | Peticiones HTTP a las APIs (timeout, `params={}`, `Session`) |
| `python-dotenv` | Cargar el archivo `.env` en las variables de entorno |

---

## 5. Estructura del Repositorio

```text
Sistema Veterinarias/
│
├── main.py                      # Punto de entrada: carga .env, crear_tablas(), armar_servicios() y main()
├── README.md                    # Este documento
├── requirements.txt             # requests y python-dotenv
├── .env.example                 # Plantilla de configuración (SIN clave)
├── .env                         # Configuración real con la clave (NO se sube)
├── .gitignore                   # Lo que no se sube: .env, *.db, venv/, __pycache__/
│
├── audit/
│   └── informe_auditoria_ia.md  # Auditoría de seguridad (SAST) contra OWASP Top 10:2021
│
├── config/                      # Configuración
│   ├── __init__.py
│   └── configuracion.py         # Configuracion.cargar(): lee el .env y valida (fail-fast)
│
├── database/                    # Persistencia
│   ├── __init__.py              # Exporta ConexionDB y RUTA_DB_POR_DEFECTO
│   ├── conexion.py              # ConexionDB: context manager (commit/rollback/close), PRAGMA FK, integridad
│   └── clinica_vetcare.db       # Base de datos SQLite (NO se sube; si falta, se crea vacía)
│
├── docs/                        # Documentación del proyecto
│   ├── Diagrama_UML_clases.md   # Diagrama de clases UML 2.5 en código PlantUML (con su explicación)
│   ├── bpmn/                    # Un BPMN por opción del menú, de la 1 a la 8 (01_… a 08_….drawio)
│   └── tablero_kanban/          # Capturas del tablero: 01_Product_Backlog a 05_Terminado
│                                #   (00_columna.png + una captura por tarjeta)
│
├── models/                      # Dominio: POO, encapsulamiento, invariantes
│   ├── __init__.py              # Exporta todas las clases
│   ├── persona.py               # Persona (ABC): rut, nombre, apellido, teléfono
│   ├── propietario.py           # Propietario(Persona): mascotas, facturación
│   ├── veterinario.py           # Veterinario(Persona): especialidades y especies
│   ├── especialidad.py          # Especialidad (catálogo)
│   ├── especie.py               # Especie (catálogo): exótica, edad geriátrica
│   ├── mascota.py               # Mascota: edad, geriátrico, consultas
│   ├── medicamento.py           # Medicamento: precio, stock
│   ├── recetamedica.py          # RecetaMedica: una línea de la receta (precio congelado)
│   ├── detalleconsulta.py       # DetalleConsulta: diagnóstico, tratamiento, receta
│   ├── estadoconsulta.py        # Enum EstadoConsulta
│   ├── consulta.py              # Consulta: raíz del agregado, máquina de estados
│   ├── raza.py                  # Raza (catálogo): especie y si es braquicéfala
│   ├── cita.py                  # Cita: una hora reservada con el RUT del dueño
│   ├── estadocita.py            # Enum EstadoCita
│   ├── motivocita.py            # Enum MotivoCita (control, vacuna, enfermo, otro)
│   ├── divisa.py                # Divisa: valor del dólar (objeto de valor inmutable)
│   ├── clima.py                 # Clima: clima actual y sus riesgos (objeto de valor inmutable)
│   └── feriado.py               # Feriado: fecha, nombre, irrenunciable (objeto de valor inmutable)
│
├── clientes/                    # Las únicas piezas que hablan con internet
│   ├── __init__.py
│   ├── cliente_http.py          # ClienteHTTP: GET con https, timeout, reintentos y tope de 1 MB
│   ├── mindicador_cliente.py    # API 1: JSON de mindicador.cl -> Divisa
│   ├── weatherapi_cliente.py    # API 2: JSON de WeatherAPI.com -> Clima
│   └── feriados_cliente.py      # API 3: JSON de api.boostr.cl -> lista de Feriado
│
├── dao/                         # Acceso a datos (SQL parametrizado)
│   ├── __init__.py
│   ├── ayudantes.py             # Funciones comunes: traducción de errores, hidratación, listas de IDs
│   ├── especie_dao.py           # ESPECIE
│   ├── especialidad_dao.py      # ESPECIALIDAD
│   ├── raza_dao.py              # RAZA
│   ├── propietario_dao.py       # PROPIETARIO
│   ├── veterinario_dao.py       # VETERINARIO + 2 tablas intermedias
│   ├── mascota_dao.py           # MASCOTA
│   ├── medicamento_dao.py       # MEDICAMENTO
│   ├── consulta_dao.py          # CONSULTA + DETALLE_CONSULTA + RECETA_MEDICA
│   ├── cita_dao.py              # CITA: horas reservadas y cupos de cada bloque
│   └── divisa_dao.py            # DIVISA: último dólar obtenido (respaldo sin internet)
│
├── services/
│   ├── __init__.py
│   ├── ayudantes.py             # Funciones comunes de los servicios de la clínica
│   ├── catalogo_service.py      # CatalogoService: especies, especialidades y razas
│   ├── propietario_service.py   # PropietarioService: propietarios, ficha y facturación
│   ├── veterinario_service.py   # VeterinarioService: especialidades, especies, regla de exóticos
│   ├── mascota_service.py       # MascotaService: mascotas
│   ├── farmacia_service.py      # FarmaciaService: medicamentos, precio y stock
│   ├── cita_service.py          # CitaService: agenda de horas y feriados
│   ├── consulta_service.py      # ConsultaService: recibir al paciente, receta y cobro
│   ├── servicios_clinica.py     # ServiciosClinica: agrupa los 7 (sin lógica)
│   ├── servicios_externos.py    # ServiciosExternos: agrupa dólar, clima, feriados y auditoría
│   ├── dolar_service.py         # DolarService: guardado, internet o respaldo
│   ├── clima_service.py         # ClimaService: clima y a qué mascotas alertar
│   ├── feriado_service.py       # FeriadoService: próximo feriado y "¿es feriado?"
│   └── auditoria_service.py     # AuditoriaService: ¿responden la BD y las 3 APIs? (opción 4)
│
├── screens/                     # Presentación (menús de consola)
│   ├── __init__.py
│   ├── menu_principal_screen.py # Dashboard: sucursal, clima, dólar y próximo feriado
│   ├── propietarios_screen.py
│   ├── veterinarios_screen.py
│   ├── mascotas_screen.py
│   ├── farmacia_screen.py
│   ├── agenda_screen.py         # Opción 10: reservar, asignar, recibir, cambiar, cancelar
│   ├── consultas_screen.py
│   ├── dolar_screen.py          # Encabezado, opción 8 y total en dólares
│   ├── clima_screen.py          # Encabezado y panel del clima con alertas
│   ├── feriado_screen.py        # Encabezado y opción 3 (horas en feriados)
│   └── auditoria_screen.py      # Opción 4: estado de la BD y de las APIs
│
├── exceptions/
│   ├── __init__.py
│   └── clinica_exceptions.py    # Jerarquía VetCareError
│
├── utils/
│   ├── __init__.py
│   ├── utilidades.py            # pedir_texto/entero/fecha, formatear_pesos, pausar...
│   ├── validaciones.py          # Reglas de formato reutilizables + TOPES (las usan los modelos)
│   ├── comunas.py               # Catálogo de las 346 comunas de Chile (datos, no clase)
│   ├── mensajes.py              # Textos que se repetían en varios archivos
│   └── datos_demo.py            # Datos de demostración (pasan por los servicios)
│
└── tests/                       # Pruebas automatizadas (unittest, BD temporal)
    ├── image/                   # Capturas de la ejecución de los tests
    ├── test_seguridad_sqli.py   # Auditoría SQLi de los DAO
    ├── test_clinica_service.py  # Reglas de negocio de los servicios (con los DAO reales)
    ├── test_conexion.py         # ConexionDB: commit, rollback, FK
    ├── test_catalogos_dao.py    # EspecieDAO, EspecialidadDAO y RazaDAO
    ├── test_propietario_dao.py
    ├── test_veterinario_dao.py
    ├── test_mascota_dao.py
    ├── test_medicamento_dao.py
    ├── test_consulta_dao.py
    ├── test_cita.py             # Cita y CitaDAO
    ├── test_cita_service.py     # Agenda: horario, cupos, asignar, cambiar, recibir
    ├── test_agenda_screen.py    # Pantallas de la agenda, con el teclado simulado
    ├── test_divisa_dao.py
    ├── test_divisa.py           # Divisa y precio en USD de un medicamento
    ├── test_clima.py            # Clima y sus umbrales de riesgo
    ├── test_comunas.py          # Catálogo de comunas, nombre oficial y sugerencias
    ├── test_cliente_http.py     # Timeout, reintentos, https (sin internet)
    ├── test_mindicador_cliente.py
    ├── test_weatherapi_cliente.py
    ├── test_feriados_cliente.py
    ├── test_dolar_service.py
    ├── test_clima_service.py
    ├── test_feriado.py          # Feriado y días que faltan
    ├── test_feriado_service.py  # Próximo feriado, "¿es feriado?", memoria por año
    ├── test_auditoria_service.py # Revisión de conectividad (siempre por internet)
    ├── test_configuracion.py    # Lectura del .env (fail-fast)
    └── test_utilidades.py       # utils, datos de demostración y main()
```

---

## 6. Diagramas UML (PlantUML)

### Diagrama de clases completo (UML 2.5 en PlantUML)

El diagrama de clases se elaboró en notación UML 2.5 con código PlantUML, alojado en el archivo [`docs/Diagrama_UML_clases.md`](docs/Diagrama_UML_clases.md) del repositorio. Incluye las carpetas de código que se ejecutan (models, dao, services, screens, clientes, exceptions, database, config y utils) y excluye tests, audit, docs y main.py. Se abre con la extensión *Draw.io Integration* de VS Code.

Se aplicó granularidad diferenciada: detalle completo (atributos privados con su tipo y métodos públicos de negocio) en models, dao, services y screens, y detalle resumido (clase y estereotipo) en clientes, exceptions, database, config y utils. No se dibujan getters ni setters, porque el acceso a los atributos se controla con @property.

#### Explicación del diagrama

En el sistema Vetcare, en nuestro diagrama UML esta agrupado en cuadros que corresponde cada uno a una carpeta, también llamados paquetes, esto refleja que nuestro sistema esta separado en capas y que cada una tiene una sola tarea que cumplir.

El recorrido que realiza va en orden desde arriba hacia abajo, comenzando con que el usuario usa los menús del paquete screens, estas pantallas no tocan la base de datos si no que trabajan con la carpeta services, que aquí es donde se encuentran las reglas de negocio previamente programadas, estos servicios utilizan los DAO para ejecutar el CRUD según corresponda en el motor de la base de datos, en este caso se utilizó SQLite.

En el centro se encuentra el paquete models, encargado de las clases del negocio, las capas lo usan, pero models no sabe que existe una base de datos.

Aparte está “clientes”, encargado de consultar las tres APIs incluidas en nuestro sistema (el dólar, clima y feriados), el paquete config lee la clave del clima desde el archivo .env y finalmente exceptions y utils son usados por todas las capas, exceptions tiene errores propios del sistema y utils validaciones principalmente que son reutilizadas en diferentes secciones de Vetcare.

Podemos encontrar en el UML las siguientes relaciones entre clases:

- **Herencia:** Se evidencia en Propietario y Veterinario que heredan de Persona, clase abstracta que nos ayuda a no repetir atributos que ambos comparten.
- **Asociación:** Muestran principalmente que un objeto tiene el conocimiento del otro con una flecha normal además de mostrarnos multiplicidad (1..*, quiere decir uno o más o 0..1, cero o uno), esto se ve representado en todo el diagrama y sus asociaciones.
- **Composición:** Se representa con un rombo relleno, que quiere decir que una parte no existe sin el todo, como ocurre en detalle consulta y receta, que en este caso la segunda no debería existir si no existe un detalle ni una consulta.
- **Agregación:** Se representa como un rombo vacío, en este caso es lo contrario a la composición y se evidencia en que una receta utiliza medicamentos, pero estos siguen presentes en el inventario, aunque la receta se anule.
- **Dependencia:** Existe cuando una clase utiliza a otra para alguna función en específico como medicamento usa divisa para calcular el precio en dólares, además de que las pantallas dependen de los servicios.

El modelo de la base de datos (6.2) está en Mermaid: GitHub lo dibuja solo y en VS Code se ve con la extensión *Markdown Preview Mermaid Support* (`Ctrl+Shift+V`).

### 6.1 Del diagrama al código

**Lo que conviene leer con calma:**

- **`RecetaMedica o-- Medicamento` (agregación):** una línea de la receta
  *usa* un medicamento del inventario, pero el medicamento existe por su
  cuenta: si se anula la receta, el medicamento sigue en la farmacia. Por eso
  es agregación (rombo blanco) y no composición. En cambio `DetalleConsulta
  *-- RecetaMedica` sí es composición: una línea de receta no existe fuera de
  su consulta.
- **`Veterinario -- Mascota` (atiende):** la atención va **directo a la
  mascota**; con la especie el veterinario solo está *habilitado* (qué
  especies puede atender). Un veterinario atiende muchas
  mascotas y una mascota es atendida por varios veterinarios (N:M). Esa
  relación **no se guarda en una tabla aparte**: cada atención es una
  `Consulta`, que une a una mascota con un veterinario en una fecha (en UML,
  `Consulta` es la *clase asociación* de esa relación).
- **`Cita` no se une con `Propietario`:** guarda solo el RUT, porque quien
  reserva puede no estar registrado todavía. Sí conoce la especie y, cuando
  recepción lo asigna, al veterinario (0 o 1: `tiene_veterinario()`).
- **Sin `None` en el dominio:** todo objeto nace **ya guardado, con su ID**
  (lo arma el DAO después del `INSERT`); el detalle de una consulta es una
  lista de 0 o 1 elemento (`tiene_detalle()`); un propietario sin correo tiene
  `email = ""`; una receta sin cobrar tiene `precio_cobrado = 0` y
  `despachada = False`. Los datos de algo nuevo se limpian antes con el
  método estático `validar_datos(...)`, que usa las mismas reglas que los
  setters.
- **Comparar por ID a la vista:** ningún modelo redefine `__eq__`. Con la BD
  cada lectura crea objetos nuevos, así que quien necesita saber si son "el
  mismo" compara el ID explícitamente (`e.id_especie == especie.id_especie`).

**Del diagrama al código y a la base de datos** (cómo se tradujo cada
relación del UML):

| Relación en el UML | En Python | En la base de datos |
|---|---|---|
| **Herencia** `Persona <\|-- Propietario / Veterinario` | `class Propietario(Persona)`; el constructor llama a `super().__init__(rut, nombre, apellido, telefono)`; `Persona` hereda de `ABC` y `obtener_rol()` es `@abstractmethod` (no se puede crear una `Persona` "suelta") | No hay tabla `PERSONA`: los datos comunes son columnas de `PROPIETARIO` y de `VETERINARIO` |
| **Asociación 1 a muchos** `Propietario --> Mascota`, `Mascota --> Consulta` | Lista privada (`self.__mascotas`) que solo cambia con un método (`asociar_mascota`); la property entrega una **copia** | Llave foránea en el hijo (`MASCOTA.id_propietario`, `CONSULTA.id_mascota`) |
| **Asociación muchos a 1** `Mascota --> Raza --> Especie`, `Consulta --> Veterinario` | Atributo con el objeto (`mascota.raza`), validado en el setter con `isinstance`; `mascota.especie` sale de la raza, así no se pueden contradecir | Llave foránea (`CONSULTA.id_veterinario`); la de `MASCOTA` usa dos columnas (`id_raza`, `id_especie`), para que la BD rechace una raza de otra especie |
| **Muchos a muchos** `Veterinario --> Especialidad / Especie` | Listas privadas de objetos (`__especialidades`, `__especies`) | **Tablas intermedias** `VETERINARIO_ESPECIALIDAD` y `VETERINARIO_ESPECIE` (PK compuesta), leídas con `JOIN` |
| **Asociación** `Veterinario -- Mascota` (atiende) | Cada atención es una `Consulta`, que guarda su `veterinario`; la mascota guarda sus `consultas` | `CONSULTA` con dos llaves foráneas (mascota y veterinario) |
| **Composición** `Consulta *-- DetalleConsulta *-- RecetaMedica` | Las partes solo se agregan **a través de `Consulta`** (raíz del agregado), sin setter público; el detalle es una tupla de 0 o 1 | `DETALLE_CONSULTA.id_consulta UNIQUE` (0..1) y `RECETA_MEDICA.id_detalle`; las tres tablas las maneja **un** DAO |
| **Agregación** `RecetaMedica o-- Medicamento` | La receta **recibe** un `Medicamento` que ya existe (no lo crea) | Llave foránea `RECETA_MEDICA.id_medicamento`; un medicamento recetado no se puede borrar |
| **Dependencia** `Medicamento ..> Divisa` | `Divisa` llega como **parámetro** de `calcular_arancel_usd(dolar)` y no se guarda en el objeto | Nada: el precio en dólares no se guarda |
| **Asociación 0 a 1** `Cita --> Veterinario` | Tupla de 0 o 1 (`tiene_veterinario()`; leer `veterinario` sin tenerlo lanza `DatosInvalidosError`) | `CITA.id_veterinario`, `NULL` mientras nadie esté asignado; un `CHECK` exige que calce con el estado |
| **Enumeración** `EstadoConsulta`, `EstadoCita`, `MotivoCita` | `class EstadoConsulta(Enum)` | `CHECK (estado IN ('AGENDADA', ...))` |

### 6.2 Modelo de la base de datos (Mermaid)

```mermaid
%%{init: {"theme": "base", "themeVariables": {"lineColor": "#60A5FA", "primaryColor": "#EAF2FF", "primaryBorderColor": "#3B82F6", "primaryTextColor": "#111111", "edgeLabelBackground": "#FFFFFF"}, "themeCSS": ".relation, .relationshipLine { stroke: #60A5FA !important; stroke-width: 2px !important; }"}}%%
erDiagram
    PROPIETARIO ||--o{ MASCOTA : "tiene"
    ESPECIE ||--o{ RAZA : "tiene"
    RAZA ||--o{ MASCOTA : "clasifica"
    MASCOTA ||--o{ CONSULTA : "recibe"
    VETERINARIO ||--o{ CONSULTA : "atiende"
    VETERINARIO ||--|{ VETERINARIO_ESPECIALIDAD : "tiene 1 o más"
    ESPECIALIDAD ||--o{ VETERINARIO_ESPECIALIDAD : "asignada a"
    VETERINARIO ||--o{ VETERINARIO_ESPECIE : "habilitado para"
    ESPECIE ||--o{ VETERINARIO_ESPECIE : "habilita a"
    CONSULTA ||--o| DETALLE_CONSULTA : "tiene 0 o 1"
    DETALLE_CONSULTA ||--o{ RECETA_MEDICA : "líneas"
    MEDICAMENTO ||--o{ RECETA_MEDICA : "se receta en"
    ESPECIE ||--o{ CITA : "animal que viene"
    VETERINARIO |o--o{ CITA : "asignado a"

    PROPIETARIO {
        INTEGER id_propietario PK
        TEXT rut UK "CUERPO-DV"
        TEXT nombre
        TEXT apellido
        TEXT telefono "9 dígitos"
        TEXT comuna
        TEXT email "vacío = sin email (NOT NULL)"
    }
    VETERINARIO {
        INTEGER id_veterinario PK
        TEXT rut UK
        TEXT nombre
        TEXT apellido
        TEXT telefono
    }
    ESPECIALIDAD {
        INTEGER id_especialidad PK
        TEXT nombre_especialidad "MAYUSCULAS"
        INTEGER es_quirurgica "0/1"
        INTEGER atiende_exoticos "0/1"
    }
    ESPECIE {
        INTEGER id_especie PK
        TEXT nombre_especie "MAYUSCULAS"
        INTEGER es_exotica "0/1"
        INTEGER edad_geriatrica "mayor a 0"
    }
    RAZA {
        INTEGER id_raza PK
        TEXT nombre_raza "MAYUSCULAS, UNIQUE con especie"
        INTEGER id_especie FK
        INTEGER es_braquicefala "0/1"
    }
    VETERINARIO_ESPECIALIDAD {
        INTEGER id_veterinario PK, FK "ON DELETE CASCADE"
        INTEGER id_especialidad PK, FK
    }
    VETERINARIO_ESPECIE {
        INTEGER id_veterinario PK, FK "ON DELETE CASCADE"
        INTEGER id_especie PK, FK
    }
    MASCOTA {
        INTEGER id_mascota PK
        TEXT nombre "UNIQUE con dueño y especie"
        TEXT fecha_nacimiento "ISO"
        INTEGER id_propietario FK
        INTEGER id_raza FK "FK (id_raza, id_especie)"
        INTEGER id_especie FK
    }
    MEDICAMENTO {
        INTEGER id_medicamento PK
        TEXT nombre_comercial UK "sin contar espacios"
        INTEGER precio "mayor a 0"
        INTEGER stock "0 o más"
    }
    CONSULTA {
        INTEGER id_consulta PK
        INTEGER id_mascota FK
        INTEGER id_veterinario FK
        TEXT fecha_consulta "ISO"
        TEXT motivo
        INTEGER valor_base "0 o más"
        TEXT estado "AGENDADA, EN_ATENCION, COMPLETADA, CANCELADA"
    }
    DETALLE_CONSULTA {
        INTEGER id_detalle PK
        INTEGER id_consulta FK, UK
        TEXT diagnostico
        TEXT tratamiento
    }
    RECETA_MEDICA {
        INTEGER id_receta_medica PK
        INTEGER id_detalle FK
        INTEGER id_medicamento FK
        INTEGER cantidad "mayor a 0"
        TEXT instrucciones
        INTEGER precio_cobrado "0 = sin cobrar (NOT NULL)"
    }
    CITA {
        INTEGER id_cita PK
        TEXT rut "de quien reserva (sin FK)"
        TEXT telefono "9 dígitos"
        INTEGER id_especie FK
        TEXT motivo "CONTROL, VACUNA, ENFERMO, OTRO"
        TEXT comentario "obligatorio si es OTRO"
        TEXT fecha "ISO"
        TEXT hora "HH:MM, 24 horas"
        INTEGER id_veterinario FK "NULL = por asignar"
        TEXT estado "POR_ASIGNAR, ASIGNADA, RECIBIDA, CANCELADA"
    }
    DIVISA {
        TEXT codigo PK "a-z y _ (ej: dolar)"
        TEXT nombre "nombre de la divisa"
        TEXT valor "Decimal exacto, mayor a 0"
        TEXT fecha "ISO"
    }
```

`CITA` no tiene llave foránea a `PROPIETARIO`: quien reserva puede no estar
registrado. Un índice `UNIQUE` (veterinario, fecha y hora, sin contar las
canceladas) impide dos citas del mismo veterinario a la misma hora.

`DIVISA` no se relaciona con las demás: guarda solo el **último** dólar
obtenido, como respaldo para cuando internet falle (si llega uno más viejo,
no reemplaza al guardado). El valor se guarda como texto porque `REAL` es un
`float` y perdería exactitud. El precio en dólares de un medicamento **no se
guarda**: se calcula en memoria con el dólar del día
(`calcular_arancel_usd`), porque cambia todos los días. El clima y los
feriados tampoco se guardan (viven en memoria).

Todas las tablas son `STRICT` (SQLite rechaza un texto en una columna
`INTEGER`) y, salvo `DIVISA` (su llave es el código), usan `AUTOINCREMENT`
(un ID borrado no se reutiliza). La única columna que admite `NULL` es
`CITA.id_veterinario` (cita por asignar); en Python eso es una tupla vacía,
no un `None`. Los
`CHECK` repiten las reglas que nunca cambian (precio > 0, fechas válidas,
mayúsculas, estados permitidos) como **segunda barrera**; los topes que la
clínica podría querer cambiar viven solo en el modelo.

---

## 7. Módulos, Clases y Funciones

### Punto de entrada (`main.py`)

- **`crear_tablas(conexion)`**: crea las tablas que falten, una sola vez al
  iniciar y en orden (primero las que otras referencian). El SQL de cada tabla
  está en su DAO.
- **`armar_servicios(conexion, servicio_feriados) -> ServiciosClinica`**:
  crea los DAO (con las tablas ya listas), carga los catálogos y le entrega a
  cada uno de los 7 servicios **solo los DAO que usa** (inyección de
  dependencias manual); `CitaService` recibe también el de feriados. Los
  tests usan esta misma función, con un servicio de feriados simulado.
- **`armar_servicio_feriados(cliente_http) -> FeriadoService`**: `ClienteHTTP`
  → `FeriadosCliente`. Sin base de datos ni clave.
- **`armar_servicio_dolar(conexion, cliente_http) -> DolarService`**:
  `ClienteHTTP` → `MindicadorCliente` + `DivisaDAO` (misma conexión).
- **`armar_servicio_clima(configuracion, cliente_http) -> ClimaService`**: `ClienteHTTP`
  → `WeatherApiCliente` con la clave del `.env` + comuna de la sucursal. Sin
  base de datos: el clima solo vive en memoria.
- **`armar_servicios_externos(conexion, configuracion, cliente_http) ->
  ServiciosExternos`**: llama a los tres anteriores y crea `AuditoriaService`
  con la misma conexión y esos mismos servicios: revisa las **mismas** piezas
  que usa el programa.
- **`main()`**: `Configuracion.cargar()` (si falta algo del `.env`, avisa y
  no abre ni la BD) → `ConexionDB()` → un solo `ClienteHTTP` (tiempos del `.env`)
  para las 3 APIs, dentro de un `with` que lo cierra al salir →
  `armar_servicios_externos` → `armar_servicios` →
  `iniciar_menu_principal(servicios, externos)`.
  Atrapa los errores al iniciar, Ctrl+C y cualquier error inesperado, sin
  mostrar el traceback.

### Persistencia (`database/conexion.py`)

- **`ConexionDB(ruta_db=RUTA_DB_POR_DEFECTO)`**: la ruta por defecto es
  **absoluta** (calculada desde el archivo), así la BD siempre queda en
  `database/` aunque el programa se ejecute desde otra carpeta.
  - `@contextmanager obtener_conexion()`: `sqlite3.connect`, `row_factory`
    (columnas por nombre), `PRAGMA foreign_keys = ON` (SQLite las trae
    apagadas), `commit()` al terminar bien, `rollback()` ante cualquier
    error (incluido Ctrl+C) y `close()` siempre.
  - `revisar_integridad() -> bool`: `PRAGMA quick_check` (para la opción 4);
    si el archivo no se puede abrir, `PersistenciaError` sin detalles técnicos.

**Configuración de la conexión** (librería oficial `sqlite3`, incluida en
Python):

| Parámetro | Valor | Por qué |
|---|---|---|
| Archivo | `sqlite3.connect(ruta)` con la ruta **absoluta** `database/clinica_vetcare.db` | Una ruta relativa crearía otra BD vacía si el programa se abre desde otra carpeta |
| `conn.row_factory` | `sqlite3.Row` | Leer columnas por nombre (`fila["precio"]`) y no por posición |
| `PRAGMA foreign_keys` | `ON`, en **cada** conexión | SQLite trae las llaves foráneas apagadas; sin esto se podría borrar un dueño con mascotas |
| Transacción | El `with` de `obtener_conexion()`: `commit()` si todo salió bien, `rollback()` ante cualquier error (también Ctrl+C), `close()` siempre | Todo o nada: nunca queda una operación a medias ni el archivo bloqueado |
| Tablas | `STRICT`, `CHECK`, `UNIQUE`, `FOREIGN KEY`, `AUTOINCREMENT` | La BD es la segunda barrera: rechaza lo que el modelo no alcanzó a frenar (por ejemplo, otra ventana) |

**Lógica del CRUD** (igual en los 10 DAO; siempre con marcadores `?`):

| Operación | SQL | Lógica |
|---|---|---|
| **Registrar** | `INSERT` | El modelo limpia los datos (`validar_datos`) → `INSERT` → `cursor.lastrowid` da el ID → el DAO arma el objeto **dentro** de la transacción. Si algo falla, `rollback` y no se gasta ID |
| **Consultar** | `SELECT ... WHERE ... = ?` (con `JOIN` para las relaciones) | Cada fila se convierte en objeto **por el constructor**, que vuelve a validar (una fila dañada da `PersistenciaError`). Buscar uno que no existe lanza `ElementoNoEncontradoError`; buscar varios devuelve una lista (puede ser vacía) |
| **Actualizar** | `UPDATE ... WHERE id = ?` | `cursor.rowcount == 0` = ese ID no existe (si no, parecería que se guardó). Los números que cambian otras ventanas se actualizan **en el SQL** (`stock = stock + ?`), no con un valor calculado en Python |
| **Eliminar** | `DELETE ... WHERE id = ?` | El servicio revisa antes y explica por qué no se puede ("tiene 2 mascotas"); la pantalla pide confirmación s/n; la llave foránea es la segunda barrera (`ReferenciaIntegridadError`). Las consultas y las citas nunca se eliminan: se cancelan (historial) |

### Dominio (`models/`)

- **`Divisa`** (objeto de valor): código, nombre, valor (`Decimal`) y fecha;
  `convertir_desde_pesos(monto)` con 2 decimales y redondeo `ROUND_HALF_UP`
  (0,005 → 0,01). `Medicamento.calcular_arancel_usd(dolar)` delega en ella.
- **`Clima`** (objeto de valor): comuna, temperatura, sensación térmica,
  humedad, condición, lluvia y hora de la medición;
  `es_riesgoso_para_braquicefalos()` (más de 28 °C) y
  `es_riesgoso_para_geriatricos()` (menos de 8 °C o lluvia).
- **`Feriado`** (objeto de valor): fecha (`date`), nombre e irrenunciable
  (`bool` estricto: `1` o `"true"` se rechazan); `dias_que_faltan(hoy)`
  (0 = hoy, negativo = ya pasó). Recibe `hoy` como parámetro para que los
  tests no dependan del día en que se ejecutan.
- **`Cita`**: una hora reservada (RUT, teléfono, especie, motivo, comentario,
  fecha y hora), sin setters. `tiene_veterinario()`, `veterinario` y
  `describir_motivo()` (el texto que pasa a la consulta: "Control: ..."). El
  constructor revisa que el estado y el veterinario calcen.
- **`Persona` (ABC)** → **`Propietario`**, **`Veterinario`**: datos
  personales validados; `obtener_rol()` abstracto;
  `_validar_datos_persona(...)` reúne las 4 reglas comunes (la reutilizan los
  `validar_datos` de las dos hijas).
- **`Consulta`**: **raíz del agregado** Consulta → DetalleConsulta →
  RecetaMedica. Desde afuera solo se habla con la consulta. **Máquina de
  estados** como tabla (`_TRANSICIONES`):
  `AGENDADA → EN_ATENCION | CANCELADA`, `EN_ATENCION → COMPLETADA | CANCELADA`.
  Al completar despacha las recetas: descuenta stock y **congela el precio**.
- **El ID es el primer parámetro, obligatorio** (`validar_id`: entero mayor
  a 0), sin setter: un objeto del dominio **nace ya guardado**, porque lo arma
  el DAO con el ID que entrega la BD. El usuario nunca lo inventa.
- **`validar_datos(...)`** (método estático en cada modelo con datos que
  escribe el usuario): limpia y valida los datos de algo **nuevo** antes de
  guardarlo, con las mismas reglas (`_limpiar_*`) que usan los setters.
- **Sin `None`**: email vacío = `SIN_EMAIL` (`""`); receta sin cobrar =
  `SIN_COBRAR` (`0`) + `despachada=False`; detalle de la consulta = lista de
  0 o 1 (`tiene_detalle()`; leer `detalle` sin tenerlo lanza `DatosInvalidosError`).
- Ningún modelo redefine la igualdad (`__eq__`): se compara el ID a la vista
  (`any(e.id_especie == especie.id_especie for e in ...)`).
- Las listas se exponen como **copia**.

### Acceso a datos (`dao/`)

Cada DAO guarda la conexión en su constructor (construirlo no toca la BD) y
tiene el SQL de su tabla en `crear_tabla()`, que `main.py` llama una vez al
iniciar (`crear_tablas`). Lo común son funciones de **`dao/ayudantes.py`**:
`traducir_error` (devuelve el error propio que corresponde a un error de
SQLite; el `raise ... from error` lo hace cada método), `construir` (hidrata
por el constructor, que vuelve a validar), `ids_en_json` (lista de IDs como un
solo parámetro), `texto_a_fecha`, `texto_a_hora` y `es_id_posible`. Antes de un `INSERT` se
llama a `validar_datos` del modelo. Cada método abre su
transacción con `with self.__conexion_db.obtener_conexion() as conn:` dentro
de un `try/except` (ver sección 3). **Regla del proyecto: ningún DAO devuelve
un opcional (`X | None`)**:
no encontrado → `obtener_por_id_estricto` lanza `ElementoNoEncontradoError`;
preguntas → `bool`; búsquedas → lista (puede estar vacía). Un test revisa
todos los DAO.

| DAO | Métodos principales |
|---|---|
| `EspecieDAO` | `cargar_catalogo` (`ON CONFLICT DO NOTHING`), `listar_todas`, `obtener_por_id_estricto`, `actualizar` |
| `EspecialidadDAO` | `cargar_catalogo`, `listar_todas`, `obtener_por_id_estricto` (solo lectura) |
| `RazaDAO` | `cargar_catalogo`, `listar_por_especie`, `obtener_por_id_estricto` (solo lectura) |
| `PropietarioDAO` | `insertar(rut, nombre, apellido, telefono, comuna, email) -> Propietario`, `listar_todos`, `listar_por_ids`, `obtener_por_id_estricto`, `obtener_por_rut_estricto`, `existe_rut`, `actualizar`, `eliminar` |
| `VeterinarioDAO` | `insertar(rut, ..., especialidades) -> Veterinario` (con sus especialidades, en una transacción), `agregar_especialidad`, `quitar_especialidad`, `asignar_especie`, `listar_todos`, `listar_por_ids`, `listar_por_especie` (JOIN: solo los que atienden esa especie), `obtener_por_*_estricto`, `existe_rut`, `actualizar`, `eliminar` |
| `MascotaDAO` | `insertar(id_propietario, nombre, fecha_nacimiento, raza) -> Mascota`, `listar_todas`, `listar_por_propietario`, `agrupar_por_propietario`, `agrupar_por_consulta` (dueño y mascota de esas consultas, con JOIN), `obtener_por_id_estricto`, `obtener_id_propietario`, `existe_igual`, `actualizar`, `eliminar` |
| `MedicamentoDAO` | `insertar(nombre_comercial, precio, stock) -> Medicamento`, `listar_todos`, `listar_por_ids`, `obtener_por_id_estricto`, `obtener_por_nombre_estricto` (sin contar espacios, usa el índice UNIQUE), `existe_nombre`, `buscar_por_termino` (`LIKE ? ESCAPE`), `actualizar`, `actualizar_precio`, `actualizar_nombre`, `reponer_stock` (`stock + ?`), `eliminar` |
| `CitaDAO` | `insertar(..., hoy) -> Cita` (revisa el cupo y "un RUT, una cita" en la misma transacción), `listar_por_fecha`, `listar_por_asignar`, `listar_activas_por_rut`, `listar_activas_desde`, `obtener_por_id_estricto`, `listar_horas_llenas(fecha, id_especie)`, `listar_veterinarios_libres(cita)`, `contar_por_asignar`, `contar_por_veterinario`, `asignar_veterinario`, `cambiar_hora`, `cancelar` |
| `ConsultaDAO` | `insertar(id_mascota, fecha, motivo, valor_base, veterinario) -> Consulta`, `insertar_de_cita(cita, id_mascota, valor_base) -> Consulta` (consulta nueva + cita RECIBIDA en UNA transacción), `registrar_detalle(id_consulta, diagnostico, tratamiento) -> DetalleConsulta`, `insertar_receta(id_detalle, cantidad, instrucciones, medicamento) -> RecetaMedica`, `actualizar_receta`, `eliminar_receta`, `cancelar`, `completar` (estado + stock + precios en UNA transacción); lecturas filtradas por la BD: `listar_todas`, `listar_por_mascota`, `listar_por_estados`, `agrupar_por_mascota`, `agrupar_por_mascota_del_propietario`, `obtener_por_id_estricto`; conteos con `COUNT`: `contar_por_veterinario`, `contar_recetas_con_medicamento`. No elimina consultas: son historial clínico |
| `DivisaDAO` | `guardar` (*upsert*: `ON CONFLICT (codigo) DO UPDATE ... WHERE` la fecha nueva no es más vieja), `obtener_por_codigo_estricto` |

Las lecturas evitan el **problema N+1** (una consulta a la BD por cada
elemento de una lista): las relaciones se leen en consultas agrupadas con un
número fijo de `SELECT`, sin importar cuántos registros haya (los tests los
cuentan). Además, **la BD filtra, no Python**: para responder "¿qué
veterinarios atienden perros?", "¿cuántas recetas tiene este medicamento?" o
"¿a qué horas ya no queda cupo?" se usa `WHERE`, `JOIN` y
`COUNT`, en vez de traer todo y recorrerlo. Una consulta pide al
`VeterinarioDAO` y al `MedicamentoDAO` **solo** los veterinarios y
medicamentos que aparecen en sus filas (`listar_por_ids`). Los tests lo
comprueban mirando el SQL que llega a SQLite.

### Negocio (`services/`)

Siete servicios, uno por tema. Importan las funciones que necesitan de
**`services/ayudantes.py`** (`obtener`: busca o lanza
`ElementoNoEncontradoError`, la usan las reglas; `buscar_o_none`: solo para los
`buscar_*` que llaman las pantallas; `exigir_confirmacion_feriado`;
`cambiar_datos_persona`), limpian los datos con
`validar_datos` del modelo y reciben por el constructor **solo** lo que usan:

| Servicio (constructor) | Métodos |
|---|---|
| `CatalogoService(especie_dao, especialidad_dao, raza_dao)` (al crearse carga los catálogos si faltan) | `crear_catalogo_especies/especialidades/razas` (estáticos), `listar_especies/especialidades`, `listar_razas_de(id_especie)`, `obtener_raza`, `obtener_raza_no_especificada(id_especie)`, `buscar_especie/especialidad_por_id`, `obtener_especie/especialidad` (o error), `actualizar_edad_geriatrica_especie` |
| `PropietarioService(propietario_dao, mascota_dao, consulta_dao)` | `registrar_propietario`, `actualizar_propietario` (incluido el RUT), `eliminar_propietario`, `listar_propietarios`, `buscar_propietario_por_id/rut`, `obtener_historial_facturacion`, `revisar_comuna`, `buscar_comunas_parecidas` |
| `VeterinarioService(veterinario_dao, catalogo, consulta_dao, cita_dao)` | `registrar_veterinario` (una o más especialidades), `actualizar_veterinario`, `eliminar_veterinario`, `agregar/quitar_especialidad_a_veterinario`, `asignar_especie_a_veterinario` (regla de exóticos), `listar_veterinarios`, `listar_veterinarios_que_atienden(id_especie)`, `buscar_veterinario_por_id/rut` |
| `MascotaService(mascota_dao, propietario_dao, catalogo, consulta_dao)` | `registrar_mascota`, `actualizar_mascota`, `eliminar_mascota`, `listar_mascotas`, `buscar_mascota_por_id` |
| `FarmaciaService(medicamento_dao, consulta_dao)` | `registrar_medicamento`, `revisar_nombre_medicamento`, `buscar_medicamentos_parecidos` (`difflib`), `unidades_desconocidas`, `corregir_nombre_medicamento`, `actualizar_precio_medicamento`, `reponer_stock_medicamento`, `eliminar_medicamento`, `listar_medicamentos`, `buscar_medicamento_por_id/nombre` |
| `CitaService(cita_dao, veterinario_dao, catalogo, feriado_service, ahora=datetime.now)` | `horas_del_dia(fecha, id_especie) -> list[HoraAgenda(hora, disponible)]`, `reservar` (con `confirmar_feriado`), `asignar_veterinario`, `cambiar_hora`, `cancelar`, `buscar_cita_activa(rut)`, `listar_citas_del_dia`, `listar_por_asignar`, `contar_por_asignar`, `listar_veterinarios_libres`, `ultima_fecha()`, `consultar_feriado(fecha)`, `revisar_citas_en_feriados() -> CitasEnFeriado(en_feriado, sin_verificar)` |
| `ConsultaService(consulta_dao, mascota_dao, veterinario_dao, medicamento_dao, propietario_dao, cita_dao, ahora=datetime.now)` | `recibir_cita(id_cita, id_mascota, valor_base)`, `registrar_sin_hora(id_mascota, id_veterinario, motivo, valor_base)`, `agregar_detalle_consulta`, `agregar/modificar/anular_receta_de_consulta`, `finalizar_consulta`, `cancelar_consulta`, `calcular_costo_consulta`, `listar_consultas(*estados)`, `buscar_consulta_por_id`, `duenos_y_mascotas_de(consultas)` |

**`ServiciosClinica`** (`@dataclass(frozen=True)`) solo agrupa los siete para
que `main.py` los entregue al menú; no tiene lógica. Cada pantalla recibe
únicamente el servicio de su tema (por ejemplo, Farmacia recibe
`FarmaciaService`; Mascotas recibe `MascotaService`, `CatalogoService` y
`PropietarioService` para buscar al dueño por RUT).

- Patrón de todo `registrar_*`: revisar que existan los relacionados →
  **limpiar los datos con el modelo** (`validar_datos`, sin crear nada) →
  revisar duplicados con el dato ya limpio → **guardar al final**: el DAO hace
  el `INSERT` y devuelve el objeto armado con su ID, dentro de la misma
  transacción (si algo falla, no queda nada a medias ni se gasta un ID).
- Patrón "preguntar antes de actuar": el servicio pregunta al modelo
  (`consulta.puede_cambiar_a(...)`); si dice que no → `OperacionInvalidaError`.
- Los servicios solo lanzan excepciones de `exceptions/`; nunca dejan escapar
  un `ValueError` de Python.
- Los `buscar_*` de los servicios devuelven `X | None` para que las pantallas
  pregunten "¿existe?"; Pylance obliga a revisar el `None`. La regla "sin
  opcionales" se aplica a los DAO y al dominio.

### Servicios de las APIs y de la auditoría (`dolar_service.py`, `clima_service.py`, `feriado_service.py`, `auditoria_service.py`)

- **`DolarService(cliente, divisa_dao, hoy=date.today)`** →
  `obtener_dolar() -> DolarObtenido(divisa, es_respaldo, motivo)`:
  1. si el dólar guardado ya es de hoy, lo usa (sin internet);
  2. si no, lo pide a mindicador.cl y lo guarda como respaldo;
  3. si internet falla, entrega el guardado con `es_respaldo=True` y el
     motivo; si no hay ninguno guardado, `ServicioExternoError`;
  4. si falla la base de datos al leer o guardar la copia, el dólar que
     llegó de internet se muestra igual.
  `hoy` se inyecta para que los tests elijan qué día es "hoy".
  `actualizar_dolar()` hace lo mismo pero **siempre** va a internet (lo usa
  la auditoría), manteniendo el respaldo si falla.
- **`ClimaService(cliente, comuna_sucursal, reloj=time.monotonic)`** →
  `obtener_clima_sucursal()`, `actualizar_clima_sucursal()` (siempre va a
  internet: lo usa la auditoría)
  y `revisar_clima_de(propietario) -> AlertasClima(clima,
  riesgo_calor, geriatricos)` con `hay_alertas()`. Con calor, avisa según
  `raza.es_braquicefala`; si la raza no está registrada, avisa solo a las
  especies de `ESPECIES_CON_RAZAS_BRAQUICEFALAS` (`PERRO`, `GATO`). El clima
  de cada comuna sirve 10 minutos (`SEGUNDOS_EN_MEMORIA`); si venció e
  internet falla, no se entrega el viejo.
- **`FeriadoService(cliente, hoy=date.today)`** → `feriados_del_anio(anio)`,
  `proximo_feriado()` (si hoy es feriado, el de hoy; después del último del
  año pasa al año siguiente) y `buscar_feriado(fecha) -> Feriado | None`
  (`None` = día normal; sin internet, `ServicioExternoError`). Guarda en
  memoria los feriados de cada año (se piden una vez); si internet falla no
  guarda nada y vuelve a intentar la próxima vez.
  `actualizar_proximo_feriado()` vuelve a pedir los de este año aunque estén
  en memoria (auditoría); si falla, lo que había en memoria se mantiene.
- **`AuditoriaService(conexion, servicio_dolar, servicio_clima,
  servicio_feriados, reloj=time.perf_counter, ahora=datetime.now)`** →
  `revisar_conectividad() -> ResultadoAuditoria(revisado, base_datos, dolar,
  clima, feriados, valor_dolar, valor_clima, proximo_feriado)`, con
  `estados()` y `cantidad_operativos()`. Cada estado es un
  `EstadoServicio(disponible, milisegundos, motivo)`. `reloj` y `ahora` se
  inyectan para que los tests fijen los tiempos.
- Los resultados (`DolarObtenido`, `AlertasClima`, `CitasEnFeriado`,
  `ResultadoAuditoria`, `EstadoServicio`) son
  `@dataclass(frozen=True)` con tuplas: la pantalla los muestra, pero no los
  puede modificar.

### Clientes de APIs (`clientes/`)

- **`ClienteHTTP(timeout_segundos=5, max_intentos=3, pausa_segundos=1,
  sesion=None, esperar=time.sleep, reloj=time.monotonic)`** →
  `obtener_json(url, parametros)`:
  solo `https://`, timeout siempre, reintentos con pausa creciente solo ante
  fallas pasajeras, JSON con `Decimal`. No imprime nada: avisa con
  `ServicioExternoError`. Se usa con `with`, que cierra la sesión. La sesión,
  `esperar` y `reloj` se inyectan para probarlo sin internet ni esperas reales.
  Correcciones de la auditoría: la respuesta se pide con `stream=True` y se
  lee por partes hasta `TAMANO_MAXIMO_RESPUESTA` (1 MB) y dentro de
  un plazo total de timeout × `FACTOR_PLAZO_TOTAL` (3); la dirección final,
  después de redirigir, también debe ser `https://` y de un sitio de la lista
  blanca `SITIOS_PERMITIDOS`; se rechazan `NaN` e `Infinity`; y la conexión se cierra
  siempre (`finally`).
- **`MindicadorCliente(cliente_http)`** → `obtener_dolar() -> Divisa`
  (URL fija `https://mindicador.cl/api/dolar`; rechaza otro indicador).
- **`WeatherApiCliente(cliente_http, clave_api)`** →
  `obtener_clima(comuna) -> Clima` (envía la comuna sin tildes + `", Chile"`,
  `lang=es`; revisa país y nombre de la respuesta; reconoce la lluvia por los
  códigos oficiales de condición).
- **`FeriadosCliente(cliente_http)`** → `obtener_feriados(anio) ->
  list[Feriado]` ordenados por fecha (año validado antes de armar la URL;
  `status` debe ser `"success"`; lista vacía = la API no conoce el año; todos
  los feriados deben ser del año pedido; fecha exacta `AAAA-MM-DD`). Si uno
  solo viene malo, se rechaza toda la respuesta: un calendario a medias
  engañaría.

### Configuración (`config/configuracion.py`)

- **`Configuracion`** (`@dataclass(frozen=True)`): `clave_api_clima`
  (16 a 64 letras y números; `repr=False` para que nunca se imprima) y
  `comuna_sucursal` (validada con el catálogo de comunas), más dos
  opcionales: `timeout_segundos` (3 por defecto, máximo 30) y
  `max_intentos` (2 por defecto, máximo 5).
- **`Configuracion.cargar(ruta_env)`**: `load_dotenv` con ruta absoluta y
  `os.getenv`; si falta un dato o está mal, `ConfiguracionError` con un
  mensaje que explica qué hacer, sin mostrar la clave.

### Presentación (`screens/`)

Funciones `ejecutar_submenu_X(...)`, que reciben solo el servicio de su tema
(ver la tabla de servicios), y un `subflujo_*` por opción. Atrapan
`VetCareError` y muestran `[!] REGLA DE NEGOCIO: ...`. Pueden filtrar para
**mostrar** (ej. solo los veterinarios que atienden la especie), pero el
servicio vuelve a revisar todo. Eliminar y completar piden confirmación s/n.

- `menu_principal_screen.py`: dashboard con `[SUCURSAL VETCARE]`,
  `[CLIMA EN VIVO]` (más la alerta general), `[MERCADO CAMBIARIO]` y
  `[PRÓXIMO FERIADO]`; clima, dólar y feriado se piden una vez al iniciar y
  la opción 4 los actualiza.
- `auditoria_screen.py`: opción 4, `subflujo_auditoria`. Una fila por pieza
  en 80 columnas, con `[OK]` o `[!]`, el detalle y los milisegundos a la
  derecha; si falló, el motivo debajo. Devuelve el resultado para que el menú
  actualice su encabezado.
- `feriado_screen.py`: línea del próximo feriado ("en 2 días", "mañana",
  "hoy"; los días de la semana escritos a mano porque `strftime("%A")`
  depende del idioma de Windows), la opción 3 (`subflujo_citas_en_feriados`) y
  `preguntar_si_es_feriado`: apenas se escribe la fecha al reservar, avisa si es
  feriado y pregunta "¿Agendar igual? (s/n)"; sin
  internet avisa que no se pudo verificar.
- `agenda_screen.py`: opción 10. `pedir_hora` numera solo las horas con cupo;
  `mostrar_aviso_por_asignar` es la línea del menú principal; al recibir a un
  paciente nuevo usa los mismos formularios de Propietarios y Mascotas
  (`registrar_propietario`, `registrar_mascota`).
- `dolar_screen.py`: encabezado, opción 8 y el total en dólares de una
  consulta; si el valor es el guardado, lo avisa con `[!]`.
- `clima_screen.py`: encabezado y panel `[MONITOREO CLIMÁTICO COMUNAL]` de la
  ficha; `mostrar_alerta` arma cada alerta y la
  corta a 80 columnas con `textwrap`; `texto_riesgo_calor` escribe la línea
  de cada mascota: su raza braquicéfala o el mensaje fijo si no se sabe.
- `mascotas_screen.pedir_raza`: lista numerada de las razas de la especie
  (0 = no se sabe); las especies sin razas en el catálogo no preguntan.
- `propietarios_screen.pedir_comuna`: repite la pregunta hasta tener una
  comuna real y ofrece las parecidas numeradas.

### Excepciones (`exceptions/clinica_exceptions.py`)

Ver la [jerarquía en la sección 3](#3-flujo-y-manejo-de-excepciones-por-capas).

### Utilidades (`utils/`)

- `utilidades.py`: `pedir_texto`, `pedir_entero`, `pedir_fecha`
  (DD-MM-AAAA; con `valor_actual`, Enter = mantener), `pedir_opcion`,
  `pedir_confirmacion`, `formatear_fecha`, `formatear_pesos` (`$15.000`),
  `limpiar_pantalla` (sin `shell=True`), `pausar`, `mostrar_titulo`,
  `mostrar_error_negocio`. Solo revisan que lo escrito **se pueda
  convertir**; las reglas las aplica el modelo.
- `validaciones.py`: funciones que validan **y devuelven el valor limpio**
  o lanzan `DatosInvalidosError` con un mensaje claro (las usan los modelos):
  `validar_texto`, `validar_nombre`, `validar_nombre_persona`,
  `validar_nombre_mascota`, `validar_nombre_en_mayusculas` (medicamentos,
  especies y especialidades), `validar_rut` (módulo 11, guarda `CUERPO-DV`),
  `validar_telefono`, `validar_fecha`, `validar_hora`, `convertir_fecha_iso`, `validar_fecha_no_futura`,
  `validar_entero_positivo`, `validar_entero_no_negativo`, `validar_booleano`,
  `validar_id`, `validar_email`, `validar_comuna` (devuelve el nombre
  oficial), `validar_decimal_positivo` y `validar_decimal_en_rango` (datos de
  las APIs). Constantes `SIN_EMAIL = ""` y `SIN_COBRAR = 0`, y la sección
  **TOPES** con todos los máximos (cambiar uno = cambiar una línea).
- `comunas.py`: `COMUNAS_DE_CHILE` (346), `clave_comuna` (para comparar sin
  tildes, mayúsculas, espacios ni guiones), `buscar_nombre_oficial` y
  `comunas_parecidas` (`difflib`, hasta 3, la más parecida primero).
- `mensajes.py`: los textos que se repetían en varios archivos (por ejemplo
  `NO_EXISTE_CON_ID`, `SELECCIONE_OPCION`, `CONFIRMAR_ELIMINAR`,
  `REGISTRADO_CON_ID`, `ELIMINADO`, `NO_SE_PUEDE_ELIMINAR`), en un solo
  lugar; los que tienen datos usan `.format(...)`. Se revisó con un script
  (`ast`) que ningún texto quede repetido entre archivos fuera de
  `mensajes.py`, salvo nombres de campo ("nombre comercial") y piezas de
  una plantilla ("El medicamento" para `NO_EXISTE_CON_ID`).
- `datos_demo.py`: `cargar_datos_demo(servicios)` registra datos de ejemplo
  **usando los métodos públicos de los servicios** (pasan por todas las
  validaciones); `hay_datos_cargados(servicios)` evita cargarlos dos veces.

### Pruebas (`tests/`)

**853 pruebas** con `unittest`. Cada test usa **una base de datos temporal
nueva** y los DAO reales (`armar_servicios` de `main.py`), así se prueban
también los `CHECK`, las llaves foráneas y las transacciones; la base de
datos real nunca se toca. Para revisar un resultado se **vuelve a leer** de
la BD. Las pruebas de las APIs **no usan internet**: la sesión de `requests`
y los clientes se reemplazan por objetos simulados (`unittest.mock.Mock` con
`spec`, que falla si se llama a un método que la clase real no tiene), con
respuestas copiadas de las APIs reales. Además se hicieron **pruebas de
mutación**: se rompió el código a propósito (más de 200 roturas distintas)
para comprobar que algún test falla con cada una.

| Archivo | Qué prueba |
|---|---|
| `test_seguridad_sqli.py` | Auditoría SQLi de los 10 DAO (ver sección 2) |
| `test_clinica_service.py` | Las reglas de negocio de los servicios (menos la agenda), editar/eliminar, topes, cerrar y abrir el programa, dos ventanas a la vez, N+1, que ningún modelo exista sin ID y que ninguno redefina la igualdad |
| `test_cita.py`, `test_cita_service.py`, `test_agenda_screen.py` | La agenda: horario y límite de meses, cupos por especie, dos ventanas por el último cupo, un RUT una cita, feriados (con y sin confirmar, sin internet), asignar, cambiar, cancelar, recibir al paciente, urgencias y las pantallas |
| `test_*_dao.py` | Cada DAO: CRUD, `CHECK`, llaves foráneas, duplicados, filas dañadas, ataques en las búsquedas, datos inválidos que no llegan a la BD, y que los filtros estén **en el SQL** (se revisa el SQL que recibe SQLite) |
| `test_conexion.py` | `commit`, `rollback`, `PRAGMA foreign_keys`, ruta absoluta, revisión de integridad (base sana, una página dañada a propósito y un archivo que no es base de datos) |
| `test_utilidades.py` | Entradas por teclado (simuladas con `unittest.mock`), datos de demostración y `main()` (sin `.env` no abre la BD) |
| `test_configuracion.py` | Lectura del `.env` con fail-fast: falta o vacía, clave inválida (sin mostrarla), comuna, tiempos de espera opcionales y sus máximos, inmutable, plantilla `.env.example` sin clave |
| `test_cliente_http.py` | Solo https, timeout siempre, qué fallas se reintentan y cuáles no, pausa creciente, JSON ilegible, `Decimal`, tildes partidas entre trozos; correcciones de la auditoría: tope de 1 MB, redirección a http rechazada, conexión cortada a mitad, conexión cerrada siempre, plazo total de 3 veces el timeout |
| `test_mindicador_cliente.py`, `test_weatherapi_cliente.py`, `test_feriados_cliente.py` | JSON real → objeto; llaves faltantes, tipos malos, otro indicador, otro país u otro lugar, feriados de otro año o lista vacía, año inválido que no sale a internet, la clave nunca aparece en un error |
| `test_feriado.py`, `test_feriado_service.py` | Validación del feriado, días que faltan (incluso al cambiar de año), próximo feriado, "¿es feriado?", "no sé" distinto de "no", cada año se pide una vez y se reintenta si falló |
| `test_divisa.py`, `test_clima.py`, `test_divisa_dao.py` | Validación de los objetos de valor, conversión a USD, umbrales 28 °C y 8 °C, respaldo guardado sin perder decimales |
| `test_dolar_service.py`, `test_clima_service.py` | Guardado/internet/respaldo según el día; a qué mascotas alertar (según su raza con calor, geriátricos con frío o lluvia, bordes exactos), clima en memoria por 10 minutos |
| `test_auditoria_service.py` | Las 4 piezas con sus tiempos, siempre por internet (nunca lo guardado), dólar de respaldo = falla, una falla no detiene las demás, base de datos dañada o que no abre, un error de programación no se disfraza de "sin conexión" |
| `test_comunas.py` | Que sean 346 sin repetidas, nombre oficial sin tildes ni espacios, lista blanca antes del catálogo, sugerencias |

---

## 8. Guía de Uso y Ejecución

### Ejecutar el sistema

Desde la carpeta del proyecto (en Windows se usa `py`; en otros sistemas,
`python3`):

1. Instalar las dependencias: `py -m pip install -r requirements.txt`
2. Copiar `.env.example` como `.env` y completar `WEATHER_API_KEY` (clave
   gratis de WeatherAPI.com) y `VETCARE_COMUNA_SUCURSAL` (una comuna de
   Chile, ej: `Los Ángeles`). La clave se valida al iniciar (solo letras y
   números) y nunca se muestra en pantalla. **Sin `.env` el programa avisa y
   no inicia.**
3. Ejecutar:

```bash
py main.py
```

La base de datos (`database/clinica_vetcare.db`) no está en el repositorio
(`.gitignore` excluye los `.db`): se crea sola la primera vez, con los
catálogos de especies, especialidades y razas. Para probar el sistema con
datos, elija la opción **9. Cargar datos de demostración** (solo en una base
vacía: pasan por los mismos servicios y validaciones que un usuario, no es una
puerta trasera). Carga 2 propietarios, 2 veterinarios, 4 mascotas, 3
medicamentos, 5 consultas en **los 4 estados** (dos en espera, una **en
atención** con receta, una **completada** y cobrada, una **cancelada**) y 3
citas: una de Pedro ya asignada (hoy, si quedan horas), una por asignar de
alguien que nunca ha venido y una de Ana, que cae en un feriado si hay uno
antes del límite para reservar. Son datos **ficticios**; los RUT tienen dígito
verificador válido pero no corresponden a personas reales.

**Para empezar de cero:** cierre el programa y borre
`database/clinica_vetcare.db`; al abrirlo de nuevo se crea vacía, solo con
los catálogos.

### Menús

| Menú | Opciones |
|---|---|
| **Principal** (dashboard: sucursal, clima en vivo con alerta general, dólar y próximo feriado en el encabezado; se consultan una vez al iniciar) | 1 Gestión farmacéutica · 2 Propietarios y fichas clínicas · 3 Agenda en feriados: horas por confirmar (API 3) · 4 Auditoría y estado de conectividad (revisa en el momento la BD y las 3 APIs, con su tiempo de respuesta; actualiza el encabezado) · 5 Veterinarios · 6 Mascotas · 7 Consultas y recetas · 8 Ver dólar del día (mindicador.cl; sin internet muestra el último guardado; actualiza el encabezado) · 9 Cargar datos de demostración · 10 Agenda (el encabezado avisa cuántas horas esperan veterinario) · 0 Salir |
| **1. Farmacia** | 1 Listar inventario · 2 Registrar medicamento · 3 Actualizar precio · 4 Reponer stock · 5 Eliminar (solo si no está en recetas) · 6 Corregir nombre (solo si no está en recetas) · 7 Ver detalle (precio en USD calculado en memoria con `calcular_arancel_usd`; no se guarda en la BD) |
| **2. Propietarios** | 1 Listar · 2 Registrar (la comuna se revisa apenas se escribe, con sugerencias) · 3 Ficha integral (RUT con puntos, teléfono +56, comuna, mascotas, total facturado y clima de su comuna con alertas para sus mascotas) · 4 Editar datos (RUT, nombre, teléfono, comuna, email) · 5 Eliminar (solo sin mascotas) |
| **5. Veterinarios** | 1 Listar · 2 Registrar (una o más especialidades) · 3 Asignar especie · 4 Agregar especialidad · 5 Quitar especialidad · 6 Editar datos · 7 Eliminar (solo sin consultas ni citas) |
| **6. Mascotas** | 1 Listar · 2 Registrar · 3 Ver ficha (historial) · 4 Editar (la especie solo sin consultas) · 5 Eliminar (solo sin consultas) · 6 Cambiar edad geriátrica de una especie |
| **7. Consultas** | 1 Listar · 2 Atención sin hora (urgencia, para hoy) · 3 Ver detalle (incluye el total aproximado en dólares) · 4 Iniciar atención (diagnóstico) · 5 Receta (agregar o quitar medicamentos) · 6 Completar (cobrar) · 7 Cancelar |
| **10. Agenda** | 1 Reservar una hora (si la fecha es feriado, pregunta si se reserva igual) · 2 Asignar veterinario a una hora reservada · 3 Ver la agenda de un día · 4 Recibir a un paciente (llegó a su hora) · 5 Cambiar el día o la hora · 6 Cambiar el veterinario · 7 Cancelar una hora |

En todos los menús, **0 = volver**. Al editar, **Enter vacío mantiene el
valor actual**. Las fechas se escriben `DD-MM-AAAA`.

**Flujo de una consulta** (la crea Agenda 4 al recibir al paciente, o
Consultas 2 si es una urgencia):

```
En espera ──► Iniciar atención (diagnóstico) ──► Receta (medicamentos) ──► Completar
   │                       │                                      (descuenta stock y cobra)
   └───────────────────────┴──► Cancelar (no toca el stock)
```

### Ejecutar las pruebas

```bash
py -m unittest -v                              # todas (853, ~2 min)
py -m unittest tests.test_seguridad_sqli -v    # solo la auditoría SQLi
py -X utf8 -m unittest tests.test_mascota_dao -v   # un archivo (-X utf8: tildes en consola)
```

**Resultado obtenido (todas las pruebas; captura del 09-12-2026, cuando eran
720):**

![Evidencia - Ejecución de todas las pruebas](tests/image/resultado_todos_los_tests.png)

---

## 9. Mejoras Futuras

- **Usuarios, roles y permisos** (recepción, veterinario, farmacia,
  administrador) con contraseñas guardadas con *hash* y permisos revisados en
  el servicio, aplicando mínimo privilegio. En una versión web, además,
  protección contra **IDOR** (que un usuario cambie un ID en la URL y vea
  datos ajenos). Junto con los usuarios, un **registro de operaciones**
  (`logging`, hallazgo #2 de la auditoría): quién cambió qué y cuándo, solo
  con IDs, sin datos personales ni la clave.
- **Cifrar los datos personales en disco** (hallazgo #5): cifrado del disco
  del equipo o una base de datos cifrada (SQLCipher).
- **Agenda por internet:** que el dueño reserve desde una página web, con un
  calendario mensual para elegir el día. `CitaService` ya tiene las reglas; la
  web no debe mostrar los datos de una reserva solo con el RUT, porque el RUT
  no prueba quién es (hace falta una cuenta con clave).
- **Bloquear horas de un veterinario** (vacaciones, licencia, cirugía): hoy
  recepción simplemente no se las asigna.
- **Avisar al dueño** por correo o WhatsApp cuando se le asigna veterinario o
  cambia su hora.
- **Segunda hora para el mismo RUT**, autorizada por recepción (dos mascotas).
- **BPMN de la agenda** (opción 10).
- **Traspaso de una mascota a otro dueño** y **quitar especies a un
  veterinario** (con sus reglas para el historial).
- Separar el nombre del medicamento en nombre, concentración y unidad.
- Marcar las líneas de receta como "anuladas" en vez de borrarlas (auditoría).
- **Migraciones** de la base de datos en vez de `CREATE TABLE IF NOT EXISTS`
  (hoy, si una tabla cambia, hay que borrar el archivo `.db` mientras se
  desarrolla).
- **Clima por coordenadas:** guardar la latitud y longitud oficial de cada
  comuna y consultar WeatherAPI con ellas, para obtener el clima también de
  las comunas que la API no reconoce por nombre (Hualpén, San Pedro de la
  Paz...).
- **Recargo de urgencia en domingos y feriados:** cobrar un porcentaje extra
  sobre el valor de la atención, calculado al recibir al paciente y guardado
  en la consulta (como el precio congelado de los medicamentos).
- **Cambiar la hora** directamente desde la lista de horas en feriados (hoy se
  hace en Agenda, opción 5).

---

## 10. Soporte de Inteligencia Artificial

### 10.1 Cómo se integró

El usuario escribió el código base del sistema y usó la IA (Claude Code)
como **revisor**: la IA leía lo escrito, señalaba errores, reglas mal
ubicadas o riesgos de seguridad y proponía cómo corregirlos; el usuario
decidía qué cambiar y lo comprobaba con los controles de 10.2. El usuario
también definió qué debía hacer el sistema, sus reglas de negocio y las
decisiones de diseño. El trabajo se repartió así:

1. **Modelos, DAO y excepciones (la base del sistema):** los escribió el
   usuario y la IA los revisó. Cada corrección propuesta la aceptaba,
   ajustaba o descartaba el usuario.
2. **Servicios, pantallas, APIs y tests (trabajo colaborativo):** **cada
   decisión la tomó el usuario.** Antes de escribir código, la IA
   planteaba las opciones posibles (2 o 3 caminos, con sus ventajas y
   riesgos) y el usuario decidía cuál seguir, o pedía otra. Así se
   definieron, por ejemplo, la regla de exóticos, que el stock solo baje al
   completar, preguntar antes de reservar en un feriado, el respaldo del
   dólar en la BD, separar los servicios por tema y que el veterinario de una
   cita lo asigne una persona (todas las de [Reglas de Negocio, Invariantes y Decisiones de Diseño](#reglas-de-negocio-invariantes-y-decisiones-de-diseño)).
   Con la opción elegida, el desarrollo se realizó en conjunto: la IA
   escribía una primera versión y el usuario la revisaba, la probaba en el
   programa y pedía ajustes cuando algo tenía errores o no hacía lo
   esperado, hasta dejarla como la necesitaba.

En ambas etapas nada se daba por terminado sin pasar los controles de 10.2.
El detalle por carpeta está en [10.8](#108-qué-partes-se-apoyaron-en-ia).

### 10.2 Cómo se validó cada sugerencia

| Control | Qué detecta |
| :--- | :--- |
| **Probar antes de afirmar** | Cada afirmación sobre SQLite, Python o una API se comprobó con un script pequeño antes de usarla en el código (casos en 10.4). |
| **Tests automáticos** (`unittest`, 853) | Que el programa hace lo que debe y que los errores se rechazan. |
| **Pruebas de mutación** | Se rompía el código a propósito en una copia (por ejemplo, quitar una regla) y se revisaba que algún test fallara. Si ningún test fallaba, faltaba un test y se agregaba. |
| **Sesiones simuladas** | El programa real se ejecutaba con respuestas escritas en un archivo, para revisar las pantallas completas, incluso con las APIs caídas. |
| **Pylance y Black** | Errores de tipos y formato del código. |
| **Revisión humana** | El usuario revisaba cada cambio y marcaba la verificación de la auditoría (Anexo D del informe). |

### 10.3 Sugerencias descartadas

| Sugerencia o idea | Por qué se descartó | Qué se hizo |
| :--- | :--- | :--- |
| Un "superadministrador" oculto para hacer pruebas | Sería una puerta trasera con una credencial en el código (CWE-798) | Pruebas con tests y datos de demostración (opción 9) |
| `limpiar_pantalla` con `shell=True` (así venía en un tutorial) | Abre la puerta a la inyección de comandos (CWE-78) | `subprocess.run` con una lista de argumentos |
| `INSERT OR IGNORE` para cargar los catálogos | Se probó que se salta **en silencio** una fila que rompe un `CHECK` | `ON CONFLICT (id) DO NOTHING`, que solo ignora el ID repetido |
| Tests del servicio con DAO "falsos" | Habría que mantener una clase falsa por DAO que se porte igual que la real; si una difiere, el test pasa y el programa falla | Tests con los DAO reales y una BD temporal |
| Un archivo DAO inseguro para mostrar la inyección SQL | Ningún código inseguro dentro del proyecto | La comparación f-string vs. `?` va solo como texto (sección 2) y los ataques se hacen contra los DAO reales |

### 10.4 Supuestos que resultaron falsos al probarlos

Estos casos muestran por qué no se aceptó nada sin probarlo:

- **Fechas de las APIs:** cortar el texto con `[:10]` dejaba pasar fechas
  con basura al final, y `datetime.fromisoformat` acepta `"20261225"` y
  `"2026-W52-5"`. Se exige primero el formato `AAAA-MM-DD` con una expresión
  regular.
- **Decimales:** un texto como `"1034,97"` no lanza `ValueError` sino
  `InvalidOperation`, y además pasaba el `CHECK` de la BD (SQLite lo lee como
  1034). Se atrapa esa excepción al leer, y el `CHECK` ahora solo acepta
  dígitos y un punto.
- **WeatherAPI no avisa cuando no encuentra un lugar:** devuelve otro
  (`"Hualpen"` dio un lugar en Honduras y `"Ñuñoa"` uno en Colombia). Por eso
  se revisa que la respuesta sea de Chile y de la misma comuna, y las
  comunas se eligen de un catálogo oficial.
- **SQLite:** `lower()` y `NOCASE` no entienden la ñ ni las tildes, y un
  `CHECK` no puede usar `date('now')`. Esas reglas quedaron en el modelo.
- **Dos ventanas abiertas:** se demostró que dos despachos del mismo stock
  podían perder una resta ("actualización perdida"). El stock se descuenta en
  SQL con `stock = stock - ? WHERE stock >= ?`.

### 10.5 IA en la auditoría de seguridad

La auditoría de [`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md)
se hizo con dos prompts, copiados tal cual en su Anexo A:

- **Prompt especializado para SAST avanzado:** consumo de las
  APIs (timeouts, fuga de credenciales y errores transitorios).
- **Prompt de auditoría estática (SAST) con formato estricto:** todo el
  código contra el OWASP Top 10:2021 y CWE.

Se entregó el código **real** del proyecto, no un archivo vulnerable de
ejemplo. La IA encontró 7 hallazgos (ninguno crítico ni alto) y cada uno se
trató así:

- **Comprobado antes de aceptarlo.** El #7 (el `timeout` de `requests` vale
  para cada lectura, no para la respuesta completa) se demostró con un
  servidor de prueba que enviaba la respuesta de a poco: con `timeout=1`
  tardó 4 segundos sin error. El #4 se confirmó leyendo el código de
  `requests` (sigue redirecciones por defecto).
- **Corregidos con tests:** #3 (tope de 1 MB), #4 (https también después de
  redirigir) y #7 (plazo total de 3 veces el timeout), en `ClienteHTTP`.
- **Resuelto:** #6, con `pip-audit` (sin vulnerabilidades conocidas).
- **Aceptados con justificación:** #1 (sin login), #2 (sin registro de
  operaciones) y #5 (`.db` sin cifrar). Son mejoras futuras (sección 9): el
  registro necesita saber **quién** hizo el cambio, y eso llega con los
  usuarios.
- **Re-auditoría (09-12):** después de las últimas correcciones se
  repitió el prompt 2 sobre el código que cambió. No hubo vulnerabilidades
  nuevas; el estado de los 7 hallazgos se mantuvo.

El mismo método sirvió para revisar un **ejemplo "seguro"** de consumo de
APIs: un script mostró que el mensaje de `ConnectionError` de `requests` incluye la
URL completa con `?key=...`, así que imprimirlo filtra la clave de la API
(CWE-532/209). Por eso `ClienteHTTP` nunca muestra los mensajes de
`requests`, y un test lo vigila
(`test_la_clave_no_aparece_en_los_mensajes_de_error`).

### 10.6 Errores encontrados gracias a la verificación

- Un ID escrito como texto cerraba el programa, y `True` o `1.0` traían el
  registro 1. Lo encontraron los tests de seguridad (`test_seguridad_sqli`);
  se arregló en `es_id_posible` (`dao/ayudantes.py`).
- Al modificar una receta, el cambio se hacía en el objeto recibido y no en
  la línea guardada en la consulta. Apareció al reorganizar los modelos y se
  corrigió con `DetalleConsulta._receta_propia`.
- Las pruebas de mutación mostraron tests que faltaban; por ejemplo, el
  dólar guardado como `float` en vez de texto no hacía fallar ningún test
  (se agregó uno con 17 decimales).

### 10.7 Correcciones posteriores

En una revisión posterior se corrigieron puntos que la IA había dado por
buenos: la clase `Entidad` (igualdad por ID) no aportaba con una BD, el
dominio tenía valores `None`, un solo servicio concentraba todo,
`@contextmanager` estaba en la base de los DAO y se usaban alias antiguos de
`typing`. Cada corrección
se volvió a verificar con los controles de 10.2 ([Decisiones de diseño](#decisiones-de-diseño-y-por-qué)). La lección: la
IA acelera el trabajo, pero el criterio final es humano.

### 10.8 Qué partes se apoyaron en IA

| Carpeta | Origen | Qué se corrigió, adaptó o descartó |
|---|---|---|
| `models/` | **Escrito por el usuario**, revisado y corregido con IA | Validaciones reunidas en `utils/validaciones.py`; RUT y teléfono solo con dígitos ASCII; textos sin caracteres invisibles (CWE-150); topes de largo y valor; se **quitó** la clase `Entidad` y los `None` del dominio; `DatosInvalidosError` como excepción de dominio |
| `dao/` | **Escrito por el usuario** (base: un tutorial), revisado y corregido con IA | Un ID escrito como texto cerraba el programa (`es_id_posible`); `LIKE ? ESCAPE`; `ON CONFLICT DO NOTHING` en vez de `INSERT OR IGNORE`; stock restado en el SQL (dos ventanas); filtros y conteos en la BD (`JOIN`, `COUNT`, `json_each`); se **descartó** `@contextmanager` en los DAO |
| `exceptions/` | **Escrito por el usuario** | Se agregaron `PersistenciaError`, `ReferenciaIntegridadError`, `ServicioExternoError` y `ConfiguracionError` al sumar la BD y las APIs; `DatosInvalidosError` pasó a ser la excepción de dominio (hereda también de `ValueError`) |
| `database/conexion.py` | Un tutorial, ajustado con IA | Ruta absoluta; `rollback` también con Ctrl+C; se **quitó** el tipo `Iterator` |
| `services/` | Desarrollado en colaboración con la IA, con las reglas y decisiones del usuario | Se separó el servicio único en servicios por tema; las reglas de negocio las definió el usuario (exóticos, stock al completar, feriados, cupos de la agenda) |
| `screens/`, `utils/` | Elaborado de forma conjunta con la IA, con decisiones del usuario | Se **descartó** `shell=True` al limpiar la pantalla (CWE-78); textos repetidos movidos a `utils/mensajes.py` |
| Agenda (`cita*.py`, `agenda_screen.py`) | Escrita por la IA con el diseño y las decisiones del usuario | El usuario definió que se reserve solo con el RUT, un RUT una hora, el cupo según el equipo y que recepción asigne a mano; se **descartaron** por ahora los bloqueos de veterinarios |
| `clientes/`, `config/` (APIs) | Implementado en colaboración con la IA, con decisiones del usuario | Fecha con `[:10]` y `fromisoformat` dejaban pasar datos malos; WeatherAPI devolvía otro país; la clave no puede aparecer en mensajes de error; hallazgos #3, #4 y #7 de la auditoría |
| `tests/` | Elaborado en conjunto con la IA | El usuario comprobó con pruebas de mutación que detectan errores; se agregaron los tests que faltaban |
| `audit/` | Generado por IA con dos prompts de auditoría | Cada hallazgo lo verificó el usuario a mano (Anexo D del informe) |
