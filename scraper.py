"""
scraper.py — Scraping de momios desde casas de apuestas.

Usa Cloudflare Browser Rendering REST API como capa principal.
Estrategia: /json → /scrape → render HTML + BeautifulSoup.
"""

import asyncio
import json
import logging
import re
from datetime import datetime
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from config import CF_BASE_URL, CF_API_TOKEN, BOOKMAKERS, LINEAS_GOLES
from aliases import normalize_team_name
from database import (
    insert_odds_1x2, insert_totals, log_scraper_run,
    get_all_partidos,
)

logger = logging.getLogger(__name__)

# ── Timeouts ──────────────────────────────────────────────────────────────────
TIMEOUT = httpx.Timeout(60.0, connect=15.0)
MAX_RETRIES = 2


# ═══════════════════════════════════════════════════════════════════════════════
# CLOUDFLARE BROWSER RENDERING
# ═══════════════════════════════════════════════════════════════════════════════

async def _cf_headers() -> dict:
    """Headers para Cloudflare API."""
    return {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type": "application/json",
    }


async def _cf_json_extract(url: str, prompt: str) -> dict | None:
    """
    Usa Cloudflare Browser Rendering /json para extraer datos estructurados.
    """
    if not CF_API_TOKEN:
        logger.warning("CF_API_TOKEN no configurado. Saltando /json.")
        return None

    endpoint = f"{CF_BASE_URL}/json"
    payload = {
        "url": url,
        "prompt": prompt,
        "timeout": 45000,
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.post(endpoint, json=payload, headers=await _cf_headers())
            if resp.status_code == 200:
                data = resp.json()
                logger.info(f"CF /json OK para {url}")
                return data
            else:
                logger.warning(f"CF /json falló ({resp.status_code}) para {url}")
                return None
    except Exception as e:
        logger.error(f"CF /json error para {url}: {e}")
        return None


async def _cf_scrape(url: str, selectors: dict) -> str | None:
    """
    Usa Cloudflare Browser Rendering /scrape para obtener contenido.
    """
    if not CF_API_TOKEN:
        return None

    endpoint = f"{CF_BASE_URL}/scrape"
    payload = {
        "url": url,
        "elements": [
            {"selector": selectors.get("odds_container", "body")},
        ],
        "timeout": 45000,
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.post(endpoint, json=payload, headers=await _cf_headers())
            if resp.status_code == 200:
                data = resp.json()
                logger.info(f"CF /scrape OK para {url}")
                return json.dumps(data)
            else:
                logger.warning(f"CF /scrape falló ({resp.status_code}) para {url}")
                return None
    except Exception as e:
        logger.error(f"CF /scrape error para {url}: {e}")
        return None


async def _cf_render_html(url: str) -> str | None:
    """
    Renderiza la página completa con Cloudflare y devuelve HTML.
    Último recurso de fallback.
    """
    if not CF_API_TOKEN:
        return None

    endpoint = f"{CF_BASE_URL}/content"
    payload = {
        "url": url,
        "timeout": 45000,
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.post(endpoint, json=payload, headers=await _cf_headers())
            if resp.status_code == 200:
                logger.info(f"CF /content OK para {url}")
                return resp.text
            else:
                logger.warning(f"CF /content falló ({resp.status_code}) para {url}")
                return None
    except Exception as e:
        logger.error(f"CF /content error para {url}: {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# PARSEO DE DATOS
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_json_response(data: dict | list) -> list[dict]:
    """
    Parsea la respuesta JSON de Cloudflare /json.
    Espera una estructura con partidos, odds 1X2 y totales.
    """
    partidos = []

    # Si es un dict con clave 'matches' o 'events'
    if isinstance(data, dict):
        items = data.get("matches") or data.get("events") or data.get("data") or []
    elif isinstance(data, list):
        items = data
    else:
        return []

    for item in items:
        try:
            match = {
                "home_team": normalize_team_name(
                    item.get("homeTeam") or item.get("home_team") or item.get("home", "")
                ),
                "away_team": normalize_team_name(
                    item.get("awayTeam") or item.get("away_team") or item.get("away", "")
                ),
                "date": item.get("date", ""),
                "odds_1x2": {},
                "totals": [],
            }

            # Odds 1X2
            odds = item.get("odds") or item.get("odds_1x2") or {}
            if isinstance(odds, dict):
                match["odds_1x2"] = {
                    "odds_home": _safe_float(odds.get("home") or odds.get("1")),
                    "odds_draw": _safe_float(odds.get("draw") or odds.get("X") or odds.get("x")),
                    "odds_away": _safe_float(odds.get("away") or odds.get("2")),
                }

            # Totales
            totals = item.get("totals") or item.get("total_goals") or []
            if isinstance(totals, list):
                for t in totals:
                    match["totals"].append({
                        "linea": _safe_float(t.get("line") or t.get("linea")),
                        "odds_over": _safe_float(t.get("over") or t.get("odds_over")),
                        "odds_under": _safe_float(t.get("under") or t.get("odds_under")),
                    })

            if match["home_team"] and match["away_team"]:
                partidos.append(match)
        except Exception as e:
            logger.warning(f"Error parseando item: {e}")
            continue

    return partidos


def _parse_html_response(html: str, selectors: dict) -> list[dict]:
    """
    Parsea HTML renderizado con BeautifulSoup usando los selectores configurados.
    """
    partidos = []

    try:
        soup = BeautifulSoup(html, "lxml")
        containers = soup.select(selectors.get("odds_container", ".event"))

        for container in containers:
            teams = container.select(selectors.get("team_selector", ".team-name"))
            odds_els = container.select(selectors.get("odds_selector", ".odds-value"))

            if len(teams) >= 2 and len(odds_els) >= 3:
                match = {
                    "home_team": normalize_team_name(teams[0].get_text(strip=True)),
                    "away_team": normalize_team_name(teams[1].get_text(strip=True)),
                    "odds_1x2": {
                        "odds_home": _safe_float(odds_els[0].get_text(strip=True)),
                        "odds_draw": _safe_float(odds_els[1].get_text(strip=True)),
                        "odds_away": _safe_float(odds_els[2].get_text(strip=True)),
                    },
                    "totals": [],
                }

                # Intentar parsear totales
                totals_els = container.select(selectors.get("totals_selector", ".totals"))
                for tel in totals_els:
                    values = tel.select(".value, .odds-value, span")
                    if len(values) >= 3:
                        match["totals"].append({
                            "linea": _safe_float(values[0].get_text(strip=True)),
                            "odds_over": _safe_float(values[1].get_text(strip=True)),
                            "odds_under": _safe_float(values[2].get_text(strip=True)),
                        })

                partidos.append(match)
    except Exception as e:
        logger.error(f"Error parseando HTML: {e}")

    return partidos


def _safe_float(value) -> float:
    """Convierte un valor a float de forma segura."""
    if value is None:
        return 0.0
    try:
        if isinstance(value, str):
            value = value.replace(",", ".").strip()
        return float(value)
    except (ValueError, TypeError):
        return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# SCRAPING POR CASA
# ═══════════════════════════════════════════════════════════════════════════════

async def scrape_bookmaker(bookmaker: dict) -> list[dict]:
    """
    Scrapea una casa de apuestas con la estrategia de fallback:
    1. /json con prompt
    2. /scrape con selectores
    3. render HTML + BeautifulSoup
    """
    name = bookmaker["name"]
    url = bookmaker["base_url"]
    selectors = {k: bookmaker[k] for k in bookmaker if k.endswith("_selector") or k == "odds_container"}

    logger.info(f"Iniciando scraping de {name} ({url})")
    partidos = []

    # Intento 1: /json
    prompt = (
        "Extract all football/soccer World Cup match odds. "
        "For each match return: homeTeam, awayTeam, date, "
        "odds (home, draw, away for 1X2 market), "
        "and totals array with objects containing line, over, under "
        "for total goals markets (1.5, 2.5, 3.5, 4.5). "
        "Return as JSON array of matches."
    )
    json_data = await _cf_json_extract(url, prompt)
    if json_data:
        partidos = _parse_json_response(json_data)
        if partidos:
            await log_scraper_run(name, url, "OK_JSON", len(partidos), "Extraído vía /json")
            logger.info(f"{name}: {len(partidos)} partidos vía /json")
            return _tag_source(partidos, name, url)

    # Intento 2: /scrape
    scrape_data = await _cf_scrape(url, selectors)
    if scrape_data:
        try:
            parsed = json.loads(scrape_data)
            partidos = _parse_json_response(parsed)
            if partidos:
                await log_scraper_run(name, url, "OK_SCRAPE", len(partidos), "Extraído vía /scrape")
                logger.info(f"{name}: {len(partidos)} partidos vía /scrape")
                return _tag_source(partidos, name, url)
        except Exception:
            pass

    # Intento 3: render HTML
    html = await _cf_render_html(url)
    if html:
        partidos = _parse_html_response(html, selectors)
        if partidos:
            await log_scraper_run(name, url, "OK_HTML", len(partidos), "Extraído vía HTML render")
            logger.info(f"{name}: {len(partidos)} partidos vía HTML")
            return _tag_source(partidos, name, url)

    # Falló todo
    await log_scraper_run(name, url, "FAILED", 0, "Todos los métodos fallaron")
    logger.warning(f"{name}: No se pudieron extraer datos")
    return []


def _tag_source(partidos: list[dict], casa: str, url: str) -> list[dict]:
    """Agrega casa y source_url a cada partido."""
    for p in partidos:
        p["casa"] = casa
        p["source_url"] = url
    return partidos


# ═══════════════════════════════════════════════════════════════════════════════
# SCRAPING COMPLETO
# ═══════════════════════════════════════════════════════════════════════════════

async def scrape_all_bookmakers() -> list[dict]:
    """
    Scrapea todas las casas en paralelo.
    Devuelve la lista consolidada de partidos con odds.
    """
    logger.info(f"Iniciando scraping de {len(BOOKMAKERS)} casas...")
    start = datetime.now()

    tasks = [scrape_bookmaker(bm) for bm in BOOKMAKERS]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_partidos = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            logger.error(f"Error en {BOOKMAKERS[i]['name']}: {result}")
            await log_scraper_run(
                BOOKMAKERS[i]["name"], BOOKMAKERS[i]["base_url"],
                "ERROR", 0, str(result),
            )
        elif isinstance(result, list):
            all_partidos.extend(result)

    elapsed = (datetime.now() - start).total_seconds()
    logger.info(f"Scraping completado en {elapsed:.1f}s. Total: {len(all_partidos)} registros.")

    return all_partidos


async def save_scraped_odds(scraped: list[dict]) -> dict:
    """
    Guarda las odds scrapeadas en la base de datos.
    Intenta hacer match con partidos existentes por nombre de equipo.
    """
    partidos_db = await get_all_partidos()
    saved_1x2 = 0
    saved_totals = 0
    unmatched = []

    for item in scraped:
        home = normalize_team_name(item.get("home_team", ""))
        away = normalize_team_name(item.get("away_team", ""))
        casa = item.get("casa", "")
        source = item.get("source_url", "")

        # Buscar match en DB
        partido_id = None
        for p in partidos_db:
            if p["local"] == home and p["visita"] == away:
                partido_id = p["id"]
                break

        if not partido_id:
            unmatched.append(f"{home} vs {away} ({casa})")
            continue

        # Guardar 1X2
        odds = item.get("odds_1x2", {})
        if odds.get("odds_home") and odds.get("odds_draw") and odds.get("odds_away"):
            await insert_odds_1x2(
                partido_id, casa,
                odds["odds_home"], odds["odds_draw"], odds["odds_away"],
                source,
            )
            saved_1x2 += 1

        # Guardar totales
        for t in item.get("totals", []):
            if t.get("linea") and t.get("odds_over") and t.get("odds_under"):
                await insert_totals(
                    partido_id, casa,
                    t["linea"], t["odds_over"], t["odds_under"],
                    source,
                )
                saved_totals += 1

    if unmatched:
        logger.warning(f"Partidos no encontrados en DB: {unmatched[:10]}")

    return {
        "saved_1x2": saved_1x2,
        "saved_totals": saved_totals,
        "unmatched": len(unmatched),
    }


async def refresh_odds() -> dict:
    """
    Pipeline completo: scrape → save → retorna resumen.
    """
    scraped = await scrape_all_bookmakers()
    if scraped:
        result = await save_scraped_odds(scraped)
        return result
    return {"saved_1x2": 0, "saved_totals": 0, "unmatched": 0, "note": "No data scraped"}
