"""
aliases.py — Normalización de nombres de equipos.
Mapea variantes en español, inglés, abreviaciones y errores comunes
a un nombre canónico.
"""

import re
import unicodedata

# ── Diccionario de aliases ────────────────────────────────────────────────────
# Clave: nombre canónico (inglés, estándar FIFA)
# Valores: lista de variantes conocidas
_ALIASES_MAP: dict[str, list[str]] = {
    "Mexico": ["México", "MEX", "Mexique", "El Tri"],
    "USA": ["United States", "Estados Unidos", "EE.UU.", "EEUU", "US", "USMNT",
            "États-Unis", "Vereinigte Staaten"],
    "Canada": ["Canadá", "CAN"],
    "Germany": ["Alemania", "Deutschland", "GER", "Allemagne"],
    "France": ["Francia", "FRA", "Frankreich"],
    "Brazil": ["Brasil", "BRA", "Brésil", "Brasilien"],
    "Argentina": ["ARG", "Argentine", "Argentinien"],
    "England": ["Inglaterra", "ENG", "Angleterre"],
    "Spain": ["España", "ESP", "Espagne", "Spanien"],
    "Portugal": ["POR", "PRT"],
    "Netherlands": ["Países Bajos", "Holanda", "Holland", "NED", "Pays-Bas", "Niederlande"],
    "Belgium": ["Bélgica", "BEL", "Belgique", "Belgien"],
    "Italy": ["Italia", "ITA", "Italie", "Italien"],
    "Croatia": ["Croacia", "CRO", "HRV", "Croatie", "Kroatien"],
    "Uruguay": ["URU"],
    "Colombia": ["COL"],
    "Japan": ["Japón", "JPN", "Japon"],
    "South Korea": ["Corea del Sur", "Korea Republic", "KOR", "Rep. Corea",
                     "República de Corea", "Corée du Sud", "Südkorea"],
    "Australia": ["AUS", "Australie", "Australien"],
    "Morocco": ["Marruecos", "MAR", "Maroc", "Marokko"],
    "Senegal": ["SEN", "Sénégal"],
    "Nigeria": ["NGA", "Nigéria"],
    "Cameroon": ["Camerún", "CMR", "Cameroun", "Kamerun"],
    "Ghana": ["GHA"],
    "Tunisia": ["Túnez", "TUN", "Tunisie", "Tunesien"],
    "Egypt": ["Egipto", "EGY", "Égypte", "Ägypten"],
    "Ivory Coast": ["Costa de Marfil", "Côte d'Ivoire", "CIV", "Elfenbeinküste"],
    "South Africa": ["Sudáfrica", "RSA", "Afrique du Sud", "Südafrika"],
    "Saudi Arabia": ["Arabia Saudita", "KSA", "Arabie Saoudite", "Saudi-Arabien"],
    "Iran": ["Irán", "IRN", "IR Iran"],
    "Qatar": ["QAT", "Katar"],
    "Switzerland": ["Suiza", "SUI", "Suisse", "Schweiz"],
    "Denmark": ["Dinamarca", "DEN", "Danemark", "Dänemark"],
    "Serbia": ["SRB", "Serbie", "Serbien"],
    "Wales": ["Gales", "WAL", "Pays de Galles"],
    "Poland": ["Polonia", "POL", "Pologne", "Polen"],
    "Sweden": ["Suecia", "SWE", "Suède", "Schweden"],
    "Austria": ["AUT", "Autriche", "Österreich"],
    "Czech Republic": ["República Checa", "Chequia", "CZE", "Tchéquie", "Tschechien"],
    "Scotland": ["Escocia", "SCO", "Écosse", "Schottland"],
    "Turkey": ["Turquía", "TUR", "Turquie", "Türkei"],
    "Peru": ["Perú", "PER", "Pérou"],
    "Chile": ["CHI", "CHL"],
    "Ecuador": ["ECU", "Équateur"],
    "Paraguay": ["PAR", "PRY"],
    "Bolivia": ["BOL", "Bolivie", "Bolivien"],
    "Venezuela": ["VEN"],
    "Costa Rica": ["CRC", "CRI"],
    "Honduras": ["HON", "HND"],
    "Panama": ["Panamá", "PAN"],
    "Jamaica": ["JAM", "Jamaïque", "Jamaika"],
    "Trinidad and Tobago": ["Trinidad y Tobago", "TRI", "TTO"],
    "New Zealand": ["Nueva Zelanda", "NZL", "Nouvelle-Zélande", "Neuseeland"],
    "Algeria": ["Argelia", "ALG", "DZA", "Algérie", "Algerien"],
    "Mali": ["MLI"],
    "Burkina Faso": ["BFA"],
    "DR Congo": ["RD Congo", "Congo DR", "COD", "RDC"],
    "Uganda": ["UGA", "Ouganda"],
    "Tanzania": ["TAN", "TZA", "Tanzanie", "Tansania"],
    "Kenya": ["KEN"],
    "Zambia": ["ZAM", "ZMB", "Zambie", "Sambia"],
    "Zimbabwe": ["ZIM", "ZWE", "Simbabwe"],
    "Mozambique": ["MOZ", "MZB"],
    "Angola": ["ANG", "AGO"],
    "Congo": ["CGO", "COG"],
    "China PR": ["China", "CHN", "Chine"],
    "India": ["IND", "Inde", "Indien"],
    "Indonesia": ["IDN", "Indonésie", "Indonesien"],
    "Thailand": ["Tailandia", "THA", "Thaïlande"],
    "Vietnam": ["VIE", "VNM"],
    "Iraq": ["Irak", "IRQ"],
    "Jordan": ["Jordania", "JOR", "Jordanie", "Jordanien"],
    "Uzbekistan": ["Uzbekistán", "UZB", "Ouzbékistan", "Usbekistan"],
    "Palestine": ["Palestina", "PLE", "PSE"],
    "Bahrain": ["BHR", "Baréin", "Bahreïn"],
    "Oman": ["OMA"],
    "Kuwait": ["KUW", "KWT", "Koweït"],
    "North Korea": ["Corea del Norte", "PRK", "Corée du Nord", "Nordkorea"],
    "Albania": ["ALB", "Albanie", "Albanien"],
    "Bosnia and Herzegovina": ["Bosnia", "BIH", "Bosnie", "Bosnien"],
    "Montenegro": ["MNE", "Monténégro"],
    "North Macedonia": ["Macedonia del Norte", "MKD", "Macédoine du Nord", "Nordmazedonien"],
    "Slovenia": ["Eslovenia", "SVN", "Slovénie", "Slowenien"],
    "Slovakia": ["Eslovaquia", "SVK", "Slovaquie", "Slowakei"],
    "Romania": ["Rumania", "ROU", "Roumanie", "Rumänien"],
    "Bulgaria": ["BUL", "BGR", "Bulgarie", "Bulgarien"],
    "Greece": ["Grecia", "GRE", "Grèce", "Griechenland"],
    "Hungary": ["Hungría", "HUN", "Hongrie", "Ungarn"],
    "Finland": ["Finlandia", "FIN", "Finlande", "Finnland"],
    "Norway": ["Noruega", "NOR", "Norvège", "Norwegen"],
    "Iceland": ["Islandia", "ISL", "Islande", "Island"],
    "Ireland": ["Irlanda", "IRL", "Irlande"],
    "Northern Ireland": ["Irlanda del Norte", "NIR"],
    "Ukraine": ["Ucrania", "UKR"],
    "Russia": ["Rusia", "RUS", "Russie", "Russland"],
    "Georgia": ["GEO", "Géorgie", "Georgien"],
    "Armenia": ["ARM", "Arménie", "Armenien"],
    "Azerbaijan": ["Azerbaiyán", "AZE", "Azerbaïdjan", "Aserbaidschan"],
    "Belarus": ["Bielorrusia", "BLR", "Biélorussie", "Weißrussland"],
    "Luxembourg": ["Luxemburgo", "LUX"],
    "Cyprus": ["Chipre", "CYP", "Chypre", "Zypern"],
    "Malta": ["MLT", "Malte"],
    "Liechtenstein": ["LIE"],
    "Faroe Islands": ["Islas Feroe", "FRO", "Îles Féroé", "Färöer"],
    "Andorra": ["AND", "Andorre"],
    "San Marino": ["SMR", "Saint-Marin"],
    "Gibraltar": ["GIB"],
}

