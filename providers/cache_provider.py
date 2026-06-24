import json
from datetime import datetime
from database import get_db

async def get_cache(key: str) -> dict | None:
    """Obtiene un valor cacheado si existe."""
    db = await get_db()
    try:
        cursor = await db.execute("SELECT value FROM api_cache WHERE key = ?", (key,))
        row = await cursor.fetchone()
        if row:
            return json.loads(row[0])
        return None
    finally:
        await db.close()

async def set_cache(key: str, value: dict) -> None:
    """Guarda un valor en el cache."""
    db = await get_db()
    try:
        now = datetime.now().isoformat()
        val_str = json.dumps(value)
        # Upsert
        cursor = await db.execute("SELECT key FROM api_cache WHERE key = ?", (key,))
        if await cursor.fetchone():
            await db.execute(
                "UPDATE api_cache SET value = ?, timestamp = ? WHERE key = ?",
                (val_str, now, key)
            )
        else:
            await db.execute(
                "INSERT INTO api_cache (key, value, timestamp) VALUES (?, ?, ?)",
                (key, val_str, now)
            )
        await db.commit()
    finally:
        await db.close()
