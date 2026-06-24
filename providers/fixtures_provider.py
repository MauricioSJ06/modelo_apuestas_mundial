import httpx
import logging
from datetime import datetime
from config import FOOTBALL_DATA_API_KEY, FOOTBALL_DATA_BASE_URL
from providers.cache_provider import get_cache, set_cache
from database import upsert_partido
from aliases import normalize_team_name

logger = logging.getLogger(__name__)

async def fetch_fixtures():
    """
    Obtiene los fixtures y resultados de football-data.org y los guarda en DB.
    """
    if not FOOTBALL_DATA_API_KEY:
        logger.error("❌ FOOTBALL_DATA_API_KEY no configurada. Abortando obtención de fixtures.")
        return {"status": "error", "message": "Missing API Key", "from_cache": False}

    base_url = FOOTBALL_DATA_BASE_URL.rstrip("/")
    url = f"{base_url}/competitions/WC/matches"
    headers = {
        "X-Auth-Token": FOOTBALL_DATA_API_KEY
    }
    # No necesitamos mandar season o parameters extra para el Mundial 2026 si la API ya devuelve el actual por defecto.
    # Pero aseguramos el filtro si existe
    params = {"season": "2026"}

    from_cache = False
    try:
        logger.info(f"Conectando a Football-Data.org: {url}")
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, headers=headers, params=params, timeout=15.0)
            resp.raise_for_status()
            data = resp.json()
            if "errorCode" in data:
                raise Exception(f"Football-Data Errors: {data.get('message', data)}")
            await set_cache("fixtures_api_latest", {"data": data, "error": None})
            logger.info("✅ Football-Data.org consultada con éxito y resultados guardados en caché.")
    except Exception as e:
        logger.error(f"❌ Error consultando Football-Data.org: {e}")
        cached = await get_cache("fixtures_api_latest")
        if cached and "data" in cached:
            logger.warning("⚠️ Usando caché de Football-Data.org debido a falla de conexión.")
            data = cached["data"]
            from_cache = True
            await set_cache("fixtures_api_latest", {"data": data, "error": str(e)})
        else:
            return {"status": "error", "message": str(e), "from_cache": False}

    # Mapeo de status de football-data.org a nuestros status
    # FINISHED, IN_PLAY, PAUSED, TIMED, SCHEDULED, POSTPONED, CANCELLED, SUSPENDED, AWARDED
    def map_status(short_status: str) -> str:
        if short_status in ("FINISHED", "AWARDED"):
            return "finalizado"
        elif short_status in ("TIMED", "SCHEDULED", "POSTPONED", "CANCELLED", "SUSPENDED"):
            return "pendiente"
        elif short_status in ("IN_PLAY", "PAUSED"):
            return "en_vivo"
        else:
            return "pendiente"

    saved = 0
    now = datetime.now().isoformat()
    
    response_data = data.get("matches", [])
    for match in response_data:
        fecha_utc = match.get("utcDate", "")
        if fecha_utc:
            # Convertir 2026-06-11T19:00:00Z a 2026-06-11 19:00:00
            fecha = fecha_utc.replace("T", " ").replace("Z", "")
        else:
            continue
            
        status = map_status(match.get("status", "SCHEDULED"))
        grupo = match.get("group", match.get("stage", ""))
        
        home_team_dict = match.get("homeTeam", {})
        away_team_dict = match.get("awayTeam", {})
        
        local = normalize_team_name(home_team_dict.get("name", ""))
        visita = normalize_team_name(away_team_dict.get("name", ""))
        
        score = match.get("score", {}).get("fullTime", {})
        goles_local = score.get("home") if score.get("home") is not None else None
        goles_visita = score.get("away") if score.get("away") is not None else None
        
        # Saltarse partidos que aún no tienen equipos definidos (TBD)
        if local and visita and local.lower() != "tba" and visita.lower() != "tba":
            await upsert_partido(
                fecha=fecha,
                local=local,
                visita=visita,
                grupo=grupo,
                goles_local=goles_local,
                goles_visita=goles_visita,
                estado=status,
                source_type="api",
                source_name="football-data.org",
                fetched_at=now,
                is_real_data=True
            )
            saved += 1

    return {
        "status": "success",
        "saved_fixtures": saved,
        "from_cache": from_cache
    }
