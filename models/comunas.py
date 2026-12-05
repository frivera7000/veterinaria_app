"""
Catálogo FIJO de las 346 comunas de Chile (no es una clase: una comuna no
tiene ID, no cambia y no tiene comportamiento; solo se consulta).

Fuente: anexo "Comunas de Chile" de Wikipedia en español (tabla con los
códigos CUT oficiales de SUBDERE/INE), leído fila por fila y revisado: 346
nombres, sin repetidos y con el conteo oficial por región. Orden de norte a
sur, con la Región Metropolitana al final (como en la fuente).
"""

import unicodedata
from difflib import get_close_matches
from typing import Dict, List, Optional, Tuple

# Black pondría una comuna por línea (346 líneas): se le pide no tocar la tupla
# fmt: off
COMUNAS_DE_CHILE: Tuple[str, ...] = (
    # Región de Arica y Parinacota (4)
    "Arica", "Camarones", "Putre", "General Lagos",
    # Región de Tarapacá (7)
    "Iquique", "Alto Hospicio", "Pozo Almonte", "Camiña", "Colchane", "Huara", "Pica",
    # Región de Antofagasta (9)
    "Antofagasta", "Mejillones", "Sierra Gorda", "Taltal", "Calama", "Ollagüe",
    "San Pedro de Atacama", "Tocopilla", "María Elena",
    # Región de Atacama (9)
    "Copiapó", "Caldera", "Tierra Amarilla", "Chañaral", "Diego de Almagro", "Vallenar",
    "Alto del Carmen", "Freirina", "Huasco",
    # Región de Coquimbo (15)
    "La Serena", "Coquimbo", "Andacollo", "La Higuera", "Paihuano", "Vicuña", "Illapel",
    "Canela", "Los Vilos", "Salamanca", "Ovalle", "Combarbalá", "Monte Patria",
    "Punitaqui", "Río Hurtado",
    # Región de Valparaíso (38)
    "Valparaíso", "Casablanca", "Concón", "Juan Fernández", "Puchuncaví", "Quintero",
    "Viña del Mar", "Isla de Pascua", "Los Andes", "Calle Larga", "Rinconada",
    "San Esteban", "La Ligua", "Cabildo", "Papudo", "Petorca", "Zapallar", "Quillota",
    "La Calera", "Hijuelas", "La Cruz", "Nogales", "San Antonio", "Algarrobo",
    "Cartagena", "El Quisco", "El Tabo", "Santo Domingo", "San Felipe", "Catemu",
    "Llay-Llay", "Panquehue", "Putaendo", "Santa María", "Quilpué", "Limache", "Olmué",
    "Villa Alemana",
    # Región del Libertador General Bernardo O'Higgins (33)
    "Rancagua", "Codegua", "Coinco", "Coltauco", "Doñihue", "Graneros", "Las Cabras",
    "Machalí", "Malloa", "Mostazal", "Olivar", "Peumo", "Pichidegua",
    "Quinta de Tilcoco", "Rengo", "Requínoa", "San Vicente", "Pichilemu", "La Estrella",
    "Litueche", "Marchigüe", "Navidad", "Paredones", "San Fernando", "Chépica",
    "Chimbarongo", "Lolol", "Nancagua", "Palmilla", "Peralillo", "Placilla", "Pumanque",
    "Santa Cruz",
    # Región del Maule (30)
    "Talca", "Constitución", "Curepto", "Empedrado", "Maule", "Pelarco", "Pencahue",
    "Río Claro", "San Clemente", "San Rafael", "Cauquenes", "Chanco", "Pelluhue",
    "Curicó", "Hualañé", "Licantén", "Molina", "Rauco", "Romeral", "Sagrada Familia",
    "Teno", "Vichuquén", "Linares", "Colbún", "Longaví", "Parral", "Retiro",
    "San Javier", "Villa Alegre", "Yerbas Buenas",
    # Región de Ñuble (21)
    "Chillán", "Bulnes", "Chillán Viejo", "El Carmen", "Pemuco", "Pinto", "Quillón",
    "San Ignacio", "Yungay", "Quirihue", "Cobquecura", "Coelemu", "Ninhue",
    "Portezuelo", "Ránquil", "Treguaco", "San Carlos", "Coihueco", "Ñiquén",
    "San Fabián", "San Nicolás",
    # Región del Biobío (33)
    "Concepción", "Coronel", "Chiguayante", "Florida", "Hualqui", "Lota", "Penco",
    "San Pedro de la Paz", "Santa Juana", "Talcahuano", "Tomé", "Hualpén", "Lebu",
    "Arauco", "Cañete", "Contulmo", "Curanilahue", "Los Álamos", "Tirúa", "Los Ángeles",
    "Antuco", "Cabrero", "Laja", "Mulchén", "Nacimiento", "Negrete", "Quilaco",
    "Quilleco", "San Rosendo", "Santa Bárbara", "Tucapel", "Yumbel", "Alto Biobío",
    # Región de La Araucanía (32)
    "Temuco", "Carahue", "Cunco", "Curarrehue", "Freire", "Galvarino", "Gorbea",
    "Lautaro", "Loncoche", "Melipeuco", "Nueva Imperial", "Padre Las Casas",
    "Perquenco", "Pitrufquén", "Pucón", "Saavedra", "Teodoro Schmidt", "Toltén",
    "Vilcún", "Villarrica", "Cholchol", "Angol", "Collipulli", "Curacautín", "Ercilla",
    "Lonquimay", "Los Sauces", "Lumaco", "Purén", "Renaico", "Traiguén", "Victoria",
    # Región de Los Ríos (12)
    "Valdivia", "Corral", "Lanco", "Los Lagos", "Máfil", "Mariquina", "Paillaco",
    "Panguipulli", "La Unión", "Futrono", "Lago Ranco", "Río Bueno",
    # Región de Los Lagos (30)
    "Puerto Montt", "Calbuco", "Cochamó", "Fresia", "Frutillar", "Los Muermos",
    "Llanquihue", "Maullín", "Puerto Varas", "Castro", "Ancud", "Chonchi",
    "Curaco de Vélez", "Dalcahue", "Puqueldón", "Queilén", "Quellón", "Quemchi",
    "Quinchao", "Osorno", "Puerto Octay", "Purranque", "Puyehue", "Río Negro",
    "San Juan de la Costa", "San Pablo", "Chaitén", "Futaleufú", "Hualaihué", "Palena",
    # Región de Aysén (10)
    "Coyhaique", "Lago Verde", "Aysén", "Cisnes", "Guaitecas", "Cochrane", "O'Higgins",
    "Tortel", "Chile Chico", "Río Ibáñez",
    # Región de Magallanes (11)
    "Punta Arenas", "Laguna Blanca", "Río Verde", "San Gregorio", "Cabo de Hornos",
    "Antártica", "Porvenir", "Primavera", "Timaukel", "Natales", "Torres del Paine",
    # Región Metropolitana de Santiago (52)
    "Santiago", "Cerrillos", "Cerro Navia", "Conchalí", "El Bosque", "Estación Central",
    "Huechuraba", "Independencia", "La Cisterna", "La Florida", "La Granja",
    "La Pintana", "La Reina", "Las Condes", "Lo Barnechea", "Lo Espejo", "Lo Prado",
    "Macul", "Maipú", "Ñuñoa", "Pedro Aguirre Cerda", "Peñalolén", "Providencia",
    "Pudahuel", "Quilicura", "Quinta Normal", "Recoleta", "Renca", "San Joaquín",
    "San Miguel", "San Ramón", "Vitacura", "Puente Alto", "Pirque", "San José de Maipo",
    "Colina", "Lampa", "Til Til", "San Bernardo", "Buin", "Calera de Tango", "Paine",
    "Melipilla", "Alhué", "Curacaví", "María Pinto", "San Pedro", "Talagante",
    "El Monte", "Isla de Maipo", "Padre Hurtado", "Peñaflor",
)
# fmt: on

