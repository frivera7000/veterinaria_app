# VetCare — Sistema de Gestión de Clínica Veterinaria (CLI)

Sistema de consola en **Python** para administrar una clínica veterinaria:
propietarios, veterinarios, mascotas, farmacia, consultas médicas con
diagnóstico y receta, y facturación. Está construido con **arquitectura en
capas** (Presentación, Servicio, Acceso a Datos, Modelo y Persistencia), usa
**SQLite3** como base de datos relacional y aplica **POO estricta**
(encapsulamiento, herencia, clases abstractas, invariantes en los setters),
**transacciones atómicas**, **traducción de excepciones por capa** y
**defensa en profundidad contra la inyección SQL** y otras entradas maliciosas.

Además consume **tres APIs externas** con `requests`: el **dólar del día**
(mindicador.cl), para mostrar precios y totales en dólares; el **clima en
vivo** (WeatherAPI.com) de la sucursal y de la comuna de cada propietario,
con **alertas preventivas** para sus mascotas; y los **feriados oficiales de
Chile** (api.boostr.cl), para avisar al agendar en un feriado y listar las
consultas que hay que confirmar. Si internet falla, el programa sigue
funcionando, y la opción **Auditoría y estado de conectividad** revisa en el
momento si la base de datos y las tres APIs responden.

El código pasó por una **auditoría de seguridad estática (SAST)** contra el
OWASP Top 10:2021; el informe está en
[`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md).

> Curso: Programación Orientada a Objetos Seguro — INACAP.
> Dependencias externas: `requests` y `python-dotenv`; el resto es la
> biblioteca estándar de Python.

---

## Índice

1. [Arquitectura del Proyecto](#1-arquitectura-del-proyecto)
   - [Integración con APIs externas](#integración-con-apis-externas)
   - [Alertas climáticas preventivas](#alertas-climáticas-preventivas)
   - [Catálogo de comunas](#catálogo-de-comunas)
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
6. [Diagramas UML (Mermaid)](#6-diagramas-uml-mermaid)
7. [Módulos, Clases y Funciones](#7-módulos-clases-y-funciones)
8. [Guía de Uso y Ejecución](#8-guía-de-uso-y-ejecución)
9. [Reglas de Negocio, Invariantes y Decisiones de Diseño](#9-reglas-de-negocio-invariantes-y-decisiones-de-diseño)
10. [Mejoras Futuras](#10-mejoras-futuras)
11. [Soporte de Inteligencia Artificial](#11-soporte-de-inteligencia-artificial)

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
     │  ClinicaService, DolarService,              ▲          ▲
     │  ClimaService, FeriadoService,              │          │ (JSON -> objeto)
     │  AuditoriaService                           │          │
     ├──► [ Clientes de APIs (clientes/) ] ────────┼──────────┘
     │      requests: https, timeout, reintentos   │
     ▼                                             │ (hidratación)
[ Acceso a Datos / DAO (dao/) ] ───────────────────┘
     │  SQL parametrizado, traducción de errores
     ▼
[ Persistencia (database/) ]  conexión, transacción, PRAGMA foreign_keys
     │
     ▼
[ database/clinica_vetcare.db ]  (se crea sola al iniciar)
```

- **Presentación (`screens/`)**: menús de consola. Pide datos, llama a los
  servicios y muestra el resultado o el error. **No tiene reglas de negocio**
  y nunca habla con un DAO, con la base de datos ni con internet.
- **Servicios (`services/`)**: `ClinicaService` aplica las reglas que cruzan
  objetos (duplicados, regla de exóticos, estados de la consulta, stock,
  facturación). No guarda listas en memoria: **la base de datos es la única
  fuente de verdad**. Cada operación: *leer con el DAO → aplicar reglas en
  memoria → guardar con el DAO*. `DolarService`, `ClimaService` y
  `FeriadoService` son servicios **aparte** (responsabilidad única): deciden
  de dónde sale el dólar, a qué mascotas alertar según el clima y qué días
  son feriado. `AuditoriaService` revisa si la base de datos y las APIs
  responden (opción 4).
- **Clientes (`clientes/`)**: las únicas piezas que hablan con internet.
  `ClienteHTTP` hace las peticiones; `MindicadorCliente`, `WeatherApiCliente`
  y `FeriadosCliente` traducen el JSON de cada API a un objeto del dominio
  (`Divisa`, `Clima`, `Feriado`).
- **Configuración (`config/`)**: `Configuracion` lee el `.env` una vez al
  iniciar y valida cada dato.
- **DAO (`dao/`)**: un DAO por entidad (y uno por agregado: `ConsultaDAO`
  maneja la consulta, su detalle y su receta). Crea su tabla, convierte filas
  en objetos (*hidratación*) y traduce los errores de SQLite a errores propios.
- **Modelos (`models/`)**: entidades del dominio con atributos privados,
  `@property` y setters que validan. Los modelos **no saben que existe una
  base de datos**.
- **Persistencia (`database/`)**: `ConexionDB` entrega conexiones con un
  *context manager*: `commit()` si todo sale bien, `rollback()` si algo falla,
  y siempre `close()`.

**Regla de dependencias (Clean Architecture):** `models/` y `services/` nunca
importan `screens/` ni `utils/`. Las dependencias se **inyectan** por el
constructor (`ClinicaService` recibe sus 7 DAO y el `FeriadoService`; cada
DAO recibe la `ConexionDB`). Así, los tests usan exactamente las mismas clases con una base
de datos temporal, sin tocar la real. Lo mismo con internet: los clientes
reciben el `ClienteHTTP` y este recibe la sesión de `requests`, así los tests
usan una sesión simulada (sin internet y sin esperar segundos reales).

### Integración con APIs externas

| API | Qué entrega | Dónde se ve | Si falla |
|---|---|---|---|
| **1. mindicador.cl** (dólar observado, sin clave) | Pesos por 1 dólar y su fecha | Encabezado del menú, opción 8, detalle de un medicamento (Farmacia 7) y total de una consulta (Consultas 3) | Se muestra el **último valor guardado** (tabla `DIVISA`) con el aviso `[!] Valor guardado del ...`; si no hay ninguno, "no disponible" |
| **2. WeatherAPI.com** (clima actual, con clave en `.env`) | Temperatura, sensación térmica, humedad, condición y si llueve | Encabezado del menú (clima de la sucursal) y ficha del propietario (clima de **su** comuna, con alertas) | `[!] Clima no disponible: ...` y la pantalla se muestra igual |
| **3. api.boostr.cl** (feriados de Chile, sin clave) | Fecha, nombre y si es irrenunciable de cada feriado del año | Encabezado del menú (próximo feriado), al agendar una consulta ("¿agendar igual?") y opción 3 (consultas agendadas en feriados) | Encabezado "no disponible"; al agendar, aviso `[!] No se pudo verificar...` y se agenda igual; en la opción 3, las consultas que no se pudieron revisar se listan aparte |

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
   `location`, `current`, `status`, `data`...)? Si no, `ServicioExternoError`.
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

