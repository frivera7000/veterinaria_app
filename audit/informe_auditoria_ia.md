# Auditoría de seguridad del código de VetCare

| | |
|---|---|
| **Fecha** | 31-12-2026 (reemplaza a la del 07-12-2026) |
| **Qué se revisó** | Todo el código que se ejecuta: `main.py`, `config/`, `clientes/`, `dao/`, `database/`, `exceptions/`, `models/`, `screens/`, `services/` y `utils/`; con más atención en la agenda de horas, que es nueva |
| **Qué no** | `venv/` y `tests/` (los tests se usan como evidencia) |
| **Referencias** | OWASP Top 10:2021 y CWE |
| **Cómo** | Lectura del código y pruebas con una base de datos temporal, hechas por una IA (Claude Code); el autor decide qué se corrige |

## 1. Resumen

**No se encontraron vulnerabilidades críticas ni altas.** Hay 11 hallazgos: los
7 de la auditoría anterior, con su estado de hoy, y 4 nuevos (#8 a #11).

| ID | Hallazgo | Categoría | Severidad | Estado |
|:---:|---|---|:---:|---|
| #1 | El programa no pide usuario ni clave | A01, A07 / CWE-306 | Media | Aceptado: mejora futura |
| #2 | No queda registro de quién cambió qué | A09 / CWE-778 | Media | Aceptado: se hará junto con #1 |
| #3 | Respuesta de una API sin tope de tamaño | A05 / CWE-770 | Baja | Corregido |
| #4 | Una redirección podía salir de https | A02 / CWE-319 | Baja | Corregido |
| #5 | Datos personales sin cifrar en el `.db` | A02 / CWE-312 | Baja | Aceptado: mejora futura |
| #6 | Dependencias sin revisar | A06 / CWE-1104 | Baja | Resuelto: `pip-audit` limpio el 31-12 |
| #7 | Una respuesta muy lenta congelaba el menú | A05 / CWE-400 | Baja | Corregido |
| #8 | Una falla al **leer** la base de datos cierra el programa | A04 / CWE-755 | Baja | Corregido |
| #9 | Dos ventanas: se puede recibir a un paciente cuya cita acaba de cambiar de día | A04 / CWE-367 | Baja | Corregido |
| #10 | El RUT y el teléfono de quien reservó y nunca vino se guardan para siempre | A04 / CWE-359 | Baja | Aceptado: borrar solo depende del reloj del equipo |
| #11 | Git no excluye el archivo temporal de SQLite | A05 / CWE-538 | Baja | Corregido |

**Escala:** *crítica*, se explota directo y con daño grave; *alta*, con poco
esfuerzo; *media*, exige acceso al equipo o una condición previa; *baja*, exige
una coincidencia poco común o que falle un tercero, o es una buena práctica
pendiente.

## 2. Hallazgos nuevos

Los corregidos se describen como estaban **antes**.

### #8. Una falla al leer la base de datos cierra el programa

- **Dónde:** las opciones que solo leen, en varios menús. Por ejemplo
  `subflujo_asignar` y `subflujo_ver_dia` (`screens/agenda_screen.py`) y
  `subflujo_listar` (consultas y farmacia).
- **Qué pasa:** guardar está dentro de un `try` que muestra el error y vuelve al
  menú, pero leer no. El error sube hasta `main()`, que termina con "No se pudo
  iniciar VetCare", un mensaje que además confunde: el programa ya estaba
  abierto.
- **Prueba:** con otra conexión bloqueando la base, Agenda 2, Consultas 1 y
  Farmacia 1 cerraron el menú. Con **una** cita dañada (escrita a mano en el
  archivo), Agenda 2 y Agenda 3 también.
- **Daño:** no se pierden datos ni se muestra información interna, pero una sola
  fila dañada impide usar esa opción.
- **Corrección:** `iniciar_menu_principal` atrapa `VetCareError`, muestra el
  aviso y vuelve al menú. Un error de programación no se esconde: sigue llegando
  a `main()`. Tests `test_si_la_bd_falla_avisa_y_vuelve_al_menu` y
  `test_un_error_de_programacion_no_se_esconde`. Con la base bloqueada de verdad,
  las tres opciones volvieron al menú.

### #9. Recibir a un paciente cuya cita acaba de cambiar de día

- **Dónde:** `ConsultaDAO.insertar_de_cita`.
- **Qué pasa:** el servicio lee la cita y revisa que sea de hoy; después, el
  `UPDATE` repite la condición del estado y del veterinario, pero no la de la
  fecha. Si otra ventana cambia el día justo entre las dos cosas, la cita queda
  RECIBIDA en una fecha futura.
- **Prueba:** se leyó la cita, se movió 7 días con el DAO y se recibió con lo
  leído antes. La consulta quedó con la fecha original y la cita RECIBIDA con la
  nueva.
- **Daño:** un dato contradictorio y una hora futura ocupada. La ventana de
  tiempo es de milisegundos.
- **Corrección:** el `WHERE` incluye `AND fecha = ? AND hora = ?`; si no calza, no
  se guarda nada y se avisa. Test
  `test_si_cambio_el_dia_o_la_hora_en_otra_ventana_no_se_recibe`.

### #10. Datos personales que se guardan para siempre

- **Dónde:** tabla `CITA` (`dao/cita_dao.py`).
- **Qué pasa:** reservar guarda RUT, teléfono y comentario de alguien que puede
  no ser cliente. Si cancela o no viene, esos datos quedan, y no hay ninguna
  opción para borrarlos.
- **Prueba:** se canceló la cita de un RUT no registrado: la fila conserva RUT,
  teléfono y comentario.
- **Daño:** se acumulan datos de personas sin relación con la clínica. Si el
  archivo se copia (#5), también se exponen.
- **Decisión:** se acepta por ahora. Borrar solo, al cumplirse un plazo, depende
  del reloj del equipo: si estuviera adelantado, borraría citas vigentes sin
  avisar. Antes de usar datos de personas reales hay que definir un plazo, según
  la ley de protección de datos personales vigente, y cómo borrar.

### #11. Git no excluye el archivo temporal de SQLite

- **Dónde:** `.gitignore`, que excluye `database/*.db`.
- **Qué pasa:** mientras escribe, SQLite crea `clinica_vetcare.db-journal` con
  partes de la base. Normalmente se borra solo, pero si el equipo se apaga a
  mitad, queda en la carpeta y un `git add .` lo subiría a un repositorio
  público.
- **Prueba:** `git check-ignore database/clinica_vetcare.db-journal` no lo
  excluye.
- **Daño:** posible publicación de datos personales. **No ha ocurrido:** el
  historial de Git no tiene ningún `.db` ni `.env`.
- **Corrección:** la línea es ahora `database/*.db*`, y `git check-ignore` ya
  excluye el archivo temporal.

## 3. Hallazgos anteriores

- **#1 y #2 (usuarios y registro):** cualquiera frente al equipo puede usar todo.
  Se aceptan mientras sea un programa de consola en un solo puesto. Son
  **requisito** para la versión web. El registro va junto con los usuarios porque
  debe decir *quién*.
- **#3 (tamaño):** `ClienteHTTP` lee por partes y corta al pasar 1 MB. Tests
  `test_h03_respuesta_demasiado_grande_se_corta` y
  `test_h03_justo_en_el_tope_se_acepta`.
- **#4 (https):** cada paso de una redirección debe ser https y de la lista
  blanca de 3 sitios. Tests `test_h04_redireccion_a_http_se_rechaza` y
  `test_redireccion_a_un_sitio_fuera_de_la_lista_se_rechaza`.
- **#5 (cifrado):** el `.db` está fuera de Git. Falta cifrar el disco o usar una
  base cifrada (SQLCipher).
- **#6 (dependencias):** `pip-audit -r requirements.txt` del 31-12: "No known
  vulnerabilities found". Hay que repetirlo de vez en cuando.
- **#7 (lentitud):** además del timeout de cada lectura hay un plazo total, de 3
  veces el timeout. Test `test_h07_respuesta_que_llega_de_a_poco_se_corta`.

Después de la primera auditoría se encontró y corrigió algo que ella no había
visto: el error de `requests` trae la URL con la clave del clima, y quedaba
guardado dentro del error propio (CWE-209). Lo vigila
`test_la_clave_no_queda_guardada_en_el_error`.

## 4. Controles revisados sin problemas

| Riesgo | Control | Evidencia |
|---|---|---|
| Inyección SQL (CWE-89) | Todo el SQL usa `?`, también el de la agenda; ningún texto se pega | `test_ningun_sql_se_arma_pegando_texto`, `test_ids_raros_o_ataques_no_traen_nada_ni_cierran_el_programa` |
| Dos ventanas por la misma hora (CWE-362) | El cupo se revisa dentro de `BEGIN IMMEDIATE`, y un índice único impide dos citas del mismo veterinario | `test_dos_ventanas_no_toman_el_mismo_ultimo_cupo`, `test_dos_ventanas_no_se_mueven_al_mismo_ultimo_cupo` |
| Saltarse las reglas de la pantalla | El servicio revisa todo otra vez: una hora "no disponible" se rechaza aunque se pida directo | `test_solo_se_reserva_en_un_bloque_de_la_lista`, `test_dos_veterinarios_dos_cupos` |
| Recibir a la mascota de otra persona | La mascota debe ser del RUT que reservó | `test_mascota_de_otro_dueno_o_que_no_atiende` |
| Operaciones a medias | Cita recibida y consulta nueva, en una transacción | `test_si_falla_la_consulta_la_cita_no_queda_recibida` |
| Caracteres que alteran la consola (CWE-150) | Se rechazan en todos los textos, también en el comentario de la cita (usa el mismo `validar_texto`) | `test_invisibles_y_de_control_se_rechazan_en_todos_los_textos` |
| Clave de la API (CWE-798, CWE-532) | Solo en `.env`; no aparece en errores ni al imprimir. Tampoco está en el historial de Git | `test_la_clave_no_aparece_en_los_mensajes_de_error`, `test_la_clave_no_aparece_al_imprimir` |
| Sitios de internet (CWE-918) | Lista blanca de 3, con el nombre exacto | `test_solo_acepta_sitios_de_la_lista` |
| Datos de las APIs (CWE-502, CWE-915) | Solo JSON, copiado campo por campo y validado por el modelo | Tests de los 3 clientes |
| Comandos del sistema (CWE-78) | `subprocess` con lista, sin `shell=True`; no hay `eval`, `exec` ni `pickle` | Búsqueda en todo el código |

## 5. Antes de una versión web

En consola no son problemas, porque quien reserva es la recepción. Si los dueños
reservan por internet, sí:

- **El RUT no prueba quién es.** Mostrar o cancelar una cita solo con el RUT
  dejaría ver datos de otros. Se necesita una cuenta con clave.
- **Llenar la agenda con RUT inventados** (CWE-799). El dígito verificador se
  puede calcular: en la prueba, 20 reservas seguidas con RUT inventados llenaron
  un día completo. Hace falta un límite por persona y confirmar el correo o el
  teléfono.
- **Los hallazgos #1, #2, #5 y #10** pasan a ser obligatorios.

## 6. Conclusión

VetCare es adecuado para lo que es hoy: un programa de consola en un solo puesto.
La agenda resiste inyección y reservas simultáneas. Los 4 hallazgos nuevos son de
severidad baja: #8, #9 y #11 están corregidos. Siguen abiertos, aceptados como
mejoras futuras, #1, #2, #5 y #10; este último debe resolverse antes de usar
datos de personas reales.