# Qué tan parecida debe ser una comuna para sugerirla (0 a 1, de difflib)
SIMILITUD_MINIMA_COMUNA = 0.75


def clave_comuna(texto: str) -> str:
    """Para COMPARAR: sin tildes, minúsculas y solo letras/números.
    "LOS ANGELES", "los ángeles" y "Los-Ángeles" -> "losangeles"."""
    # NFKD separa "á" en "a" + tilde; la tilde no es alfanumérica y se va
    separado = unicodedata.normalize("NFKD", texto.lower())
    return "".join(caracter for caracter in separado if caracter.isalnum())


# Se arma UNA vez al importar: buscar en un dict es inmediato
_POR_CLAVE: Dict[str, str] = {clave_comuna(c): c for c in COMUNAS_DE_CHILE}


def buscar_nombre_oficial(texto: str) -> Optional[str]:
    """Nombre oficial de la comuna escrita ("nunoa" -> "Ñuñoa"), o None."""
    return _POR_CLAVE.get(clave_comuna(texto))


def comunas_parecidas(texto: str, cantidad: int = 3) -> List[str]:
    """Hasta 'cantidad' comunas parecidas, la más parecida primero
    ("Concepsion" -> ["Concepción"]). Solo para sugerir."""
    buscada = clave_comuna(texto)
    claves = get_close_matches(
        buscada, list(_POR_CLAVE), n=cantidad, cutoff=SIMILITUD_MINIMA_COMUNA
    )
    return [_POR_CLAVE[clave] for clave in claves]
