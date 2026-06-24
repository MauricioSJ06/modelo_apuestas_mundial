"""
database.py — Capa de persistencia SQLite asíncrona.
Maneja creación de tablas, CRUD y queries para el dashboard.
"""

import aiosqlite
import logging
from datetime import datetime
from pathlib import Path

from config import DB_PATH, BANK_INICIAL_MXN, TIMEZONE
from aliases import normalize_team_name

logger = logging.getLogger(__name__)

# ── Asegurar que el directorio de datos exista ────────────────────────────────
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)


# ── SQL de creación de tablas ─────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS partidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT,
    local TEXT,
    visita TEXT,
    grupo TEXT,
    goles_local INTEGER,
    goles_visita INTEGER,
    total_goles INTEGER,
    estado TEXT DEFAULT 'pendiente',
    source_type TEXT,
    source_name TEXT,
    fetched_at DATETIME,
    is_real_data BOOLEAN DEFAULT 0
);

CREATE TABLE IF NOT EXISTS odds_1x2_raw (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partido_id INTEGER,
    casa TEXT,
    odds_home REAL,
    odds_draw REAL,
    odds_away REAL,
    source_url TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    source_type TEXT,
    source_name TEXT,
    fetched_at DATETIME,
    is_real_data BOOLEAN DEFAULT 0,
    FOREIGN KEY (partido_id) REFERENCES partidos(id)
);

CREATE TABLE IF NOT EXISTS totals_raw (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partido_id INTEGER,
    casa TEXT,
    linea REAL,
    odds_over REAL,
    odds_under REAL,
    source_url TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    source_type TEXT,
    source_name TEXT,
    fetched_at DATETIME,
    is_real_data BOOLEAN DEFAULT 0,
    FOREIGN KEY (partido_id) REFERENCES partidos(id)
);

CREATE TABLE IF NOT EXISTS picks_1x2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partido_id INTEGER,
    fecha_generacion DATETIME,
    pick TEXT,
    prob_real REAL,
    prob_implicita REAL,
    cuota_mejor REAL,
    cuota_justa REAL,
    casa_mejor TEXT,
    edge REAL,
    ev REAL,
    kelly REAL,
    senal TEXT,
    stake_sugerido REAL,
    resultado TEXT,
    ganancia REAL,
    status TEXT,
    source_type TEXT,
    source_name TEXT,
    fetched_at DATETIME,
    is_real_data BOOLEAN DEFAULT 0,
    FOREIGN KEY (partido_id) REFERENCES partidos(id)
);

CREATE TABLE IF NOT EXISTS picks_totals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partido_id INTEGER,
    fecha_generacion DATETIME,
    linea REAL,
    lado TEXT,
    prob_real REAL,
    prob_implicita REAL,
    cuota_mejor REAL,
    cuota_justa REAL,
    casa_mejor TEXT,
    edge REAL,
    ev REAL,
    kelly REAL,
    senal TEXT,
    stake_sugerido REAL,
    resultado TEXT,
    ganancia REAL,
    status TEXT,
    source_type TEXT,
    source_name TEXT,
    fetched_at DATETIME,
    is_real_data BOOLEAN DEFAULT 0,
    FOREIGN KEY (partido_id) REFERENCES partidos(id)
);

CREATE TABLE IF NOT EXISTS bank (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha DATETIME DEFAULT CURRENT_TIMESTAMP,
    balance REAL,
    evento TEXT,
    monto REAL
);

