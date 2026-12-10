# Plan testów na sprzęcie i napraw

Znane huby testowe:

| Hub | Domyślny adres | Uwagi |
|---|---|---|
| SBUS | `http://<SBUS_HUB_IP>` | może używać statycznego tokenu API |
| WTP | `http://<WTP_HUB_IP>` | login hasłem przez `/api/v1/login` |
| Video | `http://<VIDEO_HUB_IP>` | kamery IP/ONVIF, wymaga osobnej walidacji |
| LoRa | `http://<LORA_HUB_IP>` | gateway LoRa, ACW THO (temp/wilgotność), token `SINUM_LORA_TOKEN` |

Sekrety nie mogą być zapisane w repozytorium. Testy live uruchamiaj przez env:

```bash
export SINUM_SMOKE_HUBS="WTP=http://<WTP_HUB_IP>,SBUS=http://<SBUS_HUB_IP>,VIDEO=http://<VIDEO_HUB_IP>"
export SINUM_USERNAME="admin"
export SINUM_PASSWORD="<hub-password>"
python3 scripts/hardware_smoke_check.py
```

Dla hubów z tokenem można użyć zmiennej per label, np. `SINUM_SBUS_TOKEN`, `SINUM_LORA_TOKEN`.

### Smoke test samego huba LoRa

```bash
export SINUM_LORA_TOKEN="<lora-api-token>"
python3 scripts/hardware_smoke_check.py --hub LORA=http://<LORA_HUB_IP>
```

Wyniki sprawdź w `docs/hardware_smoke_latest.md`. Powinna pojawić się sekcja **LoRa Devices** z EUI urządzeń.

### Czego sprawdzić po deployu na RPi (LoRa)

1. W HA → Settings → Devices & Services → Sinum (sinum-lora) — sprawdź czy pojawiły się urządzenia LoRa
2. Na karcie urządzenia sprawdź:
   - **Serial number** = EUI (np. `70B3D59BA000A200`)
   - **Firmware** = `sw_version` z API
3. Sensory: temperatura, wilgotność, poziom baterii, RSSI — weryfikacja odczytu
4. Jeśli hub ma przekaźnik LoRa: test zapisu (OSTROŻNIE — fizycznie przełącza)
Token HA podawaj wyłącznie poza repo, np. jako sekret CI lub lokalny env.

---

## Smoke test sprzętowy (2026-06-24)

Read-only test API wykonany na obu hubach (logowanie + odczyt endpointów krytycznych):

| Hub | Login | `/api/v1/info` | `/api/v1/devices/wtp` | `/api/v1/devices/sbus` | `/api/v1/devices/virtual` |
|---|---|---|---|---|---|
| `<WTP_HUB_IP>` (WTP) | 200 | 200 | 200 | 200 | 200 |
| `<SBUS_HUB_IP>` (SBUS) | 200 | 200 | 200 | 200 | 200 |

Wniosek: łączność i autoryzacja działają, kluczowe endpointy zwracają poprawne odpowiedzi.

## Smoke test sprzętowy (2026-06-30)

Read-only smoke wykonany na pięciu aktywnych hubach przez `scripts/hardware_smoke_check.py`.
Źródło: `docs/hardware_smoke_latest.md`.

| Hub | `/api/v1/info` | `/api/v1/devices/wtp` | `/api/v1/devices/sbus` | `/api/v1/devices/virtual` |
|---|---:|---:|---:|---:|
| tablica-wtp (`<WTP_HUB_IP>`) | 200 | 200 | 200 | 200 |
| sinum-tablica-sbus-1 (`<SBUS_HUB_IP>`) | 200 | 200 | 200 | 200 |
| tablica-video-nowa (`<VIDEO_HUB_IP>`) | 200 | 200 | 200 | 200 |
| tablicaKlimak (`<KLIMAK_HUB_IP>`) | 200 | 200 | 200 | 200 |
| sinum-tablica-sbus2 (`<SBUS2_HUB_IP>`) | 200 | 200 | 200 | 200 |

Dodatkowo:
- HIL API coverage: 5/5 PASS, 0 critical failures.
- HIL smoke: 5/5 PASS.
- Kamera `tablica-video-nowa`: snapshot device `27` zwrócił HTTP 200.
- HIL WebSocket format: 4/4 non-video huby PASS.
- HA/RPi deploy check: zainstalowany manifest `0.5.21`, 5 config entries Sinum, registry migration przez HA WebSocket API usunęła 322 stare kolizje, pozostałe kandydaty migracji: 0.
- Finalny post-deploy smoke: 5/5 hubów PASS, źródło `docs/hardware_smoke_latest.md`.

