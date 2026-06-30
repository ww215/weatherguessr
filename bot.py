"""
WeatherBet - prosty bot zakładów na coiny dla Discorda.

Gra: "Ile stacji pogodowych na Islandii (z puli ~25-30) przekroczy
zadaną temperaturę w ciągu najbliższych 48h?"

Dane: oficjalne, darmowe API Islandzkiego Instytutu Meteorologicznego
(api.vedur.is/weather/), które zawiera też stacje drogowe Vegagerðin
- czyli te same, które widać na umferdin.is.

Uruchomienie:
    1. pip install -r requirements.txt
    2. ustaw zmienną środowiskową DISCORD_TOKEN (albo wpisz w config.py)
    3. python bot.py
"""

import random
import datetime as dt
import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
import database as db
import weather

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("weatherbet")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@bot.event
async def on_ready():
    await db.init_db()
    await bot.tree.sync()
    if not poll_weather.is_running():
        poll_weather.start()
    if not resolve_rounds.is_running():
        resolve_rounds.start()
    log.info(f"Zalogowano jako {bot.user} - bot gotowy.")


# ---------------------------------------------------------------------------
# Tasks w tle
# ---------------------------------------------------------------------------

@tasks.loop(minutes=config.POLL_INTERVAL_MINUTES)
async def poll_weather():
    """Co X minut: pobierz pomiary i zaktualizuj max_temp dla aktywnych rund."""
    try:
        rounds = await db.get_open_rounds()
        if not rounds:
            return
        observations = await weather.fetch_latest_observations()
        for r in rounds:
            progress = await db.get_station_progress(r["id"])
            for p in progress:
                obs = observations.get(p["station_id"])
                if obs and obs.get("t") is not None:
                    await db.update_station_max(r["id"], p["station_id"], float(obs["t"]))
                # tx = maksymalna temperatura w danej godzinie - też warto uwzględnić
                if obs and obs.get("tx") is not None:
                    await db.update_station_max(r["id"], p["station_id"], float(obs["tx"]))
        log.info(f"poll_weather: zaktualizowano {len(rounds)} aktywnych rund")
    except Exception:
        log.exception("Błąd w poll_weather")


@tasks.loop(minutes=config.RESOLVE_CHECK_INTERVAL_MINUTES)
async def resolve_rounds():
    """Co X minut: sprawdź czy któraś runda osiągnęła closes_at i rozlicz ją."""
    try:
        rounds = await db.get_open_rounds()
        now = dt.datetime.utcnow()
        for r in rounds:
            closes_at = dt.datetime.fromisoformat(r["closes_at"])
            if now >= closes_at:
                await _resolve_round(r["id"])
    except Exception:
        log.exception("Błąd w resolve_rounds")


async def _resolve_round(round_id: int):
    r = await db.get_round(round_id)
    progress = await db.get_station_progress(round_id)
    threshold = r["threshold"]

    result = sum(
        1 for p in progress if p["max_temp"] is not None and p["max_temp"] >= threshold
    )
    await db.close_round(round_id, result)

    bets = await db.get_bets_for_round(round_id)
    summary_lines = []
    for bet in bets:
        diff = abs(bet["guess"] - result)
        multiplier = config.PAYOUT_TABLE.get(diff, 0.0)
        payout = int(bet["stake"] * multiplier)
        if payout > 0:
            await db.change_balance(bet["discord_id"], payout)
        await db.settle_bet(bet["id"], payout)
        summary_lines.append(
            f"<@{bet['discord_id']}>: zgadywał {bet['guess']}, stawka {bet['stake']} -> "
            f"{'wygrana ' + str(payout) if payout else 'przegrana'}"
        )

    log.info(f"Runda {round_id} rozliczona. Wynik: {result}/{len(progress)} stacji >= {threshold}°C")

    # opcjonalnie: wyślij podsumowanie na kanał, jeśli zapamiętamy kanał przy tworzeniu
    # (w tej prostej wersji tylko logujemy; można rozszerzyć o przechowywanie channel_id)
    return result, summary_lines


# ---------------------------------------------------------------------------
# Komendy: ekonomia
# ---------------------------------------------------------------------------

@bot.tree.command(name="saldo", description="Sprawdź swoje saldo coinów")
async def saldo(interaction: discord.Interaction):
    balance = await db.get_or_create_user(str(interaction.user.id))
    await interaction.response.send_message(f"💰 Twoje saldo: **{balance}** coinów")


@bot.tree.command(name="daily", description="Odbierz dzienny bonus coinów")
async def daily(interaction: discord.Interaction):
    claimed = await db.try_claim_daily(str(interaction.user.id))
    if claimed:
        balance = await db.get_or_create_user(str(interaction.user.id))
        await interaction.response.send_message(
            f"✅ Odebrano dzienny bonus: +{config.DAILY_BONUS} coinów. Saldo: {balance}"
        )
    else:
        await interaction.response.send_message(
            "⏳ Dzienny bonus już odebrany - wróć za jakiś czas.", ephemeral=True
        )


@bot.tree.command(name="ranking", description="Top 10 graczy wg salda")
async def ranking(interaction: discord.Interaction):
    top = await db.get_leaderboard(10)
    if not top:
        await interaction.response.send_message("Brak graczy w bazie jeszcze.")
        return
    lines = [f"{i+1}. <@{row['discord_id']}> - {row['balance']} coinów" for i, row in enumerate(top)]
    await interaction.response.send_message("🏆 **Ranking graczy**\n" + "\n".join(lines))


# ---------------------------------------------------------------------------
# Komendy: rundy
# ---------------------------------------------------------------------------

