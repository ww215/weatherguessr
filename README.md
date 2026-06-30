# WeatherBet — bot zakładów pogodowych na coiny (Discord)

Gra: **"Na ilu z N islandzkich stacji pogodowych temperatura przekroczy zadany
próg (np. 15°C) w ciągu najbliższych 48h?"**

Dane pobierane są z oficjalnego, darmowego API Islandzkiego Instytutu
Meteorologicznego (Veðurstofa Íslands), które hostuje także dane stacji
drogowych Vegagerðin (te same, które widać na umferdin.is):
https://api.vedur.is/weather/

## Instalacja

```bash
pip install -r requirements.txt
```

## Konfiguracja

1. Stwórz bota na https://discord.com/developers/applications
2. Skopiuj token i ustaw zmienną środowiskową:
   ```bash
   export DISCORD_TOKEN="twój_token_tutaj"
   ```
   (albo wpisz go bezpośrednio w `config.py`, niezalecane)
3. W `config.py` w `ADMIN_IDS` dodaj swoje Discord ID (Ustawienia Discord →
   Zaawansowane → Tryb dewelopera, potem PPM na siebie → Kopiuj ID).
4. Zaproś bota na serwer z uprawnieniami `applications.commands` + `bot`
   (uprawnienie "Send Messages" wystarczy).

## Uruchomienie

```bash
python bot.py
```

Pierwsze uruchomienie zsynchronizuje komendy slash (`/`) i utworzy plik
`weatherbet.db` (SQLite) w katalogu bota.

## Komendy

| Komenda | Opis |
|---|---|
| `/saldo` | Sprawdź stan konta coinów |
| `/daily` | Odbierz dzienny bonus (raz na 24h) |
| `/nowa_runda [prog] [godziny] [liczba_stacji]` | (Admin) Utwórz nową rundę |
| `/aktywne_rundy` | Lista trwających rund + aktualny postęp |
| `/zaklad runda_id zgadnij stawka` | Postaw zakład |
| `/moje_zaklady` | Twoje ostatnie zakłady i wyniki |
| `/ranking` | Top 10 graczy wg salda |

## Jak działa rozliczanie

- Bot co `POLL_INTERVAL_MINUTES` (domyślnie 20 min) pobiera jednym
  zapytaniem najnowsze pomiary ze wszystkich stacji i aktualizuje
  zapamiętane maksimum temperatury dla każdej stacji w każdej aktywnej
  rundzie.
- Co `RESOLVE_CHECK_INTERVAL_MINUTES` (domyślnie 5 min) bot sprawdza, czy
  któraś runda osiągnęła czas zamknięcia. Jeśli tak — liczy ile stacji
  osiągnęło próg i rozlicza wszystkie zakłady wg `PAYOUT_TABLE`
  w `config.py`:
  - trafienie dokładne → x5 stawki
  - pudło o 1 → x2 stawki
  - pudło o 2 → x1.2 stawki
  - większe pudło → przegrana (stawka przepada)

## Co warto dodać dalej (pomysły na rozbudowę)

- Zapamiętywanie kanału, na który bot wysyła ogłoszenie o wyniku rundy po
  rozliczeniu (obecnie tylko loguje do konsoli).
- Wykres historii temperatur dla danej rundy (np. matplotlib + embed z
  obrazkiem).
- Dynamiczne mnożniki wypłat na podstawie rozkładu zakładów innych graczy
  (pula/pari-mutuel zamiast stałej tabeli).
- Migracja z SQLite na PostgreSQL przy większym ruchu.
- Komenda `/anuluj_runde` dla admina (zwrot stawek).