# ── Invertir el mapa: variante → canónico ────────────────────────────────────
_LOOKUP: dict[str, str] = {}

def _normalize_key(name: str) -> str:
    """Normaliza un string para comparación: minúsculas, sin acentos, sin puntos."""
    name = name.strip()
    # Quitar acentos
    nfkd = unicodedata.normalize("NFKD", name)
    name = "".join(c for c in nfkd if not unicodedata.combining(c))
    # Minúsculas, sin puntos ni guiones extras
    name = name.lower().replace(".", "").replace("-", " ").strip()
    name = re.sub(r"\s+", " ", name)
    return name


def _build_lookup() -> None:
    """Construye el diccionario inverso de búsqueda."""
    for canonical, variants in _ALIASES_MAP.items():
        key = _normalize_key(canonical)
        _LOOKUP[key] = canonical
        for variant in variants:
            vkey = _normalize_key(variant)
            _LOOKUP[vkey] = canonical


_build_lookup()


def normalize_team_name(name: str) -> str:
    """
    Normaliza un nombre de equipo a su forma canónica.
    Si no se encuentra en el diccionario, devuelve el nombre
    con capitalización estándar (title-case).
    """
    if not name:
        return name
    key = _normalize_key(name)
    return _LOOKUP.get(key, name.strip().title())


def get_canonical_names() -> list[str]:
    """Devuelve la lista de nombres canónicos disponibles."""
    return sorted(_ALIASES_MAP.keys())