---

## Testy end-to-end na żywo (2026-12-09)

Pakiet `tests/hardware_in_loop/test_ha_end_to_end.py` uruchamia prawdziwy rdzeń Home Assistant z integracją na prawdziwej centrali. Wywołuje usługi HA (cover, light, switch, climate, fan), odczytuje centralę surowym API i przywraca stan urządzeń. Odczyt surowym API jest konieczny: PATCH z nieznanym kluczem kończy się cicho (centrala odpowiada HTTP 304, a HA nie pokazuje błędu). Pakiet jest opt-in i **zapisuje do centrali**: bez `SINUM_HIL_HOST` i `SINUM_HIL_TOKEN` wszystkie testy są pomijane, a każdy scenariusz potrzebuje identyfikatora urządzenia z `SINUM_HIL_*` (lista w nagłówku pliku). Używaj centrali testowej.

```bash
export SINUM_HIL_HOST="<IP-centrali>"
export SINUM_HIL_TOKEN="<token-API>"
export SINUM_HIL_SBUS_BLIND=<id> SINUM_HIL_SBUS_DIMMER=<id> SINUM_HIL_SBUS_RELAY=<id>
python3 -m pytest tests/hardware_in_loop/test_ha_end_to_end.py -s
```

Scenariusze alarmu nie potrzebują identyfikatora: test sam tworzy jednorazowy wirtualny system alarmowy z losowym PIN-em, który nigdzie się nie wypisuje, i usuwa go na końcu. Scenariusz ładowarki potrzebuje `SINUM_HIL_OCPP_CHARGER=<id złącza>` i zmienia `auto_charge` punktu ładowania oraz wysyła `start_charge` i `stop_charge` (nie rusza kart ani tagów), po czym przywraca stan; drugi scenariusz wymaga wolnego złącza (`available`).

Wykonano na trzech centralach (firmware 1.26.0-alpha.7, alpha.9, alpha.10) z Home Assistant 2026.6.4 (wersja testowego RPi) i 2026.2.3 (przypięta w CI):

| Obszar | Scenariusz | Wynik |
|---|---|---|
| Cover | pozycja, stop w trakcie ruchu, zamykanie, stan opening/closing, tilt żaluzji | OK |
| Cover | komendy przez `POST /command`; stary `PATCH {"command": ...}` centrala ignoruje (HTTP 304) | znalezione i naprawione |
| Cover | brama: komenda, której centrala nie przyjęła, nie zmienia stanu | naprawione |
| Light | dimmer: jasność i wyłączanie; wirtualny integrator RGB: kolor, temperatura barwowa i jasność przez komendy (`led_color` i `white_temperature` są tylko do odczytu) | OK po naprawie |
| Light | sterowniki RGB WTP (id 226) i SBUS (id 274): kolor, jasność, wyłączanie przez `POST /command`; PATCH `color` zmieniał tylko kolor widżetu, nie diodę (2026-12-10) | znalezione i naprawione |
| Light | ściemniacz SBUS: `brightness=1` dawało `target_level` 0, a centrala przyjmuje 1–100 (HTTP 422) (2026-12-10) | znalezione i naprawione |
| Switch | przekaźnik SBUS i WTP, integrator przekaźników, przekaźnik domofonu | OK |
| Climate | termostat wirtualny, regulatory SBUS i WTP: temperatura i tryb | OK |
| Climate | manager pompy ciepła: `target_temperature.current` jest tylko do odczytu (HTTP 422), zapis idzie do klucza trybu (`heating`, `cooling`, `automatic`); w trybie `fireplace` brak temperatury docelowej (2026-12-10) | znalezione i naprawione |
| Fan | bieg wentylokonwektora SBUS (obiekt `fan`, klucz z kropką jest ignorowany) | znalezione i naprawione |
| Fan | `fan.turn_on` zawsze kończyło się `TypeError` (HA woła `async_turn_on(percentage, preset_mode)` pozycyjnie); WTP `fan_coil_v2` odrzuca `work_mode: automatic` (HTTP 422, ma tylko off/heating/cooling); wyłączenie i ponowne włączenie na WTP V2 i SBUS (2026-12-10) | znalezione i naprawione |
| Climate | manager pompy ciepła: `enabled` i `dhw_control.enabled` zapisują się i wracają (2026-12-10) | OK |
| Alarm | `PATCH {"bypassed", "pin"}` na strefie: HTTP 304, pole nieznane (metody usunięte) | znalezione i naprawione |
| Alarm | jednorazowy wirtualny system alarmowy z własnym PIN-em (test tworzy go i usuwa): uzbrojenie przez panel HA daje `arming`, po 15 s `armed_away`, rozbrojenie wraca do `disarmed`; brak PIN-u odrzucany przed wysłaniem; zły PIN: centrala odpowiada HTTP 200 i nie zmienia strefy, a panel nie pokazywał żadnego błędu (2026-12-10) | znalezione i naprawione |
| Notify | `POST /api/v1/notify`: HTTP 404 na firmware alpha.9, endpointu nie ma w API 1.26.0 | otwarta decyzja |
| WebSocket | HA widzi końcową pozycję rolety bez ręcznego odświeżenia (ok. 6 s) | OK |
| Video | tylko kamery są encjami kamery (8 → 2 na tablicy z domofonem) | naprawione |
| Start HA | nieosiągalna centrala nie blokuje startu (257 s → 65 s na RPi z sześcioma martwymi wpisami) | naprawione |
| OCPP | ładowarka (Sinum Lite 1.26.0-alpha.9, jeden punkt, dwa złącza) odczytana 2026-12-10, encje zbudowane z tych danych bez błędów; `auto_charge` zapisany przez HA i przywrócony; `start_charge` i `stop_charge` przyjęte bez błędu, ale bez podłączonego pojazdu złącze zostaje `available` i przełącznik zostaje wyłączony; ładowanie z pojazdem nie było uruchamiane | odczyt i zapis |
| OCPP | przełącznik `auto_charge` nie powstawał: `/parent-devices` zawiera rodziców wszystkich magistral, a punkt ładowania był szukany po samym `id`, więc trafiał na rodzica innej magistrali (2026-12-10) | znalezione i naprawione |
| NVR | rejestrator jest w sieci, brak tokenu API | niesprawdzone |

