"""FarmaciaService: inventario de medicamentos."""

import re
from difflib import get_close_matches

from dao import ConsultaDAO, MedicamentoDAO
from exceptions import (
    DatosInvalidosError,
    ElementoDuplicadoError,
    ElementoNoEncontradoError,
    OperacionInvalidaError,
)
from models import Medicamento
from services.base_service import BaseService
from utils.mensajes import NO_EXISTE_CON_ID
from utils.validaciones import (
    STOCK_MAXIMO,
    validar_entero_positivo,
    validar_nombre_en_mayusculas,
)

# "¿Quiso decir...?" (0 a 1): PARASETAMOL -> PARACETAMOL 0.91 sí; AMOXICILINA
# -> MELOXICAM 0.6 no. Otra dosis también se parece: solo se pregunta
SIMILITUD_MINIMA = 0.8
# Unidades pegadas a un número ("500MG"); otra se avisa, no se rechaza
UNIDADES_CONOCIDAS = frozenset({"MG", "MCG", "G", "KG", "ML", "L", "UI"})


class FarmaciaService(BaseService):
    """Registrar medicamentos, precio y stock. El stock solo BAJA al completar
    una consulta (lo hace ConsultaService)."""

    def __init__(
        self, medicamento_dao: MedicamentoDAO, consulta_dao: ConsultaDAO
    ) -> None:
        """Las consultas solo se CUENTAN (un medicamento recetado no se borra
        ni se renombra)."""
        self.__medicamentos = medicamento_dao
        self.__consultas = consulta_dao

    def buscar_medicamento_por_id(self, id_medicamento: int) -> Medicamento | None:
        """El medicamento, o None."""
        return self._buscar_o_none(
            self.__medicamentos.obtener_por_id_estricto, id_medicamento
        )

    def buscar_medicamento_por_nombre(self, nombre: str) -> Medicamento | None:
        """Busca sin contar mayúsculas ni espacios ("500mg" = "500 MG"); o None."""
        if not isinstance(nombre, str):
            return None
        try:
            return self.__medicamentos.obtener_por_nombre_estricto(nombre)
        except ElementoNoEncontradoError:
            return None

    def registrar_medicamento(
        self, nombre_comercial: str, precio: int, stock: int
    ) -> Medicamento:
        """Registra un medicamento nuevo (nombre único sin contar espacios)."""
        # 1. El modelo limpia y valida nombre, precio y stock (sin crear nada)
        nombre_limpio, precio, stock = self._validar_datos(
            Medicamento.validar_datos, nombre_comercial, precio, stock
        )

        # 2. Duplicado, con el nombre ya limpio
        existente = self.buscar_medicamento_por_nombre(nombre_limpio)
        if existente is not None:
            raise ElementoDuplicadoError(
                f"Ya existe un medicamento llamado '{existente.nombre_comercial}'."
            )

        # 3. Guardar al final: el DAO lo devuelve armado con su ID
        return self.__medicamentos.insertar(nombre_limpio, precio, stock)

    def actualizar_precio_medicamento(
        self, id_medicamento: int, nuevo_precio: int
    ) -> Medicamento:
        """Cambia el precio (no afecta consultas ya cobradas)."""
        medicamento = self._obtener_medicamento(id_medicamento)

        try:
            medicamento.precio = nuevo_precio
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # Solo el precio (no el stock que el objeto leyó antes)
        self.__medicamentos.actualizar_precio(id_medicamento, medicamento.precio)
        return medicamento

    def reponer_stock_medicamento(
        self, id_medicamento: int, cantidad: int
    ) -> Medicamento:
        """Suma unidades al stock (sin pasar el máximo)."""
        # 1. Entero mayor a 0 y hasta el tope
        try:
            validar_entero_positivo(cantidad, "cantidad a reponer", STOCK_MAXIMO)
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e

        # 2. Tiene que existir
        medicamento = self._obtener_medicamento(id_medicamento)

        # 3. El stock que QUEDARÍA tampoco pasa el tope (el DAO lo repite en
        #    el SQL por si otra ventana repuso)
        if medicamento.stock + cantidad > STOCK_MAXIMO:
            raise OperacionInvalidaError(
                f"No se puede reponer {cantidad}: el stock de "
                f"{medicamento.nombre_comercial} quedaría en "
                f"{medicamento.stock + cantidad} y el máximo es {STOCK_MAXIMO}."
            )

        # 4. Suma la BD y se devuelve lo guardado (el stock solo BAJA al
        #    completar una consulta)
        self.__medicamentos.reponer_stock(id_medicamento, cantidad)
        return self.__medicamentos.obtener_por_id_estricto(id_medicamento)

    def corregir_nombre_medicamento(
        self, id_medicamento: int, nuevo_nombre: str
    ) -> Medicamento:
        """Corrige un nombre mal escrito, solo si NO está en ninguna receta (el
        historial diría que se entregó otra cosa)."""
        medicamento = self._obtener_medicamento(id_medicamento)
        cantidad = self.__consultas.contar_recetas_con_medicamento(id_medicamento)
        if cantidad:
            raise OperacionInvalidaError(
                f"No se puede corregir {medicamento.nombre_comercial}: ya está en "
                f"{cantidad} receta(s) y su historial no se puede cambiar."
            )
        clave_anterior = self._clave_medicamento(medicamento.nombre_comercial)
        try:
            medicamento.nombre_comercial = nuevo_nombre  # mismas reglas
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        # Duplicado solo con OTRO medicamento (corregir espacios no cuenta)
        if self._clave_medicamento(medicamento.nombre_comercial) != clave_anterior:
            existente = self.buscar_medicamento_por_nombre(medicamento.nombre_comercial)
            if existente is not None:
                raise ElementoDuplicadoError(
                    "Ya existe un medicamento llamado "
                    f"'{existente.nombre_comercial}'."
                )
        # Solo el nombre (no pisa el stock); el UNIQUE frena a otra ventana
        self.__medicamentos.actualizar_nombre(
            id_medicamento, medicamento.nombre_comercial
        )
        return medicamento

    def eliminar_medicamento(self, id_medicamento: int) -> Medicamento:
        """Elimina un medicamento que no esté en NINGUNA receta."""
        medicamento = self._obtener_medicamento(id_medicamento)
        cantidad = self.__consultas.contar_recetas_con_medicamento(id_medicamento)
        if cantidad:
            raise OperacionInvalidaError(
                f"No se puede eliminar {medicamento.nombre_comercial}: está en "
                f"{cantidad} receta(s) de consultas."
            )
        self.__medicamentos.eliminar(id_medicamento)  # la FK es la 2a barrera
        return medicamento

    def listar_medicamentos(self) -> list[Medicamento]:
        """Todo el inventario."""
        return self.__medicamentos.listar_todos()

    # ---------- Ayudas para escribir bien el nombre (antes de registrar) ----------

    def revisar_nombre_medicamento(self, nombre: str) -> str:
        """Revisa el nombre apenas se escribe (formato y duplicado) y lo
        devuelve como quedaría guardado."""
        try:
            limpio = validar_nombre_en_mayusculas(nombre, "nombre comercial")
        except ValueError as e:
            raise DatosInvalidosError(str(e)) from e
        existente = self.buscar_medicamento_por_nombre(limpio)
        if existente is not None:
            raise ElementoDuplicadoError(
                f"Ya existe un medicamento llamado '{existente.nombre_comercial}'."
            )
        return limpio

    def buscar_medicamentos_parecidos(self, nombre: str) -> list[Medicamento]:
        """Medicamentos con nombre PARECIDO (difflib): "PARASETAMOL" ->
        [PARACETAMOL]. Solo para preguntar "¿quiso decir...?"."""
        if not isinstance(nombre, str):
            return []
        buscado = self._clave_medicamento(nombre)
        por_clave = {
            self._clave_medicamento(m.nombre_comercial): m
            for m in self.__medicamentos.listar_todos()
        }
        por_clave.pop(buscado, None)  # el MISMO nombre es duplicado, no parecido
        claves = get_close_matches(
            buscado, list(por_clave), n=3, cutoff=SIMILITUD_MINIMA
        )
        return [por_clave[clave] for clave in claves]

    @staticmethod
    def unidades_desconocidas(nombre: str) -> list[str]:
        """Unidades desconocidas pegadas a un número: "500M" -> ["500M"] (solo
        un aviso)."""
        if not isinstance(nombre, str):
            return []
        # \d+ = dígitos; [A-Z]+ = letras pegadas
        encontradas = re.findall(r"\d+[A-Z]+", nombre.upper())
        return [
            texto
            for texto in encontradas
            if re.sub(r"^\d+", "", texto) not in UNIDADES_CONOCIDAS
        ]

    @staticmethod
    def _clave_medicamento(nombre: str) -> str:
        """Para COMPARAR: "Amoxicilina 500 mg" -> "AMOXICILINA500MG"."""
        return "".join(nombre.split()).upper()

    def _obtener_medicamento(self, id_medicamento: int) -> Medicamento:
        """El medicamento, o ElementoNoEncontradoError."""
        medicamento = self.buscar_medicamento_por_id(id_medicamento)
        if medicamento is None:
            raise ElementoNoEncontradoError(
                NO_EXISTE_CON_ID.format(elemento="El medicamento", id=id_medicamento)
            )
        return medicamento