CREATE TABLE IF NOT EXISTS scraper_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    casa TEXT,
    url TEXT,
    status TEXT,
    partidos_detectados INTEGER,
    mensaje TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS api_cache (
    key TEXT PRIMARY KEY,
    value TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


# ── Conexión ──────────────────────────────────────────────────────────────────
async def get_db() -> aiosqlite.Connection:
    """Devuelve una conexión a la base de datos."""
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db


# ── Inicialización ────────────────────────────────────────────────────────────
async def init_db() -> None:
    """Crea las tablas y, si es necesario, inicializa el bank."""
    db = await get_db()
    try:
        await db.executescript(_SCHEMA)
        await db.commit()
        logger.info("Base de datos inicializada correctamente")
    finally:
        await db.close()


# ── PARTIDOS ──────────────────────────────────────────────────────────────────
async def upsert_partido(
    fecha: str, local: str, visita: str, grupo: str = "",
    goles_local: int | None = None, goles_visita: int | None = None,
    estado: str = "pendiente", source_type: str = "", source_name: str = "",
    fetched_at: str | None = None, is_real_data: bool = False
) -> int:
    """Inserta o actualiza un partido. Devuelve el ID."""
    local_n = normalize_team_name(local)
    visita_n = normalize_team_name(visita)
    total = None
    if goles_local is not None and goles_visita is not None:
        total = goles_local + goles_visita

    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT id FROM partidos WHERE local = ? AND visita = ? AND fecha = ?",
            (local_n, visita_n, fecha),
        )
        row = await cursor.fetchone()

        if row:
            partido_id = row[0]
            await db.execute(
                """UPDATE partidos
                   SET grupo = ?, goles_local = ?, goles_visita = ?,
                       total_goles = ?, estado = ?, source_type = ?,
                       source_name = ?, fetched_at = ?, is_real_data = ?
                   WHERE id = ?""",
                (grupo, goles_local, goles_visita, total, estado, source_type, source_name, fetched_at, is_real_data, partido_id),
            )
        else:
            cursor = await db.execute(
                """INSERT INTO partidos (fecha, local, visita, grupo,
                   goles_local, goles_visita, total_goles, estado,
                   source_type, source_name, fetched_at, is_real_data)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (fecha, local_n, visita_n, grupo, goles_local, goles_visita, total, estado,
                 source_type, source_name, fetched_at, is_real_data),
            )
            partido_id = cursor.lastrowid

        await db.commit()
        return partido_id
    finally:
        await db.close()


async def get_partidos(fecha: str | None = None, estado: str | None = None) -> list[dict]:
    """Obtiene partidos filtrados por fecha y/o estado."""
    db = await get_db()
    try:
        query = "SELECT * FROM partidos WHERE 1=1"
        params: list = []
        if fecha:
            query += " AND fecha = ?"
            params.append(fecha)
        if estado:
            query += " AND estado = ?"
            params.append(estado)
        query += " ORDER BY fecha, id"

        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def get_partido_by_id(partido_id: int) -> dict | None:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM partidos WHERE id = ?", (partido_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None
    finally:
        await db.close()


async def get_all_partidos() -> list[dict]:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM partidos ORDER BY fecha, id")
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


# ── ODDS 1X2 ──────────────────────────────────────────────────────────────────
async def insert_odds_1x2(
    partido_id: int, casa: str,
    odds_home: float, odds_draw: float, odds_away: float,
    source_url: str = "", source_type: str = "", source_name: str = "",
    fetched_at: str | None = None, is_real_data: bool = False
) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            """INSERT INTO odds_1x2_raw (partido_id, casa, odds_home, odds_draw,
               odds_away, source_url, source_type, source_name, fetched_at, is_real_data) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (partido_id, casa, odds_home, odds_draw, odds_away, source_url,
             source_type, source_name, fetched_at, is_real_data),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def get_latest_odds_1x2(partido_id: int) -> list[dict]:
    """Últimas odds 1X2 por casa para un partido."""
    db = await get_db()
    try:
        cursor = await db.execute(
            """SELECT * FROM odds_1x2_raw
               WHERE partido_id = ?
               ORDER BY timestamp DESC""",
            (partido_id,),
        )
        rows = await cursor.fetchall()
        # Quedarse con la más reciente por casa
        seen: dict[str, dict] = {}
        for r in rows:
            d = dict(r)
            if d["casa"] not in seen:
                seen[d["casa"]] = d
        return list(seen.values())
    finally:
        await db.close()


# ── TOTALS ────────────────────────────────────────────────────────────────────
async def insert_totals(
    partido_id: int, casa: str, linea: float,
    odds_over: float, odds_under: float, source_url: str = "",
    source_type: str = "", source_name: str = "",
    fetched_at: str | None = None, is_real_data: bool = False
) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            """INSERT INTO totals_raw (partido_id, casa, linea, odds_over,
               odds_under, source_url, source_type, source_name, fetched_at, is_real_data) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (partido_id, casa, linea, odds_over, odds_under, source_url,
             source_type, source_name, fetched_at, is_real_data),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def get_latest_totals(partido_id: int) -> list[dict]:
    """Últimos totals por casa y línea para un partido."""
    db = await get_db()
    try:
        cursor = await db.execute(
            """SELECT * FROM totals_raw
               WHERE partido_id = ?
               ORDER BY timestamp DESC""",
            (partido_id,),
        )
        rows = await cursor.fetchall()
        seen: dict[str, dict] = {}
        for r in rows:
            d = dict(r)
            key = f"{d['casa']}|{d['linea']}"
            if key not in seen:
                seen[key] = d
        return list(seen.values())
    finally:
        await db.close()


# ── PICKS 1X2 ─────────────────────────────────────────────────────────────────
async def save_pick_1x2(data: dict) -> int:
    db = await get_db()
    try:
        # Eliminar pick anterior del mismo partido
        await db.execute(
            "DELETE FROM picks_1x2 WHERE partido_id = ?", (data["partido_id"],)
        )
        cursor = await db.execute(
            """INSERT INTO picks_1x2 (partido_id, fecha_generacion, pick,
               prob_real, prob_implicita, cuota_mejor, cuota_justa, casa_mejor,
               edge, ev, kelly, senal, stake_sugerido, status, source_type,
               source_name, fetched_at, is_real_data)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["partido_id"], data.get("fecha_generacion", datetime.now().isoformat()),
                data["pick"], data["prob_real"], data["prob_implicita"],
                data["cuota_mejor"], data["cuota_justa"], data["casa_mejor"],
                data["edge"], data["ev"], data["kelly"], data["senal"],
                data["stake_sugerido"], data.get("status", ""), data.get("source_type", ""),
                data.get("source_name", ""), data.get("fetched_at", ""), data.get("is_real_data", False)
            ),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def get_picks_1x2(fecha: str | None = None) -> list[dict]:
    db = await get_db()
    try:
        query = """
            SELECT p1.*, pa.local, pa.visita, pa.fecha as fecha_partido, pa.grupo
            FROM picks_1x2 p1
            JOIN partidos pa ON p1.partido_id = pa.id
        """
        params: list = []
        if fecha:
            query += " WHERE pa.fecha = ?"
            params.append(fecha)
        query += " ORDER BY p1.ev DESC"
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


