# Sinapse — integracja Sinum dla Home Assistant

**Sinapse** łączy centralę automatyki budynkowej [TECH Sterowniki](https://www.techsterowniki.pl) **Sinum EH-01** z Home Assistant przez sieć lokalną. Urządzenia fizyczne i wirtualne z centrali są widoczne w HA jako natywne encje z pełnym odczytem, sterowaniem i aktualizacjami stanu w czasie rzeczywistym.

**Język:** [English](README.md) | Polski

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-blue.svg)](https://www.home-assistant.io)
[![Tests](https://img.shields.io/badge/testy-2500%2B%20OK-brightgreen.svg)](tests/)
[![CC Gate](https://img.shields.io/badge/CC-%E2%89%A44%20everywhere-brightgreen.svg)](tests/test_code_quality.py)
[![Version](https://img.shields.io/badge/wersja-0.10.0-blue.svg)](custom_components/sinum/manifest.json)
[![License](https://img.shields.io/badge/licencja-Source%20Available-lightgrey.svg)](LICENSE)

---

## Co zyskujesz

- **Prawdziwe centrale, prawdziwy Home Assistant**: sześć central laboratoryjnych na firmware 1.24 (lipiec 2026); 2026-12-09 trzy z nich ponownie na firmware 1.26.0-alpha.7 do alpha.10 z prawdziwym rdzeniem Home Assistant (ok. 2 500 encji Sinum)
- **15 platform encji**: climate, sensor, binary\_sensor, switch, cover, light, event, button, number, select, fan, notify, update, alarm\_control\_panel, camera
- **9 lokalnych powierzchni API**: Virtual, WTP, SBUS, LoRa, SLINK, Modbus, Video, OCPP, moduł urządzeń własnych — odpytywane równolegle co 30 s
- **Aktualizacje w czasie rzeczywistym** przez WebSocket (opóźnienie \< 1 s), most MQTT jako wariant awaryjny
- **2 400+ przechodzących testów** w 60+ plikach (plus opcjonalny pakiet na żywo z prawdziwą centralą), 100% pokrycia linii, CC ≤ 4 w każdej funkcji, czysty ruff i mypy

---

## Szybki start

```
1. HACS → Integrations → ⋮ → Custom repositories
   URL: https://github.com/zaba848/sinapse-sinum-integration-for-home-assistant
   Category: Integration

2. Zainstaluj "Sinum (Sinapse)" → Uruchom ponownie Home Assistant

3. Settings → Devices & Services → Add Integration → wyszukaj "Sinum"
   Wpisz adres IP centrali i token API

4. Transport WebSocket jest włączony domyślnie.
```

→ **[Pełny przewodnik instalacji ze zrzutami ekranu](docs/installation.pl.md)**

---

## Dokumentacja

| Dokument | Zawartość |
|---|---|
| [Przewodnik instalacji](docs/installation.pl.md) | HACS, instalacja ręczna, generowanie tokena, zrzuty ekranu |
| [Referencja encji](docs/entities.pl.md) | Wszystkie platformy, atrybuty, przykłady automatyzacji |
| [Transport czasu rzeczywistego](docs/real-time.pl.md) | Konfiguracja WebSocket + most MQTT (wariant awaryjny) |
| [Mostek Home Assistant](docs/bridge.pl.md) | Urządzenie niestandardowe, które integracja instaluje w centrali: powiadomienia, zdarzenia z centrali, własne funkcje Lua |
| [Przewodnik developera](docs/development.pl.md) | Środowisko, testy, reguły CC, nowe typy urządzeń |
| [Historia zmian](CHANGELOG.md) | Pełna historia wersji |
| [Bezpieczeństwo](SECURITY.md) | Zgłaszanie podatności |
| [Wkład w projekt](CONTRIBUTING.md) | Jak współtworzyć, styl kodu, lista kontrolna PR |

---

## Architektura

```
Centrala Sinum
    │  REST API (HTTP/JSON)  PATCH /api/v1/devices/{magistrala}/{id}
    ▼
SinumClient (api.py)
    │  aiohttp · auto-odświeżanie JWT · ponowna próba przy 408 · SinumNotSupportedError
    ▼
SinumCoordinator (coordinator.py)
    │  DataUpdateCoordinator · równoległy odczyt magistral · fallback na cache
    │  śledzenie removed_ids → czyszczenie przestarzałych encji z rejestru
    │
    ├──► Platformy encji (climate · sensor · switch · cover · light · …)
    │    Odczyt: coordinator.{magistrala}_devices[id]
    │    Zapis: coordinator.client.patch_{magistrala}_device(id, payload)
    │
    ├──► Most WebSocket (websocket.py)       ← zalecane
    │    Centrala wysyła zdarzenia device_state_changed
    │    Cache koordynatora aktualizowany natychmiast → encje odświeżane < 1 s
    │
    └──► Most MQTT (mqtt.py + lua_scripts/mqtt_bridge.lua)  ← wariant awaryjny
         Skrypt Lua w centrali publikuje zmiany do brokera MQTT
         Integracja subskrybuje i aktualizuje cache koordynatora
```

**Logowanie**: preferowany statyczny token API (bez wygaśnięcia). Alternatywnie login + hasło z JWT z automatycznym odświeżaniem przy 401.

**Obsługa błędów**: `SinumConnectionError` przy problemach sieciowych/JSON. Koordynator zwraca stan z cache podczas niedostępności centrali. Operacje zapisu trafiają do użytkownika jako `HomeAssistantError` w UI HA. HTTP 408 (zajęta magistrala) — jedna ponowna próba po 1 s.

---

## Obsługiwane urządzenia

### Platformy encji

| Platforma | Zakres |
|---|---|
| `climate` | Termostaty wirtualne · fan coile WTP/SBUS · regulatory temperatury · manager pompy ciepła · klimatyzatory (moduł urządzeń własnych) |
| `sensor` | Temperatura · wilgotność · CO₂ · ciśnienie · natężenie światła · PM · IAQ · moc · energia · napięcie · prąd · pogoda · diagnostyka centrali · Energy Center · status automatyzacji · harmonogramy · wartości ładowarki EV (OCPP) · czujnik światła domofonu · liczniki, baterie, falowniki i wartości pompy ciepła z modułu urządzeń własnych |
| `binary_sensor` | Zalanie · ruch · otwarcie · dym · wejście dwustanowe · stan zaworu fan coila WTP · łączność urządzeń nadrzędnych · stan ładowania EV · wejścia, ruch i połączenie domofonu · detekcje NVR |
| `switch` | Integratory przekaźników · przekaźniki WTP/SBUS · elektrozaczep · pompa zaworu · zawór wspólny · ładowanie EV i automatyczne ładowanie · przekaźnik domofonu · przełączniki detekcji NVR |
| `cover` | Integratory rolet wirtualnych · brama · sterowniki rolet WTP/SBUS |
| `light` | Integratory ściemniaczy/RGB · ściemniacze WTP/SBUS · sterowniki RGB WTP/SBUS |
| `event` | Zdarzenia przycisków fizycznych — idealne do automatyzacji HA (magistrale i moduł urządzeń własnych) · **Zdarzenie z centrali** mostka Home Assistant (zdarzenia wysyłane przez skrypty centrali) |
| `button` | Sceny Sinum Lua (uruchamiane przez `POST /activate`) · **Restart centrali** na urządzeniu centrali (domyślnie wyłączony) |
| `number` | Numeryczne zmienne środowiskowe Lua · wyjście analogowe SBUS (0–10 V) · otwarcie zaworu grzejnikowego (moduł urządzeń własnych) |
| `update` | Śledzenie firmware urządzeń nadrzędnych |
| `alarm_control_panel` | System alarmowy (jeśli dostępny w centrali) |
| `camera` | Kamery IP/ONVIF · kanały NVR · domofony — klatki RTSP (gdy dostępne dane logowania) + snapshot przez centralę (fallback) + widok na żywo WebRTC |

### Typy urządzeń na magistralach

**Virtual** — `thermostat` · `relay_integrator` · `blind_controller_integrator` · `gate` · `wicket` · `dimmer_rgb_controller_integrator` · `dimmer_rgb_integrator` · `heat_pump_manager`

**WTP** — `temperature_sensor` · `humidity_sensor` · `pressure_sensor` · `light_sensor` · `co2_sensor` · `iaq_sensor` · `aq_sensor` · `motion_sensor` · `flood_sensor` · `opening_sensor` · `smoke_sensor` · `two_state_input_sensor` · `relay` · `dimmer` · `rgb_controller` · `blind_controller` · `energy_meter` · `fan_coil` · `fan_coil_v2` · `temperature_regulator` · `button`

**SBUS** — `temperature_sensor` · `humidity_sensor` · `light_sensor` · `motion_sensor` · `two_state_input_sensor` · `analog_input` · `analog_output` · `impulse_meter` · `relay` · `dimmer` · `rgb_controller` · `fan_coil` · `temperature_regulator` · `button` · `valve_pump` · `common_valve` · `pulse_width_modulation` · `blind_controller` · `energy_meter`

**LoRa** — `temperature_sensor` · `humidity_sensor` · `opening_sensor` · `flood_sensor` · `relay` · `two_state_input_sensor` · `smoke_sensor`

**OCPP** (API 1.26, firmware z `/devices/ocpp`) — `car_charger`; punkt ładowania jest jego urządzeniem nadrzędnym

**Moduł urządzeń własnych** (API 1.26, `/devices/custom-device-module`; urządzenia nie leżą w pomieszczeniach, zob. [opis encji](docs/entities.pl.md)) — `relay` · `dimmer` · `rgb_controller` · `blind_controller` · `temperature_regulator` · `air_conditioner` · `radiator_actuator` · `common_valve` · `analog_input` · `analog_output` · `button` · `temperature_sensor` · `humidity_sensor` · `light_sensor` · `co2_sensor` · `pressure_sensor` · `iaq_sensor` · `aq_sensor` · `two_state_input_sensor` · `motion_sensor` · `flood_sensor` · `smoke_sensor` · `opening_sensor` · `energy_meter` · `battery` · `inverter` · `car_charger` · `water_meter` · `gas_meter` · `heat_meter` · `heat_pump` · `common_dhw_main`

**Video** — `ip_camera` · `onvif_camera` · `nvr_camera` · `intercom` oraz części domofonu: `relay` · `two_state_input_sensor` · `motion_sensor` · `light_sensor`

---

## Konfiguracja

### Opcje integracji (Settings → … → Sinum → Configure)

| Opcja | Domyślnie | Opis |
|---|---|---|
| Scan interval | 30 s | Interwał odpytywania REST (10–300 s). Zawsze aktywne jako ścieżka kontrolna. |
| Enable WebSocket real-time transport | **włączone** | Stałe połączenie WebSocket z centralą dla natychmiastowych aktualizacji. Zalecane. |
| WebSocket endpoint path | `/api/v1/ws` | Zmień tylko jeśli Twój firmware centrali używa innej ścieżki. |
| Enable MQTT real-time transport | wyłączone | Starszy wariant push przez Lua i MQTT. Używaj tylko gdy WebSocket nie działa. |
| MQTT topic prefix | `sinum` | Musi być zgodny z `TOPIC_PREFIX` w skrypcie `mqtt_bridge.lua`. |
| Zainstaluj mostek Home Assistant w centrali | **włączone** | Instaluje w centrali i aktualizuje jedno urządzenie niestandardowe, [mostek Home Assistant](docs/bridge.pl.md), przez które idą powiadomienia, zdarzenia z centrali i wywołania Twoich funkcji Lua. Wyłączenie opcji zostawia zainstalowany mostek w centrali; usuwa go usługa `sinum.remove_bridge`. |

### Reautoryzacja

Jeśli token lub hasło ulegną zmianie, HA wyświetli powiadomienie. Kliknij **Re-authenticate** i wpisz nowe dane — restart nie jest potrzebny.

### Wiele central

Wiele central Sinum można dodać jako oddzielne wpisy konfiguracyjne. Wszystkie usługi Sinum (`sinum.send_notification`, `sinum.update_schedule`, `sinum.upload_mqtt_bridge`, `sinum.run_scene`, `sinum.reboot_hub`, `sinum.call_hub_function`, `sinum.install_bridge`, `sinum.remove_bridge`) akceptują opcjonalne pole `entry_id` wskazujące konkretną centralę. Gdy załadowana jest więcej niż jedna centrala, wymagają go wszystkie usługi poza `sinum.send_notification`. Bez `entry_id` usługa `sinum.send_notification` wysyła powiadomienie przez każdą załadowaną centralę; identyfikatory użytkowników w `users` należą do jednej centrali, więc przy kilku centralach podawaj `entry_id`, gdy używasz `users`.

Gdy aktywne są dwie lub więcej central, nazwy urządzeń automatycznie otrzymują prefiks z nazwą centrali (np. `tablica-wtp: Energy Meter 1`), aby zapobiec kolizjom. W instalacjach z jedną centralą nazwy są wyświetlane bez prefiksu.

---

## Usługi HA

### `sinum.send_notification`

Wysyła powiadomienie push przez centralę do aplikacji mobilnej Sinum. Idzie przez [mostek Home Assistant](docs/bridge.pl.md), który integracja instaluje w centrali; `level` (`info`, `warning`, `error`) i `users` (identyfikatory użytkowników Sinum) są opcjonalne.

```yaml
service: sinum.send_notification
data:
  title: "Home Assistant"
  message: "Drzwi wejściowe otwarte od 10 minut."
  level: warning
```

### `sinum.update_schedule`

Aktualizuje harmonogram termiczny Sinum. Przydatne do dynamicznych programów grzewczych z automatyzacji HA.

```yaml
service: sinum.update_schedule
data:
  schedule_id: 3
  payload:
    name: "Tryb letni"
    periods:
      - start: "08:00"
        temperature: 210   # °C × 10
```

### `sinum.upload_mqtt_bridge`

Renderuje i wgrywa skrypt Lua mostu MQTT do sceny w centrali. Zastępuje ręczne kopiowanie kodu.

```yaml
service: sinum.upload_mqtt_bridge
data:
  scene_id: 1         # ID sceny w centrali do nadpisania
  mqtt_client_id: 1   # ID klienta MQTT z web UI Sinum
  dry_run: false      # true = podgląd skryptu Lua bez wgrywania
```

### `sinum.call_hub_function`

Uruchamia w centrali funkcję z rozszerzenia Lua `ha_functions` [mostka Home Assistant](docs/bridge.pl.md) (tylko administratorzy). Wynik widać w czujniku **Status** mostka. Są też `sinum.install_bridge` i `sinum.remove_bridge`.

```yaml
service: sinum.call_hub_function
data:
  function: ping
  argument: "z Home Assistanta"
```

### `sinum.reboot_hub`

Restartuje centralę (`POST /system/reboot`). Centrala jest niedostępna przez około minutę, a sterowanie ogrzewaniem jest w tym czasie wstrzymane; integracja łączy się ponownie sama. Usługę mogą wywołać tylko administratorzy. To samo robi przycisk **Restart centrali** na urządzeniu centrali; jest domyślnie wyłączony (włącz go w ustawieniach encji). Przycisk nie sprawdza uprawnień administratora: po jego włączeniu centralę może zrestartować każdy, kto w Home Assistant może naciskać przyciski.

```yaml
service: sinum.reboot_hub
data:
  entry_id: "<id wpisu konfiguracji>"   # tylko przy więcej niż jednej centrali
```

---

## Testowane centrale

| Centrala | Firmware | Virtual | WTP | SBUS | LoRa | SLINK | Modbus | Video | Alarm | Moduł własny |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tablica-wtp | 1.26.0-alpha.9 | 52 | 262 | 8 | 0 | 2 | 1 | 0 | 1 | 37 |
| sinum-tablica-sbus2 | 1.26.0-alpha.7 | 54 | 54 | 213 | 0 | 5 | 0 | 8 | 16 | 6 |
| tablicaKlimak | 1.26.0-alpha.10 | 30 | 59 | 38 | 0 | 0 | 0 | 0 | 0 | 64 |
| sinum-tablica-sbus-1 | 1.24.0-alpha.4 (2026-07, bez ponownego testu) | 171 | 35 | 436 | 0 | 0 | 1 | 0 | 3 | brak danych |
| tablica-video-nowa | 1.24.0-alpha.4 (2026-07, bez ponownego testu) | 6 | 21 | 77 | 0 | 0 | 1 | 6 | 0 | brak danych |
| sinum-lora | 1.24.0-alpha.4 (2026-07, bez ponownego testu) | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | brak danych |

2026-12-09, trzy pierwsze wiersze (liczby to urządzenia na centrali): testy smoke tylko do odczytu oraz testy end-to-end na żywo z prawdziwym rdzeniem Home Assistant (2026.6.4, wersja testowego Raspberry Pi; uruchamiane też na przypiętej w CI 2026.2.3), które wywołują usługi Home Assistant, odczytują centralę surowym API i przywracają stan. Home Assistant ładuje z tych trzech central odpowiednio 1 270, 812 i 448 encji Sinum (w kolejności tabeli) bez ostrzeżeń. Sprawdzone na sprzęcie: rolety (pozycja, stop, tilt, stan opening/closing), ściemniacze, przekaźniki, wirtualny integrator przekaźników, wirtualny integrator RGB, sterowniki RGB WTP i SBUS, brama, klimat (termostat wirtualny, manager pompy ciepła, regulatory SBUS i WTP), bieg wentylokonwektora SBUS, przekaźnik i czujniki domofonu, aktualizacje w czasie rzeczywistym przez WebSocket. Wiersze 1.24 przeszły testy smoke tylko do odczytu, API coverage, HIL smoke i WebSocket 2026-07-01 i nie były powtarzane. 2026-12-10 doszedł moduł urządzeń własnych (37, 6 i 64 urządzenia na pierwszej, drugiej i trzeciej centrali; „brak danych” = firmware bez tej magistrali, nie czytano). Na testowym Raspberry Pi daje 86 encji z dwóch pierwszych central, żadna niedostępna; zapis sprawdzono na klimatyzatorze i siłowniku grzejnikowym z trzeciej centrali i przywrócono stan.

**OCPP na sprzęcie:** odczytano Sinum Lite (1.26.0-alpha.9) z jednym punktem ładowania i dwoma złączami, wszystkie encje OCPP (42) powstają z tych danych bez błędów, przełącznik automatycznego ładowania zmieniono przez Home Assistant i przywrócono, a polecenia start i stop zostały przyjęte (pojazd nie był podłączony, więc ładowanie się nie rozpoczęło); pozostałe centrale testowe odpowiadają 404 na `/devices/ocpp`. **Alarm na sprzęcie:** jednorazowy wirtualny system alarmowy z własnym PIN-em, tworzony i usuwany przez test, uzbrajano i rozbrajano przez panel alarmowy Home Assistant (opóźnienie wyjścia, zły PIN, brak PIN-u). **Niesprawdzone na sprzęcie:** ładowanie z podłączonym pojazdem, kanały NVR oraz przyciski i zawory wspólne modułu urządzeń własnych (żadna centrala testowa ich nie ma; zrobione według specyfikacji API).

`tablica-wtp` (instalacja WTP-heavy): 108 przekaźników WTP, 17 sterowników rolet, 15 regulatorów temperatury, 28 przycisków, pełny zestaw czujników (temperatura/wilgotność/CO₂/IAQ/ciśnienie/światło/ruch/zalanie), 2 fan coile, 1 licznik energii. Jej rolety przyjmują komendę, ale centrala po ok. 4 s cofa cel bez ruchu (stanowisko testowe); rolety SBUS na `sinum-tablica-sbus2` się poruszają.

`sinum-tablica-sbus-1` (instalacja SBUS-heavy): 83 termostaty wirtualne, 51 regulatorów SBUS, 69 przekaźników SBUS, 38 ściemniaczy SBUS, 6 sterowników RGB SBUS, 30 przycisków SBUS, 134 czujniki temperatury SBUS, 46 czujników wilgotności SBUS, 1 manager pompy ciepła.

`sinum-lora` (brama LoRa): 2 urządzenia LoRa z czujnika Atim ACW THO (EUI 70B3D59BA000A200) — temperatura i wilgotność, poziom baterii, siła sygnału. EUI widoczny jako numer seryjny w rejestrze urządzeń HA.

---

## Kontrola jakości i testy

Bramki wymagane przed każdym mergem (testy, CC ≤ 4, ruff, mypy, brak poświadczeń w commitach) i testy na centralach laboratoryjnych po wydaniu (smoke test tylko do odczytu, zapisy z przywróceniem stanu, zdarzenia WebSocket) opisuje przewodnik developera: [Bramki jakości kodu](docs/development.pl.md#bramki-jakości-kodu) i [Testy na sprzęcie](docs/development.pl.md#testy-na-sprzęcie).

Test end-to-end na żywo (opcjonalny, **zapisuje do centrali i przywraca stan**; używaj centrali testowej) uruchamia prawdziwy rdzeń Home Assistant, wywołuje usługi Home Assistant i odczytuje centralę surowym API, bo PATCH z nieznanym kluczem niczego nie zmienia (HTTP 304). Bez `SINUM_HIL_HOST` i `SINUM_HIL_TOKEN` wszystkie testy są pomijane; każdy scenariusz potrzebuje też id urządzenia, którym może sterować (lista w nagłówku pliku):

```bash
export SINUM_HIL_HOST="<hub-ip>"
export SINUM_HIL_TOKEN="<api-token>"
export SINUM_HIL_SBUS_BLIND=<id> SINUM_HIL_SBUS_DIMMER=<id> SINUM_HIL_SBUS_RELAY=<id>
python3 -m pytest tests/hardware_in_loop/test_ha_end_to_end.py -s
```

### Pokrycie testami

| Miara | Wartość | Cel |
|---|---|---|
| Pliki testów | 90+ | ≥40 |
| Przypadki testowe | 2600+ | ≥1600 |
| Błędy ruff | 0 | 0 |
| Błędy mypy | 0 | 0 |
| Funkcje z CC > 4 | 0 | 0 |
| Magistrale we wspólnym pliku fixture | 6 z 9 (moduł urządzeń niestandardowych, OCPP i wideo mają fixture we własnych testach) | — |
| Sprzęt | 3 z 6 central sprawdzone ponownie na firmware 1.26 (2026-12-09) | 3/3 PASS |

---

## Znane ograniczenia

| Ograniczenie | Szczegóły |
|---|---|
| **Typ akcji przycisku SBUS bez transportu push** | Centrala SBUS zeruje pole `action` od razu po naciśnięciu. Naciśnięcie jest wykrywane przez `buttons_count`, ale `action` będzie `None` bez WebSocket/MQTT. |
| **Typ wirtualny `custom_device`** | Kontrakty Lua różnią się między instalacjami — nie mapowany na encje HA, z wyjątkiem [mostka Home Assistant](docs/bridge.pl.md), który instaluje sama integracja (czujnik **Status**, **Zdarzenie z centrali**). Używaj scen i automatyzacji. |
| **`thermostat_output_group`** | Tylko diagnostyczny sensor (liczba wyjść), bez encji sterujących. |
| **Integratory rolet wirtualnych** | Raportują `position = None` gdy brak podłączonych sterowników fizycznych (kwestia konfiguracji centrali). |
| **Energy Center** | Sensory pojawiają się tylko gdy firmware eksponuje `/api/v1/energy-center/*`. |
| **Harmonogramy** | Tylko odczyt + usługa `sinum.update_schedule`. Pełny edytor UI harmonogramów nie jest zaimplementowany. |
| **Czujniki LoRa** | Encje temperature, humidity, opening, flood, smoke i two-state-input zweryfikowane na sprzęcie (czujnik ACW THO). EUI widoczne jako numer seryjny, `software_version` jako firmware w rejestrze urządzeń HA. Zapis LoRa (przekaźnik) jest zaimplementowany, ale nie zweryfikowany sprzętowo. |
| **SLINK / Video** | Wymagają specyficznych modułów sprzętowych. Przekaźniki i liczniki energii SLINK są mapowane; kamery używają RTSP dla miniatur (gdy dane logowania są dostępne) i WebRTC dla widoku na żywo, ze snapshotem przez centralę jako fallback. Części domofonu (przekaźnik, wejścia, czujnik ruchu i światła) mają własne encje i nie są kamerami. |
| **Ładowarki OCPP, kanały NVR** | OCPP: odczytane na ładowarce (Sinum Lite 1.26.0-alpha.9), a przełącznik automatycznego ładowania zapisany i przywrócony; polecenia start i stop są przyjmowane, ładowanie z podłączonym pojazdem nie było uruchamiane. Kanały NVR wynikają z dokumentacji API i nie były sprawdzone na rejestratorze. Pozostałe centrale laboratoryjne (firmware 1.26.0-alpha.7 do alpha.10) nie mają `/devices/ocpp`; firmware bez endpointu po prostu nie tworzy encji ładowarek. PTZ i tryb nagrywania NVR nie są jeszcze zaimplementowane. |
| **Błędy 408 firmware alpha** | Sporadyczne przy odpytywaniu magistral. Integracja ponawia raz, potem serwuje stan z cache. |

---

## Bezpieczeństwo

Centrala komunikuje się po HTTP w sieci lokalnej.

- **Sieć**: umieść centralę na dedykowanym VLAN IoT. Zezwól tylko HA na dostęp do portu 80. Zablokuj bezpośredni dostęp z internetu.
- **Token zamiast hasła**: wygeneruj dedykowany token API dla integracji HA. Jest ograniczony zakresem, nie daje dostępu do powłoki i można go odwołać niezależnie.
- **Nie ujawniaj**: nie wklejaj tokena do zgłoszeń GitHub, logów, zrzutów ekranu ani wiadomości. Integracja usuwa go z diagnostyki HA.
- **TLS (opcjonalnie)**: umieść odwrotne proxy nginx lub Caddy na tym samym VLAN, które terminuje TLS i przekierowuje do centrali.
- **Ochrona reautoryzacji**: integracja blokuje reautoryzację po 5 kolejnych nieudanych próbach na 5 minut.

Szczegóły: [SECURITY.md](SECURITY.md)

---

## Oficjalne zasoby Sinum

| Zasób | URL |
|---|---|
| Dokumentacja REST API Sinum | <https://apidocs.sinum.tech/> |
| Podręcznik skryptowania Lua | <https://www.techsterowniki.pl/!uploads/SINUM/LUA_user_manual.pdf> |
| FAQ Sinum | <https://www.techsterowniki.pl/blog/system-sinum-najczesciej-zadawane-pytania> |
| Baza wiedzy | <https://www.techsterowniki.pl/blog/kategoria/sinum> |
| Integracja z Google Home | <https://www.techsterowniki.pl/blog/polaczenie-centrali-sinum-z-usluga-google-home> |
| Aplikacja Sinum Cloud | <https://sinum.tech/sign-in> |

---

## Informacja prawna

To nieoficjalny projekt społecznościowy. Nie jest powiązany z TECH Sterowniki, autoryzowany przez nich ani przez nich utrzymywany. Nazwy „TECH", „Sinum" oraz powiązane oznaczenia mogą być znakami towarowymi ich właścicieli. Integracja korzysta z lokalnego API centrali do sterowania urządzeniami we własnej instalacji użytkownika. Użytkownik odpowiada za zgodność użycia z prawem i regulaminami dostawcy.

---

## Licencja

**Source Available — Ograniczone użycie komercyjne**

© 2026 Tomasz Panek · Wszelkie prawa zastrzeżone

Użytek osobisty i niekomercyjna automatyka domowa: **bezpłatne**.  
Wdrożenie komercyjne, organizacyjne lub produktowe: **wymagana licencja** — kontakt: zaba9214@gmail.com.

Pełne warunki: [LICENSE](LICENSE)
