# INFORME DE AUDITORÍA ESTÁTICA DE CIBERSEGURIDAD (SAST)
**Proyecto:** Sistema CLI de Clínica Veterinaria "VetCare System v3.0"  
**Objetivo de Evaluación:** todo el código fuente del proyecto: `main.py`, `config/`, `clientes/`, `dao/`, `database/`, `exceptions/`, `models/`, `screens/`, `services/` y `utils/` (fuera de alcance: `venv/`, `.vscode/`, `audit/` y `tests/`; los tests se usan como evidencia)  
**Rol:** Auditor Senior de Ciberseguridad y Especialista en Arquitectura de Software Python  
**Estándares de Referencia:** OWASP Top 10:2021 | MITRE CWE (Common Weakness Enumeration)  
**Herramienta de IA:** Claude Code (modelo Claude Opus 5.5, Anthropic), ejecutado sobre la carpeta del proyecto, con los prompts del Anexo A  
**Fecha:** 2026-12-07 (actualizado el 2026-12-08 con el prompt de la Semana 13 y re-auditado el 2026-12-09 después de las últimas correcciones, Anexo E)  
**Verificación humana:** usuario (Anexo D)  
**Uso de la IA:** el usuario escribió el código base (`models/`, `dao/`, `exceptions/`) y tomó las decisiones de diseño; la IA actuó como **revisor**: auditó el código, propuso hallazgos y correcciones, y el usuario comprobó cada uno antes de aceptarlo o corregirlo (detalle en la sección 10 del README)  

---

## 1. TABLA RESUMEN DE VULNERABILIDADES

| ID | Línea o Función Afectada | Categoría de Seguridad (OWASP / CWE) | Nivel de Severidad | Justificación Técnica del Riesgo |
| :---: | :--- | :--- | :---: | :--- |
| **#1** | **Línea 111**<br>`main.py` → `main()`<br>**Línea 109**<br>`screens/menu_principal_screen.py` → `iniciar_menu_principal()` | **OWASP A01:2021** – Broken Access Control<br>**OWASP A07:2021** – Identification and Authentication Failures<br>**CWE-306**: Missing Authentication for Critical Function<br>**CWE-862**: Missing Authorization | **MEDIA** | El programa no pide identificarse. Cualquier persona frente al equipo puede eliminar propietarios, cambiar precios o cancelar consultas. No hay roles (recepción, veterinario, farmacia). Requiere acceso físico al equipo, por eso no es ALTA. |
| **#2** | `services/` (todas las operaciones que cambian datos) | **OWASP A09:2021** – Security Logging and Monitoring Failures<br>**CWE-778**: Insufficient Logging | **MEDIA** | No queda registro de qué se cambió ni cuándo (precio actualizado, mascota eliminada, consulta cancelada). Los errores solo se muestran en pantalla y se pierden al cerrarla. Ante un incidente no hay cómo reconstruir lo ocurrido. |
| **#3** | **Líneas 71 y 118**<br>`clientes/cliente_http.py` → `obtener_json()` / `_leer_json()` | **OWASP A05:2021** – Security Misconfiguration<br>**CWE-770**: Allocation of Resources Without Limits or Throttling | **BAJA** | La respuesta de la API se descargaba y se leía completa, sin tope de tamaño. Una API comprometida o con fallas podría enviar una respuesta enorme y agotar la memoria. Las respuestas reales pesan entre 0,9 y 1,8 KB. |
| **#4** | **Líneas 71 y 109**<br>`clientes/cliente_http.py` → `obtener_json()` / `_revisar_redirecciones()` | **OWASP A02:2021** – Cryptographic Failures<br>**CWE-319**: Cleartext Transmission of Sensitive Information | **BAJA** | Solo se revisaba que la URL **inicial** fuera `https://`. `requests` sigue redirecciones por defecto (`allow_redirects=True`, comprobado en su código), así que una redirección a `http://` se seguía sin cifrado. Hoy ninguna API redirige. |
| **#5** | **Línea 24**<br>`dao/propietario_dao.py` (tabla `PROPIETARIO`) y tabla `VETERINARIO`, archivo `database/clinica_vetcare.db` | **OWASP A02:2021** – Cryptographic Failures<br>**CWE-312**: Cleartext Storage of Sensitive Information | **BAJA** | RUT, nombre, teléfono y correo se guardan sin cifrar (datos personales, Ley 19.628). Mitigado en parte: el archivo es local, Git lo excluye y el que se entrega aparte solo tiene datos de demostración ficticios. Quien copie el archivo puede leerlo con cualquier visor de SQLite. |
| **#6** | **Líneas 5 y 6**<br>`requirements.txt` | **OWASP A06:2021** – Vulnerable and Outdated Components<br>**CWE-1104**: Use of Unmaintained Third Party Components | **BAJA** | Las versiones están fijadas (`requests==2.34.2`, `urllib3==2.8.0`...), lo que es correcto. Faltaba un escaneo automático de vulnerabilidades conocidas (CVE) de esas versiones. |
| **#7** | **Línea 118**<br>`clientes/cliente_http.py` → `_leer_json()` | **OWASP A05:2021** – Security Misconfiguration<br>**CWE-400**: Uncontrolled Resource Consumption | **BAJA** | El `timeout` de `requests` limita cada lectura, no la respuesta completa. Un servidor que envía la respuesta muy lenta, sin pasar nunca el timeout entre un pedazo y el siguiente, deja al programa esperando. Si envía un byte justo antes de que se cumplan los 3 s, la espera **no tiene un límite práctico** y el menú queda congelado. El tope de 1 MB (#3) no ayuda, porque mide tamaño y no tiempo. |

**No se encontraron vulnerabilidades CRÍTICAS ni ALTAS** (tampoco en la re-auditoría del 09-12). Las categorías A03 (Inyección), A08 (Integridad de datos) y A10 (SSRF) se revisaron y están controladas (Anexo C). El estado de cada hallazgo (corregido, resuelto o aceptado) se indica en la sección 2.

