"""
Konfiguracja bota.

WAŻNE: ustaw zmienną środowiskową DISCORD_TOKEN albo wpisz token poniżej
(niezalecane w wersji produkcyjnej - lepiej trzymać w env/.env).
"""

import os

DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN", "WKLEJ_TUTAJ_TOKEN_BOTA")

# ID osób, które mogą tworzyć rundy (admini bota). Dodaj swoje Discord ID.
ADMIN_IDS = {
    # 123456789012345678,
}

DB_PATH = "weatherbet.db"

# Startowe saldo nowego gracza
STARTING_BALANCE = 1000

# Dzienny bonus
DAILY_BONUS = 75

# Domyślne parametry rundy
DEFAULT_THRESHOLD_C = 15.0
DEFAULT_DURATION_HOURS = 48
DEFAULT_STATION_COUNT = 25

# Co ile minut bot odpytuje API o nowe pomiary
POLL_INTERVAL_MINUTES = 20

# Co ile minut bot sprawdza, czy któraś runda powinna się zamknąć/rozliczyć
RESOLVE_CHECK_INTERVAL_MINUTES = 5

# Limity zakładów
MIN_STAKE = 10
MAX_STAKE_FRACTION = 0.5  # max 50% aktualnego salda na jeden zakład

# Mnożniki wypłat w zależności od odchylenia zgadywanej liczby od wyniku
# klucz = |guess - wynik|, wartość = mnożnik stawki
PAYOUT_TABLE = {
    0: 5.0,   # strzał idealny
    1: 2.0,   # pudło o 1
    2: 1.2,   # pudło o 2
}

# Pula stacji pogodowych do losowania rund (id, nazwa) - mix znanych miejsc
# z całej Islandii (część to stacje drogowe Vegagerðin, część IMO).
STATION_POOL = [
    (1470, "Reykjavík"),
    (1453, "Garðskagaviti"),
    (1361, "Grindavík"),
    (31640, "Reykjanesviti"),
    (6015, "Vestmannaeyjabær"),
    (6300, "Selfoss"),
    (6049, "Vík í Mýrdal"),
    (5544, "Höfn í Hornafirði"),
    (4271, "Egilsstaðaflugvöllur"),
    (4182, "Seyðisfjörður"),
    (3696, "Húsavík"),
    (3976, "Grímsey"),
    (3470, "Akureyri lögreglustöð"),
    (3752, "Siglufjörður"),
    (2738, "Bolungarvík"),
    (2642, "Ísafjörður - vindur"),
    (2050, "Stykkishólmur"),
    (1924, "Ólafsvík"),
    (1938, "Grundarfjörður"),
    (2304, "Bjargtangar"),
    (2481, "Hólmavík"),
    (3317, "Blönduós"),
    (3433, "Sauðárkrókur flugvöllur"),
    (1596, "Þingvellir"),
    (1777, "Hvanneyri"),
    (6935, "Hveravellir"),
    (1350, "Keflavíkurflugvöllur"),
    (4828, "Raufarhöfn"),
    (4300, "Mývatn"),
    (6499, "Skaftafell"),
]