# ── PICKS TOTALS ──────────────────────────────────────────────────────────────
async def save_pick_totals(data: dict) -> int:
    db = await get_db()
    try:
        await db.execute(
            "DELETE FROM picks_totals WHERE partido_id = ? AND linea = ?",
            (data["partido_id"], data["linea"]),
        )
        cursor = await db.execute(
            """INSERT INTO picks_totals (partido_id, fecha_generacion, linea,
               lado, prob_real, prob_implicita, cuota_mejor, cuota_justa,
               casa_mejor, edge, ev, kelly, senal, stake_sugerido,
               status, source_type, source_name, fetched_at, is_real_data)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["partido_id"], data.get("fecha_generacion", datetime.now().isoformat()),
                data["linea"], data["lado"], data["prob_real"],
                data["prob_implicita"], data["cuota_mejor"], data["cuota_justa"],
                data["casa_mejor"], data["edge"], data["ev"], data["kelly"],
                data["senal"], data["stake_sugerido"], data.get("status", ""),
                data.get("source_type", ""), data.get("source_name", ""),
                data.get("fetched_at", ""), data.get("is_real_data", False)
            ),
        )
        await db.commit()
        return cursor.lastrowid
    finally:
        await db.close()


async def get_picks_totals(fecha: str | None = None) -> list[dict]:
    db = await get_db()
    try:
        query = """
            SELECT pt.*, pa.local, pa.visita, pa.fecha as fecha_partido, pa.grupo
            FROM picks_totals pt
            JOIN partidos pa ON pt.partido_id = pa.id
        """
        params: list = []
        if fecha:
            query += " WHERE pa.fecha = ?"
            params.append(fecha)
        query += " ORDER BY pt.ev DESC"
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


# ── HISTORIAL (picks con resultado) ──────────────────────────────────────────
async def get_picks_history() -> dict:
    db = await get_db()
    try:
        cursor_1x2 = await db.execute(
            """SELECT p1.*, pa.local, pa.visita, pa.fecha as fecha_partido
               FROM picks_1x2 p1
               JOIN partidos pa ON p1.partido_id = pa.id
               WHERE p1.resultado IS NOT NULL
               ORDER BY pa.fecha DESC"""
        )
        rows_1x2 = await cursor_1x2.fetchall()

        cursor_tot = await db.execute(
            """SELECT pt.*, pa.local, pa.visita, pa.fecha as fecha_partido
               FROM picks_totals pt
               JOIN partidos pa ON pt.partido_id = pa.id
               WHERE pt.resultado IS NOT NULL
               ORDER BY pa.fecha DESC"""
        )
        rows_tot = await cursor_tot.fetchall()

        return {
            "picks_1x2": [dict(r) for r in rows_1x2],
            "picks_totals": [dict(r) for r in rows_tot],
        }
    finally:
        await db.close()


# ── BANK ──────────────────────────────────────────────────────────────────────
async def get_bank_balance() -> float:
    db = await get_db()
    try:
        cursor = await db.execute(
            "SELECT balance FROM bank ORDER BY id DESC LIMIT 1"
        )
        row = await cursor.fetchone()
        return row[0] if row else 0.0
    finally:
        await db.close()


async def get_bank_history() -> list[dict]:
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM bank ORDER BY id ASC")
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def update_bank(evento: str, monto: float) -> float:
    """Registra un movimiento en el bank. Devuelve el nuevo balance."""
    db = await get_db()
    try:
        balance = await get_bank_balance()
        new_balance = balance + monto
        now = datetime.now().isoformat()
        await db.execute(
            "INSERT INTO bank (fecha, balance, evento, monto) VALUES (?, ?, ?, ?)",
            (now, new_balance, evento, monto),
        )
        await db.commit()
        logger.info(f"Bank: {evento} | {monto:+.2f} MXN | Balance: {new_balance:.2f} MXN")
        return new_balance
    finally:
        await db.close()


# ── SCRAPER LOGS ──────────────────────────────────────────────────────────────
async def log_scraper_run(
    casa: str, url: str, status: str,
    partidos_detectados: int = 0, mensaje: str = "",
) -> None:
    db = await get_db()
    try:
        await db.execute(
            """INSERT INTO scraper_logs (casa, url, status, partidos_detectados, mensaje)
               VALUES (?, ?, ?, ?, ?)""",
            (casa, url, status, partidos_detectados, mensaje),
        )
        await db.commit()
    finally:
        await db.close()


# ── RESULTADO Y LIQUIDACIÓN ──────────────────────────────────────────────────
async def registrar_resultado(
    partido_id: int, goles_local: int, goles_visita: int,
) -> dict:
    """Registra el resultado de un partido y liquida los picks asociados."""
    total = goles_local + goles_visita
    db = await get_db()
    try:
        # Actualizar partido
        await db.execute(
            """UPDATE partidos
               SET goles_local = ?, goles_visita = ?, total_goles = ?, estado = 'finalizado'
               WHERE id = ?""",
            (goles_local, goles_visita, total, partido_id),
        )

        # Liquidar pick 1X2
        if goles_local > goles_visita:
            resultado_1x2 = "Home"
        elif goles_local == goles_visita:
            resultado_1x2 = "Draw"
        else:
            resultado_1x2 = "Away"

        cursor = await db.execute(
            "SELECT * FROM picks_1x2 WHERE partido_id = ?", (partido_id,)
        )
        pick_1x2 = await cursor.fetchone()
        ganancia_1x2 = 0.0
        if pick_1x2:
            pick_1x2 = dict(pick_1x2)
            if pick_1x2["senal"] in ("METER", "MIRAR"):
                stake = pick_1x2["stake_sugerido"]
                if pick_1x2["pick"] == resultado_1x2:
                    ganancia_1x2 = stake * (pick_1x2["cuota_mejor"] - 1)
                    res = "ganada"
                else:
                    ganancia_1x2 = -stake
                    res = "perdida"
                await db.execute(
                    "UPDATE picks_1x2 SET resultado = ?, ganancia = ? WHERE id = ?",
                    (res, ganancia_1x2, pick_1x2["id"]),
                )

        # Liquidar picks totals
        cursor = await db.execute(
            "SELECT * FROM picks_totals WHERE partido_id = ?", (partido_id,)
        )
        picks_tot = await cursor.fetchall()
        ganancia_totals = 0.0
        for pt in picks_tot:
            pt = dict(pt)
            if pt["senal"] in ("METER", "MIRAR"):
                stake = pt["stake_sugerido"]
                linea = pt["linea"]
                if pt["lado"] == "Over":
                    won = total > linea
                else:
                    won = total < linea
                if won:
                    g = stake * (pt["cuota_mejor"] - 1)
                    res = "ganada"
                else:
                    g = -stake
                    res = "perdida"
                ganancia_totals += g
                await db.execute(
                    "UPDATE picks_totals SET resultado = ?, ganancia = ? WHERE id = ?",
                    (res, g, pt["id"]),
                )

        # Actualizar bank
        ganancia_total = ganancia_1x2 + ganancia_totals
        if ganancia_total != 0:
            partido = await get_partido_by_id(partido_id)
            evento = f"Resultado {partido['local']} vs {partido['visita']}"
            await update_bank(evento, ganancia_total)

        await db.commit()
        return {
            "partido_id": partido_id,
            "resultado": f"{goles_local}-{goles_visita}",
            "ganancia_1x2": ganancia_1x2,
            "ganancia_totals": ganancia_totals,
            "ganancia_total": ganancia_total,
        }
    finally:
        await db.close()