Uwaga: rolety WTP na `tablica-wtp` przyjmują komendę (HTTP 200), ale centrala po ok. 4 s cofa cel bez ruchu (stanowisko testowe); rolety SBUS się poruszają.

---

## Bramka wydania (CC + sprzęt)

Ten projekt traktuje testy jako walidację funkcji, nie "liczbę testów".
Przed każdym release obowiązuje bramka:

1. **CC (Coverage Check)** w CI (`ci.yml`) musi przejść z progiem `--cov-fail-under=80`.
2. **Functional Smoke Tests** (`tests.yml`) muszą przejść na PR/release.
3. **Manualny test sprzętowy** poniżej musi zostać odhaczony i udokumentowany.

### Manualny smoke test sprzętowy (release checklist)

Wykonaj na żywych hubach SBUS/WTP i zapisz wynik (OK/NOK + krótka notatka):

| Obszar | Scenariusz | Wynik |
|---|---|---|
| API/Auth | Ponowne logowanie token/JWT po restarcie HA | ☐ |
| MQTT | Zmiana stanu urządzenia propaguje się < 1 s | ☐ |
| Climate | `set_temperature` i `set_hvac_mode` działają | ☐ |
| Light | SBUS RGB: kolor + jasność + temp. barwowa | ☐ |
| Cover | Brama/roleta reaguje na open/close/stop | ☐ |
| Switch | Relay on/off zgodny ze stanem fizycznym | ☐ |
| Sensor | Odczyty temperatury/wilgotności bez regresji | ☐ |

Release bez pełnego przejścia tej checklisty powinien być traktowany jako RC, nie final.

---

## ELEMENT 1: RGB controller — jasność/kolor/temperatura
**Status: DONE ✓ (2026-06-22). Metoda zastąpiona 2026-12-10: sterowniki RGB WTP i SBUS przyjmują udokumentowane komendy `set_color`, `set_brightness`, `set_temperature`, `turn_on`, `turn_off` przez `POST /devices/<szyna>/<id>/command/<komenda>`; sceny Lua i PATCH koloru nie są już używane. Opis poniżej jest historyczny.**

### Metoda:
SBUS rgb_controller NIE obsługuje REST PATCH dla color/brightness — pola są read-only.
Rozwiązanie: trwała scena Lua per urządzenie (PATCH lua + activate).