---

## 2. ANÁLISIS TÉCNICO DETALLADO DE HALLAZGOS

### Hallazgo 1: Sin autenticación ni control de acceso (CWE-306 / CWE-862)
- **Mecanismo:** `main()` arma los servicios y abre el menú directamente. Todas las opciones quedan disponibles para quien use la consola.
- **Impacto:** un usuario sin autorización puede borrar datos o alterar precios, y no se sabe quién fue (se agrava por el hallazgo 2).
- **Remediación:** tabla `USUARIO` con contraseña guardada como hash (`hashlib.scrypt` con sal), login al iniciar y permisos por rol revisados en el **servicio** (no en la pantalla). El menú solo mostraría lo que el rol puede hacer.
- **Estado: Aceptado (mejora futura).** Es un sistema de consola para un solo puesto, y el enunciado no pide usuarios. Está registrado como mejora futura en el README (decisión 9). También se descartó a propósito un "superadmin oculto", porque sería una credencial en el código (CWE-798).

### Hallazgo 2: Sin registro de auditoría de operaciones (CWE-778)
- **Mecanismo:** el servicio guarda los cambios con los DAO, pero no deja constancia de la operación. Las pantallas muestran `[!] REGLA DE NEGOCIO: ...` y nada más.
- **Impacto:** no hay trazabilidad (A09). Un precio cambiado por error o un propietario eliminado no se pueden rastrear.
- **Remediación:** usar el módulo `logging` de Python con un archivo `logs/vetcare.log` (excluido de Git) y registrar **eventos**: operación, ID afectado, **usuario**, fecha y hora. **No** se deben registrar datos personales ni la clave de la API (CWE-532). Ver la propuesta en la sección 3.2.
- **Estado: Aceptado (decisión del equipo).** Un registro de auditoría sirve para responder **quién** hizo cada cambio, y hoy el sistema no tiene usuarios (hallazgo 1). Se implementará junto con los permisos por rol; registrar solo la fecha y la hora dejaría la tarea a medias.

### Hallazgo 3: Respuesta HTTP sin límite de tamaño (CWE-770)
- **Mecanismo:** `self.__sesion.get(...)` sin `stream=True` descargaba todo el cuerpo, y `respuesta.json()` lo convertía entero en memoria.
- **Impacto:** depende de un tercero: el proveedor tendría que fallar o ser comprometido. El efecto sería que el programa se cuelgue o se cierre (denegación de servicio local).
- **Remediación:** se rechazan las respuestas de más de 1 MB (`ClienteHTTP.TAMANO_MAXIMO_RESPUESTA`), unas 500 veces lo que hoy responden las APIs. Como `iter_content` descomprime, el tope también protege contra una respuesta comprimida que se infla al abrirla.
- **Estado: Corregido** (sección 3.1), vigilado por los tests `test_h03_...` de `tests/test_cliente_http.py`.

### Hallazgo 4: Redirección a HTTP no controlada (CWE-319)
- **Mecanismo:** la regla "solo https" estaba en `obtener_json()`, pero se aplicaba a la URL que escribe el código, no a la URL final después de las redirecciones.
- **Impacto:** si un proveedor redirigiera a `http://`, la consulta viajaría sin cifrar. En WeatherAPI eso incluye la clave, que va como parámetro de la URL.
- **Remediación:** `ClienteHTTP._revisar_url_final()` exige que `respuesta.url`, la dirección final después de redirigir, también empiece con `https://`. Si no, se rechaza sin leer el cuerpo. **Reforzado el 2026-12-23** (`_revisar_redirecciones()`): cada paso de la redirección debe ser https y estar en la lista blanca `SITIOS_PERMITIDOS` (las 3 APIs); otro sitio https ya no se acepta.
- **Estado: Corregido** (sección 3.1), vigilado por los tests `test_h04_...` de `tests/test_cliente_http.py`.

### Hallazgo 5: Datos personales sin cifrar en la base de datos (CWE-312)
- **Mecanismo:** SQLite guarda el archivo tal cual en el disco.
- **Impacto:** si se pierde o se copia el equipo o el archivo, se exponen los datos de los tutores.
- **Mitigación actual:** `.gitignore` excluye `database/*.db`, así que nunca se sube al repositorio. El `.db` que pide la pauta para la defensa se entrega aparte, generado con la opción 9 y solo con datos **ficticios** de demostración. El programa no muestra el contenido sin pasar por las pantallas.
- **Remediación:** cifrado del disco del equipo (BitLocker) o una base de datos cifrada (SQLCipher). Cifrar campo por campo con Python complicaría las búsquedas por RUT sin una ganancia proporcional.
- **Estado: Aceptado (mejora futura).**

### Hallazgo 6: Sin escaneo de dependencias (CWE-1104)
- **Mecanismo:** `requirements.txt` fija las versiones exactas, pero nadie había revisado si esas versiones tienen vulnerabilidades publicadas.
- **Remediación:** se ejecutó `pip-audit -r requirements.txt` (pip-audit 2.10.1, 2026-12-07), con resultado **"No known vulnerabilities found"**. pip-audit se instaló solo en el `venv` como herramienta de revisión y **no** se agregó a `requirements.txt`, porque el programa no lo necesita para funcionar. Se debe repetir antes de cada entrega.
- **Estado: Resuelto** (sin vulnerabilidades).