**Configuración (`.env`, fail-fast):** la clave de WeatherAPI
(`WEATHER_API_KEY`) y la comuna de la sucursal (`VETCARE_COMUNA_SUCURSAL`)
se leen del archivo `.env` con `python-dotenv`. Si falta un dato o está mal
escrito, el programa **avisa y no inicia** (es mejor fallar al partir que a
mitad de una atención). El `.env` **no se entrega**: se entrega
`.env.example`, la plantilla sin clave.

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
  solución completa (coordenadas) queda en [Mejoras Futuras](#10-mejoras-futuras).

### Alertas climáticas preventivas

`Clima` responde **qué riesgo hay** y `ClimaService` decide **a qué mascotas
del propietario afecta** (`revisar_clima_de(propietario)` devuelve un
`AlertasClima` inmutable):

| Condición (temperatura real, no la sensación térmica) | Mascotas nombradas | Por qué |
|---|---|---|
| **Más de 28 °C** | Los **perros y gatos** del propietario, como "posibles" braquicéfalos | El enunciado habla de razas caninas, pero los gatos persa e himalayo también son braquicéfalos (hocico corto) y sufren el calor igual. VetCare aún no guarda la raza, por eso la alerta dice "**si** Firulais o Luna son de raza braquicéfala..." en vez de afirmarlo |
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
 ATENCIÓN: La temperatura en Los Ángeles supera los 28°C. Si Firulais o Luna son
 de raza braquicéfala como bulldog, pug o persa, tener especial consideración:
 1. Prohibir paseos en asfalto caliente y ejercicio intenso entre 11:00 y 19:00
    hrs.
 2. Disponer de agua fresca permanente y lugares ventilados con sombra.
 3. Ante respiración ruidosa o jadeo excesivo, aplicar paños tibios y acudir a
    urgencia.
```

Sin riesgo se muestra `[OK] Sin alertas climáticas para sus pacientes.` El
encabezado del menú principal muestra una alerta **general** de una línea
(sin nombres, porque no mira a ningún propietario). El clima **no se guarda**
en la base de datos: cambia a cada rato y un clima viejo daría alertas
equivocadas.

### Catálogo de comunas

El clima se consulta por la comuna del propietario, así que la comuna debe
existir de verdad. `models/comunas.py` tiene las **346 comunas de Chile**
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

### Feriados oficiales (API 3)

API elegida del catálogo oficial: **Feriados Oficiales de Chile**
(`https://api.boostr.cl/holidays/{año}.json`). Se usa en tres lugares:

1. **Encabezado del menú:** el próximo feriado y cuánto falta.

```
 [PRÓXIMO FERIADO]  : Inmaculada Concepción, martes 08-12 (en 2 días)
```

2. **Al agendar una consulta:** si la fecha es feriado (irrenunciable o no),
   el sistema pregunta si hay quien atienda. La clínica puede abrir en un
   feriado si hay personal, así que **no se bloquea**: se pide confirmar.

```
Fecha de la consulta (DD-MM-AAAA): 25-12-2026
[!] El 25-12-2026 es feriado irrenunciable: Navidad.
¿Hay quien atienda ese día? ¿Agendar igual? (s/n):
```

   La regla vive en el **servicio**, no solo en la pantalla:
   `agendar_consulta(..., confirmar_feriado=False)` rechaza un feriado que
   no venga confirmado con `True`. Así, aunque una pantalla se olvide de
   preguntar, nunca se agenda un feriado sin confirmación.

3. **Opción 3 del menú, "Agenda en Feriados: Consultas por Confirmar"**
   (la Pantalla 4 del enunciado): las consultas AGENDADAS que caen en un
   feriado, agrupadas por día, con el tutor y su teléfono, para que
   recepción confirme quién atiende o llame para cambiar la hora.

```
================================================================================
                  AGENDA EN FERIADOS - CONSULTAS POR CONFIRMAR
================================================================================
 [CONSULTAS AGENDADAS EN DÍAS FERIADOS]:

 viernes 25-12-2026 - Navidad (irrenunciable)
 1. Consulta N° 5: Rocky (PERRO) con Carlos Soto
    * Tutor    : Pedro Díaz
    * Teléfono : +56 9 9887 7665
    * Motivo   : Urgencia: vomitos
--------------------------------------------------------------------------------
 Indicación: confirme que el veterinario atiende ese día; si no,
 llame al tutor para cambiar la hora (Consultas > Cancelar y agendar).
================================================================================
```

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
consultas aparte, en vez de mostrar un `[OK]` falso. Los feriados **no se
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

`tests/test_seguridad_sqli.py` revisa **los 8 DAO** a la vez (los 7 de la
clínica y `DivisaDAO`; este último se busca por código y no por ID, así que
sus ataques están en `test_divisa_dao.py`):

| Test | Qué prueba |
|---|---|
| `test_ningun_sql_se_arma_pegando_texto` | Lee el código de cada archivo de `dao/` con `ast` (el "árbol" que arma Python al leer un archivo) y falla si encuentra un f-string, `+`, `%` o `.format()` con SQL, o un `execute()` sin un SQL fijo. Si alguien agrega un DAO inseguro en el futuro, este test lo detecta. |
| `test_el_revisor_detecta_un_dao_inseguro` | Le entrega código inseguro **escrito como texto** (nunca se ejecuta ni queda en el proyecto) y comprueba que el revisor lo detecta. |
| `test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa` | Con una BD de demostración, ataca `obtener_por_id_estricto` de los 7 DAO con `"1 OR 1=1"`, `"' OR '1'='1"`, `True`, `1.0`, `None`... Todos responden "no existe", sin traer datos ni cerrar el programa. |

Además, cada `tests/test_*_dao.py` ataca las búsquedas de su propia tabla con
`' OR '1'='1`, `' OR 1=1 --`, `'; DROP TABLE ...; --` y
`' UNION SELECT ... FROM sqlite_master --`: todas devuelven 0 filas y la tabla
sigue intacta.

**Resultado obtenido:**

![Evidencia - Auditoría de seguridad SQL Injection](tests/image/resultado_test_seguridad_sqli.png)

### Otras medidas de seguridad

| Medida | Dónde | Qué evita |
|---|---|---|
| **Validación de entradas en el modelo** (lista blanca de símbolos en nombres de medicamentos, solo letras en nombres de personas, RUT con dígito verificador, teléfono de 9 dígitos) | `models/validaciones.py` | Datos basura o con forma de ataque (`X'); DROP TABLE...` no es un nombre válido) |
| **Rechazo de caracteres de control e invisibles** en todos los textos | `validar_texto` | *Inyección en la terminal* (CWE-150): un motivo con `\x1b[2J` borraría la consola y podría pintar un `[OK]` falso |
| **Topes máximos** de largo de texto y de números (precio, stock, cantidad, valor base, edad) | sección `TOPES` de `models/validaciones.py` | Textos de un millón de letras, precios absurdos, números que no caben en la BD |
| **IDs revisados en el DAO** (`_es_id_posible`: solo `int` de 1 a 2⁶³−1, nunca `bool`) | `dao/base_dao.py` | Que un texto como ID cierre el programa, o que `True`/`1.0` traigan el registro 1 |
| **Mensajes de error sin detalles técnicos** (tablas, SQL, rutas) y error original guardado con `raise ... from error` | `BaseDAO._abrir_sesion` | Darle pistas a un atacante sobre la estructura interna |
| **Sin traceback para el usuario**: `main()` atrapa Ctrl+C y los errores inesperados y muestra un mensaje genérico | `main.py` | Exponer rutas, funciones y líneas del código (CWE-209) |
| **Tablas `STRICT` + `CHECK` + `FOREIGN KEY` + índices `UNIQUE`** | cada DAO | Que un dato inválido llegue a la BD aunque alguien se salte el programa (segunda barrera) |
| **Transacciones atómicas** (todo o nada) | `ConexionDB` y `ConsultaDAO.completar` | Consultas cobradas a medias, stock descontado sin cobrar |
| **Operaciones en SQL contra "actualización perdida"** (`stock = stock - ? WHERE stock >= ?`, `stock + ? <= ?`) | `ConsultaDAO`, `MedicamentoDAO` | Que dos ventanas abiertas descuenten o repongan el mismo stock y una pise a la otra |
| **`subprocess` sin `shell=True`** para limpiar la pantalla | `utils/utilidades.py` | Inyección de comandos del sistema operativo |
| **Sin usuarios ni contraseñas escritos en el código** (no hay "superadmin" oculto) | todo el proyecto | Puertas traseras (CWE-798) |
| **Clave de la API fuera del código**: en el `.env` (no se entrega), validada al iniciar y **nunca mostrada** (no sale en `repr` ni en los mensajes de error; un test lo revisa) | `config/configuracion.py`, `WeatherApiCliente` | Filtrar la credencial en el código entregado o en pantalla (CWE-798) |
| **Solo `https://`** y **timeout** en toda petición | `ClienteHTTP` | Datos viajando sin cifrar (CWE-319); programa colgado esperando a un servidor |
| **https también después de redirigir**: se revisa la dirección final (`respuesta.url`), no solo la inicial | `ClienteHTTP._revisar_url_final` | Que una redirección lleve la consulta (y la clave) a `http://` sin cifrar (CWE-319; hallazgo #4 de la auditoría) |
| **Tope de 1 MB por respuesta**, leída por partes (`stream=True` + `iter_content`), y conexión cerrada siempre | `ClienteHTTP._leer_json` | Que una respuesta gigante o comprimida agote la memoria (CWE-770; hallazgo #3) |
| **Plazo total de 10 s para recibir una respuesta**, medido con `time.monotonic()` (el `timeout` de requests vale por cada lectura, no por toda la respuesta) | `ClienteHTTP._leer_json` | Que un servidor que envía la respuesta de a poco deje el menú congelado (CWE-400; hallazgo #7) |
| **Dependencias revisadas con `pip-audit`** (sin vulnerabilidades conocidas, 07-12-2026) | `requirements.txt` | Usar una librería con una vulnerabilidad publicada (CWE-1104; hallazgo #6) |
| **Parámetros de la URL con `params={}`** (requests los codifica) + **lista blanca** en lo que viaja en la URL (comuna: letras, espacio, `-`, `'`; código de divisa: `a-z` y `_`) | `ClienteHTTP`, `validar_comuna`, `Divisa` | *Inyección de parámetros*: una comuna `Temuco&key=otra` agregaría otro parámetro |
| **Respuestas de las APIs validadas como entrada no confiable** (estructura, mapeo a mano sin asignación masiva, contenido validado por el modelo) | `clientes/` | Que una respuesta alterada o dañada meta datos inválidos al sistema |
| **Comuna solo del catálogo oficial** (346 comunas) | `models/comunas.py` | Comunas inventadas o mal escritas que la API del clima confundiría con otro lugar |
| **Año de los feriados validado antes de armar la URL** (solo un entero de 2000 a 2100) y **cada feriado revisado contra el año pedido** | `FeriadosCliente` | Que algo como `2026/../otra` viaje en la ruta; aceptar los feriados de otro año que la API devuelve sin avisar |
| **Confirmación explícita para agendar en feriado** (`confirmar_feriado is True`, no basta `"s"` ni `1`) revisada en el servicio | `ClinicaService.agendar_consulta` | Que una pantalla mal hecha agende un feriado sin preguntar |

### Auditoría de seguridad del código (`audit/`)

El informe [`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md)
es una **auditoría estática (SAST)** de todo el código, excepto `venv/`,
`.vscode/`, `audit/` y `tests/`, contra el **OWASP Top 10:2021** y la
clasificación **CWE**. Se hizo con 2 prompts de la clase: el de SAST de la
Semana 13 (sobre el consumo de las APIs) y el de auditoría SAST (para todo el
código). Sigue el formato del informe de ejemplo: tabla resumen, análisis de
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
| #5 | Datos personales sin cifrar en el `.db` (A02, CWE-312) | Baja | Aceptado: fuera de Git; mejora futura |
| #6 | Dependencias sin escaneo de vulnerabilidades (A06, CWE-1104) | Baja | **Resuelto** (`pip-audit`, sin vulnerabilidades) |
| #7 | Sin plazo total para recibir una respuesta lenta (A05, CWE-400) | Baja | **Corregido** (plazo total de 10 s) |

No hubo hallazgos críticos ni altos.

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
[ Servicio: ClinicaService.eliminar_propietario ]
   ──► Revisa ANTES con el DAO: ¿tiene mascotas?
   ──► Sí ──► Lanza OperacionInvalidaError(
                "No se puede eliminar a Ana Pérez: tiene 2 mascota(s) (Firulais, Luna).")
                     │
   (Si otra ventana le registró una mascota justo ahora, la 2a barrera es la BD:)
[ DAO: PropietarioDAO.eliminar ]
   ──► SQLite lanza sqlite3.IntegrityError (FOREIGN KEY)
   ──► BaseDAO._abrir_sesion la traduce:
       raise ReferenciaIntegridadError("...tiene mascotas registradas.") from error
                     │
                     ▼
[ Pantalla ]
   ──► except VetCareError as error: mostrar_error_negocio(error)
   ──► "[!] REGLA DE NEGOCIO: ...  No se guardó ningún cambio."
   ──► El menú sigue funcionando.
```

**Traducciones principales:**

| Origen | Se traduce a | Dónde |
|---|---|---|
| `ValueError` de un setter del modelo (dato mal escrito) | `DatosInvalidosError` | Servicio (`_construir_entidad` y cada `try/except`) |
| `sqlite3.IntegrityError` UNIQUE / PRIMARY KEY | `ElementoDuplicadoError` | `BaseDAO._abrir_sesion` |
| `sqlite3.IntegrityError` FOREIGN KEY | `ReferenciaIntegridadError` | `BaseDAO._abrir_sesion` |
| `sqlite3.IntegrityError` CHECK / NOT NULL, `sqlite3.Error`, `OverflowError` | `PersistenciaError` | `BaseDAO._abrir_sesion` |
| Fila que el modelo rechaza al leer (archivo modificado a mano) | `PersistenciaError` ("dato dañado") | `BaseDAO._construir` |
| ID que no existe | `ElementoNoEncontradoError` | DAO (`obtener_por_id_estricto`) |
| `requests.Timeout` / `ConnectionError` (tras reintentar), código HTTP de error, JSON ilegible | `ServicioExternoError` | `ClienteHTTP` |
| JSON con llaves faltantes o datos que el modelo rechaza, lugar equivocado del clima, feriados de otro año o lista vacía | `ServicioExternoError` ("datos incompletos o no válidos", "no encontró la comuna", "aún no tiene los del año ...") | `MindicadorCliente`, `WeatherApiCliente`, `FeriadosCliente` |
| Respuesta de más de 1 MB, redirección a `http://` o conexión cortada a mitad de la respuesta | `ServicioExternoError` ("datos demasiado grandes", "dirección no segura", "se cortó la conexión") | `ClienteHTTP` |
| Archivo `.db` dañado o que no se puede abrir, al revisar la integridad | `PersistenciaError` (sin detalles técnicos) | `ConexionDB.revisar_integridad` |
| Fecha de feriado sin confirmar al agendar | `OperacionInvalidaError` ("Confirme que hay quien atienda...") | `ClinicaService.agendar_consulta` |
| Falta un dato del `.env` o está mal escrito | `ConfiguracionError` (el programa no inicia) | `Configuracion.cargar` |
| Ctrl+C / error inesperado | Mensaje genérico, sin traceback | `main.py` |

Los errores de las APIs **no cortan la pantalla**: el encabezado muestra "no
disponible", la ficha del propietario muestra `[!] Clima no disponible: ...`,
el dólar usa su respaldo guardado y, sin los feriados, la consulta se agenda
igual con un aviso, y la auditoría (opción 4) muestra cada falla con su
motivo y sigue con las demás. Solo un `.env` incompleto detiene el inicio
(fail-fast).

En todas las traducciones se usa `raise NuevoError(...) from error`: el
mensaje es para el usuario y el error original queda en `__cause__` para
quien depura (los tests lo revisan).

**Jerarquía (`exceptions/clinica_exceptions.py`):**

```
VetCareError
├── DatosInvalidosError        formato o rango inválido (teléfono de 8 dígitos)
├── ElementoDuplicadoError     RUT, medicamento o mascota repetidos
├── ElementoNoEncontradoError  ID o RUT que no existe
├── StockInsuficienteError     no alcanza el stock al completar una consulta
├── OperacionInvalidaError     la regla no lo permite (estado, exóticos, eliminar con historial)
├── PersistenciaError          falla de la BD (mensaje sin detalles técnicos)
│   └── ReferenciaIntegridadError  una llave foránea lo impide
├── ServicioExternoError       falla al consultar una API (sin conexión, demora, datos malos)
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
| `sqlite3` | Base de datos relacional y transacciones |
| `contextlib.contextmanager` | Conexión y transacción con `with` (commit/rollback/close) |
| `abc` (`ABC`, `abstractmethod`) | Clases abstractas: `Entidad`, `Persona`, `BaseDAO` |
| `enum` | `EstadoConsulta` (AGENDADA, EN_ATENCION, COMPLETADA, CANCELADA) |
| `datetime` | Fechas de nacimiento, de consulta y de feriados |
| `pathlib` | Ruta absoluta de la BD (funciona desde cualquier carpeta) |
| `typing` | Tipos: `List`, `Dict`, `Optional`, `TYPE_CHECKING`... |
| `re` | RUT, email, unidades de medicamentos, código de divisa, clave de la API, fecha de un feriado |
| `difflib` | "¿Quiso decir...?" con medicamentos y comunas parecidas |
| `decimal` | Dólar, montos en USD y temperaturas exactos (`float` no lo es) |
| `dataclasses` | Resultados inmutables: `DolarObtenido`, `AlertasClima`, `ConsultasEnFeriado`, `Configuracion` |
| `unicodedata` | Comparar comunas sin tildes (`"Ñuñoa"` -> `"nunoa"`) |
| `textwrap` | Cortar las alertas a 80 columnas sin partir palabras; acortar el motivo en la lista de feriados |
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
├── main.py                      # Punto de entrada: carga .env, armar_servicio() y main()
├── README.md                    # Este documento
├── requirements.txt             # requests y python-dotenv
├── .env.example                 # Plantilla de configuración (se entrega SIN clave)
├── .env                         # Configuración real con la clave (NO se entrega)
├── .gitignore                   # Lo que no se sube: .env, venv/, *.db, __pycache__/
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
│   └── clinica_vetcare.db       # Base de datos SQLite (se genera sola; no se entrega)
│
├── models/                      # Dominio: POO, encapsulamiento, invariantes
│   ├── __init__.py              # Exporta todas las clases
│   ├── validaciones.py          # Reglas de formato reutilizables + TOPES
│   ├── comunas.py               # Catálogo de las 346 comunas de Chile (datos, no clase)
│   ├── entidad.py               # Entidad (ABC): igualdad por ID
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
│   ├── base_dao.py              # BaseDAO (ABC): sesión, traducción de errores, hidratación
│   ├── especie_dao.py           # ESPECIE
│   ├── especialidad_dao.py      # ESPECIALIDAD
│   ├── propietario_dao.py       # PROPIETARIO
│   ├── veterinario_dao.py       # VETERINARIO + 2 tablas intermedias
│   ├── mascota_dao.py           # MASCOTA
│   ├── medicamento_dao.py       # MEDICAMENTO
│   ├── consulta_dao.py          # CONSULTA + DETALLE_CONSULTA + RECETA_MEDICA
│   └── divisa_dao.py            # DIVISA: último dólar obtenido (respaldo sin internet)
│
├── services/
│   ├── __init__.py
│   ├── clinica_service.py       # ClinicaService: reglas de negocio de la clínica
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
│   ├── consultas_screen.py
│   ├── dolar_screen.py          # Encabezado, opción 8 y total en dólares
│   ├── clima_screen.py          # Encabezado y panel del clima con alertas
│   ├── feriado_screen.py        # Encabezado y opción 3 (consultas en feriados)
│   └── auditoria_screen.py      # Opción 4: estado de la BD y de las APIs
│
├── exceptions/
│   ├── __init__.py
│   └── clinica_exceptions.py    # Jerarquía VetCareError
│
├── utils/
│   ├── __init__.py
│   ├── utilidades.py            # pedir_texto/entero/fecha, formatear_pesos, pausar...
│   └── datos_demo.py            # Datos de demostración (pasan por el servicio)
│
└── tests/                       # Pruebas automatizadas (unittest, BD temporal)
    ├── image/                   # Capturas de la ejecución de los tests
    ├── test_seguridad_sqli.py   # Auditoría SQLi de los DAO
    ├── test_clinica_service.py  # Reglas de negocio (con los DAO reales)
    ├── test_conexion.py         # ConexionDB: commit, rollback, FK
    ├── test_catalogos_dao.py    # EspecieDAO y EspecialidadDAO
    ├── test_propietario_dao.py
    ├── test_veterinario_dao.py
    ├── test_mascota_dao.py
    ├── test_medicamento_dao.py
    ├── test_consulta_dao.py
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

## 6. Diagramas UML (Mermaid)

> GitHub dibuja estos bloques como diagramas. En VS Code se necesita la
> extensión *Markdown Preview Mermaid Support* y luego la vista previa
> (`Ctrl+Shift+V`). También se pueden pegar en https://mermaid.live.

### 6.1 Diagrama de clases del dominio (`models/`)

```mermaid
%%{init: {"theme": "base", "themeVariables": {"lineColor": "#60A5FA", "primaryColor": "#EAF2FF", "primaryBorderColor": "#3B82F6", "primaryTextColor": "#111111", "edgeLabelBackground": "#FFFFFF"}, "themeCSS": ".relation, .relationshipLine { stroke: #60A5FA !important; stroke-width: 2px !important; }"}}%%
classDiagram
    direction LR

    class Entidad {
        <<abstract>>
        #_id_entidad()* int
        +__eq__(otro) bool
        +__hash__() int
    }

    class Persona {
        <<abstract>>
        -rut: str
        -nombre: str
        -apellido: str
        -telefono: str
        +nombre_completo: str
        +obtener_rol()* str
    }

    class Propietario {
        -id_propietario: int
        -comuna: str
        -email: str | None
        -mascotas: List~Mascota~
        +asociar_mascota(mascota)
        +obtener_historial_facturacion() int
        +obtener_rol() str
    }

    class Veterinario {
        -id_veterinario: int
        -especialidades: List~Especialidad~
        -especies: List~Especie~
        +tiene_especialidad(especialidad) bool
        +agregar_especialidad(especialidad)
        +quitar_especialidad(especialidad)
        +atiende_exoticos() bool
        +agregar_especie_atendida(especie)
        +puede_atender_especie(especie) bool
        +tiene_especies_exoticas() bool
        +obtener_rol() str
    }

    class Especialidad {
        -id_especialidad: int
        -nombre_especialidad: str
        -es_quirurgica: bool
        -atiende_exoticos: bool
    }

    class Especie {
        -id_especie: int
        -nombre_especie: str
        -es_exotica: bool
        -edad_geriatrica: int
    }

    class Mascota {
        -id_mascota: int
        -nombre: str
        -fecha_nacimiento: date
        -especie: Especie
        -consultas: List~Consulta~
        +agregar_consulta(consulta)
        +calcular_edad() int
        +es_paciente_geriatrico() bool
    }

    class Consulta {
        -id_consulta: int
        -fecha_consulta: date
        -motivo: str
        -valor_base: int
        -estado: EstadoConsulta
        -veterinario: Veterinario
        -detalle: DetalleConsulta
        +puede_cambiar_a(estado) bool
        +puede_registrar_detalle() bool
        +puede_modificar_recetas() bool
        +medicamentos_sin_stock() Dict
        +registrar_detalle(detalle)
        +agregar_receta(receta)
        +modificar_receta(receta, cantidad, instrucciones)
        +anular_receta(receta)
        +cambiar_estado(estado)
        +calcular_costo_medicamentos() int
        +calcular_costo_total_consulta() int
    }

    class EstadoConsulta {
        <<enumeration>>
        AGENDADA
        EN_ATENCION
        COMPLETADA
        CANCELADA
    }

    class DetalleConsulta {
        -id_detalle: int
        -diagnostico: str
        -tratamiento: str
        -recetas: List~RecetaMedica~
    }

    class RecetaMedica {
        -id_receta_medica: int
        -cantidad: int
        -instrucciones: str
        -medicamento: Medicamento
        -precio_cobrado: int
        +fue_despachada: bool
        +precio_unitario: int
        +calcular_subtotal() int
    }

    class Medicamento {
        -id_medicamento: int
        -nombre_comercial: str
        -precio: int
        -stock: int
        +hay_stock_suficiente(cantidad) bool
        +descontar_stock(cantidad)
        +calcular_arancel_usd(dolar_actual) Decimal
    }

    class Divisa {
        <<valor>>
        -codigo: str
        -nombre: str
        -valor: Decimal
        -fecha: date
        +convertir_desde_pesos(monto) Decimal
    }

    class Clima {
        <<valor>>
        -comuna: str
        -temperatura_c: Decimal
        -sensacion_termica_c: Decimal
        -humedad: int
        -condicion: str
        -llueve: bool
        -actualizado: datetime
        +es_riesgoso_para_braquicefalos() bool
        +es_riesgoso_para_geriatricos() bool
    }

    class Feriado {
        <<valor>>
        -fecha: date
        -nombre: str
        -irrenunciable: bool
        +dias_que_faltan(hoy) int
    }

    Entidad <|-- Persona
    Persona <|-- Propietario
    Persona <|-- Veterinario
    Entidad <|-- Especialidad
    Entidad <|-- Especie
    Entidad <|-- Mascota
    Entidad <|-- Consulta
    Entidad <|-- DetalleConsulta
    Entidad <|-- RecetaMedica
    Entidad <|-- Medicamento

    Propietario "1" --> "*" Mascota : tiene
    Mascota "*" --> "1" Especie : es de
    Mascota "1" --> "*" Consulta : historial
    Veterinario "*" --> "1..*" Especialidad : tiene
    Veterinario "*" --> "*" Especie : atiende
    Consulta "*" --> "1" Veterinario : la atiende
    Consulta --> EstadoConsulta
    Consulta "1" *-- "0..1" DetalleConsulta : agregado
    DetalleConsulta "1" *-- "*" RecetaMedica : líneas de la receta
    RecetaMedica "*" --> "1" Medicamento
    Medicamento ..> Divisa : usa para el precio en USD
```

**Cómo leerlo:** `-` = atributo privado (`self.__x`, se lee con `@property`
y se escribe con un setter que valida); `+` = público; `#` = interno (con
`_` delante); `*` al final de un método = abstracto; `X` = la entidad
(`registrar_propietario`, `registrar_mascota`...);
`<|--` = herencia; `*--` = composición (la parte no existe sin el todo);
`-->` = referencia; `..>` = dependencia (la recibe como parámetro). Las
relaciones van **en un solo sentido**: la mascota no sabe quién es su dueño y
la consulta no sabe de qué mascota es (la base de datos sí lo guarda, en las
llaves foráneas). `Divisa`, `Clima` y `Feriado` son **objetos de valor**: no heredan de
`Entidad` porque no tienen ID (importan sus datos, como dos billetes de
$1.000) y no tienen setters (si el valor cambia, llega un objeto nuevo).

### 6.2 Diagrama de capas y DAO

```mermaid
%%{init: {"theme": "base", "themeVariables": {"lineColor": "#60A5FA", "primaryColor": "#EAF2FF", "primaryBorderColor": "#3B82F6", "primaryTextColor": "#111111", "edgeLabelBackground": "#FFFFFF"}, "themeCSS": ".relation, .relationshipLine { stroke: #60A5FA !important; stroke-width: 2px !important; }"}}%%
classDiagram
    direction TB

    class ConexionDB {
        -ruta_db: Path
        +obtener_conexion() contextmanager
        +revisar_integridad() bool
    }

    class BaseDAO {
        <<abstract>>
        -conexion_db: ConexionDB
        +crear_tabla()*
        #_abrir_sesion(accion, duplicado, referencia)
        #_construir(clase, datos)
        #_es_id_posible(id) bool
        #_texto_a_fecha(texto) date
    }

    class EspecieDAO
    class EspecialidadDAO
    class PropietarioDAO
    class VeterinarioDAO
    class MascotaDAO
    class MedicamentoDAO
    class ConsultaDAO {
        +completar(consulta)
        +registrar_detalle(consulta)
        +insertar_receta(detalle, receta)
    }

    class ClinicaService {
        +registrar_X() X
        +actualizar_X() X
        +eliminar_X() X
        +buscar_X_por_id() Optional
        +listar_X() List
        +agendar_consulta(..., confirmar_feriado) Consulta
        +consultar_feriado(fecha) Optional
        +revisar_consultas_en_feriados() ConsultasEnFeriado
        +finalizar_consulta(id) Consulta
        +obtener_historial_facturacion(id) int
    }

    class FeriadoService {
        -por_anio: Dict
        +feriados_del_anio(anio) List
        +proximo_feriado() Feriado
        +actualizar_proximo_feriado() Feriado
        +buscar_feriado(fecha) Optional
    }

    class FeriadosCliente {
        +obtener_feriados(anio) List
    }

    class DivisaDAO {
        +guardar(divisa)
        +obtener_por_codigo_estricto(codigo) Divisa
    }

    class DolarService {
        +obtener_dolar() DolarObtenido
        +actualizar_dolar() DolarObtenido
    }

    class AuditoriaService {
        -reloj: Callable
        +revisar_conectividad() ResultadoAuditoria
    }

    class ClimaService {
        +comuna_sucursal: str
        +obtener_clima_sucursal() Clima
        +revisar_clima_de(propietario) AlertasClima
    }

    class ClienteHTTP {
        -timeout: int
        -max_intentos: int
        +TAMANO_MAXIMO_RESPUESTA$
        +PLAZO_TOTAL_LECTURA$
        +obtener_json(url, parametros) dict
    }

    class MindicadorCliente {
        +obtener_dolar() Divisa
    }

    class WeatherApiCliente {
        -clave: str
        +obtener_clima(comuna) Clima
    }

    class Configuracion {
        <<dataclass>>
        +clave_api_clima: str
        +comuna_sucursal: str
        +cargar(ruta_env)$
    }

    class Pantallas {
        <<screens>>
        +ejecutar_submenu_X(servicio)
    }

    BaseDAO <|-- EspecieDAO
    BaseDAO <|-- EspecialidadDAO
    BaseDAO <|-- PropietarioDAO
    BaseDAO <|-- VeterinarioDAO
    BaseDAO <|-- MascotaDAO
    BaseDAO <|-- MedicamentoDAO
    BaseDAO <|-- ConsultaDAO
    BaseDAO --> ConexionDB : usa
    ConsultaDAO --> VeterinarioDAO : arma veterinarios
    ConsultaDAO --> MedicamentoDAO : arma medicamentos
    BaseDAO <|-- DivisaDAO
    ClinicaService o-- "7" BaseDAO : recibe por constructor
    ClinicaService o-- FeriadoService : regla de agendar
    FeriadoService o-- FeriadosCliente : internet
    FeriadosCliente o-- ClienteHTTP
    DolarService o-- MindicadorCliente : internet
    DolarService o-- DivisaDAO : respaldo
    ClimaService o-- WeatherApiCliente
    MindicadorCliente o-- ClienteHTTP
    WeatherApiCliente o-- ClienteHTTP
    Configuracion ..> WeatherApiCliente : clave del .env
    Pantallas --> ClinicaService : solo habla con
    Pantallas --> DolarService
    Pantallas --> ClimaService
    Pantallas --> FeriadoService : próximo feriado
    AuditoriaService --> ConexionDB : integridad
    AuditoriaService o-- DolarService
    AuditoriaService o-- ClimaService
    AuditoriaService o-- FeriadoService
    Pantallas --> AuditoriaService : opción 4
```

### 6.3 Modelo de la base de datos

```mermaid
%%{init: {"theme": "base", "themeVariables": {"lineColor": "#60A5FA", "primaryColor": "#EAF2FF", "primaryBorderColor": "#3B82F6", "primaryTextColor": "#111111", "edgeLabelBackground": "#FFFFFF"}, "themeCSS": ".relation, .relationshipLine { stroke: #60A5FA !important; stroke-width: 2px !important; }"}}%%
erDiagram
    PROPIETARIO ||--o{ MASCOTA : "tiene"
    ESPECIE ||--o{ MASCOTA : "clasifica"
    MASCOTA ||--o{ CONSULTA : "recibe"
    VETERINARIO ||--o{ CONSULTA : "atiende"
    VETERINARIO ||--|{ VETERINARIO_ESPECIALIDAD : "tiene 1 o más"
    ESPECIALIDAD ||--o{ VETERINARIO_ESPECIALIDAD : "asignada a"
    VETERINARIO ||--o{ VETERINARIO_ESPECIE : "atiende"
    ESPECIE ||--o{ VETERINARIO_ESPECIE : "atendida por"
    CONSULTA ||--o| DETALLE_CONSULTA : "tiene 0 o 1"
    DETALLE_CONSULTA ||--o{ RECETA_MEDICA : "líneas"
    MEDICAMENTO ||--o{ RECETA_MEDICA : "se receta en"

    PROPIETARIO {
        INTEGER id_propietario PK
        TEXT rut UK "CUERPO-DV"
        TEXT nombre
        TEXT apellido
        TEXT telefono "9 dígitos"
        TEXT comuna
        TEXT email "NULL = sin email"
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
        INTEGER precio_cobrado "NULL = sin cobrar"
    }
    DIVISA {
        TEXT codigo PK "a-z y _ (ej: dolar)"
        TEXT valor "Decimal exacto, mayor a 0"
        TEXT fecha "ISO"
    }
```

`DIVISA` no se relaciona con las demás: guarda solo el **último** dólar
obtenido, como respaldo para cuando internet falle (si llega uno más viejo,
no reemplaza al guardado). El valor se guarda como texto porque `REAL` es un
`float` y perdería exactitud. El precio en dólares de un medicamento **no se
guarda**: se calcula en memoria con el dólar del día
(`calcular_arancel_usd`), porque cambia todos los días. El clima y los
feriados tampoco se guardan (viven en memoria).

Todas las tablas son `STRICT` (SQLite rechaza un texto en una columna
`INTEGER`) y, salvo `DIVISA` (su llave es el código), usan `AUTOINCREMENT` (un ID borrado no se reutiliza). Los
`CHECK` repiten las reglas que nunca cambian (precio > 0, fechas válidas,
mayúsculas, estados permitidos) como **segunda barrera**; los topes que la
clínica podría querer cambiar viven solo en el modelo.

---

## 7. Módulos, Clases y Funciones

### Punto de entrada (`main.py`)

- **`armar_servicio(conexion, servicio_feriados) -> ClinicaService`**: crea
  los DAO en orden (catálogos y "padres" primero, porque cada uno crea su
  tabla y las llaves foráneas apuntan a tablas ya creadas) y se los entrega
  al servicio junto con el de feriados (inyección de dependencias manual).
  Los tests usan esta misma función, con un servicio de feriados simulado.
- **`armar_servicio_feriados() -> FeriadoService`**: `ClienteHTTP` (3 s,
  2 intentos) → `FeriadosCliente`. Sin base de datos ni clave.
- **`armar_servicio_dolar(conexion) -> DolarService`**: `ClienteHTTP` (3 s,
  2 intentos) → `MindicadorCliente` + `DivisaDAO` (misma conexión).
- **`armar_servicio_clima(configuracion) -> ClimaService`**: `ClienteHTTP`
  → `WeatherApiCliente` con la clave del `.env` + comuna de la sucursal. Sin
  base de datos: el clima solo vive en memoria.
- **`main()`**: `Configuracion.cargar()` (si falta algo del `.env`, avisa y
  no abre ni la BD) → `ConexionDB()` → los cuatro servicios →
  `AuditoriaService` (con la misma conexión y los servicios del dólar, el
  clima y los feriados: revisa las **mismas** piezas que usa el programa) →
  `iniciar_menu_principal(servicio, servicio_dolar, servicio_clima,
  servicio_feriados, servicio_auditoria)`.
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

### Dominio (`models/`)

- **`validaciones.py`**: funciones que validan **y devuelven el valor
  limpio** o lanzan `ValueError` con un mensaje claro: `validar_texto`,
  `validar_nombre`, `validar_nombre_persona`, `validar_nombre_mascota`,
  `validar_nombre_en_mayusculas` (medicamentos, especies y especialidades),
  `validar_rut` (módulo 11, guarda `CUERPO-DV`), `validar_telefono`,
  `validar_fecha`, `validar_fecha_no_futura`, `validar_entero_positivo`,
  `validar_entero_no_negativo`, `validar_booleano`, `validar_id_nuevo`,
  `validar_email`, `validar_comuna` (devuelve el nombre oficial),
  `validar_decimal_positivo` y `validar_decimal_en_rango` (datos de las APIs).
  Sección **TOPES** con todos los máximos (cambiar uno = cambiar una línea).
- **`comunas.py`**: `COMUNAS_DE_CHILE` (346), `clave_comuna` (para comparar
  sin tildes, mayúsculas, espacios ni guiones), `buscar_nombre_oficial` y
  `comunas_parecidas` (`difflib`, hasta 3, la más parecida primero).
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
- **`Entidad` (ABC)**: igualdad por ID (`__eq__`/`__hash__`). Con la BD,
  cada lectura crea un objeto nuevo; "el mismo" significa "mismo ID". Un
  objeto sin ID no se puede usar en un `dict`/`set` (lanza `TypeError`).
- **`Persona` (ABC)** → **`Propietario`**, **`Veterinario`**: datos
  personales validados; `obtener_rol()` abstracto.
- **`Consulta`**: **raíz del agregado** Consulta → DetalleConsulta →
  RecetaMedica. Desde afuera solo se habla con la consulta. **Máquina de
  estados** como tabla (`_TRANSICIONES`):
  `AGENDADA → EN_ATENCION | CANCELADA`, `EN_ATENCION → COMPLETADA | CANCELADA`.
  Al completar despacha las recetas: descuenta stock y **congela el precio**.
- Los IDs los asigna el sistema (`asignar_id`, una sola vez); el usuario
  nunca los inventa. Las listas se exponen como **copia**.

### Acceso a datos (`dao/`)

Todos heredan de **`BaseDAO` (ABC)**: `crear_tabla()` abstracto (cada DAO crea
su tabla en el constructor), `_abrir_sesion` (traduce errores de SQLite),
`_construir` (hidrata por el constructor, que vuelve a validar),
`_es_id_posible`. **Regla del proyecto: ningún DAO devuelve `Optional`**:
no encontrado → `obtener_por_id_estricto` lanza `ElementoNoEncontradoError`;
preguntas → `bool`; búsquedas → lista (puede estar vacía). Un test revisa
todos los DAO.

| DAO | Métodos principales |
|---|---|
| `EspecieDAO` | `cargar_catalogo` (`ON CONFLICT DO NOTHING`), `listar_todas`, `obtener_por_id_estricto`, `actualizar` |
| `EspecialidadDAO` | `cargar_catalogo`, `listar_todas`, `obtener_por_id_estricto` (solo lectura) |
| `PropietarioDAO` | `insertar`, `listar_todos`, `obtener_por_id_estricto`, `obtener_por_rut_estricto`, `existe_rut`, `actualizar`, `eliminar` |
| `VeterinarioDAO` | `insertar` (con sus especialidades, en una transacción), `agregar_especialidad`, `quitar_especialidad`, `asignar_especie`, `listar_todos`, `obtener_por_*_estricto`, `existe_rut`, `actualizar`, `eliminar` |
| `MascotaDAO` | `insertar(mascota, id_propietario)`, `listar_todas`, `listar_por_propietario`, `agrupar_por_propietario`, `obtener_por_id_estricto`, `existe_igual`, `actualizar`, `eliminar` |
| `MedicamentoDAO` | `insertar`, `listar_todos`, `obtener_por_id_estricto`, `existe_nombre`, `buscar_por_termino` (`LIKE ? ESCAPE`), `actualizar`, `actualizar_precio`, `actualizar_nombre`, `reponer_stock` (`stock + ?`), `eliminar` |
| `ConsultaDAO` | `insertar(consulta, id_mascota)`, `listar_todas`, `listar_por_mascota`, `agrupar_por_mascota`, `obtener_por_id_estricto`, `registrar_detalle`, `insertar_receta`, `actualizar_receta`, `eliminar_receta`, `cancelar`, `completar` (estado + stock + precios en UNA transacción). No elimina consultas: son historial clínico |
| `DivisaDAO` | `guardar` (*upsert*: `ON CONFLICT (codigo) DO UPDATE ... WHERE` la fecha nueva no es más vieja), `obtener_por_codigo_estricto` |

Las lecturas evitan el **problema N+1** (una consulta a la BD por cada
elemento de una lista): las relaciones se leen en consultas agrupadas con un
número fijo de `SELECT`, sin importar cuántos registros haya (los tests los
cuentan).

### Negocio (`services/clinica_service.py`)

**`ClinicaService(propietario_dao, veterinario_dao, especie_dao,
especialidad_dao, mascota_dao, medicamento_dao, consulta_dao,
feriado_service)`**. Al crearse carga los catálogos de especies y
especialidades si faltan.

| Área | Métodos |
|---|---|
| Propietarios | `registrar_propietario`, `actualizar_propietario` (incluido el RUT), `eliminar_propietario`, `listar_propietarios`, `buscar_propietario_por_id/rut`, `obtener_historial_facturacion`, `revisar_comuna`, `buscar_comunas_parecidas` |
| Veterinarios | `registrar_veterinario` (una o más especialidades), `actualizar_veterinario`, `eliminar_veterinario`, `agregar/quitar_especialidad_a_veterinario`, `asignar_especie_a_veterinario`, `listar_veterinarios`, `buscar_veterinario_por_id/rut` |
| Catálogos | `crear_catalogo_especies/especialidades`, `listar_especies/especialidades`, `buscar_especie/especialidad_por_id`, `actualizar_edad_geriatrica_especie` |
| Mascotas | `registrar_mascota`, `actualizar_mascota`, `eliminar_mascota`, `listar_mascotas`, `buscar_mascota_por_id` |
| Farmacia | `registrar_medicamento`, `revisar_nombre_medicamento`, `buscar_medicamentos_parecidos` (`difflib`), `unidades_desconocidas`, `corregir_nombre_medicamento`, `actualizar_precio_medicamento`, `reponer_stock_medicamento`, `eliminar_medicamento`, `listar_medicamentos`, `buscar_medicamento_por_id/nombre` |
| Consultas | `agendar_consulta` (con `confirmar_feriado`), `agregar_detalle_consulta`, `agregar/modificar/anular_receta_de_consulta`, `finalizar_consulta`, `cancelar_consulta`, `listar_consultas`, `buscar_consulta_por_id`, `calcular_costo_consulta` |
| Feriados (API 3) | `consultar_feriado(fecha)` (para que la pantalla pregunte antes; sin internet lanza `ServicioExternoError`), `revisar_consultas_en_feriados() -> ConsultasEnFeriado(en_feriado, sin_verificar)` |

- Patrón de todo `registrar_*`: revisar que existan los relacionados → crear
  el objeto **sin guardar** (el modelo valida) → revisar duplicados con el
  dato ya limpio → **guardar al final** (si algo falla antes, no queda nada a
  medias ni se gasta un ID).
- Patrón "preguntar antes de actuar": el servicio pregunta al modelo
  (`consulta.puede_cambiar_a(...)`); si dice que no → `OperacionInvalidaError`.
- El servicio solo lanza excepciones de `exceptions/`; nunca deja escapar un
  `ValueError`.
- Los `buscar_*` del servicio devuelven `Optional` (objeto o `None`) para que
  las pantallas pregunten "¿existe?"; Pylance obliga a revisar el `None`. La
  regla "sin `Optional`" se aplica a los DAO, como pide la pauta.

### Servicios de las APIs y de la auditoría (`dolar_service.py`, `clima_service.py`, `feriado_service.py`, `auditoria_service.py`)

- **`DolarService(cliente, divisa_dao, hoy=date.today)`** →
  `obtener_dolar() -> DolarObtenido(divisa, es_respaldo, motivo)`:
  1. si el dólar guardado ya es de hoy, lo usa (sin internet);
  2. si no, lo pide a mindicador.cl y lo guarda como respaldo;
  3. si internet falla, entrega el guardado con `es_respaldo=True` y el
     motivo; si no hay ninguno guardado, `ServicioExternoError`.
  `hoy` se inyecta para que los tests elijan qué día es "hoy".
  `actualizar_dolar()` hace lo mismo pero **siempre** va a internet (lo usa
  la auditoría), manteniendo el respaldo si falla.
- **`ClimaService(cliente, comuna_sucursal)`** → `obtener_clima_sucursal()`
  y `revisar_clima_de(propietario) -> AlertasClima(clima,
  posibles_braquicefalos, geriatricos)` con `hay_alertas()`. Las especies
  con razas braquicéfalas están en `ESPECIES_CON_RAZAS_BRAQUICEFALAS`
  (`PERRO`, `GATO`).
- **`FeriadoService(cliente, hoy=date.today)`** → `feriados_del_anio(anio)`,
  `proximo_feriado()` (si hoy es feriado, el de hoy; después del último del
  año pasa al año siguiente) y `buscar_feriado(fecha) -> Optional[Feriado]`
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
- Los resultados (`DolarObtenido`, `AlertasClima`, `ConsultasEnFeriado`,
  `ResultadoAuditoria`, `EstadoServicio`) son
  `@dataclass(frozen=True)` con tuplas: la pantalla los muestra, pero no los
  puede modificar.

### Clientes de APIs (`clientes/`)

- **`ClienteHTTP(timeout_segundos=5, max_intentos=3, pausa_segundos=1,
  sesion=None, esperar=time.sleep, reloj=time.monotonic)`** →
  `obtener_json(url, parametros)`:
  solo `https://`, timeout siempre, reintentos con pausa creciente solo ante
  fallas pasajeras, JSON con `Decimal`. No imprime nada: avisa con
  `ServicioExternoError` (con `from` para guardar la causa). La sesión,
  `esperar` y `reloj` se inyectan para probarlo sin internet ni esperas reales.
  Correcciones de la auditoría: la respuesta se pide con `stream=True` y se
  lee por partes hasta `TAMANO_MAXIMO_RESPUESTA` (1 MB) y dentro de
  `PLAZO_TOTAL_LECTURA` (10 s); la dirección final,
  después de redirigir, también debe ser `https://`; y la conexión se cierra
  siempre (`finally`).
- **`MindicadorCliente(cliente_http)`** → `obtener_dolar() -> Divisa`
  (URL fija `https://mindicador.cl/api/dolar`; rechaza otro indicador).
- **`WeatherApiCliente(cliente_http, clave_api)`** →
  `obtener_clima(comuna) -> Clima` (envía la comuna sin tildes + `", Chile"`,
  `lang=es`; revisa país y nombre de la respuesta; reconoce la lluvia por los
  códigos oficiales de condición).
- **`FeriadosCliente(cliente_http)`** → `obtener_feriados(anio) ->
  List[Feriado]` ordenados por fecha (año validado antes de armar la URL;
  `status` debe ser `"success"`; lista vacía = la API no conoce el año; todos
  los feriados deben ser del año pedido; fecha exacta `AAAA-MM-DD`). Si uno
  solo viene malo, se rechaza toda la respuesta: un calendario a medias
  engañaría.

### Configuración (`config/configuracion.py`)

- **`Configuracion`** (`@dataclass(frozen=True)`): `clave_api_clima`
  (16 a 64 letras y números; `repr=False` para que nunca se imprima) y
  `comuna_sucursal` (validada con el catálogo de comunas).
- **`Configuracion.cargar(ruta_env)`**: `load_dotenv` con ruta absoluta y
  `os.getenv`; si falta un dato o está mal, `ConfiguracionError` con un
  mensaje que explica qué hacer, sin mostrar la clave.

### Presentación (`screens/`)

Funciones `ejecutar_submenu_X(servicio)` y un `subflujo_*` por opción. Atrapan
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
  depende del idioma de Windows) y la opción 3, `subflujo_consultas_en_feriados`.
- `consultas_screen.preguntar_si_es_feriado`: apenas se escribe la fecha al
  agendar, avisa si es feriado y pregunta "¿Agendar igual? (s/n)"; sin
  internet avisa que no se pudo verificar.
- `dolar_screen.py`: encabezado, opción 8 y el total en dólares de una
  consulta; si el valor es el guardado, lo avisa con `[!]`.
- `clima_screen.py`: encabezado y panel `[MONITOREO CLIMÁTICO COMUNAL]` de la
  ficha; `mostrar_alerta` arma cada alerta con el formato del enunciado y la
  corta a 80 columnas con `textwrap`; `unir_nombres` usa "o" en la alerta de
  calor (no se sabe cuál es braquicéfala) e "y" en la de frío (sí se sabe
  cuáles son geriátricas).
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
- `datos_demo.py`: `cargar_datos_demo(servicio)` registra datos de ejemplo
  **usando los métodos públicos del servicio** (pasan por todas las
  validaciones); `hay_datos_cargados(servicio)` evita cargarlos dos veces.

### Pruebas (`tests/`)

**693 pruebas** con `unittest`. Cada test usa **una base de datos temporal
nueva** y los DAO reales (`armar_servicio` de `main.py`), así se prueban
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
| `test_seguridad_sqli.py` | Auditoría SQLi de los 8 DAO (ver sección 2) |
| `test_clinica_service.py` | Todas las reglas de negocio, editar/eliminar, topes, cerrar y abrir el programa, dos ventanas a la vez, N+1, agendar en feriado (con y sin confirmar, sin internet) y la lista de consultas en feriados |
| `test_*_dao.py` | Cada DAO: CRUD, `CHECK`, llaves foráneas, duplicados, filas dañadas, ataques en las búsquedas |
| `test_conexion.py` | `commit`, `rollback`, `PRAGMA foreign_keys`, ruta absoluta, revisión de integridad (base sana, una página dañada a propósito y un archivo que no es base de datos) |
| `test_utilidades.py` | Entradas por teclado (simuladas con `unittest.mock`), datos de demostración y `main()` (sin `.env` no abre la BD) |
| `test_configuracion.py` | Lectura del `.env` con fail-fast: falta o vacía, clave inválida (sin mostrarla), comuna, inmutable, plantilla `.env.example` sin clave |
| `test_cliente_http.py` | Solo https, timeout siempre, qué fallas se reintentan y cuáles no, pausa creciente, JSON ilegible, `Decimal`, tildes partidas entre trozos; correcciones de la auditoría: tope de 1 MB, redirección a http rechazada, conexión cortada a mitad, conexión cerrada siempre, plazo total de 10 s |
| `test_mindicador_cliente.py`, `test_weatherapi_cliente.py`, `test_feriados_cliente.py` | JSON real → objeto; llaves faltantes, tipos malos, otro indicador, otro país u otro lugar, feriados de otro año o lista vacía, año inválido que no sale a internet, la clave nunca aparece en un error |
| `test_feriado.py`, `test_feriado_service.py` | Validación del feriado, días que faltan (incluso al cambiar de año), próximo feriado, "¿es feriado?", "no sé" distinto de "no", cada año se pide una vez y se reintenta si falló |
| `test_divisa.py`, `test_clima.py`, `test_divisa_dao.py` | Validación de los objetos de valor, conversión a USD, umbrales 28 °C y 8 °C, respaldo guardado sin perder decimales |
| `test_dolar_service.py`, `test_clima_service.py` | Guardado/internet/respaldo según el día; a qué mascotas alertar (perros y gatos con calor, geriátricos con frío o lluvia, bordes exactos) |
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

La base de datos `database/clinica_vetcare.db` se crea sola la primera vez,
con los catálogos de especies y especialidades cargados. El proyecto se
entrega **sin** el archivo `.db`: al abrirlo por primera vez la base queda
vacía, y los datos de la demostración se cargan con la opción 9.

**Para probar rápido:** en el menú principal elija **9. Cargar datos de
demostración** (2 propietarios, 2 veterinarios, 4 mascotas, 3 medicamentos y
3 consultas en distintos estados).

**Para empezar de cero:** cierre el programa y borre
`database/clinica_vetcare.db`; al abrirlo de nuevo se crea vacía.

### Menús

| Menú | Opciones |
|---|---|
| **Principal** (dashboard: sucursal, clima en vivo con alerta general, dólar y próximo feriado en el encabezado; se consultan una vez al iniciar) | 1 Gestión farmacéutica · 2 Propietarios y fichas clínicas · 3 Agenda en feriados: consultas por confirmar (API 3) · 4 Auditoría y estado de conectividad (revisa en el momento la BD y las 3 APIs, con su tiempo de respuesta; actualiza el encabezado) · 5 Veterinarios · 6 Mascotas · 7 Consultas y recetas · 8 Ver dólar del día (mindicador.cl; sin internet muestra el último guardado; actualiza el encabezado) · 9 Cargar datos de demostración · 0 Salir. Las opciones 1 a 4 tienen los números del enunciado v3 |
| **1. Farmacia** | 1 Listar inventario · 2 Registrar medicamento · 3 Actualizar precio · 4 Reponer stock · 5 Eliminar (solo si no está en recetas) · 6 Corregir nombre (solo si no está en recetas) · 7 Ver detalle (precio en USD calculado en memoria con `calcular_arancel_usd`; no se guarda en la BD) |
| **2. Propietarios** | 1 Listar · 2 Registrar (la comuna se revisa apenas se escribe, con sugerencias) · 3 Ficha integral (RUT con puntos, teléfono +56, comuna, mascotas, total facturado y clima de su comuna con alertas para sus mascotas) · 4 Editar datos (RUT, nombre, teléfono, comuna, email) · 5 Eliminar (solo sin mascotas) |
| **5. Veterinarios** | 1 Listar · 2 Registrar (una o más especialidades) · 3 Asignar especie · 4 Agregar especialidad · 5 Quitar especialidad · 6 Editar datos · 7 Eliminar (solo sin consultas) |
| **6. Mascotas** | 1 Listar · 2 Registrar · 3 Ver ficha (historial) · 4 Editar (la especie solo sin consultas) · 5 Eliminar (solo sin consultas) · 6 Cambiar edad geriátrica de una especie |
| **7. Consultas** | 1 Listar · 2 Agendar (si la fecha es feriado, pregunta si se agenda igual) · 3 Ver detalle (incluye el total aproximado en dólares) · 4 Iniciar atención (diagnóstico) · 5 Receta (agregar o quitar medicamentos) · 6 Completar (cobrar) · 7 Cancelar |

En todos los menús, **0 = volver**. Al editar, **Enter vacío mantiene el
valor actual**. Las fechas se escriben `DD-MM-AAAA`.

**Flujo de una consulta:**

```
Agendar ──► Iniciar atención (diagnóstico) ──► Receta (medicamentos) ──► Completar
   │                       │                                    (descuenta stock y cobra)
   └───────────────────────┴──► Cancelar (no toca el stock)
```

### Ejecutar las pruebas

```bash
py -m unittest -v                              # todas (693, ~50 s)
py -m unittest tests.test_seguridad_sqli -v    # solo la auditoría SQLi
py -X utf8 -m unittest tests.test_mascota_dao -v   # un archivo (-X utf8: tildes en consola)
```

**Resultado obtenido (todas las pruebas):**

![Evidencia - Ejecución de todas las pruebas](tests/image/resultado_todos_los_tests.png)

---

## 9. Reglas de Negocio, Invariantes y Decisiones de Diseño

### Reglas de negocio

1. **Separación de código y datos (OWASP A03):** ningún dato del usuario se
   pega en un SQL; siempre `?`. Un test lee el código de los DAO y lo vigila.
2. **IDs automáticos:** los asigna la base de datos (`AUTOINCREMENT`); el
   usuario nunca los escribe y un ID borrado no se reutiliza.
3. **RUT chileno** con dígito verificador (módulo 11), guardado siempre como
   `12345678-5` (acepta puntos, sin guion o K minúscula; rechaza espacios).
   Único por rol: no hay dos propietarios ni dos veterinarios con el mismo RUT.
4. **Teléfono:** exactamente 9 dígitos.
   **Comuna** del propietario obligatoria (con ella se consulta su clima):
   una de las 346 comunas de Chile, guardada con su nombre oficial
   ("los angeles" → "Los Ángeles"). **Email** opcional, formato
   `nombre@dominio.cl`, guardado en minúsculas.
5. **Mascotas:** el dueño y la especie deben existir; fecha de nacimiento no
   futura; un dueño no puede tener dos mascotas con el mismo nombre y la
   misma especie. El nombre se guarda de una sola forma (`"ÑOÑO"` → `"Ñoño"`).
6. **Regla de exóticos:** una especie exótica solo se asigna a un veterinario
   que tenga alguna especialidad habilitada para exóticos; no se le puede
   quitar esa especialidad mientras atienda exóticos, ni su única especialidad.
7. **Agendar:** fecha de hoy o futura, y el veterinario debe atender la
   especie de la mascota. Si la fecha es **feriado** (irrenunciable o no),
   solo se agenda con confirmación explícita (hay quien atienda); si no se
   puede saber porque la API no responde, se agenda igual avisando.
8. **Estados de la consulta:** el diagnóstico se registra una sola vez y pasa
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
16. **Alertas climáticas:** más de 28 °C → alerta de golpe de calor para los
    perros y gatos del propietario (posibles braquicéfalos); menos de 8 °C o
    lluvia → alerta para sus pacientes geriátricos de cualquier especie. Se
    usa la temperatura real, no la sensación térmica.
17. **Consultas en feriados:** la opción 3 lista solo las consultas
    AGENDADAS de hoy en adelante que caen en feriado (las canceladas, en
    atención o completadas no hay que confirmarlas). Una consulta que no se
    puede revisar (sin internet o año que la API aún no publica) se muestra
    aparte y no impide revisar las demás.
18. **Auditoría de conectividad:** cada revisión va siempre a internet (nunca
    responde con lo guardado) y revisa todas las piezas aunque alguna falle.

### Decisiones de diseño (y por qué)

- **Persona abstracta + herencia** (Propietario, Veterinario): sin código
  repetido y cada rol obligado a implementar `obtener_rol()`.
- **Validaciones centralizadas** en `models/validaciones.py`; las reglas que
  cruzan objetos, en el servicio; `utils/` solo convierte lo escrito. Cada
  pregunta se responde en un solo lugar.
- **Consulta como raíz del agregado** y **un DAO por agregado**
  (`ConsultaDAO` guarda la consulta, su detalle y su receta en una
  transacción): con tres DAO separados, cada uno sería una transacción
  aparte y una consulta podría quedar COMPLETADA sin sus precios.
- **Máquina de estados como tabla** de transiciones permitidas.
- **Igualdad por ID** en una clase base `Entidad`: con la BD cada lectura es
  un objeto nuevo (una "fotocopia"); se compara con `==`, nunca con `is`.
- **El servicio no guarda nada en memoria:** la BD es la única fuente de
  verdad; dos ventanas abiertas ven los cambios de la otra en la siguiente
  operación.
- **Defensa en profundidad:** cada regla importante se revisa en el modelo o
  el servicio **y** en la BD (`CHECK`, `UNIQUE`, `FOREIGN KEY`, condiciones
  en el `WHERE`), por si otra ventana cambió algo justo antes.
- **Tests con los DAO reales y una BD temporal** (no con DAO falsos): si un
  DAO falso se portara distinto al real, el test pasaría y el programa
  fallaría.
- **Datos de demostración por el servicio**, no con SQL directo: pasan por
  las mismas validaciones que un usuario.
- **Carpeta `clientes/` aparte de `services/`**: "hablar con internet"
  (URL, JSON, reintentos) y "decidir qué hacer" (respaldo, a quién alertar)
  son responsabilidades distintas. Si mañana cambia la API del clima, solo
  cambia `WeatherApiCliente`; las reglas y las pantallas quedan iguales.
- **Servicios aparte para el dólar y el clima** (no dentro de
  `ClinicaService`): responsabilidad única; además `ClinicaService` no tiene
  que saber que existe internet.
- **`Divisa` y `Clima` como objetos de valor inmutables** (sin ID ni
  setters): se validan una sola vez al crearse y nadie los altera después.
- **`Decimal` en vez de `float`** para el dólar, los montos en USD y las
  temperaturas: `float` no representa exacto `0.1`, y un umbral de 28 °C debe
  compararse sin errores de redondeo.
- **El dólar se guarda (respaldo); el clima no**: un dólar de ayer sigue
  siendo útil con su fecha a la vista, pero un clima viejo daría alertas
  equivocadas.
- **Alerta de calor para perros y gatos**, no solo perros: hay razas de gato
  braquicéfalas (persa, himalayo). Como aún no se guarda la raza, la alerta
  nombra a las mascotas como **posibles** braquicéfalas ("si Firulais o Luna
  son de raza braquicéfala...") en vez de afirmarlo.
- **Comunas como catálogo en el código**, no como tabla: son datos fijos que
  casi nunca cambian, y también los necesitan la configuración y el clima,
  que no usan la base de datos. Se aceptan las 346
  y no solo las cercanas a la clínica: los clientes pueden venir de otras
  comunas, y la sucursal se puede cambiar en el `.env` sin tocar el código.
- **API 3 = feriados** (del catálogo oficial), elegida tras probar también
  Farmacias de Turno MINSAL (datos sucios: farmacias con fechas de meses
  atrás y nombres dañados como `�U�OA`), TheDogAPI (exige clave y no dice
  qué razas son braquicéfalas) y QR Server (devuelve una imagen, no JSON).
  Los feriados se integran con una regla real de la clínica (agendar).
- **Feriado: preguntar, no bloquear**, ni siquiera en los irrenunciables: si
  hay un veterinario disponible, una urgencia debe poder agendarse.
- **La regla del feriado en el servicio** (`confirmar_feriado`), aunque la
  pregunta la hace la pantalla: la regla no depende de que cada pantalla se
  acuerde de preguntar.
- **`FeriadoService` inyectado en `ClinicaService`** (igual que los DAO): en
  los tests se reemplaza por uno simulado, sin internet, con los feriados que
  cada prueba necesita.
- **Feriados en memoria, sin tabla:** cambian muy poco y se piden una vez por
  año y sesión; guardarlos agregaría una tabla y un DAO sin una ganancia clara.
- **El año de los feriados no va en el `.env`:** sale de la fecha (hoy, o la
  fecha de la consulta). En el `.env` habría que cambiarlo a mano cada 1 de
  enero.
- **Opción 3 = consultas por confirmar** y no un calendario: un calendario
  solo informa; la lista sirve para una tarea concreta de recepción.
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

## 10. Mejoras Futuras

- **Usuarios, roles y permisos** (recepción, veterinario, farmacia,
  administrador) con contraseñas guardadas con *hash* y permisos revisados en
  el servicio, aplicando mínimo privilegio. En una versión web, además,
  protección contra **IDOR** (que un usuario cambie un ID en la URL y vea
  datos ajenos). Junto con los usuarios, un **registro de operaciones**
  (`logging`, hallazgo #2 de la auditoría): quién cambió qué y cuándo, solo
  con IDs, sin datos personales ni la clave.
- **Cifrar los datos personales en disco** (hallazgo #5): cifrado del disco
  del equipo o una base de datos cifrada (SQLCipher).
- **Horario de consultas:** bloques de 30 minutos en el horario de la
  clínica, sin que un veterinario o una mascota tengan dos consultas en el
  mismo bloque.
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
- **Raza de la mascota:** con la raza guardada, la alerta de calor nombraría
  solo a las mascotas realmente braquicéfalas.
- **Recargo de urgencia en domingos y feriados:** cobrar un porcentaje extra
  sobre el valor de la atención, calculado al agendar y guardado en la
  consulta (como el precio congelado de los medicamentos).
- **Reagendar una consulta** directamente desde la lista de consultas en
  feriados (hoy se cancela y se agenda de nuevo).

---

## 11. Soporte de Inteligencia Artificial

Se usó un asistente de IA (Claude Code) como apoyo en dos tareas:

- **Estructurar el proyecto:** ordenar las capas, las clases y los archivos
  según Clean Architecture y el patrón DAO.
- **Encontrar y corregir errores:** cada corrección se comprobó con tests
  automáticos (`unittest`), con pruebas de mutación (romper el código a
  propósito y ver que un test falle) y con sesiones de prueba del programa.

La auditoría de seguridad de la carpeta `audit/` se hizo con dos prompts de
la clase:

- **Prompt especializado para SAST avanzado** (Semana 13): auditoría del
  consumo de las APIs (timeouts, fuga de credenciales y errores
  transitorios).
- **Prompt de auditoría estática de código (SAST) con formato estricto:**
  auditoría de todo el código contra el OWASP Top 10 y CWE.

Cada hallazgo se verificó a mano antes de aceptarlo o corregirlo (Anexo D de
[`audit/informe_auditoria_ia.md`](audit/informe_auditoria_ia.md)).