### Potwierdzone Lua calls (SBUS):
- `sbus[id]:call("set_color", {"#RRGGBB", 200})` — zmienia kolor, zachowuje brightness
- `sbus[id]:call("set_brightness", {pct})` — zmienia jasność 0-100
- `sbus[id]:call("set_temperature", {kelvin, pct})` — ustawia temperaturę barwową

### Wyniki testów na sprzęcie (device 119 SBUS):
- turn_on(hs_color=[0,100], brightness=127) → bright=50, led=#800000 (czerwony 50%) ✓
- turn_on(hs_color=[120,100], brightness=255) → bright=100, led=#00ff00 (zielony 100%) ✓
- turn_on(brightness=77) → bright=30, led=#004d00 (zachował kolor, zmienił brightness 30%) ✓
- turn_on(color_temp_kelvin=6500) → mode=temperature ✓
- turn_off → state=False ✓

### Implementacja:
- `api.py`: `create_scene`, `patch_scene_lua`, `delete_scene`, `get_or_create_scene`
- `light.py` SinumBusRgbLight: `_ensure_lua_scene()`, `_run_lua()`, przepisany `async_turn_on`
- WTP rgb_controller: REST PATCH (Lua nie działa na WTP firmware RGB-P4 v1.1.1)

### Znane ograniczenia:
- WTP rgb_controller (226): Lua nie działa, REST color/brightness może być ignorowane w trybie temperature
- Po zmianie koloru przez Lua, harmonogram SBUS może przywrócić tryb temperature przy kolejnym cyklu

---

## ELEMENT 2: Dimmer (WTP/SBUS) — brightness
**Status: DONE ✓ (2026-06-22)**

### Wyniki testów (light.dimmer_122 → SBUS device 122):
- turn_on(brightness=128) → hub target_level=50 (128/255×100) ✓
- turn_on(brightness=255) → hub target_level=100 ✓
- turn_off → hub state=False ✓

---

## ELEMENT 3: Climate (termostat) — set_hvac_mode/set_temperature
**Status: DONE ✓ (2026-06-22)**

### Wyniki testów (climate.parter_1_termostat_1):
- set_temperature(22.0) → HA temperature=22.0 ✓
- set_hvac_mode(off) → HA state=off ✓
- set_hvac_mode(heat) → HA state=heat ✓

---

## ELEMENT 4: Cover (roleta/brama) — open/close/stop/position
**Status: PARTIAL (2026-06-22)**

### Wyniki testów:
- cover.brama (gate): komendy open/close dostarczone, state=open (brama fizycznie otwarta)
- cover.wirtualny_integrator_rolet: state=unknown, pos=None — wirtualne integratory nie mają feedbacku pozycji z fizycznych urządzeń WTP
- WTP hub: 0 urządzeń typu "blind" (rolety kontrolowane przez virtual integrators)

### Do zbadania:
- Czy komendy open/close dla wirtualnych integratorów docierają do hubu
- Brama: sprawdzić czy state zmienia się po czasie

---

## ELEMENT 5: Switch (relay) — on/off
**Status: DONE ✓ (2026-06-22)**

### Wyniki testów (switch.wirtualny_integrator_przekaznikow):
- turn_on → state=on ✓
- turn_off → state=off ✓

---

## ELEMENT 6: Sensor — odczyty temperatury/wilgotności
**Status: DONE ✓ (2026-06-22)**

### Wyniki:
- 374 sensory temperature/humidity w HA
- Porównanie z climate.current_temperature:
  - parter_3_temperatura: HA=26.5°C, climate.current=26.6°C ✓ (±0.1)
  - parter_5_temperatura: HA≈31.5°C, climate.current=31.5°C ✓
- Sensory z 0.0°C: termostaty bez fizycznego czujnika (current=None w climate) — poprawne zachowanie

### Znane issue:
- Termostaty bez czujnika pokazują 0.0°C zamiast "unavailable" — kosmetyczne

---

## Realizacja

Każdy element: test na sprzęcie → naprawić kod jeśli coś nie gra → test jednostkowy → przejść dalej.

## Podsumowanie

| Element | Status | Uwagi |
|---------|--------|-------|
| 1: RGB | ✓ DONE | od 2026-12-10 komendy REST (wcześniej scena Lua) |
| 2: Dimmer | ✓ DONE | target_level działa poprawnie |
| 3: Climate | ✓ DONE | temp i hvac_mode działają |
| 4: Cover | PARTIAL | gate OK, virtual integrators bez pozycji |
| 5: Switch | ✓ DONE | on/off działa |
| 6: Sensor | ✓ DONE | wartości poprawne, 0.0 dla brak czujnika |