### Hallazgo 7: Sin plazo total para recibir la respuesta (CWE-400)
- **Mecanismo:** `timeout=3` en `requests` vale para conectarse y para **cada** lectura del socket. `_leer_json()` lee por partes con `iter_content()`, y cada parte reinicia la cuenta.
- **Evidencia:** servidor local que envía 8 pedazos, uno cada 0,5 s, frente a `requests.get(..., timeout=1, stream=True)`. La lectura duró **4,0 s** (4 veces el timeout) y terminó sin error.
- **Impacto:** el programa es de consola y de un solo hilo. Mientras espera, el menú no responde y la única salida es Ctrl+C. Requiere un proveedor comprometido o con fallas, por eso es BAJA.
- **Remediación:** agregar un **plazo total** para la lectura, medido con `time.monotonic()`, un reloj que no retrocede si se cambia la hora del equipo. Si se pasa el plazo, se corta con `ErrorDeRed`. Queda como **segunda capa**, porque el `timeout` por lectura se mantiene (sección 3.1).
- **Estado: Corregido**, vigilado por los tests `test_h07_...` de `tests/test_cliente_http.py`. El reloj se inyecta (`reloj=time.monotonic`), igual que la pausa, para que los tests simulen una respuesta lenta sin esperar segundos reales.

---

## 3. CÓDIGO DE REFACTORIZACIÓN COMPLETO

A continuación se presenta el módulo `clientes/cliente_http.py` **completo**, tal como quedó en el proyecto después de corregir los hallazgos 3, 4 y 7. Es la única pieza del sistema que sale a internet. Aplica **Programación Orientada a Objetos (POO)**, **`timeout` obligatorio**, **reintentos solo ante fallas pasajeras**, **control específico de excepciones** (`Timeout`, `ConnectionError`, `RequestException`, `ValueError`) con la causa original guardada (`raise ... from error`), **solo https** (también después de redirigir), **tope de tamaño** y **plazo total** para recibir la respuesta. La clave de la API se carga con **`python-dotenv`** en `config/configuracion.py` (*fail-fast*: sin `.env` válido el programa no abre), y las **consultas parametrizadas** están en `dao/` (Anexo C).

### 3.1 Módulo corregido (aplicado y vigilado por `TestHallazgosAuditoria` en `tests/test_cliente_http.py`)

