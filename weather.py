"""
Komunikacja z otwartym API Islandzkiego Instytutu Meteorologicznego
(Veðurstofa Íslands), które hostuje też dane stacji drogowych Vegagerðin.

Dokumentacja: https://api.vedur.is/weather/
"""

import aiohttp

BASE_URL = "https://api.vedur.is/weather"


async def fetch_latest_observations() -> dict[int, dict]:
    """
    Pobiera najnowsze godzinowe pomiary ze WSZYSTKICH stacji automatycznych
    w jednym zapytaniu i zwraca słownik {station_id: observation_dict}.

    Najważniejsze pola w observation_dict:
      t   - aktualna temperatura powietrza (°C)
      tx  - maksymalna temperatura w danej godzinie (°C)
      tn  - minimalna temperatura w danej godzinie (°C)
      f   - wiatr średni (m/s)
      fg  - poryw wiatru (m/s)
      time - znacznik czasu pomiaru (ISO)
    """
    url = f"{BASE_URL}/observations/aws/hour/latest?parameters=basic"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            resp.raise_for_status()
            data = await resp.json()

    return {row["station"]: row for row in data}


async def fetch_station_list(active_only: bool = True) -> list[dict]:
    """Pobiera pełną listę stacji (do np. komendy /stacje albo losowania puli)."""
    url = f"{BASE_URL}/stations?station_type=sj"
    if active_only:
        url += "&active=true"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            resp.raise_for_status()
            return await resp.json()
