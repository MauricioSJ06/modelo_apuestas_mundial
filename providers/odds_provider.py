import httpx
import logging
from datetime import datetime
from config import ODDSAPIKEY, ODDSAPIBASEURL
from providers.cache_provider import get_cache, set_cache
from database import upsert_partido, insert_odds_1x2, insert_totals
from aliases import normalize_team_name

logger = logging.getLogger(__name__)

async def fetch_odds():
    """
    Obtiene las cuotas de The Odds API y las inserta en la BD.
    Utiliza el caché si la API falla.
    """
    if not ODDSAPIKEY:
        logger.error("❌ ODDSAPIKEY no configurada. Abortando obtención de cuotas.")
        return {"status": "error", "message": "Missing API Key", "from_cache": False}

    # Limpiar base url por si termina en /
    base_url = ODDSAPIBASEURL.rstrip("/")
    url = f"{base_url}/sports/soccer_fifa_world_cup/odds"
    params = {
        "apiKey": ODDSAPIKEY,
        "regions": "eu,us",
        "markets": "h2h,totals",
        "oddsFormat": "decimal"
    }

    from_cache = False
    try:
        logger.info(f"Conectando a The Odds API: {url}")
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, params=params, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            await set_cache("odds_api_latest", {"data": data, "error": None})
            logger.info("✅ The Odds API consultada con éxito y resultados guardados en caché.")
    except Exception as e:
        logger.error(f"❌ Error consultando The Odds API: {e}")
        cached = await get_cache("odds_api_latest")
        if cached and "data" in cached:
            logger.warning("⚠️ Usando caché de The Odds API debido a falla de conexión.")
            data = cached["data"]
            from_cache = True
            # Update cache to track the latest error
            await set_cache("odds_api_latest", {"data": data, "error": str(e)})
        else:
            return {"status": "error", "message": str(e), "from_cache": False}

    saved_1x2 = 0
    saved_totals = 0

    if not isinstance(data, list):
        data = []

    now = datetime.now().isoformat()

    for event in data:
        home_team = event.get("home_team")
        away_team = event.get("away_team")
        commence_time = event.get("commence_time")

        if not home_team or not away_team or not commence_time:
            continue

        # Convertir a datetime str formato ISO sin Z
        dt = datetime.fromisoformat(commence_time.replace('Z', '+00:00'))
        fecha_str = dt.strftime("%Y-%m-%d %H:%M:%S")

        # Asegurar que el partido exista en la BD (fallback si API-Football falla)
        partido_id = await upsert_partido(
            fecha=fecha_str,
            local=home_team,
            visita=away_team,
            estado="pendiente",
            source_type="odds_api",
            source_name="The Odds API",
            is_real_data=True
        )

        for bookmaker in event.get("bookmakers", [])[:3]:
            casa = bookmaker["title"]
            for market in bookmaker.get("markets", []):
                if market["key"] == "h2h":
                    odds_home = odds_draw = odds_away = 0.0
                    for outcome in market.get("outcomes", []):
                        if normalize_team_name(outcome["name"]) == normalize_team_name(home_team):
                            odds_home = outcome["price"]
                        elif outcome["name"].lower() == "draw":
                            odds_draw = outcome["price"]
                        elif normalize_team_name(outcome["name"]) == normalize_team_name(away_team):
                            odds_away = outcome["price"]
                    
                    if odds_home and odds_draw and odds_away:
                        await insert_odds_1x2(
                            partido_id=partido_id,
                            casa=casa,
                            odds_home=odds_home,
                            odds_draw=odds_draw,
                            odds_away=odds_away,
                            source_url="the-odds-api",
                            source_type="api",
                            source_name="the-odds-api",
                            fetched_at=now,
                            is_real_data=True
                        )
                        saved_1x2 += 1
                
                elif market["key"] == "totals":
                    for outcome in market.get("outcomes", []):
                        line = outcome.get("point")
                        name = outcome.get("name", "").lower()
                        price = outcome.get("price")
                        
                        # Guardar O/U. Se asume que viene el par.
                        # Para simplificar, guardamos Over y Under por separado no es ideal.
                        # Buscamos el par en outcomes
                        odds_over = odds_under = 0.0
                        for out2 in market.get("outcomes", []):
                            if out2.get("point") == line:
                                if out2.get("name", "").lower() == "over":
                                    odds_over = out2.get("price")
                                elif out2.get("name", "").lower() == "under":
                                    odds_under = out2.get("price")
                        
                        if odds_over and odds_under:
                            await insert_totals(
                                partido_id=partido_id,
                                casa=casa,
                                linea=line,
                                odds_over=odds_over,
                                odds_under=odds_under,
                                source_url="the-odds-api",
                                source_type="api",
                                source_name="the-odds-api",
                                fetched_at=now,
                                is_real_data=True
                            )
                            saved_totals += 1
                            # Break para no procesar la misma linea dos veces
                            break 

    return {
        "status": "success",
        "saved_1x2": saved_1x2,
        "saved_totals": saved_totals,
        "from_cache": from_cache
    }