```python
"""
ClienteHTTP: la ÚNICA pieza que hace peticiones a internet (genérica: no sabe
del dólar). Resiliencia de red: timeout, reintentos con pausa creciente solo
ante fallas PASAJERAS, y sin insistir ante fallas permanentes (404, 401...).
No imprime: avisa con ServicioExternoError o una de sus hijas (ErrorDeRed,
ErrorHTTP, DatosExternosInvalidosError). El error NO guarda el de requests, que
trae la URL con la clave (?key=...): se lanza FUERA del except, porque
adentro Python lo dejaría en __context__ aunque se use "from None" (CWE-209).
"""

import json
import time
from collections.abc import Callable, Mapping
from decimal import Decimal
from types import TracebackType
from typing import Any, NoReturn, Self
from urllib.parse import urlsplit

import requests

from exceptions import (
    DatosExternosInvalidosError,
    ErrorDeRed,
    ErrorHTTP,
    ServicioExternoError,
)
from utils.validaciones import validar_entero_positivo


class ClienteHTTP:
    """Hace GET a una API con timeout y reintentos. Se usa con 'with', que
    cierra la sesión al salir: with ClienteHTTP() as cliente: ..."""

    # Lista blanca: los ÚNICOS sitios a los que sale el programa, también
    # después de redirigir. Una API nueva se agrega aquí
    SITIOS_PERMITIDOS = frozenset(
        {"mindicador.cl", "api.weatherapi.com", "api.boostr.cl"}
    )
    # 429 = "demasiadas peticiones" y 5xx = falla del servidor: suelen
    # arreglarse solos. Otros (400, 401, 404...) son permanentes
    _CODIGOS_PASAJEROS = frozenset({429, 500, 502, 503, 504})
    # Tope del cuerpo de la respuesta: las APIs reales responden ~2 KB
    # (auditoría #3: sin tope, una respuesta enorme agota la memoria)
    TAMANO_MAXIMO_RESPUESTA = 1_000_000  # 1 MB
    # Plazo para recibir el cuerpo COMPLETO: el timeout de requests vale
    # por cada lectura, no por toda la respuesta (auditoría #7). Se calcula
    # como timeout x 3: así nunca queda más corto que una sola espera
    FACTOR_PLAZO_TOTAL = 3

    def __init__(
        self,
        timeout_segundos: int = 5,
        max_intentos: int = 3,
        pausa_segundos: int = 1,
        sesion: requests.Session | None = None,
        esperar: Callable[[float], None] = time.sleep,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        """Guarda cuánto esperar, cuántas veces intentar y cuánto pausar."""
        self.__timeout = validar_entero_positivo(
            timeout_segundos, "timeout en segundos"
        )
        self.__plazo_total = self.__timeout * self.FACTOR_PLAZO_TOTAL
        self.__max_intentos = validar_entero_positivo(
            max_intentos, "máximo de intentos"
        )
        self.__pausa = validar_entero_positivo(pausa_segundos, "pausa en segundos")
        # Inyectados: los tests pasan una sesión simulada, un "esperar" que
        # no espera y un reloj fijo (sin internet ni segundos reales).
        # monotonic: no retrocede si se cambia la hora del equipo
        self.__sesion = sesion if sesion is not None else requests.Session()
        self.__esperar = esperar
        self.__reloj = reloj

    def __enter__(self) -> Self:
        """Al entrar al 'with': entrega el mismo cliente."""
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        error: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        """Al salir del 'with', también con un error o Ctrl+C: cierra la
        sesión. Devuelve None: el error sigue su camino, no se oculta."""
        self.cerrar()

    def cerrar(self) -> None:
        """Cierra la sesión y las conexiones que dejó abiertas."""
        self.__sesion.close()

    def obtener_json(
        self, url: str, parametros: Mapping[str, str] | None = None
    ) -> Any:
        """GET a 'url' y devuelve el JSON como dict/list.

        'parametros' los codifica requests (sanitización de URL):
        {"q": "San Pedro & Ñuñoa"} -> ?q=San+Pedro+%26+%C3%91u%C3%B1oa
        """
        # Solo https: con http los datos viajan sin cifrar (CWE-319).
        # ValueError: es un error de programación (la URL la escribe el código)
        if not url.startswith("https://"):
            raise ValueError("ClienteHTTP solo acepta direcciones https://")
        if not self._es_sitio_permitido(url):
            raise ValueError("ClienteHTTP: ese sitio no está en SITIOS_PERMITIDOS")

        veces = f"Se intentó {self.__max_intentos} veces."
        # La ÚLTIMA falla: se crea aquí o en el ciclo, pero se lanza al final
        falla: ServicioExternoError = ErrorDeRed("No se hizo ningún intento.")
        for intento in range(1, self.__max_intentos + 1):
            if intento > 1:
                # Pausa creciente: 1 s, 2 s, 4 s...
                self.__esperar(self.__pausa * 2 ** (intento - 2))
            respuesta = None
            try:
                # stream=True: el cuerpo se lee después, por partes y con tope
                respuesta = self.__sesion.get(
                    url, params=parametros, timeout=self.__timeout, stream=True
                )
            # Timeout PRIMERO: ConnectTimeout es Timeout y ConnectionError a la
            # vez (probado), y el mensaje correcto es "no respondió a tiempo"
            except requests.Timeout:
                falla = ErrorDeRed(
                    f"El servicio externo no respondió a tiempo. {veces}"
                )
                continue
            except requests.ConnectionError:
                falla = ErrorDeRed(f"No hay conexión con el servicio externo. {veces}")
                continue
            except requests.RequestException:
                pass  # el error se lanza abajo, ya fuera del except
            if respuesta is None:
                # URL mal formada, demasiadas redirecciones...: no se reintenta
                raise ServicioExternoError("No se pudo consultar el servicio externo.")

            try:
                codigo = respuesta.status_code
                if 200 <= codigo < 300:
                    self._revisar_redirecciones(respuesta)
                    return self._leer_json(respuesta)
                if codigo not in self._CODIGOS_PASAJEROS:
                    raise ErrorHTTP(
                        f"El servicio externo rechazó la consulta (código {codigo}).",
                        codigo,
                    )
                falla = ErrorHTTP(
                    f"El servicio externo tiene problemas (código {codigo}). {veces}",
                    codigo,
                )
            finally:
                # Con stream=True la conexión queda abierta hasta cerrarla
                respuesta.close()

        raise falla  # se agotaron los intentos

    @classmethod
    def _es_sitio_permitido(cls, url: str) -> bool:
        """El nombre EXACTO del sitio está en la lista. Con startswith pasarían
        "https://mindicador.cl.malo.com" y "https://mindicador.cl@malo.com"."""
        return urlsplit(url).hostname in cls.SITIOS_PERMITIDOS

    @classmethod
    def _revisar_redirecciones(cls, respuesta: requests.Response) -> None:
        """requests sigue las redirecciones solo: cada paso (history) y la
        dirección FINAL deben ser https (auditoría #4) y de la lista blanca."""
        for paso in (*respuesta.history, respuesta):
            if not paso.url.startswith("https://"):
                raise ServicioExternoError(
                    "El servicio externo redirigió a una dirección no segura."
                )
            if not cls._es_sitio_permitido(paso.url):
                raise ServicioExternoError(
                    "El servicio externo redirigió a un sitio no permitido."
                )

    @staticmethod
    def _rechazar_constante(texto: str) -> NoReturn:
        """NaN, Infinity y -Infinity no son JSON válido, pero Python los acepta."""
        raise ValueError(f"{texto} no es un número JSON válido")

    def _leer_json(self, respuesta: requests.Response) -> Any:
        """Texto JSON -> dict/list, con decimales EXACTOS (Decimal, no float).
        Se lee por partes y se corta al pasar el tope de tamaño (auditoría
        #3) o el plazo total (auditoría #7)."""
        contenido = bytearray()
        inicio = self.__reloj()
        se_corto = False
        try:
            # iter_content ya descomprime: el tope vale también para gzip
            for parte in respuesta.iter_content(chunk_size=8192):
                contenido.extend(parte)
                if len(contenido) > self.TAMANO_MAXIMO_RESPUESTA:
                    raise DatosExternosInvalidosError(
                        "El servicio externo respondió con datos demasiado grandes."
                    )
                # Un servidor que envía de a poco nunca pasa el timeout
                # de cada lectura: este plazo pone el límite total
                if self.__reloj() - inicio > self.__plazo_total:
                    raise ErrorDeRed(
                        "El servicio externo tardó demasiado en enviar los datos."
                    )
        except requests.RequestException:
            se_corto = True
        if se_corto:
            raise ErrorDeRed(
                "Se cortó la conexión al recibir los datos del servicio externo."
            )
        try:
            return json.loads(
                contenido,
                parse_float=Decimal,
                parse_constant=self._rechazar_constante,
            )
        # Aquí sí "from error": este error trae el texto recibido, no la URL
        except ValueError as error:  # JSONDecodeError y UnicodeDecodeError lo son
            raise DatosExternosInvalidosError(
                "El servicio externo respondió con datos que no se pueden leer."
            ) from error
```

> Hay 3 capas contra una respuesta que no termina nunca o que es enorme: el `timeout` de cada lectura (3 s), el tope de tamaño (1 MB) y el plazo total (9 s: el timeout × 3). El plazo se revisa entre una parte y la siguiente, así que la espera máxima es el plazo más un timeout (unos 12 s). El timeout se puede ajustar en el `.env` y el plazo lo sigue. Las APIs reales responden en menos de 1 s.

### 3.2 Propuesta para el hallazgo 2 (registro de eventos sin datos sensibles), para la versión con usuarios

