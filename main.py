"""
main.py — Aplicación FastAPI principal.

Endpoints REST + servidor del dashboard.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from config import BASE_DIR, LINEAS_GOLES
from database import (
    init_db, get_partidos, get_partido_by_id, get_all_partidos,
    get_latest_odds_1x2, get_latest_totals,
    save_pick_1x2, save_pick_totals,
    get_picks_1x2, get_picks_totals, get_picks_history,
    get_bank_balance, get_bank_history, update_bank,
    registrar_resultado,
)
from model import construir_ratings, analizar_partido
from providers import fetch_fixtures, fetch_odds, get_cache
from scheduler import start_scheduler, stop_scheduler
from utils import load_resultados_from_db, today_str, compute_stats_from_history

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Ratings globales (se recalculan al iniciar y al rebuild) ──────────────────
_ratings: dict = {}


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _ratings

    logger.info("🚀 Iniciando aplicación Mundial 2026 Dashboard...")

    # Inicializar DB
    await init_db()

    from config import ODDSAPIKEY, FOOTBALL_DATA_API_KEY
    logger.info("Verificando claves de API...")
    if ODDSAPIKEY:
        logger.info("✅ ODDSAPIKEY detectada.")
    else:
        logger.warning("❌ ODDSAPIKEY ausente.")

    if FOOTBALL_DATA_API_KEY:
        logger.info("✅ FOOTBALL_DATA_API_KEY detectada.")
    else:
        logger.warning("❌ FOOTBALL_DATA_API_KEY ausente.")

    # Semillar partidos usando APIs (Desactivado odds para evitar bloqueos lentos)
    logger.info("Cargando fixtures desde API...")
    res_fix = await fetch_fixtures()
    if res_fix.get("from_cache"):
        logger.warning("Fixtures cargados desde caché.")
    
    # logger.info("Cargando odds desde API...")
    # res_odds = await fetch_odds()
    # if res_odds.get("from_cache"):
    #     logger.warning("Odds cargados desde caché.")

    # Construir ratings
    df = await load_resultados_from_db()
    _ratings = construir_ratings(df)
    logger.info(f"Ratings construidos para {len(_ratings)} equipos")

    # Generar picks iniciales
    # await _rebuild_all_picks()

    # Iniciar scheduler
    start_scheduler()

    yield

    # Cleanup
    stop_scheduler()
    logger.info("Aplicación detenida")


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Mundial 2026 — Dashboard de Apuestas",
    version="1.0.0",
    lifespan=lifespan,
)

# Archivos estáticos y templates
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ═══════════════════════════════════════════════════════════════════════════════
# FUNCIONES INTERNAS
# ═══════════════════════════════════════════════════════════════════════════════

async def _rebuild_all_picks() -> dict:
    """Reconstruye todos los picks para partidos pendientes."""
    global _ratings

    # Recalcular ratings
    df = await load_resultados_from_db()
    _ratings = construir_ratings(df)

    partidos = await get_partidos(estado="pendiente")
    bank = await get_bank_balance()

    count_1x2 = 0
    count_totals = 0

    for p in partidos:
        try:
            odds_1x2 = await get_latest_odds_1x2(p["id"])
            totals = await get_latest_totals(p["id"])

            analysis = analizar_partido(
                partido_id=p["id"],
                local=p["local"],
                visita=p["visita"],
                ratings=_ratings,
                odds_1x2=odds_1x2,
                totals=totals,
                bank=bank,
            )

            # Guardar pick 1X2
            await save_pick_1x2(analysis["pick_1x2"])
            count_1x2 += 1

            # Guardar picks totales
            for pt in analysis["picks_totals"]:
                await save_pick_totals(pt)
                count_totals += 1

        except Exception as e:
            logger.error(f"Error generando picks para {p['local']} vs {p['visita']}: {e}")

    logger.info(f"Picks regenerados: {count_1x2} 1X2, {count_totals} totales")
    return {"picks_1x2": count_1x2, "picks_totals": count_totals}


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

# ── Dashboard HTML ────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Sirve el dashboard HTML."""
    return templates.TemplateResponse(name="dashboard.html", request=request)


