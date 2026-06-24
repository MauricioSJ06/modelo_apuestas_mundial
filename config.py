
"""
config.py — Configuración centralizada del proyecto.
Carga variables desde .env y expone constantes tipadas.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Cargar .env ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# ── APIs ─────────────────────────────────────────────────────────────────────
ODDSAPIKEY: str = os.getenv("ODDSAPIKEY", "")
ODDSAPIBASEURL: str = os.getenv("ODDSAPIBASEURL", "https://api.the-odds-api.com/v4/")

FOOTBALL_DATA_API_KEY: str = os.getenv("FOOTBALL_DATA_API_KEY", "")
FOOTBALL_DATA_BASE_URL: str = os.getenv("FOOTBALL_DATA_BASE_URL", "https://api.football-data.org/v4/")

# ── Bank / Apuestas ──────────────────────────────────────────────────────────
BANK_INICIAL_MXN: float = float(os.getenv("BANK_DEFAULT", "1000.0"))
KELLY_FRACCION: float = float(os.getenv("KELLY_FRACCION", "0.25"))
EV_MINIMO_METER: float = float(os.getenv("EV_MINIMO_METER", "0.10"))
EV_MINIMO_MIRAR: float = float(os.getenv("EV_MINIMO_MIRAR", "0.04"))
PROB_MINIMA_METER: float = float(os.getenv("PROB_MINIMA_METER", "0.55"))
PROB_MINIMA_MIRAR: float = float(os.getenv("PROB_MINIMA_MIRAR", "0.48"))
MAX_STAKE_PCT: float = float(os.getenv("MAX_STAKE_PCT", "0.05"))

# ── Zona horaria ─────────────────────────────────────────────────────────────
TIMEZONE: str = os.getenv("TIMEZONE", "America/Mexico_City")

# ── Base de datos ─────────────────────────────────────────────────────────────
DB_PATH: str = os.getenv("DB_PATH", str(BASE_DIR / "data" / "mundial.db"))

# ── Rutas de datos ───────────────────────────────────────────────────────────
DATA_DIR: Path = BASE_DIR / "data"
RESULTADOS_CSV: Path = DATA_DIR / "resultados.csv"
PARTIDOS_CSV: Path = DATA_DIR / "partidos.csv"

# ── Casas de apuestas ────────────────────────────────────────────────────────
# Cada entrada contiene: nombre, URL de Mundial, y selectores CSS (editables).
BOOKMAKERS: list[dict] = [
    {
        "name": "Caliente.mx",
        "base_url": "https://www.caliente.mx/deportes/futbol/copa-del-mundo",
        "odds_container": ".event-card",
        "team_selector": ".participant-name",
        "odds_selector": ".odds-value",
        "totals_selector": ".totals-market",
    },
    {
        "name": "Betsson.mx",
        "base_url": "https://www.betsson.mx/apuestas/futbol/copa-del-mundo",
        "odds_container": ".match-event",
        "team_selector": ".team-name",
        "odds_selector": ".odd-value",
        "totals_selector": ".total-goals",
    },
    {
        "name": "1xBet MX",
        "base_url": "https://1xbet.mx/line/football/world-cup",
        "odds_container": ".c-events__item",
        "team_selector": ".c-events__team",
        "odds_selector": ".c-bets__bet",
        "totals_selector": ".c-bets__inner",
    },
    {
        "name": "Codere MX",
        "base_url": "https://www.codere.mx/deportes/futbol/copa-del-mundo",
        "odds_container": ".event-row",
        "team_selector": ".event-name",
        "odds_selector": ".bet-button",
        "totals_selector": ".market-totals",
    },
    {
        "name": "Betboom MX",
        "base_url": "https://betboom.mx/sports/football/world-cup",
        "odds_container": ".sport-event",
        "team_selector": ".team",
        "odds_selector": ".coefficient",
        "totals_selector": ".market-total",
    },
]

# ── Líneas de goles a monitorear ─────────────────────────────────────────────
LINEAS_GOLES: list[float] = [1.5, 2.5, 3.5, 4.5]

# ── Modelo ────────────────────────────────────────────────────────────────────
LAMBDA_FLOOR: float = 0.35          # Piso mínimo para lambdas
MAX_GOALS_MATRIX: int = 8           # Máximo de goles para la matriz de scores
MAX_GOALS_TOTAL: int = 12           # Máximo de goles para distribución total
MEDIA_GLOBAL_GOLES: float = 1.30    # Media global de goles por equipo por partido

# ── Logs ──────────────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
