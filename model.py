

"""
model.py — Motor estadístico Poisson para análisis dual (1X2 + Totales).

Un solo modelo base genera lambdas por equipo, de los cuales se derivan
tanto las probabilidades de ganador como las de líneas de goles.            
"""

import logging
import math
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd
from scipy.stats import poisson

from config import (
    LAMBDA_FLOOR, MAX_GOALS_MATRIX, MAX_GOALS_TOTAL,
    MEDIA_GLOBAL_GOLES, KELLY_FRACCION, MAX_STAKE_PCT,
    EV_MINIMO_METER, EV_MINIMO_MIRAR,
    PROB_MINIMA_METER, PROB_MINIMA_MIRAR,
    LINEAS_GOLES,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. RATINGS DE EQUIPOS
# ═══════════════════════════════════════════════════════════════════════════════

def construir_ratings(resultados_df: pd.DataFrame) -> dict[str, dict]:
    """
    Calcula ratings de ataque y defensa por equipo a partir de resultados.

    Para cada equipo:
      - ataque = GF / PJ
      - defensa = GC / PJ
      - Se aplica piso mínimo de LAMBDA_FLOOR

    Returns:
        dict: {equipo: {pj, gf, gc, ataque, defensa, muestra_limitada}}
    """
    if resultados_df.empty:
        return {}

    equipos: dict[str, dict] = {}

    for _, row in resultados_df.iterrows():
        home = row["HomeTeam"]
        away = row["AwayTeam"]
        fthg = int(row["FTHG"])
        ftag = int(row["FTAG"])

        # Home
        if home not in equipos:
            equipos[home] = {"pj": 0, "gf": 0, "gc": 0}
        equipos[home]["pj"] += 1
        equipos[home]["gf"] += fthg
        equipos[home]["gc"] += ftag

        # Away
        if away not in equipos:
            equipos[away] = {"pj": 0, "gf": 0, "gc": 0}
        equipos[away]["pj"] += 1
        equipos[away]["gf"] += ftag
        equipos[away]["gc"] += fthg

    # Calcular tasas
    for team, stats in equipos.items():
        pj = stats["pj"]
        if pj > 0:
            stats["ataque"] = max(stats["gf"] / pj, LAMBDA_FLOOR)
            stats["defensa"] = max(stats["gc"] / pj, LAMBDA_FLOOR)
        else:
            stats["ataque"] = MEDIA_GLOBAL_GOLES
            stats["defensa"] = MEDIA_GLOBAL_GOLES

        stats["muestra_limitada"] = pj < 3

    logger.info(f"Ratings calculados para {len(equipos)} equipos")
    return equipos


# ═══════════════════════════════════════════════════════════════════════════════
# 2. CÁLCULO DE LAMBDAS
# ═══════════════════════════════════════════════════════════════════════════════

def calcular_lambdas(
    att_h: float, def_h: float,
    att_a: float, def_a: float,
    media_global: float | None = None,
) -> tuple[float, float]:
    """
    Calcula las lambdas (goles esperados) para cada equipo.

    lambda_home = att_home * def_away * factor_cancha
    lambda_away = att_away * def_home

    Se normaliza contra la media global si se proporciona.
    Se aplica piso mínimo.
    """
    if media_global is None:
        media_global = MEDIA_GLOBAL_GOLES

    # Factor de casa: +10% para el local
    home_advantage = 1.10

    lambda_home = att_h * def_a * home_advantage
    lambda_away = att_a * def_h

    # Normalizar para que la media sea consistente
    avg = (lambda_home + lambda_away) / 2
    if avg > 0:
        scale = media_global / avg
        lambda_home *= scale
        lambda_away *= scale

    # Pisos
    lambda_home = max(lambda_home, LAMBDA_FLOOR)
    lambda_away = max(lambda_away, LAMBDA_FLOOR)

    return round(lambda_home, 4), round(lambda_away, 4)


# ═══════════════════════════════════════════════════════════════════════════════
# 3. MATRIZ DE SCORES
# ═══════════════════════════════════════════════════════════════════════════════

def score_matrix(
    lambda_home: float, lambda_away: float,
    max_goals: int = MAX_GOALS_MATRIX,
) -> np.ndarray:
    """
    Genera la matriz de probabilidades conjuntas P(home=i, away=j).
    Asume independencia entre goles (Poisson bivariado simple).
    """
    home_probs = np.array([poisson.pmf(i, lambda_home) for i in range(max_goals + 1)])
    away_probs = np.array([poisson.pmf(j, lambda_away) for j in range(max_goals + 1)])
    matrix = np.outer(home_probs, away_probs)
    return matrix


# ═══════════════════════════════════════════════════════════════════════════════
# 4. PROBABILIDADES 1X2
# ═══════════════════════════════════════════════════════════════════════════════

def probs_1x2(matrix: np.ndarray) -> dict[str, float]:
    """
    Calcula P(Home), P(Draw), P(Away) a partir de la matriz de scores.
    """
    n = matrix.shape[0]
    home_win = 0.0
    draw = 0.0
    away_win = 0.0

    for i in range(n):
        for j in range(n):
            if i > j:
                home_win += matrix[i, j]
            elif i == j:
                draw += matrix[i, j]
            else:
                away_win += matrix[i, j]

    total = home_win + draw + away_win
    if total > 0:
        home_win /= total
        draw /= total
        away_win /= total

    return {
        "Home": round(home_win, 6),
        "Draw": round(draw, 6),
        "Away": round(away_win, 6),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 5. MARCADOR MÁS PROBABLE
# ═══════════════════════════════════════════════════════════════════════════════

def marcador_mas_probable(matrix: np.ndarray) -> dict:
    """
    Encuentra el scoreline con mayor probabilidad.
    """
    idx = np.unravel_index(np.argmax(matrix), matrix.shape)
    return {
        "home_goals": int(idx[0]),
        "away_goals": int(idx[1]),
        "prob": round(float(matrix[idx]), 6),
        "score": f"{idx[0]}-{idx[1]}",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 6. PROBABILIDADES DE GOLES TOTALES
# ═══════════════════════════════════════════════════════════════════════════════

def total_goals_probs(
    lambda_home: float, lambda_away: float,
    max_goals: int = MAX_GOALS_TOTAL,
) -> dict[int, float]:
    """
    Calcula la distribución de probabilidad del total de goles.
    P(total = k) para k = 0..max_goals.

    Usa convolución de las dos distribuciones Poisson.
    """
    lambda_total = lambda_home + lambda_away
    probs = {}
    for k in range(max_goals + 1):
        probs[k] = poisson.pmf(k, lambda_total)
    return probs


def prob_over(lambda_total: float, line: float) -> float:
    """P(total > line). Para line=2.5, calcula P(total >= 3)."""
    threshold = int(math.ceil(line))
    return 1.0 - poisson.cdf(threshold - 1, lambda_total)


def prob_under(lambda_total: float, line: float) -> float:
    """P(total <= line). Para line=2.5, calcula P(total <= 2)."""
    threshold = int(math.floor(line))
    return poisson.cdf(threshold, lambda_total)


# ═══════════════════════════════════════════════════════════════════════════════
# 7. FUNCIONES AUXILIARES DE APUESTAS
# ═══════════════════════════════════════════════════════════════════════════════

def fair_odds(prob: float) -> float | None:
    """Calcula la cuota justa sin margen. 1/prob."""
    if prob > 0:
        return round(1.0 / prob, 4)
    return None


def implied_prob(odds: float) -> float | None:
    """Calcula la probabilidad implícita de un momio decimal. 1/odds."""
    if odds > 0:
        return round(1.0 / odds, 6)
    return None


def expected_value(prob_real: float, odds: float) -> float:
    """Calcula el valor esperado: prob * odds - 1."""
    return round(prob_real * odds - 1, 6)


def kelly_fraction(prob_real: float, odds: float, frac: float = KELLY_FRACCION) -> float:
    """
    Calcula la fracción de Kelly (fraccional).
    f = (p * (b + 1) - 1) / b * frac
    """
    b = odds - 1
    if b <= 0:
        return 0.0
    f = (prob_real * (b + 1) - 1) / b
    return max(0.0, round(f * frac, 6))


def clasificar_senal(ev: float, prob_real: float) -> str:
    """
    Clasifica la señal del pick:
    - METER: EV >= 0.10 y prob >= 0.55
    - MIRAR: EV >= 0.04 y prob >= 0.48
    - PASAR: cualquier otro caso
    """
    if ev >= EV_MINIMO_METER and prob_real >= PROB_MINIMA_METER:
        return "METER"
    elif ev >= EV_MINIMO_MIRAR and prob_real >= PROB_MINIMA_MIRAR:
        return "MIRAR"
    return "PASAR"


def calcular_stake(kelly: float, bank: float) -> float:
    """
    Calcula el stake sugerido en MXN.
    Capado al MAX_STAKE_PCT del bank.
    """
    stake = kelly * bank
    max_stake = bank * MAX_STAKE_PCT
    return round(min(stake, max_stake), 2)


# ═══════════════════════════════════════════════════════════════════════════════
# 8. GENERADORES DE PICKS
# ═══════════════════════════════════════════════════════════════════════════════

def generar_pick_1x2(
    partido_id: int,
    probs: dict[str, float],
    odds_por_casa: list[dict],
    bank: float,
    status_override: str = "",
) -> dict:
    """
    Genera el pick 1X2 para un partido.

    Args:
        partido_id: ID del partido
        probs: {Home: p, Draw: p, Away: p} del modelo
        odds_por_casa: lista de {casa, odds_home, odds_draw, odds_away}
        bank: balance actual
        status_override: Si se provee, fuerza el pick a ser inválido con esta razón.

    Returns:
        dict con todos los campos del pick
    """
    best_pick = None
    best_ev = -999.0

    for outcome in ["Home", "Draw", "Away"]:
        prob = probs[outcome]
        if prob <= 0:
            continue

        # Encontrar la mejor cuota entre casas para este outcome
        best_odds = 0.0
        best_casa = ""
        for o in odds_por_casa:
            key = f"odds_{outcome.lower()}"
            if outcome == "Home":
                key = "odds_home"
            elif outcome == "Draw":
                key = "odds_draw"
            else:
                key = "odds_away"

            val = o.get(key, 0)
            if val and val > best_odds:
                best_odds = val
                best_casa = o.get("casa", "")

        if best_odds <= 1.0:
            continue

        ev = expected_value(prob, best_odds)
        if ev > best_ev:
            best_ev = ev
            imp_prob = implied_prob(best_odds) or 0
            k = kelly_fraction(prob, best_odds)
            stake = calcular_stake(k, bank)
            senal = clasificar_senal(ev, prob)
            fo = fair_odds(prob)

            best_pick = {
                "partido_id": partido_id,
                "fecha_generacion": datetime.now().isoformat(),
                "pick": outcome,
                "prob_real": round(prob, 6),
                "prob_implicita": round(imp_prob, 6),
                "cuota_mejor": round(best_odds, 4),
                "cuota_justa": fo,
                "casa_mejor": best_casa,
                "edge": round(prob - imp_prob, 6) if imp_prob else 0.0,
                "ev": round(ev, 6),
                "kelly": round(k, 6),
                "senal": senal,
                "stake_sugerido": stake,
                "status": "OK",
            }

    # Si no hay pick con EV positivo, o no hay cuotas
    if best_pick is None:
        fav = max(probs, key=probs.get) if probs else "Home"
        best_pick = {
            "partido_id": partido_id,
            "fecha_generacion": datetime.now().isoformat(),
            "pick": fav,
            "prob_real": round(probs.get(fav, 0), 6),
            "prob_implicita": 0.0,
            "cuota_mejor": 0.0,
            "cuota_justa": fair_odds(probs.get(fav, 0)) if probs else 0.0,
            "casa_mejor": "",
            "edge": 0.0,
            "ev": 0.0,
            "kelly": 0.0,
            "senal": "NO BET",
            "stake_sugerido": 0.0,
            "status": "NO_REAL_ODDS" if not odds_por_casa else "NO_VALUE",
        }

    # Sobrescribir si hay status forzado (ej. sin muestra suficiente)
    if status_override:
        best_pick["senal"] = "NO BET"
        best_pick["stake_sugerido"] = 0.0
        best_pick["status"] = status_override

    # Sobrescribir si no hay bank
    if bank <= 0 and best_pick["senal"] in ("METER", "MIRAR"):
        best_pick["senal"] = "NO BET"
        best_pick["stake_sugerido"] = 0.0
        best_pick["status"] = "NO_BANK"

    return best_pick


def generar_picks_totals(
    partido_id: int,
    lambda_home: float,
    lambda_away: float,
    totals_por_casa: list[dict],
    bank: float,
    lineas: list[float] | None = None,
    status_override: str = "",
) -> list[dict]:
    """
    Genera picks de totales para un partido, para cada línea.

    Args:
        partido_id: ID del partido
        lambda_home, lambda_away: goles esperados
        totals_por_casa: lista de {casa, linea, odds_over, odds_under}
        bank: balance actual
        lineas: líneas a evaluar (default: LINEAS_GOLES)
        status_override: Si se provee, fuerza a NO BET con esta razón.

    Returns:
        lista de picks (uno por línea, el mejor lado)
    """
    if lineas is None:
        lineas = LINEAS_GOLES

    lambda_total = lambda_home + lambda_away
    picks = []

    for line in lineas:
        p_over = prob_over(lambda_total, line)
        p_under = prob_under(lambda_total, line)

        # Buscar mejores cuotas por lado
        best_over_odds = 0.0
        best_over_casa = ""
        best_under_odds = 0.0
        best_under_casa = ""

        for t in totals_por_casa:
            if abs(t.get("linea", 0) - line) < 0.01:
                if t.get("odds_over", 0) > best_over_odds:
                    best_over_odds = t["odds_over"]
                    best_over_casa = t.get("casa", "")
                if t.get("odds_under", 0) > best_under_odds:
                    best_under_odds = t["odds_under"]
                    best_under_casa = t.get("casa", "")

        # Evaluar Over
        ev_over = expected_value(p_over, best_over_odds) if best_over_odds > 1 else -1
        ev_under = expected_value(p_under, best_under_odds) if best_under_odds > 1 else -1

        # Elegir el mejor lado
        if ev_over >= ev_under:
            lado = "Over"
            prob = p_over
            best_odds = best_over_odds
            best_casa = best_over_casa
            ev = ev_over
        else:
            lado = "Under"
            prob = p_under
            best_odds = best_under_odds
            best_casa = best_under_casa
            ev = ev_under

        imp = implied_prob(best_odds) if best_odds > 1 else 0
        k = kelly_fraction(prob, best_odds) if best_odds > 1 else 0
        stake = calcular_stake(k, bank) if best_odds > 1 else 0
        senal = clasificar_senal(ev, prob) if best_odds > 1 else "PASAR"
        fo = fair_odds(prob)

        status = "OK"
        if best_odds <= 1:
            senal = "NO BET"
            status = "NO_REAL_ODDS"
            stake = 0.0
            
        if status_override:
            senal = "NO BET"
            status = status_override
            stake = 0.0
            
        if bank <= 0 and senal in ("METER", "MIRAR"):
            senal = "NO BET"
            status = "NO_BANK"
            stake = 0.0

        picks.append({
            "partido_id": partido_id,
            "fecha_generacion": datetime.now().isoformat(),
            "linea": line,
            "lado": lado,
            "prob_real": round(prob, 6),
            "prob_implicita": round(imp, 6) if imp else 0.0,
            "cuota_mejor": round(best_odds, 4) if best_odds > 1 else 0.0,
            "cuota_justa": fo,
            "casa_mejor": best_casa,
            "edge": round(prob - (imp or 0), 6),
            "ev": round(ev, 6) if ev > -1 else 0.0,
            "kelly": round(k, 6),
            "senal": senal,
            "stake_sugerido": round(stake, 2),
            "status": status,
            # Extras para el dashboard
            "prob_over": round(p_over, 6),
            "prob_under": round(p_under, 6),
            "best_over_odds": round(best_over_odds, 4) if best_over_odds > 1 else None,
            "best_under_odds": round(best_under_odds, 4) if best_under_odds > 1 else None,
            "fair_over": fair_odds(p_over),
            "fair_under": fair_odds(p_under),
        })

    return picks


# ═══════════════════════════════════════════════════════════════════════════════
# 9. ANÁLISIS COMPLETO DE UN PARTIDO
# ═══════════════════════════════════════════════════════════════════════════════

def analizar_partido(
    partido_id: int,
    local: str,
    visita: str,
    ratings: dict[str, dict],
    odds_1x2: list[dict],
    totals: list[dict],
    bank: float,
) -> dict:
    """
    Ejecuta el análisis completo de un partido:
    - Calcula lambdas
    - Genera matriz de scores
    - Calcula 1X2
    - Calcula totales
    - Genera picks para ambos mercados

    Returns:
        dict con toda la info del análisis
    """
    # Obtener ratings (defaults si equipo desconocido)
    default_rating = {"ataque": MEDIA_GLOBAL_GOLES, "defensa": MEDIA_GLOBAL_GOLES,
                      "pj": 0, "gf": 0, "gc": 0, "muestra_limitada": True}
    r_home = ratings.get(local, default_rating)
    r_away = ratings.get(visita, default_rating)

    # Lambdas
    lh, la = calcular_lambdas(
        r_home["ataque"], r_home["defensa"],
        r_away["ataque"], r_away["defensa"],
    )

    # Matriz
    matrix = score_matrix(lh, la)

    # 1X2
    p1x2 = probs_1x2(matrix)

    # Marcador más probable
    best_score = marcador_mas_probable(matrix)

    # Total esperado
    lambda_total = lh + la

    # Determinar status general por muestra
    muestra_limitada = r_home.get("muestra_limitada", True) or r_away.get("muestra_limitada", True)
    status_override = "INSUFFICIENT_SAMPLE" if muestra_limitada else ""

    # Picks 1X2
    pick_1x2 = generar_pick_1x2(partido_id, p1x2, odds_1x2, bank, status_override)

    # Picks totales
    picks_tot = generar_picks_totals(partido_id, lh, la, totals, bank, None, status_override)

    return {
        "partido_id": partido_id,
        "local": local,
        "visita": visita,
        "lambda_home": lh,
        "lambda_away": la,
        "lambda_total": round(lambda_total, 4),
        "probs_1x2": p1x2,
        "marcador_probable": best_score,
        "pick_1x2": pick_1x2,
        "picks_totals": picks_tot,
        "rating_home": r_home,
        "rating_away": r_away,
        "muestra_limitada": muestra_limitada,
    }