# ── API: Picks de Hoy ────────────────────────────────────────────────────────
@app.get("/api/picks/hoy")
async def api_picks_hoy():
    """
    Devuelve el análisis completo de los partidos de hoy.
    Incluye datos de 1X2 y totales para cada partido.
    """
    today = today_str()
    partidos = await get_partidos(fecha=today, estado="pendiente")

    if not partidos:
        # Si no hay partidos hoy, mostrar todos los pendientes
        partidos = await get_partidos(estado="pendiente")

    bank = await get_bank_balance()
    result = []

    for p in partidos:
        odds_1x2 = await get_latest_odds_1x2(p["id"])
        totals = await get_latest_totals(p["id"])

        analysis = analizar_partido(
            partido_id=p["id"],
            local=p["local"],
            visita=p["visita"],
            ratings=_ratings,
            odds_1x2=odds_1x2,
            totals=totals,
            bank=bank,
        )

        analysis["fecha"] = p["fecha"]
        analysis["grupo"] = p.get("grupo", "")
        analysis["odds_1x2_raw"] = odds_1x2
        analysis["totals_raw"] = totals
        result.append(analysis)

    return {"fecha": today, "partidos": result, "bank": bank}


# ── API: Picks 1X2 ───────────────────────────────────────────────────────────
@app.get("/api/picks/1x2")
async def api_picks_1x2():
    """Tabla de picks 1X2 ordenada por EV."""
    picks = await get_picks_1x2()
    return {"picks": picks}


# ── API: Picks Totales ───────────────────────────────────────────────────────
@app.get("/api/picks/totals")
async def api_picks_totals():
    """Tabla de picks de totales ordenada por EV."""
    picks = await get_picks_totals()
    return {"picks": picks}


# ── API: Historial ───────────────────────────────────────────────────────────
@app.get("/api/picks/history")
async def api_picks_history():
    """Historial completo de picks con resultados."""
    history = await get_picks_history()

    stats_1x2 = compute_stats_from_history(history["picks_1x2"])
    stats_totals = compute_stats_from_history(history["picks_totals"])

    return {
        "picks_1x2": history["picks_1x2"],
        "picks_totals": history["picks_totals"],
        "stats_1x2": stats_1x2,
        "stats_totals": stats_totals,
    }


# ── API: Bank ────────────────────────────────────────────────────────────────
@app.get("/api/bank")
async def api_bank():
    """Balance actual y movimientos del bank."""
    balance = await get_bank_balance()
    history = await get_bank_history()

    # Calcular stats
    all_picks_1x2 = await get_picks_1x2()
    all_picks_totals = await get_picks_totals()
    settled_1x2 = [p for p in all_picks_1x2 if p.get("resultado")]
    settled_totals = [p for p in all_picks_totals if p.get("resultado")]

    stats = compute_stats_from_history(settled_1x2 + settled_totals)

    return {
        "balance": balance,
        "history": history,
        "stats": stats,
    }


# ── API: Equipos / Ratings ───────────────────────────────────────────────────
@app.get("/api/equipos/ratings")
async def api_equipos_ratings():
    """Ratings de todos los equipos."""
    equipos = []
    for team, r in _ratings.items():
        lambda_avg = (r["ataque"] + r["defensa"]) / 2
        equipos.append({
            "equipo": team,
            "pj": r["pj"],
            "gf": r["gf"],
            "gc": r["gc"],
            "ataque": round(r["ataque"], 4),
            "defensa": round(r["defensa"], 4),
            "lambda_promedio": round(lambda_avg, 4),
            "muestra_limitada": r.get("muestra_limitada", False),
        })

    # Ordenar por ataque descendente
    equipos.sort(key=lambda x: x["ataque"], reverse=True)
    return {"equipos": equipos}


