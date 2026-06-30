"""
Warstwa dostępu do bazy danych SQLite (aiosqlite).
Trzyma: użytkowników/saldo, rundy zakładów, postęp stacji w rundzie i zakłady.
"""

import json
import datetime as dt

import aiosqlite

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    discord_id TEXT PRIMARY KEY,
    balance INTEGER NOT NULL DEFAULT 1000,
    last_daily TEXT
);

CREATE TABLE IF NOT EXISTS rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    threshold REAL NOT NULL,
    station_ids TEXT NOT NULL,      -- JSON list [[id, name], ...]
    opens_at TEXT NOT NULL,
    closes_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',  -- open | resolved
    result INTEGER,                  -- ile stacji przekroczyło próg (po rozliczeniu)
    created_by TEXT
);

CREATE TABLE IF NOT EXISTS station_progress (
    round_id INTEGER NOT NULL,
    station_id INTEGER NOT NULL,
    max_temp REAL,
    PRIMARY KEY (round_id, station_id)
);

CREATE TABLE IF NOT EXISTS bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    round_id INTEGER NOT NULL,
    discord_id TEXT NOT NULL,
    guess INTEGER NOT NULL,
    stake INTEGER NOT NULL,
    payout INTEGER,
    settled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""


async def init_db():
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def get_or_create_user(discord_id: str) -> int:
    """Zwraca saldo użytkownika, tworząc konto jeśli nie istnieje."""
    async with aiosqlite.connect(config.DB_PATH) as db:
        async with db.execute(
            "SELECT balance FROM users WHERE discord_id = ?", (discord_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            await db.execute(
                "INSERT INTO users (discord_id, balance) VALUES (?, ?)",
                (discord_id, config.STARTING_BALANCE),
            )
            await db.commit()
            return config.STARTING_BALANCE
        return row[0]


async def change_balance(discord_id: str, delta: int):
    await get_or_create_user(discord_id)
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = balance + ? WHERE discord_id = ?",
            (delta, discord_id),
        )
        await db.commit()


async def try_claim_daily(discord_id: str) -> bool:
    """Zwraca True i wypłaca bonus jeśli gracz nie odebrał go dziś, inaczej False."""
    await get_or_create_user(discord_id)
    now = dt.datetime.utcnow()
    async with aiosqlite.connect(config.DB_PATH) as db:
        async with db.execute(
            "SELECT last_daily FROM users WHERE discord_id = ?", (discord_id,)
        ) as cur:
            row = await cur.fetchone()
        last = row[0]
        if last:
            last_dt = dt.datetime.fromisoformat(last)
            if (now - last_dt) < dt.timedelta(hours=24):
                return False
        await db.execute(
            "UPDATE users SET balance = balance + ?, last_daily = ? WHERE discord_id = ?",
            (config.DAILY_BONUS, now.isoformat(), discord_id),
        )
        await db.commit()
        return True


async def create_round(threshold: float, stations: list[tuple[int, str]],
                        duration_hours: int, created_by: str) -> int:
    now = dt.datetime.utcnow()
    closes = now + dt.timedelta(hours=duration_hours)
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO rounds (threshold, station_ids, opens_at, closes_at, created_by)
               VALUES (?, ?, ?, ?, ?)""",
            (threshold, json.dumps(stations), now.isoformat(), closes.isoformat(), created_by),
        )
        round_id = cur.lastrowid
        for sid, _name in stations:
            await db.execute(
                "INSERT INTO station_progress (round_id, station_id, max_temp) VALUES (?, ?, NULL)",
                (round_id, sid),
            )
        await db.commit()
        return round_id


async def get_open_rounds() -> list[aiosqlite.Row]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM rounds WHERE status = 'open' ORDER BY id"
        ) as cur:
            return await cur.fetchall()


async def get_round(round_id: int) -> aiosqlite.Row | None:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM rounds WHERE id = ?", (round_id,)) as cur:
            return await cur.fetchone()


async def update_station_max(round_id: int, station_id: int, observed_temp: float):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            """UPDATE station_progress
               SET max_temp = MAX(COALESCE(max_temp, -999), ?)
               WHERE round_id = ? AND station_id = ?""",
            (observed_temp, round_id, station_id),
        )
        await db.commit()


async def get_station_progress(round_id: int) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM station_progress WHERE round_id = ?", (round_id,)
        ) as cur:
            return await cur.fetchall()


async def place_bet(round_id: int, discord_id: str, guess: int, stake: int) -> int:
    await get_or_create_user(discord_id)
    async with aiosqlite.connect(config.DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO bets (round_id, discord_id, guess, stake, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (round_id, discord_id, guess, stake, dt.datetime.utcnow().isoformat()),
        )
        await db.commit()
        return cur.lastrowid


async def get_bets_for_round(round_id: int) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM bets WHERE round_id = ?", (round_id,)
        ) as cur:
            return await cur.fetchall()


async def get_user_bets(discord_id: str) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT bets.*, rounds.threshold, rounds.closes_at, rounds.status, rounds.result
               FROM bets JOIN rounds ON bets.round_id = rounds.id
               WHERE bets.discord_id = ? ORDER BY bets.id DESC LIMIT 15""",
            (discord_id,),
        ) as cur:
            return await cur.fetchall()


async def settle_bet(bet_id: int, payout: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE bets SET payout = ?, settled = 1 WHERE id = ?", (payout, bet_id)
        )
        await db.commit()


async def close_round(round_id: int, result: int):
    async with aiosqlite.connect(config.DB_PATH) as db:
        await db.execute(
            "UPDATE rounds SET status = 'resolved', result = ? WHERE id = ?",
            (result, round_id),
        )
        await db.commit()


async def get_leaderboard(limit: int = 10) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(config.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT discord_id, balance FROM users ORDER BY balance DESC LIMIT ?",
            (limit,),
        ) as cur:
            return await cur.fetchall()
