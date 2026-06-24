"""
utils.py — Utilidades generales: fechas, formatos, carga de CSV.
"""

import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd

from config import TIMEZONE, RESULTADOS_CSV, PARTIDOS_CSV
from aliases import normalize_team_name

logger = logging.getLogger(__name__)

# ── Zona horaria CDMX (UTC-6) ────────────────────────────────────────────────
# Usamos offset fijo para evitar dependencia de pytz/zoneinfo en Windows
CDMX_OFFSET = timezone(timedelta(hours=-6))


def now_cdmx() -> datetime:
    """Devuelve la fecha/hora actual en CDMX."""
    return datetime.now(CDMX_OFFSET)


def today_str() -> str:
    """Devuelve la fecha de hoy en formato YYYY-MM-DD (zona CDMX)."""
    return now_cdmx().strftime("%Y-%m-%d")


def format_mxn(amount: float) -> str:
    """Formatea un monto como MXN."""
    return f"${amount:,.2f} MXN"


def format_pct(value: float) -> str:
    """Formatea un valor como porcentaje."""
    return f"{value * 100:.1f}%"


def format_odds(odds: float) -> str:
    """Formatea un momio decimal."""
    return f"{odds:.2f}"


async def load_resultados_from_db() -> pd.DataFrame:
    """
    Carga resultados históricos desde la BD.
    Retorna un DataFrame compatible con el modelo.
    """
    from database import get_partidos
    partidos = await get_partidos(estado="finalizado")
    
    # Filtrar solo reales si es estricto, o usar todo lo que esté en DB finalizado.
    # El usuario pide 100% real:
    reales = [p for p in partidos if p.get("is_real_data", False)]
    
    if not reales:
        logger.warning("No hay resultados reales en DB. Retornando DataFrame vacío.")
        return pd.DataFrame(columns=[
            "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Date", "Group", "total_goles"
        ])
    
    data = []
    for p in reales:
        data.append({
            "HomeTeam": p["local"],
            "AwayTeam": p["visita"],
            "FTHG": p["goles_local"] or 0,
            "FTAG": p["goles_visita"] or 0,
            "Date": p["fecha"],
            "Group": p.get("grupo", ""),
            "total_goles": p.get("total_goles") or ((p["goles_local"] or 0) + (p["goles_visita"] or 0))
        })
        
    df = pd.DataFrame(data)
    logger.info(f"Cargados {len(df)} resultados reales desde DB")
    return df


def compute_stats_from_history(history: list[dict]) -> dict:
    """
    Calcula estadísticas de rendimiento a partir del historial de picks.
    """
    if not history:
        return {
            "total": 0, "ganadas": 0, "perdidas": 0, "pendientes": 0,
            "roi": 0.0, "yield_pct": 0.0, "ganancia_neta": 0.0,
            "stake_total": 0.0,
        }

    ganadas = sum(1 for p in history if p.get("resultado") == "ganada")
    perdidas = sum(1 for p in history if p.get("resultado") == "perdida")
    pendientes = sum(1 for p in history if not p.get("resultado"))

    ganancia_neta = sum(p.get("ganancia", 0) or 0 for p in history)
    stake_total = sum(p.get("stake_sugerido", 0) or 0 for p in history if p.get("resultado"))

    roi = (ganancia_neta / stake_total * 100) if stake_total > 0 else 0.0
    yield_pct = (ganancia_neta / len([p for p in history if p.get("resultado")])) if any(p.get("resultado") for p in history) else 0.0

    return {
        "total": len(history),
        "ganadas": ganadas,
        "perdidas": perdidas,
        "pendientes": pendientes,
        "roi": round(roi, 2),
        "yield_pct": round(yield_pct, 2),
        "ganancia_neta": round(ganancia_neta, 2),
        "stake_total": round(stake_total, 2),
    }
