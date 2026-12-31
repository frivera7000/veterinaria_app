"""
Tests de la Cita: el modelo (sin BD) y dao/cita_dao.py (BD temporal).

Cómo ejecutarlos:
    py -m unittest tests.test_cita -v
"""

import sqlite3
import tempfile
import unittest
from datetime import date, datetime, time, timezone
from pathlib import Path

from dao import CitaDAO, EspecialidadDAO, EspecieDAO, VeterinarioDAO
from database import ConexionDB
from exceptions import (
    DatosInvalidosError,
    ElementoNoEncontradoError,
    PersistenciaError,
    ReferenciaIntegridadError,
)
from main import crear_tablas
from models import Cita, Especialidad, Especie, EstadoCita, MotivoCita, Veterinario
from services import CatalogoService
from utils.validaciones import validar_rut

PERRO, CONEJO = 1, 3
GENERAL = 1
LUNES = date(2027, 1, 4)
LAS_10 = time(10, 0)
SQL_DIRECTO = (
    "INSERT INTO CITA (rut, telefono, id_especie, motivo, comentario, fecha,"
    " hora, id_veterinario, estado) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def datos_cita(**cambios) -> dict:
    """Datos válidos de una cita; 'cambios' reemplaza lo que se prueba."""
    datos = {
        "rut": "12.345.678-5",
        "telefono": "912345678",
        "especie": Especie(PERRO, "PERRO", False, 7),
        "motivo": MotivoCita.CONTROL,
        "comentario": "",
        "fecha": LUNES,
        "hora": LAS_10,
    }
    datos.update(cambios)
    return datos


def rut_de(cuerpo: int) -> str:
    """Un RUT válido para ese número (prueba los 11 dígitos verificadores)."""
    for dv in "0123456789K":
        try:
            return validar_rut(f"{cuerpo}-{dv}")
        except DatosInvalidosError:
            continue
    raise AssertionError("Todo número tiene un dígito verificador")


# ======================================================================
# MODELO
# ======================================================================
class TestModeloCita(unittest.TestCase):
    def test_nace_por_asignar_y_con_los_datos_limpios(self) -> None:
        cita = Cita(1, **datos_cita(comentario="  viene con bozal "))
        self.assertEqual(cita.rut, "12345678-5")
        self.assertEqual(cita.telefono, "912345678")
        self.assertEqual(cita.especie.id_especie, PERRO)
        self.assertEqual(cita.comentario, "viene con bozal")
        self.assertEqual((cita.fecha, cita.hora), (LUNES, LAS_10))
        self.assertEqual(cita.estado, EstadoCita.POR_ASIGNAR)
        self.assertFalse(cita.tiene_veterinario())
        # Nunca None: preguntar por el veterinario sin tenerlo es un error
        with self.assertRaises(DatosInvalidosError):
            cita.veterinario

    def test_rechaza_datos_invalidos(self) -> None:
        for cambio in (
            {"rut": "12345678-9"},
            {"telefono": "123"},
            {"especie": PERRO},
            {"especie": None},
            {"motivo": "CONTROL"},
            {"comentario": None},
            {"comentario": "x" * 151},
            {"comentario": "\x1b[2J"},
            {"fecha": datetime(2027, 1, 4, 10, 0)},
            {"hora": "10:00"},
            {"hora": time(10, 0, 30)},
            {"hora": time(10, 0, 0, 5)},
            {"hora": time(10, 0, tzinfo=timezone.utc)},
        ):
            with self.subTest(cambio=cambio):
                with self.assertRaises(DatosInvalidosError):
                    Cita(1, **datos_cita(**cambio))
        with self.assertRaises(DatosInvalidosError):
            Cita(0, **datos_cita())

    def test_describir_motivo_es_el_de_la_consulta(self) -> None:
        for motivo, comentario, esperado in (
            (MotivoCita.VACUNA, "", "Vacuna"),
            (MotivoCita.ENFERMO, "no come", "Enfermo o herido: no come"),
            (MotivoCita.OTRO, "Corte de uñas", "Corte de uñas"),
        ):
            with self.subTest(motivo=motivo):
                cita = Cita(1, **datos_cita(motivo=motivo, comentario=comentario))
                self.assertEqual(cita.describir_motivo(), esperado)

    def test_motivo_otro_exige_comentario(self) -> None:
        for vacio in ("", "   "):
            with self.subTest(comentario=vacio):
                with self.assertRaises(DatosInvalidosError):
                    Cita(1, **datos_cita(motivo=MotivoCita.OTRO, comentario=vacio))
                # Con los demás motivos es opcional
                self.assertEqual(Cita(1, **datos_cita(comentario=vacio)).comentario, "")
        otro = Cita(1, **datos_cita(motivo=MotivoCita.OTRO, comentario="Corte uñas"))
        self.assertEqual(otro.comentario, "Corte uñas")

    def test_estado_y_veterinario_deben_calzar(self) -> None:
        general = Especialidad(1, "MEDICINA GENERAL", False, False)
        vet = Veterinario(1, "87654321-4", "Carlos", "Soto", "987654321", [general])
        for estado, veterinarios in (
            (EstadoCita.POR_ASIGNAR, (vet,)),
            (EstadoCita.ASIGNADA, ()),
            (EstadoCita.RECIBIDA, ()),
            (EstadoCita.ASIGNADA, (vet, vet)),  # a lo más uno
            (EstadoCita.ASIGNADA, [vet]),  # tupla, no lista
            (EstadoCita.ASIGNADA, ("Carlos",)),
            ("ASIGNADA", (vet,)),
        ):
            with self.subTest(estado=estado, cantidad=len(veterinarios)):
                with self.assertRaises(DatosInvalidosError):
                    Cita(1, **datos_cita(), veterinarios=veterinarios, estado=estado)
        # Cancelada: con o sin veterinario
        for veterinarios in ((), (vet,)):
            cita = Cita(
                1,
                **datos_cita(),
                veterinarios=veterinarios,
                estado=EstadoCita.CANCELADA,
            )
            self.assertEqual(cita.tiene_veterinario(), bool(veterinarios))


# ======================================================================
# DAO
# ======================================================================
class TestCitaDAO(unittest.TestCase):
    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.conexion = ConexionDB(Path(carpeta.name) / "prueba.db")
        crear_tablas(self.conexion)
        self.especies = EspecieDAO(self.conexion)
        self.especies.cargar_catalogo(CatalogoService.crear_catalogo_especies())
        especialidades = EspecialidadDAO(self.conexion)
        especialidades.cargar_catalogo(CatalogoService.crear_catalogo_especialidades())
        self.veterinarios = VeterinarioDAO(self.conexion)
        general = especialidades.obtener_por_id_estricto(GENERAL)
        for rut, nombre in (("87654321-4", "Carlos"), ("7654321-6", "Luisa")):
            self.veterinarios.insertar(rut, nombre, "Soto", "987654321", [general])
        self.dao = CitaDAO(self.conexion, self.veterinarios)

    def guardar(self, id_especie=PERRO, **cambios) -> Cita:
        especie = self.especies.obtener_por_id_estricto(id_especie)
        # Un RUT solo puede tener una cita activa: cada una usa uno distinto
        self.numero = getattr(self, "numero", 10_000_000) + 1
        cambios.setdefault("rut", rut_de(self.numero))
        return self.dao.insertar(**datos_cita(especie=especie, **cambios), hoy=LUNES)

    def directo(self, **cambios) -> None:
        """INSERT sin pasar por el programa: prueba las reglas de la BD."""
        fila = {
            "rut": "12345678-5",
            "telefono": "912345678",
            "id_especie": PERRO,
            "motivo": "CONTROL",
            "comentario": "",
            "fecha": "2027-01-04",
            "hora": "10:00",
            "id_veterinario": None,
            "estado": "POR_ASIGNAR",
        }
        fila.update(cambios)
        with self.conexion.obtener_conexion() as conn:
            conn.execute(SQL_DIRECTO, tuple(fila.values()))

    def test_guarda_y_lee_igual(self) -> None:
        guardada = self.guardar(
            CONEJO,
            rut="12.345.678-5",
            motivo=MotivoCita.OTRO,
            comentario="Ñandú",
            hora=time(9, 30),
        )
        leida = self.dao.obtener_por_id_estricto(guardada.id_cita)
        for cita in (guardada, leida):
            self.assertEqual(cita.id_cita, 1)
            self.assertEqual(cita.rut, "12345678-5")
            self.assertEqual(cita.telefono, "912345678")
            self.assertEqual(cita.especie.id_especie, CONEJO)
            self.assertEqual(cita.motivo, MotivoCita.OTRO)
            self.assertEqual(cita.comentario, "Ñandú")
            self.assertEqual((cita.fecha, cita.hora), (LUNES, time(9, 30)))
            self.assertEqual(cita.estado, EstadoCita.POR_ASIGNAR)
            self.assertFalse(cita.tiene_veterinario())

    def test_lee_el_veterinario_y_el_estado(self) -> None:
        self.directo(id_veterinario=2, estado="ASIGNADA")
        self.directo(id_veterinario=1, estado="RECIBIDA")
        citas = self.dao.listar_por_fecha(LUNES)
        self.assertEqual(
            [(c.veterinario.nombre, c.estado) for c in citas],
            [("Luisa", EstadoCita.ASIGNADA), ("Carlos", EstadoCita.RECIBIDA)],
        )

    def test_listar_por_fecha_trae_solo_ese_dia_y_por_hora(self) -> None:
        self.guardar(hora=time(15, 0))
        self.guardar(hora=time(9, 0))
        self.guardar(fecha=date(2027, 1, 5))
        citas = self.dao.listar_por_fecha(LUNES)
        self.assertEqual([c.hora for c in citas], [time(9, 0), time(15, 0)])
        self.assertEqual(self.dao.listar_por_fecha(date(2027, 1, 6)), [])

    def test_datos_invalidos_o_especie_inexistente_no_guardan_nada(self) -> None:
        with self.assertRaises(DatosInvalidosError):
            self.guardar(telefono="1")
        inventada = Especie(99, "DRAGON", True, 7)
        with self.assertRaises(ReferenciaIntegridadError):
            self.dao.insertar(**datos_cita(especie=inventada), hoy=LUNES)
        self.assertEqual(self.dao.listar_por_fecha(LUNES), [])

    def test_cita_que_no_existe(self) -> None:
        with self.assertRaises(ElementoNoEncontradoError):
            self.dao.obtener_por_id_estricto(1)

    def test_la_bd_rechaza_filas_imposibles(self) -> None:
        for cambio in (
            {"rut": "12.345.678-5"},
            {"telefono": "12345678"},
            {"motivo": "PASEO"},
            {"motivo": "OTRO"},  # sin comentario
            {"comentario": " con espacio"},
            {"fecha": "2027-02-31"},
            {"hora": "9:00"},
            {"hora": "24:00"},
            {"hora": "10:60"},
            {"hora": "10:00:00"},
            {"hora": "now"},
            {"id_especie": 99},
            {"id_veterinario": 99, "estado": "ASIGNADA"},
            {"id_veterinario": 1},  # POR_ASIGNAR con veterinario
            {"estado": "ASIGNADA"},  # sin veterinario
            {"estado": "RECIBIDA"},
            {"estado": "PERDIDA"},
        ):
            with self.subTest(cambio=cambio):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.directo(**cambio)
        self.directo(hora="23:59")  # control: una fila buena sí entra

    def test_un_veterinario_no_tiene_dos_citas_a_la_misma_hora(self) -> None:
        self.directo(id_veterinario=1, estado="ASIGNADA")
        with self.assertRaises(sqlite3.IntegrityError):
            self.directo(id_veterinario=1, estado="ASIGNADA")
        # Sí: otro veterinario, otra hora, otro día o citas sin asignar
        self.directo(id_veterinario=2, estado="ASIGNADA")
        self.directo(id_veterinario=1, estado="ASIGNADA", hora="10:30")
        self.directo(id_veterinario=1, estado="ASIGNADA", fecha="2027-01-05")
        self.directo()
        self.directo()

    def test_una_cita_cancelada_libera_la_hora(self) -> None:
        self.directo(id_veterinario=1, estado="CANCELADA")
        self.directo(id_veterinario=1, estado="ASIGNADA")
        self.directo(estado="CANCELADA")  # cancelada antes de asignar
        self.assertEqual(len(self.dao.listar_por_fecha(LUNES)), 3)

    def test_una_fila_danada_avisa_sin_cerrar_el_programa(self) -> None:
        # Se apagan los CHECK para simular un archivo dañado
        for columna, valor in (
            ("hora", "25:00"),
            ("hora", "10"),
            ("fecha", "ayer"),
            ("motivo", "PASEO"),
            ("estado", "PERDIDA"),
            ("estado", "ASIGNADA"),
            ("rut", "1-9"),
        ):
            with self.subTest(columna=columna, valor=valor):
                cita = self.guardar()
                with self.conexion.obtener_conexion() as conn:
                    conn.execute("PRAGMA ignore_check_constraints = ON")
                    conn.execute(
                        f"UPDATE CITA SET {columna} = ? WHERE id_cita = ?",
                        (valor, cita.id_cita),
                    )
                with self.assertRaises(PersistenciaError):
                    self.dao.obtener_por_id_estricto(cita.id_cita)


if __name__ == "__main__":
    unittest.main()
