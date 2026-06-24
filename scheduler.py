"""
scheduler.py — Jobs automáticos con APScheduler.

- Cada 2 horas: actualizar odds
- 7:00 AM CDMX: regenerar picks del día
- 11:00 PM CDMX: revisar resultados y actualizar bank
"""

import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from config import TIMEZONE

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone=TIMEZONE)


async def job_refresh_odds():
    """Job: Actualizar odds de todas las casas."""
    logger.info("⏰ Job: Actualizando odds...")
    try:
        from scraper import refresh_odds
        result = await refresh_odds()
        logger.info(f"⏰ Job refresh_odds completado: {result}")
    except Exception as e:
        logger.error(f"⏰ Job refresh_odds falló: {e}")


async def job_rebuild_picks():
    """Job: Regenerar picks del día."""
    logger.info("⏰ Job: Regenerando picks del día...")
    try:
        from main import _rebuild_all_picks
        result = await _rebuild_all_picks()
        logger.info(f"⏰ Job rebuild_picks completado: {result}")
    except Exception as e:
        logger.error(f"⏰ Job rebuild_picks falló: {e}")


async def job_check_results():
    """Job: Revisar resultados y actualizar bank."""
    logger.info("⏰ Job: Revisando resultados...")
    # Este job requiere integración con una fuente de resultados.
    # Por ahora, los resultados se ingresan manualmente vía POST /api/resultado.
    logger.info("⏰ Job check_results: los resultados se registran manualmente.")


def start_scheduler():
    """Inicia el scheduler con todos los jobs configurados."""
    # Cada 2 horas: actualizar odds
    scheduler.add_job(
        job_refresh_odds,
        trigger=IntervalTrigger(hours=2),
        id="refresh_odds",
        name="Actualizar odds cada 2 horas",
        replace_existing=True,
    )

    # 7:00 AM CDMX: regenerar picks
    scheduler.add_job(
        job_rebuild_picks,
        trigger=CronTrigger(hour=7, minute=0, timezone=TIMEZONE),
        id="rebuild_picks",
        name="Regenerar picks a las 7:00 AM",
        replace_existing=True,
    )

    # 11:00 PM CDMX: revisar resultados
    scheduler.add_job(
        job_check_results,
        trigger=CronTrigger(hour=23, minute=0, timezone=TIMEZONE),
        id="check_results",
        name="Revisar resultados a las 11:00 PM",
        replace_existing=True,
    )

    scheduler.start()
    logger.info("✅ Scheduler iniciado con 3 jobs configurados")


def stop_scheduler():
    """Detiene el scheduler."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler detenido")