```python
# utils/registro.py (propuesta)
import logging
from logging.handlers import RotatingFileHandler

def configurar_registro(ruta_log: Path) -> None:
    """Archivo de eventos que rota a los 1 MB (guarda 3 copias)."""
    manejador = RotatingFileHandler(ruta_log, maxBytes=1_000_000, backupCount=3,
                                    encoding="utf-8")
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger("vetcare").addHandler(manejador)
    logging.getLogger("vetcare").setLevel(logging.INFO)

# En cada servicio, después de guardar (solo IDs: sin RUT, nombres ni la clave)
registro = logging.getLogger("vetcare.servicio")
registro.info("Precio actualizado: medicamento %s", id_medicamento)
registro.info("Propietario eliminado: id %s", id_propietario)
```

---

## 4. MATRIZ DE COMPARACIÓN ANTES VS. DESPUÉS

| Característica / Patrón | Código Original (antes de la auditoría) | Código Refactorizado o Propuesto |
| :--- | :--- | :--- |
| **Acceso al sistema (#1)** | Cualquiera frente a la consola | Login con hash y permisos por rol (mejora futura) |
| **Trazabilidad (#2)** | Sin registro de operaciones | `logs/vetcare.log` con eventos: usuario e IDs, sin datos personales (mejora futura, junto con #1) |
| **Tamaño de respuesta HTTP (#3)** | Se leía completa, sin tope | **Aplicado:** lectura por partes con tope de 1 MB, conexión cerrada siempre |
| **Cifrado de extremo a extremo (#4)** | https solo en la URL inicial | **Aplicado:** https también en la URL final, después de redirigir |
| **Datos personales en disco (#5)** | SQLite sin cifrar, fuera de Git (el entregado, solo con datos ficticios) | Cifrado del disco o SQLCipher (mejora futura) |
| **Dependencias (#6)** | Versiones fijadas, sin escaneo | **Aplicado:** `pip-audit` sin vulnerabilidades (07-12-2026); repetir antes de cada entrega |
| **Tiempo total de una respuesta (#7)** | Timeout por lectura, sin límite total | **Aplicado:** plazo total (timeout × 3, 9 s por defecto) medido con `time.monotonic()` |

---

## 5. CONCLUSIÓN Y DICTAMEN TÉCNICO

El código de VetCare **no presenta vulnerabilidades CRÍTICAS ni ALTAS**. Las 3 categorías más comunes en este tipo de sistema están controladas y vigiladas por tests automáticos:
- inyección SQL (A03);
- credenciales en el código (A07);
- peticiones sin timeout (A05).

Lo mismo ocurre con la deserialización segura (A08) y con las URLs fijas (A10).

Los hallazgos son 7:
- **2 de severidad MEDIA.** #1 (sin autenticación) y #2 (sin registro de operaciones) se aceptan por el alcance de un sistema de consola de un solo puesto. Se resolverán juntos, porque el registro necesita saber **quién** hizo cada cambio.
- **5 BAJA.**
  - #3 y #4 eran de resiliencia frente a un proveedor externo comprometido y **ya están corregidos** en `ClienteHTTP`, con tests.
  - #5, el cifrado de los datos en disco, queda como mejora futura.
  - #6 ya está resuelto: `pip-audit` no encontró vulnerabilidades en las dependencias.
  - #7, el plazo total de lectura, salió del prompt de la Semana 13 y **ya está corregido**, con tests.

**Dictamen:** apto para su uso en el contexto evaluado (un solo puesto, consola). #3, #4 y #7 ya están corregidos y #6 está resuelto. #1, #2 y #5 son requisitos para una versión multiusuario o web. La re-auditoría del 09-12 (Anexo E) confirmó que las últimas correcciones no abrieron vulnerabilidades nuevas en el código.

---

## ANEXO A. BITÁCORA DE LA AUDITORÍA

### A.1 Prompts entregados a la IA

**Prompt 1: consumo web.** Es el prompt especializado para SAST avanzado del Taller de IA y Prompt Engineering (Semana 13), copiado tal cual:

> Actúa como un Auditor de Seguridad Senior especializado en estándares OWASP
> Top 10 y CWE. Audita la siguiente función de consumo web en Python:
> [insertar código]. Identifica si existen: 1) Riesgos de denegación de
> servicio por falta de timeouts, 2) Exposición o fuga de credenciales,
> 3) Manejo inadecuado de errores transitorios. Por cada hallazgo, clasifica la
> severidad (Crítica, Alta, Media, Baja), cita el identificador CWE
> correspondiente y proporciona el fragmento refactorizado que cumpla con los
> principios de defensa en profundidad.

En `[insertar código]` se entregó, uno por uno, cada módulo que consume la web:
- `clientes/cliente_http.py`: la única pieza que hace peticiones.
- `clientes/mindicador_cliente.py`, `clientes/weatherapi_cliente.py` y `clientes/feriados_cliente.py`: las 3 APIs.
- `config/configuracion.py`: la carga de la clave de WeatherAPI.
- `services/dolar_service.py`, `services/clima_service.py`, `services/feriado_service.py` y `services/auditoria_service.py`: qué hace el programa cuando una API falla.

La respuesta a los 3 puntos de este prompt está en el Anexo B.

**Prompt 2: todo el código.** Es el prompt de auditoría SAST de la clase, copiado tal cual. Se usó porque la pauta de la evaluación pide auditar **todo** el código contra el OWASP Top 10, no solo el consumo web:

> Actúa como un Auditor Senior de Ciberseguridad y Especialista en Arquitectura
> de Software Python. Realiza una auditoría estática de código (SAST) sobre el
> siguiente fragmento del software clínico "VetCare":
>
> [PEGAR AQUÍ EL CÓDIGO DE GestorVeterinariaInseguro]
>
> Tu reporte debe tener el siguiente formato estricto:
> 1. TABLA RESUMEN DE VULNERABILIDADES:
> - ID (#1, #2, etc.)
> - Línea o función afectada.
> - Categoría de Seguridad (OWASP Top 10 o estándar CWE).
> - Nivel de Severidad (CRÍTICA, ALTA, MEDIA o BAJA).
> - Justificación técnica del riesgo.
> 2. CÓDIGO DE REFACTORIZACIÓN COMPLETO:
> - Proporciona el código corregido aplicando las mejores prácticas de Python
> (POO, dotenv, timeout, consultas parametrizadas y control específico de
> excepciones).

En lugar del código de ejemplo de la clase (`GestorVeterinariaInseguro`) se entregó el código **real** del proyecto, dentro del alcance indicado al inicio. No se agregó ningún archivo vulnerable al proyecto: todo el código entregado es el que se usa.

### A.2 Pasos realizados (en orden)

| Paso | Qué se hizo | Cómo |
| :---: | :--- | :--- |
| 1 | Búsqueda de patrones peligrosos en todo el alcance | `eval(`, `exec(`, `pickle`, `os.system`, `shell=True`, `subprocess`, `verify=`, `allow_redirects`, SQL armado con f-string/`%`/`+`/`.format`, `print` de excepciones de terceros |
| 2 | Lectura de las piezas que tocan el exterior | `clientes/cliente_http.py` (internet), `database/conexion.py` y `dao/` (SQL), `config/configuracion.py` (secretos), `main.py` (manejo final de errores) |
| 3 | Pruebas de comportamiento de las librerías (no suposiciones) | Script que provoca un `ConnectionError` de `requests` con `params={"key": ...}`: **el mensaje del error incluye la URL con la clave**. Lectura de `requests.Session.get`: usa `allow_redirects=True` por defecto |
| 4 | Revisión de las respuestas reales de las APIs | `api.boostr.cl` y `api.weatherapi.com`: 200, **0 redirecciones**, 1.825 y 898 bytes. `mindicador.cl`: caído durante la revisión (timeout) |
| 5 | Revisión de lo que se sube a Git | `git check-ignore`: `.env` y `database/clinica_vetcare.db` están excluidos. El `.db` poblado que pide la pauta se entrega aparte |
| 6 | Contraste con la evidencia automatizada | 684 tests (`py -m unittest`), incluidos los de inyección SQL, de la clave y de los mensajes sin detalles técnicos |
| 7 | Prompt 1 sobre el consumo web (2026-12-08) | Servidor local "por goteo": envía la respuesta de a poco, medio segundo cada pedazo. Con `requests.get(..., timeout=1, stream=True)` la lectura duró **4,0 s y terminó sin error**. El `timeout` de requests vale para **cada lectura**, no para la petición completa (origen del hallazgo #7) |
| 8 | Re-auditoría con el prompt 2 (2026-12-09) | Sobre lo que cambió con las últimas correcciones: `dao/`, `services/`, `models/`, `utils/`, `screens/`, y `main.py`. Mismas búsquedas del paso 1, `git diff` contra la versión auditada, `pip-audit` de nuevo y 715 tests (720 hoy, tras las pruebas agregadas después). Resultado en el Anexo E |

### A.3 Escala de severidad

La de los dos prompts:
- **CRÍTICA:** explotable de forma directa y con daño grave.
- **ALTA:** explotable con poco esfuerzo.
- **MEDIA:** requiere acceso al equipo o una condición previa.
- **BAJA:** requiere que un proveedor externo falle o sea comprometido, o es una buena práctica pendiente sin vulnerabilidad demostrada.

---

## ANEXO B. RESPUESTA A LOS 3 PUNTOS DEL PROMPT 1 (SEMANA 13)

**1) Riesgos de denegación de servicio por falta de timeouts.**
- Toda petición lleva `timeout` (3 s en las 3 APIs), y lo vigila `test_envia_parametros_aparte_y_siempre_con_timeout`.
- Los reintentos tienen un máximo (2 intentos) y la pausa entre ellos está acotada, así que la espera no crece sin fin.
- Hallazgo **#7 (BAJA, CWE-400):** el timeout de requests limita cada lectura, no la petición completa. Se comprobó con un servidor de prueba: con `timeout=1`, la respuesta tardó 4 s sin error. Se relaciona con el #3 (corregido): el tope de 1 MB evita que la memoria se agote, pero no que una descarga lenta dure indefinidamente. **Ya corregido** con un plazo total de 10 s (sección 3.1).

**2) Exposición o fuga de credenciales.**
- **Sin hallazgo.** La clave de WeatherAPI está solo en `.env`: Git la excluye, no está en el código y no hay valores de respaldo (CWE-798).
- La clave no aparece en los mensajes de error ni al imprimir la configuración (CWE-532/209). Esto se comprobó porque el `ConnectionError` de requests **sí** incluye la URL con `?key=...`, y por eso `ClienteHTTP` nunca muestra ese mensaje. **Corrección posterior (2026-12-23):** el error original quedaba guardado en `__cause__`, con la clave dentro; la auditoría no lo detectó. Ahora el error propio se lanza fuera del `except` y no lo conserva.
- Riesgo residual, sin severidad: WeatherAPI recibe la clave como parámetro de la URL (`key=`), porque así lo define su documentación. Viaja cifrada, ya que se exige https también al final de las redirecciones (#4), y el programa no guarda registros donde pudiera quedar escrita.

**3) Manejo inadecuado de errores transitorios.**
- **Sin hallazgo.** Solo se reintentan las fallas pasajeras (timeout, sin conexión, 429 y 5xx), con una pausa que se duplica entre intentos. Las fallas permanentes (400, 401, 404) no se reintentan, para no insistir en vano.
- Si la API no responde, el programa no se cae. Muestra "no disponible", o el último dólar guardado marcado como respaldo (nunca como dato actual), y sigue funcionando.
- Observaciones aceptadas, sin severidad:
  - No se lee el encabezado `Retry-After` de un 429. Con 2 intentos y una pausa de 1 s, la petición se repite una sola vez, así que no se satura al proveedor.
  - Un corte de la conexión **a mitad** de la respuesta no se reintenta, porque se avisa de inmediato. La próxima consulta del usuario vuelve a intentarlo.

---

## ANEXO C. CONTROLES VERIFICADOS SIN HALLAZGO

Cada control se comprobó en el código y tiene al menos un test automatizado que lo vigila.

| OWASP / CWE | Control en VetCare | Evidencia |
| :--- | :--- | :--- |
| **A03** – CWE-89 Inyección SQL | Todo el SQL usa marcadores `?`. Las búsquedas `LIKE` usan `ESCAPE`. Un revisor con `ast` lee los 10 archivos de `dao/` y falla si algún SQL se arma pegando texto | `tests/test_seguridad_sqli.py`: `test_ningun_sql_se_arma_pegando_texto`, `test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa`. El payload `' OR '1'='1` devuelve 0 filas |
| **A03** – CWE-78 Inyección de comandos | `limpiar_pantalla()` llama a `subprocess.run(["cmd", "/c", "cls"])` con una **lista** y sin `shell=True` | `utils/utilidades.py` |
| **A03** – CWE-150 Secuencias de control en la terminal | `validar_texto()` rechaza caracteres invisibles y de control (`isprintable()`). Ejemplo: `"\x1b[2J"` borraba la consola | `test_invisibles_y_de_control_se_rechazan_en_todos_los_textos` |
| **A03** – Inyección en la URL | Los datos van en `params={}` (requests los codifica). El año va en la ruta solo como entero 2000–2100, validado antes de armar la URL. El código de divisa solo acepta `[a-z_]+` | `test_envia_parametros_aparte_y_siempre_con_timeout`, tests de `test_feriados_cliente.py` |
| **A07** – CWE-798 Credenciales en el código | No hay claves en el código ni valores de respaldo. `Configuracion.cargar()` aplica *fail-fast*: sin `.env` válido el programa no abre (ni siquiera la BD). La clave se valida con lista blanca `[A-Za-z0-9]{16,64}` | `test_sin_env_no_inicia_ni_abre_la_bd`, `test_sin_archivo_env`, `test_gitignore_excluye_el_env` |
| **A09** – CWE-532 / CWE-209 Clave o detalles técnicos en mensajes | `ClienteHTTP` **no** muestra el mensaje de `requests`, porque se comprobó que incluye la URL con `?key=...`. Lanza mensajes propios y **no** guarda el original (ni en `__cause__` ni en `__context__`). `Configuracion` usa `repr=False`. `main()` no muestra *tracebacks* | `test_la_clave_no_aparece_en_los_mensajes_de_error`, `test_la_clave_no_queda_guardada_en_el_error`, `test_la_clave_no_aparece_al_imprimir`, `test_error_inesperado_no_muestra_detalles_internos`, `test_error_de_bd_no_muestra_detalles_tecnicos` |
| **A05** – CWE-1088 Petición sin tiempo de espera | Toda petición lleva `timeout`. Solo se reintentan las fallas pasajeras (timeout, conexión, 429, 5xx), con una pausa que se duplica en cada intento | `test_envia_parametros_aparte_y_siempre_con_timeout`, `test_siempre_timeout_se_rinde_tras_el_maximo` |
| **A02** – CWE-319 Transmisión sin cifrar | `ClienteHTTP` solo acepta URLs `https://` (para la URL final, ver #4) | `test_solo_acepta_https` |
| **A08** – CWE-502 / CWE-915 Deserialización y asignación masiva | Solo JSON (nunca `pickle`). Los decimales se leen como `Decimal` exacto. El mapeo es manual con `.get()` y nunca `Clase(**datos)`. El modelo valida el contenido, y si un elemento viene malo se rechaza todo | `tests/test_mindicador_cliente.py`, `test_weatherapi_cliente.py`, `test_feriados_cliente.py` |
| **A10** – CWE-918 SSRF | Las 3 URLs son constantes del código y ningún dato del usuario decide el servidor de destino | `clientes/*_cliente.py` (`URL_DOLAR`, `URL_CLIMA_ACTUAL`, `URL_FERIADOS`) |
| **A04** – CWE-362 / CWE-841 Diseño e integridad | Completar una consulta es **una** transacción (estado, stock y precios). El stock se descuenta con `stock = stock - ? WHERE stock >= ?`, sin actualización perdida entre dos ventanas. La BD repite las reglas con tablas `STRICT`, `CHECK` y `FOREIGN KEY` | `tests/test_consulta_dao.py`, `tests/test_clinica_service.py` |
| **A04** – CWE-20 Validación de entradas | Las validaciones de formato están en `utils/validaciones.py`, con topes de largo y de valores. El RUT se valida con su dígito verificador. La comuna se busca en un catálogo de 346 comunas oficiales | `tests/test_clinica_service.py` (`TestTextosYTopes`), `tests/test_comunas.py` |

---

## ANEXO D. BITÁCORA DE VERIFICACIÓN HUMANA

La IA revisa y propone; el usuario comprueba y decide. Cada hallazgo se verifica a mano antes de aceptarlo o corregirlo.

| ID | Qué comprobar | Cómo comprobarlo | Resultado | Decisión |
| :---: | :--- | :--- | :--- | :--- |
| #1 | Que el programa abre sin pedir usuario | `py main.py` | [x] Confirmado [ ] Falso positivo | Aceptado: mejora futura junto con los roles y permisos |
| #2 | Que no queda registro al cambiar un precio | Farmacia > actualizar precio; buscar algún archivo de registro en la carpeta | [x] Confirmado [ ] Falso positivo | Mejora futura junto con los permisos (#1) |
| #3 | Que el tope corta una respuesta grande | `py -m unittest tests.test_cliente_http -v` (`test_h03_...`) | [x] Corrección verificada | Corregido |
| #4 | Que requests sigue redirecciones por defecto, y que ahora se rechaza una que termina en http | `py -c "import inspect, requests; print(inspect.getsource(requests.Session.get))"` (muestra `allow_redirects`) y `test_h04_...` | [x] Corrección verificada | Corregido |
| #5 | Que el .db se lee sin clave | Abrir `database/clinica_vetcare.db` con un visor de SQLite | [X] Confirmado [ ] Falso positivo | Aceptado: mejora futura (cifrado de la base de datos) |
| #6 | Que el escaneo no encuentra vulnerabilidades | `pip-audit -r requirements.txt` | [X] Corrección verificada | Resuelto |
| #7 | Que el timeout no limita el tiempo total, y que ahora el plazo corta | Servidor de prueba "por goteo" (paso 7 del Anexo A.2): con `timeout=1` tarda 4 s sin error. Después: `py -m unittest tests.test_cliente_http -v` (`test_h07_...`) | [X] Confirmado [X] Corrección verificada | Corregido |
| Re-auditoría | Que los controles nuevos del Anexo E funcionan y `pip-audit` sigue limpio | `py -m unittest -v` y `pip-audit -r requirements.txt` | [x] Verificado | |
| Controles | Que los controles del Anexo C funcionan | `py -m unittest -v` (720 tests en OK) | [x] Verificado ||

---

## ANEXO E. RE-AUDITORÍA DEL 2026-12-09

**Motivo:** después de la auditoría se aplicaron correcciones que cambiaron buena parte del código. Se volvió a pasar el **prompt 2** (Anexo A.1), tal cual, sobre lo que cambió. Lo ya auditado no se borra: así queda la evidencia de antes y de después.

**Qué cambió desde la auditoría:**
- `ClinicaService` se separó en 6 servicios por tema (`services/`), cada uno con solo los DAO que necesita.
- Los DAO dejaron `@contextmanager` y traducen los errores con `_traducir_error()`. Hay SQL nuevo: `IN (SELECT value FROM json_each(?))`, `COUNT` y filtros `WHERE` que antes se hacían en Python.
- Los modelos tienen el ID obligatorio y no usan `None`; los datos nuevos se limpian con `validar_datos()` antes del `INSERT`.
- `validaciones.py` y `comunas.py` pasaron a `utils/`; textos repetidos en `utils/mensajes.py`.
- El `.db` poblado se entrega aparte; en Git sigue excluido (`git check-ignore` lo confirma).

**Sin cambios de fondo** (solo tipos y comentarios, unas 50 líneas): `clientes/`, `config/` y los servicios de dólar, clima, feriados y auditoría. `clientes/cliente_http.py`, donde están las correcciones #3, #4 y #7, no cambió. Por eso no se repitió el prompt 1.

**Estado de los hallazgos anteriores:**

| ID | Estado el 09-12 |
| :---: | :--- |
| #1 | Sigue igual (Aceptado). Línea de `main()` actualizada en la tabla (103 → 111) |
| #2 | Sigue igual (Aceptado). Ahora afecta a los 6 servicios de `services/` |
| #3, #4, #7 | Siguen corregidos: `cliente_http.py` no cambió y sus tests pasan |
| #5 | Sigue Aceptado. El `.db` sigue fuera de Git y el que se entrega aparte solo tiene datos ficticios |
| #6 | Sigue Resuelto: `pip-audit -r requirements.txt` repetido el 09-12, "No known vulnerabilities found" |

**Hallazgos nuevos:** ninguno.

**Controles nuevos verificados sin hallazgo:**

| OWASP / CWE | Control | Evidencia |
| :--- | :--- | :--- |
| **A03** – CWE-89 | Las listas de IDs y de estados viajan como **un** dato JSON en un solo `?` (`json_each(?)`); el SQL es fijo sin importar la cantidad. El revisor con `ast` sigue aprobando los 10 archivos de `dao/` | `test_ningun_sql_se_arma_pegando_texto`, `test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa` |
| **A01** – CWE-285 / falla abierta | Una lista sin IDs válidos **no** se convierte en "sin filtro": `listar_por_ids`, `agrupar_por_consulta` y `listar_por_estados` devuelven vacío. Si no, una lista vacía traería **todos** los registros | `ids_en_json()` descarta lo que no es ID y devuelve `"[]"`: el `WHERE ... IN` de una lista vacía no trae ninguna fila (falla cerrada, sin depender de un `if`) |
| **A09** – CWE-209 | `_traducir_error()` devuelve mensajes sin detalles de SQLite; el error original queda en `__cause__` (`raise ... from error`) | `test_error_de_bd_no_muestra_detalles_tecnicos` |
| **A04** – CWE-20 | Los datos nuevos pasan por `validar_datos()` del modelo **antes** del `INSERT`; un dato inválido no llega a la BD ni gasta un ID | `test_datos_invalidos_no_llegan_a_la_bd` (en los tests de los DAO de consultas, mascotas y propietarios) |
| **A04** – mínimo privilegio | Cada pantalla recibe solo los servicios que usa, y cada servicio solo sus DAO. Ninguna pantalla habla con un DAO | Firmas de `screens/` y `services/` |
| **A05** – CWE-396 | Sin `except Exception` fuera del punto de entrada (`main.py`, última barrera) ni `except:` vacíos en el código revisado | Búsqueda en `dao/`, `services/`, `models/`, `utils/`, `screens/`, `database/` |

**Observación sin severidad (corregida):** la demo y los tests usaban correos de un dominio real (`ana.perez@gmail.com`), que podrían ser de una persona real. Se cambiaron a `@example.com`, dominio reservado para ejemplos (RFC 2606), y se regeneró el `.db` entregado.

**Dictamen de la re-auditoría:** las correcciones **no introdujeron vulnerabilidades en el código**; agregaron controles (filtros en la BD sin falla abierta, validación antes del `INSERT`). No hay hallazgos nuevos.