# ── API: Registrar Resultado ──────────────────────────────────────────────────
@app.post("/api/resultado")
async def api_resultado(request: Request):
    """
    Registra el resultado de un partido y liquida picks.
    Body: {partido_id, goles_local, goles_visita}
    """
    body = await request.json()
    partido_id = body.get("partido_id")
    goles_local = body.get("goles_local")
    goles_visita = body.get("goles_visita")

    if partido_id is None or goles_local is None or goles_visita is None:
        return JSONResponse(
            status_code=400,
            content={"error": "Se requiere partido_id, goles_local, goles_visita"},
        )

    result = await registrar_resultado(partido_id, int(goles_local), int(goles_visita))
    return result


# ── API: Depósito ─────────────────────────────────────────────────────────────
@app.post("/api/bank/deposit")
async def api_deposito(request: Request):
    """
    Registra un depósito en el bank.
    Body: {monto}
    """
    body = await request.json()
    monto = float(body.get("monto", 0))
    if monto <= 0:
        return JSONResponse(
            status_code=400,
            content={"error": "El monto debe ser mayor a 0"},
        )

    new_balance = await update_bank("Depósito", monto)
    return {"balance": new_balance, "deposito": monto}

# ── API: Retiro ─────────────────────────────────────────────────────────────
@app.post("/api/bank/withdraw")
async def api_retiro(request: Request):
    """
    Registra un retiro del bank.
    Body: {monto}
    """
    body = await request.json()
    monto = float(body.get("monto", 0))
    if monto <= 0:
        return JSONResponse(
            status_code=400,
            content={"error": "El monto debe ser mayor a 0"},
        )

    new_balance = await update_bank("Retiro", -monto)
    return {"balance": new_balance, "retiro": monto}

# ── API: Inicializar Bank ─────────────────────────────────────────────────────
@app.post("/api/bank/init")
async def api_bank_init(request: Request):
    """
    Inicializa el bank.
    Body: {monto}
    """
    body = await request.json()
    monto = float(body.get("monto", 0))
    if monto <= 0:
        return JSONResponse(
            status_code=400,
            content={"error": "El monto debe ser mayor a 0"},
        )

    # Solo inicializar si está en 0
    balance_actual = await get_bank_balance()
    if balance_actual > 0:
        return JSONResponse(
            status_code=400,
            content={"error": "El banco ya está inicializado"},
        )

    new_balance = await update_bank("Depósito inicial", monto)
    return {"balance": new_balance, "init": monto}

# ── API: Status ───────────────────────────────────────────────────────────────
@app.get("/api/status")
async def api_status():
    """
    Devuelve el estado de la aplicación y las conexiones API.
    """
    from config import ODDSAPIKEY, FOOTBALL_DATA_API_KEY
    
    odds_cache = await get_cache("odds_api_latest") or {}
    fixtures_cache = await get_cache("fixtures_api_latest") or {}

    odds_ok = odds_cache.get("error") is None and bool(ODDSAPIKEY)
    fixtures_ok = fixtures_cache.get("error") is None and bool(FOOTBALL_DATA_API_KEY)

    return {
        "odds_api": {
            "configured": bool(ODDSAPIKEY),
            "connected": odds_ok,
            "last_sync": odds_cache.get("timestamp"),
            "last_error": odds_cache.get("error"),
            "using_cache": odds_cache.get("error") is not None and "data" in odds_cache
        },
        "api_football": {
            "configured": bool(FOOTBALL_DATA_API_KEY),
            "connected": fixtures_ok,
            "last_sync": fixtures_cache.get("timestamp"),
            "last_error": fixtures_cache.get("error"),
            "using_cache": fixtures_cache.get("error") is not None and "data" in fixtures_cache
        }
    }


# ── API: Refresh Odds ─────────────────────────────────────────────────────────
@app.post("/api/refresh-odds")
async def api_refresh_odds():
    """Trigger manual del scraping de odds."""
    result = await fetch_odds()
    return result


# ── API: Rebuild Picks ────────────────────────────────────────────────────────
@app.post("/api/rebuild-picks")
async def api_rebuild_picks():
    """Trigger manual de regeneración de picks."""
    result = await _rebuild_all_picks()
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# PUNTO DE ENTRADA
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000
    )