@bot.tree.command(name="nowa_runda", description="(Admin) Utwórz nową rundę zakładów pogodowych")
@app_commands.describe(
    prog="Próg temperatury w °C (domyślnie 15)",
    godziny="Czas trwania rundy w godzinach (domyślnie 48)",
    liczba_stacji="Ile stacji wylosować do rundy (domyślnie 25)",
)
async def nowa_runda(
    interaction: discord.Interaction,
    prog: float = config.DEFAULT_THRESHOLD_C,
    godziny: int = config.DEFAULT_DURATION_HOURS,
    liczba_stacji: int = config.DEFAULT_STATION_COUNT,
):
    if config.ADMIN_IDS and interaction.user.id not in config.ADMIN_IDS:
        await interaction.response.send_message(
            "🚫 Tylko admin może tworzyć rundy.", ephemeral=True
        )
        return

    pool = config.STATION_POOL.copy()
    random.shuffle(pool)
    chosen = pool[: min(liczba_stacji, len(pool))]

    round_id = await db.create_round(prog, chosen, godziny, str(interaction.user.id))
    station_names = ", ".join(name for _id, name in chosen)

    embed = discord.Embed(
        title=f"🌡️ Nowa runda #{round_id}",
        description=(
            f"**Pytanie:** Na ilu z **{len(chosen)}** stacji temperatura przekroczy "
            f"**{prog}°C** w ciągu najbliższych **{godziny}h**?\n\n"
            f"Zakłady: `/zaklad runda_id:{round_id} zgadnij:<liczba> stawka:<coiny>`"
        ),
        color=discord.Color.blue(),
    )
    embed.add_field(name="Stacje w puli", value=station_names, inline=False)
    embed.set_footer(text=f"Runda zamyka się: {(dt.datetime.utcnow() + dt.timedelta(hours=godziny)).strftime('%Y-%m-%d %H:%M UTC')}")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="aktywne_rundy", description="Pokaż aktywne rundy zakładów")
async def aktywne_rundy(interaction: discord.Interaction):
    rounds = await db.get_open_rounds()
    if not rounds:
        await interaction.response.send_message("Brak aktywnych rund. Poproś admina o `/nowa_runda`.")
        return

    lines = []
    for r in rounds:
        progress = await db.get_station_progress(r["id"])
        current_count = sum(
            1 for p in progress if p["max_temp"] is not None and p["max_temp"] >= r["threshold"]
        )
        closes = dt.datetime.fromisoformat(r["closes_at"])
        lines.append(
            f"**#{r['id']}** — próg {r['threshold']}°C, {len(progress)} stacji, "
            f"obecnie **{current_count}** już przekroczyło. Zamknięcie: {closes.strftime('%Y-%m-%d %H:%M UTC')}"
        )
    await interaction.response.send_message("\n".join(lines))


@bot.tree.command(name="zaklad", description="Postaw zakład w aktywnej rundzie")
@app_commands.describe(
    runda_id="ID rundy (zobacz /aktywne_rundy)",
    zgadnij="Twoja prognoza: ile stacji przekroczy próg",
    stawka="Ile coinów stawiasz",
)
async def zaklad(interaction: discord.Interaction, runda_id: int, zgadnij: int, stawka: int):
    discord_id = str(interaction.user.id)
    balance = await db.get_or_create_user(discord_id)

    r = await db.get_round(runda_id)
    if r is None or r["status"] != "open":
        await interaction.response.send_message("❌ Ta runda nie istnieje albo jest już zamknięta.", ephemeral=True)
        return

    progress = await db.get_station_progress(runda_id)
    n_stations = len(progress)

    if not (0 <= zgadnij <= n_stations):
        await interaction.response.send_message(
            f"❌ Liczba musi być od 0 do {n_stations}.", ephemeral=True
        )
        return

    if stawka < config.MIN_STAKE:
        await interaction.response.send_message(
            f"❌ Minimalna stawka to {config.MIN_STAKE} coinów.", ephemeral=True
        )
        return

    max_allowed = int(balance * config.MAX_STAKE_FRACTION)
    if stawka > balance:
        await interaction.response.send_message("❌ Nie masz tylu coinów.", ephemeral=True)
        return
    if stawka > max_allowed:
        await interaction.response.send_message(
            f"❌ Max stawka to {config.MAX_STAKE_FRACTION*100:.0f}% salda ({max_allowed} coinów).",
            ephemeral=True,
        )
        return

    await db.change_balance(discord_id, -stawka)
    await db.place_bet(runda_id, discord_id, zgadnij, stawka)

    await interaction.response.send_message(
        f"✅ Zakład przyjęty! Runda #{runda_id}: zgadujesz **{zgadnij}** stacji, stawka **{stawka}** coinów.\n"
        f"Wypłaty: trafienie dokładne x{config.PAYOUT_TABLE[0]}, pudło o 1 x{config.PAYOUT_TABLE[1]}, "
        f"pudło o 2 x{config.PAYOUT_TABLE[2]}."
    )


@bot.tree.command(name="moje_zaklady", description="Pokaż swoje ostatnie zakłady")
async def moje_zaklady(interaction: discord.Interaction):
    bets = await db.get_user_bets(str(interaction.user.id))
    if not bets:
        await interaction.response.send_message("Nie masz jeszcze żadnych zakładów.")
        return

    lines = []
    for b in bets:
        if b["status"] == "resolved":
            status = f"rozliczona, wynik={b['result']}, wypłata={b['payout']}"
        else:
            status = "trwa"
        lines.append(f"Runda #{b['round_id']}: zgadywałeś {b['guess']}, stawka {b['stake']} ({status})")
    await interaction.response.send_message("\n".join(lines))


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    bot.run(config.DISCORD_TOKEN)
