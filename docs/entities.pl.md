# Referencja encji — Sinapse / Sinum Integration

**[← Powrót do README](../README.pl.md)**

---

## Spis treści

- [Przegląd platform](#przegląd-platform)
- [Climate — klimat](#climate--klimat)
- [Sensor — czujnik](#sensor--czujnik)
- [Binary Sensor — czujnik binarny](#binary-sensor--czujnik-binarny)
- [Switch — przełącznik](#switch--przełącznik)
- [Cover — osłony](#cover--osłony)
- [Light — oświetlenie](#light--oświetlenie)
- [Event — zdarzenia przycisków](#event--zdarzenia-przycisków)
- [Button — sceny Sinum](#button--sceny-sinum)
- [Number — liczba](#number--liczba)
- [Update — aktualizacje](#update--aktualizacje)
- [Alarm Control Panel — panel alarmowy](#alarm-control-panel--panel-alarmowy)
- [Camera — kamera](#camera--kamera)
- [Domofon i NVR — magistrala wideo](#domofon-i-nvr--magistrala-wideo)
- [Ładowarka EV — OCPP](#ładowarka-ev--ocpp)
- [Dostępność urządzeń](#dostępność-urządzeń)

---

## Przegląd platform

| Platforma | Opis | Magistrale |
|---|---|---|
| `climate` | Termostaty, fan coile, regulatory, manager pompy ciepła | Virtual, WTP, SBUS |
| `sensor` | Temperatura, wilgotność, CO₂, energia, diagnostyka, wartości ładowarki EV i inne | Virtual, WTP, SBUS, LoRa, SLINK, Modbus, OCPP |
| `binary_sensor` | Zalanie, ruch, otwarcie, dym, stan zaworu, łączność, stan ładowania EV, detekcje domofonu i NVR | WTP, SBUS, LoRa, OCPP, Video |
| `switch` | Przekaźniki, elektrozaczep, pompa zaworu, zawór wspólny, ładowanie EV, przekaźnik domofonu, przełączniki detekcji NVR | Virtual, WTP, SBUS, LoRa, OCPP, Video |
| `cover` | Sterowniki rolet, bramy | Virtual, WTP, SBUS |
| `light` | Ściemniacze, sterowniki RGB | Virtual, WTP, SBUS |
| `event` | Zdarzenia naciśnięcia fizycznych przycisków; Zdarzenie z centrali ([mostek Home Assistant](bridge.pl.md)) | WTP, SBUS, Virtual (mostek) |
| `button` | Sceny Lua Sinum; Restart centrali (urządzenie centrali, domyślnie wyłączony) | Poziom centrali |
| `number` | Zmienne środowiskowe Lua, wyjście analogowe SBUS | Virtual, SBUS |
| `update` | Śledzenie firmware urządzeń nadrzędnych | Poziom centrali |
| `alarm_control_panel` | System alarmowy | Poziom centrali |
| `camera` | Kamery IP/ONVIF — zdjęcia RTSP + obraz na żywo WebRTC | Poziom centrali |

---

## Climate — klimat

### Termostat wirtualny (`thermostat`)

Steruje wirtualną strefą termostatyczną.

- **Tryby HVAC**: `heat` / `off`
- **Zakres temperatury**: odczytywany z centrali (`target_temperature_minimum` / `target_temperature_maximum`); wartości spoza zakresu są ograniczane przed wysłaniem
- **Temperatura bieżąca**: wyświetlana gdy czujnik fizyczny jest powiązany; w przeciwnym razie `unknown`
- **Format unique_id**: `{entry_id}_virtual_{device_id}`

### Fan Coil — WTP (`fan_coil`, `fan_coil_v2`)

Pełne sterowanie HVAC jednostką fan coil WTP.

- **Tryby HVAC**: `heat`, `cool`, `fan_only`, `off`
- **Tryby wentylatora**: `low`, `medium`, `high`
- **Temperatura zadana**: zapis przez REST PATCH

Fan coile WTP eksponują też encję `binary_sensor` ze stanem zaworu (`is_on = zawór otwarty`).

### Fan Coil — SBUS (`fan_coil`)

Identyczny jak fan coil WTP powyżej, ale komunikuje się przez magistralę SBUS.

### Regulator temperatury (`temperature_regulator` — WTP i SBUS)

Regulator grzewczy włącz/wyłącz z kontrolą temperatury.

- **Tryby HVAC**: `heat` / `off`
- **Temperatura zadana**: odczyt/zapis

### Manager pompy ciepła (`heat_pump_manager`)

Zarządza grupą centralnej pompy ciepła.

- **Tryby HVAC**: `heat`, `cool`, `off`
- **Temperatura zadana**: stosowana do zarządzanej grupy
- **Dodatkowe atrybuty stanu**: stany termostatów podrzędnych jako dane diagnostyczne

---

## Sensor — czujnik

### Jakość odczytu

Czujniki temperatury/wilgotności centrali zwracają `unknown` (nie `0.0`) gdy:
- Surowa wartość z centrali wynosi `0` i urządzenie nie ma czujnika fizycznego (`zero_is_unavailable = True`)
- Urządzenie raportuje `status = "offline"`
- Obecna jest wartość strażnikowa centrali `−3276.8` (wewnętrzny kod SBUS oznaczający „brak odczytu")

Zapobiega to pojawianiu się fałszywych odczytów 0,0 °C na wirtualnych termostatach bez powiązanego sprzętu.

### Typy czujników

| Klasa urządzenia | Jednostka | Skala | Uwagi |
|---|---|---|---|
| Temperatura | °C | ×0,1 | Surowa wartość to °C × 10 |
| Wilgotność | %RH | ×0,1 | Surowa wartość to %RH × 10 |
| CO₂ | ppm | ×1 | |
| Natężenie światła | lx | ×1 | |
| Ciśnienie | hPa | ×0,1 | |
| PM2,5 | µg/m³ | ×1 | |
| PM10 | µg/m³ | ×1 | |
| Indeks IAQ | — | ×1 | Wskaźnik jakości powietrza |
| Moc | W | ×1 | |
| Energia | kWh | ×0,001 | Surowa wartość w Wh |
| Napięcie | V | ×0,1 | |
| Prąd | A | ×0,01 | |
| Licznik impulsów | — | ×1 | Licznik skumulowany |
| Wejście analogowe | V | mapowane 0–10 V | Skala SBUS 0–100 |
| Pogoda | — | — | Enum: słonecznie, pochmurnie, deszcz, śnieg, … |

### Czujniki specjalne

**Diagnostyka centrali**: wersja firmware, wersja API, nazwa centrali, czas pracy — eksponowane jako encje `sensor.sinum_*_hub_info_*`.

**Mostek Home Assistant**: urządzenie niestandardowe, które integracja instaluje w centrali, z diagnostycznym czujnikiem **Status** (wynik ostatniego polecenia) i encją **Zdarzenie z centrali** (zdarzenia wysyłane przez skrypty centrali). Zobacz [bridge.pl.md](bridge.pl.md).

**Restart centrali**: `button` (klasa restart, kategoria konfiguracji) na urządzeniu centrali, który wywołuje `POST /system/reboot`. Jest domyślnie wyłączony, bo restart przerywa sterowanie ogrzewaniem na około minutę; to samo robi usługa `sinum.reboot_hub`.

**Energy Center**: temperatura zasilania, temperatura zasobnika, statystyki produkcji — pojawiają się tylko gdy firmware centrali udostępnia `/api/v1/energy-center/*`.

**Status automatyzacji**: znacznik czasu `last_run` i tekst `status` dla każdego skryptu automatyzacji Sinum.

**Podsumowania harmonogramów**: nazwa aktywnego okresu i temperatura zadana dla harmonogramów termicznych.

**Temperatura zadana regulatora SBUS**: temperatura zadana jako dedykowany czujnik (uzupełnienie encji climate).

### Czujniki LoRa

Urządzenia LoRa komunikują się przez sieć bezprzewodową małej mocy. Każde urządzenie fizyczne jest pogrupowane pod **urządzeniem nadrzędnym** (brama Lora device) za pomocą mechanizmu `via_device` HA — w HA widoczna jest jedna karta urządzenia na fizyczny czujnik z wszystkimi jego encjami.

**Obsługiwane typy urządzeń LoRa** (sensor + binary_sensor):

| Typ urządzenia centrali | Czujniki | Binary sensory |
|---|---|---|
| `temperature_sensor` | temperatura, poziom baterii %, sygnał % | — |
| `humidity_sensor` | wilgotność, poziom baterii %, sygnał % | — |
| `opening_sensor` | poziom baterii %, sygnał % | otwarcie/kontakt |
| `flood_sensor` | poziom baterii %, sygnał % | zalanie |
| `smoke_sensor` | poziom baterii %, sygnał % | dym |
| `relay` | — | — (encja switch) |
| `two_state_input_sensor` | poziom baterii %, sygnał % | wejście dwustanowe |

**Pola rejestru urządzeń HA** (Ustawienia → Urządzenia):

| Pole | Źródło | Przykład |
|---|---|---|
| Numer seryjny | EUI LoRa (pole `eui`) | `70B3D59BA000A200` |
| Firmware | Pole `software_version` | `ACW THO v4.x/v5.x` |
| Producent | Stałe | `TECH Sterowniki` |
| Model | Klasa urządzenia centrali | `Sinum LoRa Temperature Sensor` |

EUI jednoznacznie identyfikuje fizyczny moduł radiowy i pojawia się w rejestrze urządzeń HA pod **Numer seryjny**. Przydatne do identyfikacji krzyżowej z interfejsem webowym Sinum lub serwerem sieci LoRa.

---

## Binary Sensor — czujnik binarny

| Typ urządzenia | Znaczenie `is_on` | Magistrala |
|---|---|---|
| `flood_sensor` | Wykryto zalanie | WTP, SBUS, LoRa |
| `motion_sensor` | Wykryto ruch | WTP, SBUS |
| `opening_sensor` | Kontakt otwarty | WTP, LoRa |
| `smoke_sensor` | Wykryto dym | WTP, LoRa |
| `two_state_input_sensor` | Wejście aktywne | WTP, SBUS |
| Stan zaworu `fan_coil` | Zawór otwarty | WTP |
| Urządzenie nadrzędne | Połączony | Poziom centrali |

### Dodatkowe atrybuty fan coil

Czujniki binarne fan coil WTP eksponują stany biegów jako dodatkowe atrybuty:

```
gear_1_active: true
gear_2_active: false
gear_3_active: false
```

---

## Switch — przełącznik

Fizyczne przekaźniki na magistralach WTP i SBUS oraz wirtualne integratory przekaźników.

### Filtrowanie

Przekaźniki oznaczone etykietą `managed_by_thermostat` w Sinum są **wykluczone** z encji switch — są sterowane przez platformę `climate`. Zapobiega to konfliktom podwójnego sterowania.

### Typy specjalne

| Typ | Opis |
|---|---|
| `relay_integrator` | Wirtualny przekaźnik (bez fizycznej magistrali) |
| `wicket` | Elektrozaczep / zwolnienie drzwi |
| `valve_pump` | Sterownik pompy zaworu SBUS |
| `common_valve` | Zawór wspólny SBUS |

---

## Cover — osłony

### Sterownik rolet — WTP (`blind_controller`)

- **Funkcje**: otwieranie, zamykanie, zatrzymanie, ustawianie pozycji (0–100%), pochylenie gdy centrala raportuje `current_tilt`/`target_tilt`
- **Stan**: `open`, `closed`, `opening`, `closing`, `stopped`
- **Śledzenie pozycji**: z pola `current_opening` centrali
- **Wykrywanie ruchu**: `is_opening` / `is_closing` porównuje `target_opening` z `current_opening`
- **Przywracanie po restarcie**: pozycja i pochylenie przywracane z ostatniego stanu HA
- **Brak kalibracji**: gdy centrala zgłasza `configuration_completed: false`, polecenia ruchu kończą się błędem „not calibrated” (centrala i tak by je zignorowała); zatrzymanie działa
- **Pozycjonowanie zgrubne**: sterowniki bez etykiety `percent_opening_control` przyjmują tylko 0/50/100% — żądana pozycja jest zaokrąglana do najbliższego kroku (dotyczy też SBUS)

### Integrator rolet wirtualnych (`blind_controller_integrator`)

Takie same funkcje jak roleta WTP. Stan jest `unknown`, a pozycja `None` gdy brak podłączonych sterowników fizycznych (problem konfiguracji centrali, nie błąd integracji).

### Brama — wirtualna (`gate`)

- **Funkcje**: otwieranie, zamykanie, zatrzymanie
- **Automat stanów**: open/close/opening/closing/stopped wyznaczane z pola `state` centrali
- **Pozycja**: nie obsługiwana (bramy nie raportują pozycji)

### Sterownik rolet SBUS (`blind_controller`)

- **Funkcje**: otwieranie, zamykanie, zatrzymanie, ustawianie pozycji, opcjonalnie pochylenie (gdy pola `current_tilt`/`target_tilt` są obecne)
- **Wykrywanie pochylenia**: automatyczne — encja obsługuje `SET_TILT_POSITION` gdy pola pochylenia są obecne w urządzeniu

---

## Light — oświetlenie

### Ściemniacz — WTP / SBUS (`dimmer`)

- **Funkcje**: włącz/wyłącz, jasność 0–100%
- **Sterowanie**: REST PATCH do centrali
- **Tryb koloru**: `BRIGHTNESS`

### Sterownik RGB — WTP (`rgb_controller`)

- **Funkcje**: włącz/wyłącz, jasność, kolor RGB, temperatura barwowa
- **Sterowanie**: udokumentowane komendy urządzenia, `POST /devices/wtp/{id}/command/{komenda}` z `set_color`, `set_brightness`, `set_temperature`, `turn_on`, `turn_off`. `led_color`, `brightness`, `white_temperature` i `color_mode` są wyjściami tylko do odczytu; PATCH ogólnej właściwości `color` zmienia tylko kolor widżetu urządzenia w aplikacji Sinum i nie rusza diody (sprawdzone na sprzęcie, firmware 1.26.0-alpha.9)
- **Tryb koloru**: `HS` dla koloru, `COLOR_TEMP` dla temperatury barwowej
- **Taśmy bez białych diod** (`led_strip_type` `rgb`): temperatura barwowa jest mieszana z czerwonego, zielonego i niebieskiego i wysyłana jako `set_color`
- **Kolejność komend**: włączenie (gdy wyłączony), potem kolor albo temperatura, na końcu jasność
- **Efekty**: animacje użytkownika sterownika (`animations`, tworzone w aplikacji Sinum) są efektami światła, pod swoimi nazwami, plus `off`. Wybór wysyła `activate_animation {"id": n}`; `off` wysyła `stop_animation` i centralka wraca do poprzedniego trybu. Kolor wysłany razem z efektem jest pomijany, bo zakończyłby animację. Sprawdzone na sprzęcie (sterowniki WTP i SBUS, firmware 1.26.0)

### Sterownik RGB — SBUS (`rgb_controller`)

- **Funkcje**: włącz/wyłącz, jasność, kolor RGB, temperatura barwowa
- **Sterowanie**: te same udokumentowane komendy co w sterowniku WTP, `POST /devices/sbus/{id}/command/{komenda}`, i te same efekty
- **Aktualizacja**: wersje do 0.8.3 sterowały sterownikami RGB SBUS przez trwałą scenę Lua o nazwie `_ha_rgb_sbus_{id}`. Integracja już ich nie używa ani nie usuwa; jeśli nie są potrzebne, usuń je w aplikacji Sinum

### Podświetlenie i kolor kafelka (urządzenia WTP i SBUS)

Urządzenia z etykietą `has_backlight` (przekaźniki, ściemniacze i sterowniki rolet na szynach WTP i SBUS; widziane na wszystkich trzech tablicach) mają na stronie urządzenia cztery encje ustawień, wszystkie w kategorii `config`:

| Encja | Typ | Właściwość centralki | Uwagi |
| --- | --- | --- | --- |
| Tryb podświetlenia | select | `backlight_mode` | `auto` (czujnik światła), `fixed` (stały), `off` |
| Jasność podświetlenia | number, 0–100 % | `backlight_brightness` | zapis tylko w trybie `fixed`; w `auto` centralka odpowiada HTTP 422, więc encja odmawia zmiany z czytelnym komunikatem |
| Kolor podświetlenia (spoczynek) | światło, kolor HS | `backlight_idle_color` | kolor diod, gdy urządzenie spoczywa; czarny oznacza wyłączone |
| Kolor podświetlenia (aktywny) | światło, kolor HS | `backlight_active_color` | kolor diod, gdy urządzenie jest aktywne; czarny oznacza wyłączone |

**Kolor kafelka**: przycisk WTP lub SBUS, który zgłasza `color`, ma też światło dla tej właściwości. `color` to kolor kafelka w aplikacji Sinum, a nie dioda; do wersji 0.8.4 encja nazywała się „podświetlenie przycisku”. Id encji zostało, zmieniła się tylko nazwa.

Zapis idzie przez REST `PATCH` na urządzeniu. Wyłączone światło zapisuje `#000000`, a włączone wraca do poprzedniego koloru.

### Wirtualne integratory ściemniaczy / RGB

Urządzenia wirtualne agregujące fizyczne ściemniacze lub sterowniki RGB. Taki sam interfejs sterowania jak ich fizyczne odpowiedniki.

---

## Event — zdarzenia przycisków

Fizyczne przyciski WTP i SBUS są eksponowane jako encje **Event** (`event.sinum_*`). Każde naciśnięcie generuje zdarzenie `pressed` z typem naciśnięcia.

### Jak działa wykrywanie

Koordynator porównuje dwa pola przy każdym odpytywaniu:

| Pole | Znaczenie |
|---|---|
| `action` | Typ naciśnięcia: `"single"`, `"double"`, `"hold"`, … |
| `buttons_count` | Skumulowany licznik naciśnięć — rośnie przy każdym naciśnięciu |

Oba pola są porównywane z poprzednim odpytywaniem. Zdarzenie generuje się gdy którekolwiek zmieni wartość. `buttons_count` wykrywa szybkie naciśnięcia tego samego typu, które inaczej zostałyby pominięte.

### Opóźnienie wykrywania naciśnięć

| Transport | Typowe opóźnienie |
|---|---|
| Tylko odpytywanie REST | Do 30 s (interwał odpytywania) |
| WebSocket włączony | < 1 s |
| Most MQTT włączony | < 1 s |

### Atrybuty zdarzenia

| Atrybut | Przykład | Opis |
|---|---|---|
| `action` | `"single"`, `"double"`, `"hold"` | Typ naciśnięcia z centrali |
| `buttons_count` | `42` | Skumulowany licznik po stronie centrali |

### Ograniczenie przycisków SBUS

Przyciski SBUS zerują pole `action` do `""` natychmiast po naciśnięciu. Do czasu odpytywania przez koordynator pole `action` może być już puste. Naciśnięcie JEST wykrywane przez `buttons_count`, ale `action` będzie `None` w zdarzeniu. Włącz WebSocket lub MQTT dla wykrywania typu naciśnięcia w czasie rzeczywistym.

### Automatyzowanie naciśnięć przycisków

**Opcja A — Wyzwalacz urządzenia (zalecana dla automatyzacji przez UI):**

```yaml
automation:
  - alias: "Długie naciśnięcie → Scena noc"
    trigger:
      - platform: device
        domain: sinum
        device_id: !secret button_device_id
        type: pressed
        subtype: hold
    action:
      - service: scene.turn_on
        target:
          entity_id: scene.noc
```

**Opcja B — Wyzwalacz stanu:**

```yaml
automation:
  - alias: "Przycisk salonu → przełącz światła"
    trigger:
      - platform: state
        entity_id: event.sinum_przycisk_salon
    action:
      - service: light.toggle
        target:
          area_id: salon
```

**Opcja C — Zdarzenie MQTT (najszybsze, wymaga mostu MQTT):**

```yaml
automation:
  - alias: "Przycisk przez zdarzenie MQTT"
    trigger:
      - platform: event
        event_type: sinum_button_event
    condition:
      - condition: template
        value_template: "{{ trigger.event.data.action == 'single' }}"
    action:
      - service: scene.turn_on
        target:
          entity_id: scene.wieczor
```

---

## Button — sceny Sinum

Sceny Sinum typu `code` są eksponowane jako encje `button`. Naciśnięcie przycisku wywołuje `POST /api/v1/scenes/{id}/activate`.

```yaml
service: button.press
target:
  entity_id: button.sinum_zamknij_rolety
```

Eksponowane są tylko sceny typu `code` — sceny status/trigger są tylko do odczytu (wyświetlane jako czujniki automatyzacji).

---

## Number — liczba

### Zmienne środowiskowe Lua

Zmienne numeryczne współdzielone przez skrypty Lua w centrali. Odczyt i zapis z automatyzacji HA pozwala przekazywać wartości zadane lub warunki wyzwalania do logiki po stronie centrali.

```yaml
# Ustaw wartość zadaną z HA
service: number.set_value
target:
  entity_id: number.sinum_temperatura_sypialnia
data:
  value: 22.5
```

```lua
-- Odczyt w scenie Sinum
local temperatura = variable[1]:getValue()
sbus[42]:setValue("target_temperature", temperatura * 10)
```

### Wyjście analogowe SBUS (0–10 V)

Bezpośrednie sterowanie wyjściem napięciowym. Zakres HA: `0`–`100` mapowany na `0–10 V`.

---

## Update — aktualizacje

Śledzenie firmware urządzeń nadrzędnych. Każde urządzenie nadrzędne Sinum (moduł sprzętowy) pojawia się jako encja `update` pokazująca zainstalowaną wersję firmware. Aktualizacja firmware przez tę encję nie jest obsługiwana — użyj interfejsu webowego Sinum.

---

## Alarm Control Panel — panel alarmowy

Dostępny tylko gdy centrala ma system alarmowy (`/api/v1/devices/alarm-system` zwraca dane).

Jedna encja na strefę alarmową.

- **Akcja**: uzbrojenie (away). Centrala ma jedną komendę uzbrajania i przyjmuje ona tylko PIN, więc nie ma trybów home ani night.
- **Stany**: `disarmed`, `arming` (trwa opóźnienie wyjścia), `armed_away`, `pending` (trwa opóźnienie wejścia), `triggered` (naruszenie, pożar, alarm osobisty lub zalanie)
- **Kod**: do uzbrajania i rozbrajania potrzebny jest numeryczny PIN systemu alarmowego; bez niego wywołanie jest odrzucane, zanim cokolwiek trafi do centrali.
- **Zły PIN**: wirtualny system alarmowy odpowiada HTTP 200 i zostawia strefę bez zmian. Panel porównuje strefę po komendzie z tym, o co poproszono, i zgłasza błąd „The hub did not arm the alarm: check the PIN code" (albo „disarm"). Strefa Satel podąża za swoją centralką i może się spóźniać względem odpowiedzi, więc tak nie jest oceniana.
- **Dodatkowe atrybuty**: `entry_delay_s`, `exit_delay_s`, `armed_mode` (gdy centrala go podaje), lista wejść w formacie `{klasa}/{id}`

---

## Camera — kamera

Kamery IP i ONVIF (`ip_camera`, `onvif_camera`), kanały NVR (`nvr_camera`) i domofony (`intercom`) skonfigurowane w Sinum są eksponowane jako encje kamery HA (pozostałe części domofonu nie są kamerami, patrz niżej).

- **Snapshoty**: pobierane przez endpoint proxy centrali `/api/v1/devices/video/{id}/snapshot` (JPEG odkodowany z base64).
- **Transmisja na żywo**: włączona dla typów `ip_camera` i `onvif_camera` przez `CameraEntityFeature.STREAM`. HA obsługuje połączenie RTSP wewnętrznie — adres URL nie jest przesyłany do przeglądarki. Przy starcie transmisji odpytywany jest endpoint `/api/v1/devices/video/{id}` celem pobrania niezamaskowanych danych uwierzytelniających. Jeśli centrala nadal maskuje hasło, HA wraca do trybu snapshot.
- **Status**: `is_on = True` gdy status kamery to `"online"`.
- **Marka**: pobierana z pola `variant` centrali (np. `hikvision`); typ `generic` nie wyświetla marki.
- **Dodatkowe atrybuty**: `video_type`, `ip`, `port`, `url_path`, `mac`, `status`, `purpose`, `room_id` — dane uwierzytelniające nigdy nie są eksponowane.
- **Dostępność**: wynika z `CoordinatorEntity.available` (flaga `last_update_success` koordynatora).

---

## Domofon i NVR — magistrala wideo

Magistrala wideo (`/api/v1/devices/video`) przenosi kamery, a także części domofonu i kanały rejestratora (NVR). Tylko kamery (`ip_camera`, `onvif_camera`, `nvr_camera`, `intercom`) stają się encjami kamery; przekaźniki i czujniki domofonu pojawiały się dotąd także jako kamery, co było błędem.

| Typ urządzenia | Encje | Uwagi |
|---|---|---|
| `intercom` | kamera, sensor binarny **Połączenie** | Włączony, gdy domofon trzyma ofertę WebRTC (ktoś dzwoni; ok. 30 s) |
| `relay` (wyjście domofonu) | `switch` | `PATCH state`; sprawdzone na domofonie laboratoryjnym |
| `two_state_input_sensor` | `binary_sensor` Wejście | |
| `motion_sensor` | `binary_sensor` Ruch | PIR lub radar |
| `light_sensor` | `sensor` natężenie światła (lx) | |
| `nvr_camera` (kanał NVR) | kamera, po jednym `binary_sensor` na detekcję zgłaszaną przez kanał (`supported_detections`: ruch, osoba, pojazd, przekroczenie linii, włamanie, wejście/wyjście ze strefy, sabotaż, wejście alarmowe, twarz, tablica rejestracyjna), `sensor` Ostatnia detekcja (enum, wiek w sekundach jako atrybut), po jednym `switch` na detekcję z `detections_enabled` | Przełączniki detekcji używają `enable_detection` / `disable_detection`; rejestrator stosuje je w tle, więc przełącznik podąża za `detections_enabled`, gdy rejestrator to zgłosi |

Części domofonu są grupowane pod urządzeniem domofonu. Encje kanałów NVR **nie** były sprawdzone na prawdziwym rejestratorze (brak na tablicach laboratoryjnych); encje domofonu były. Jeszcze nie zaimplementowane: komendy PTZ (`ptz_move`, `ptz_stop`, `ptz_preset`, `ptz_cruise`), `set_record_mode`, status i informacje rejestratora (`/parent-devices/video/{id}/nvr/status`, `/nvr/info`).

---

## Ładowarka EV — OCPP

Punkty ładowania podłączone przez OCPP (magistrala `ocpp`, typ urządzenia `car_charger`) wymagają firmware, który udostępnia `/api/v1/devices/ocpp` (API Sinum 1.26). Starszy firmware odpowiada 404 i encje nie powstają. Odczytane i zmapowane na prawdziwym punkcie ładowania (Sinum Lite 1.26.0-alpha.9 z jednym punktem ładowania i dwoma złączami, 2026-12-10): wszystkie encje powstają z tych danych bez błędów, a przełącznik automatycznego ładowania zmieniono przez Home Assistant i przywrócono. Centrala przyjmuje `start_charge` i `stop_charge`; bez podłączonego pojazdu złącze zostaje `available`, więc ładowanie się nie rozpoczęło, a przełącznik został wyłączony. Ładowanie z podłączonym pojazdem nie było uruchamiane na sprzęcie.

| Encja | Platforma | Źródło | Uwagi |
|---|---|---|---|
| Status złącza | `sensor` (enum) | `connector_status` | available, preparing, charging, suspended_evse, suspended_ev, finishing, reserved, unavailable, faulted |
| Moc ładowania | `sensor` | `charge_power` | mW → W |
| Bateria pojazdu | `sensor` | `soc` | % |
| Temperatura ładowarki | `sensor` (diagnostyczny) | `temperature` | ×0,1 °C |
| Energia naładowana: razem, dziś | `sensor` | `energy_charged_total`, `energy_charged_today` | Wh, `total_increasing` |
| Faza 1–3: moc, napięcie, prąd | `sensor` (diagnostyczny) | `phase_N.active_power`, `.voltage`, `.current` | mW, mV, mA → W, V, A. Faza 1 jest włączona domyślnie; faza, której ładowarka nie zgłasza, nie dostaje encji |
| Ładowanie, Pojazd podłączony, Problem | `binary_sensor` | `connector_status` | Problem = `faulted` |
| Ładowanie | `switch` | `connector_status`; komendy `start_charge` / `stop_charge` | Włączony podczas ładowania; bez stanu optymistycznego, stan aktualizuje odpowiedź centrali i zdarzenia WebSocket |
| Automatyczne ładowanie | `switch` (konfiguracja) | `auto_charge` punktu ładowania (urządzenia nadrzędnego) | `PATCH /parent-devices/ocpp/{id}`; tylko gdy punkt ładowania zgłasza to ustawienie. Punkt ładowania jest szukany po klasie (`ocpp_parent_device`) i id, bo `/parent-devices` wymienia rodziców wszystkich magistral, a id jest unikalne tylko w obrębie klasy |

Urządzenie ładowarki ma identyfikator punktu ładowania jako numer seryjny i wersję oprogramowania; punkt ładowania jest jego urządzeniem nadrzędnym.

---

## Moduł urządzeń własnych

Urządzenia modułu urządzeń własnych (`/devices/custom-device-module`, pisane w Lua w aplikacji Sinum) są czytane jako osobna magistrala `custom_device_module`. Nie leżą w pomieszczeniach i nie mają urządzenia nadrzędnego; każde niesie identyfikator swojego urządzenia własnego i `uuid` modułu. Ich właściwości są takie jak w WTP, więc używają encji WTP na własnym magazynie. Zdarzenia websocket przychodzą z klasą `custom_device_module`.

| Typ modułu | Encja |
| --- | --- |
| `relay` | przełącznik (PATCH `state`) |
| `dimmer` | światło |
| `rgb_controller` | światło z kolorem, temperaturą bieli, jasnością i animacjami sterownika jako efektami (udokumentowane komendy urządzenia) |
| `blind_controller` | roleta z pozycją i pochyleniem (udokumentowane komendy urządzenia) |
| `temperature_regulator` | climate; temperatura docelowa i czujnik binarny `target_reached` |
| `air_conditioner` | climate: włączony/wyłączony, tryb (`automatic` = grzanie/chłodzenie, `cooling`, `heating`, `fan`, `drying`), temperatura docelowa, prędkość wentylatora i wahanie pionowe/poziome, każde oferowane tylko wtedy, gdy urządzenie podaje wybór. `eco` i `ion` nie mają odpowiednika w Home Assistant: nie są oferowane, a bieżący tryb zostaje czytelny w atrybucie `mode` |
| `temperature_sensor`, `humidity_sensor`, `light_sensor`, `co2_sensor`, `pressure_sensor`, `iaq_sensor`, `aq_sensor` | czujniki (oraz bateria i sygnał, gdy są zgłaszane; klimatyzator zgłasza `battery: 0` i nie dostaje czujnika baterii) |
| `two_state_input_sensor`, `motion_sensor`, `flood_sensor`, `smoke_sensor`, `opening_sensor` | czujniki binarne (zwykły boolean na typ) |
| `analog_output` | liczba |
| `analog_input` | czujnik w jednostce urządzenia i diagnostyczny czujnik binarny `value_valid` |
| `radiator_actuator` | liczba dla otwarcia zaworu w granicach `opening_minimum`–`opening_maximum` (PATCH `opening`) |
| `common_valve` | przełącznik dla `enabled` (PATCH), `blockade` jako atrybut |
| `button` | encja zdarzenia (`pressed`, z akcją i liczbą przycisków) oraz czujnik ostatniej akcji |
| `energy_meter` | moc czynna łączna (W) i energia łączna (Wh) |
| `battery` | stan naładowania, moc ładowania, energia naładowana i rozładowana dziś |
| `inverter` | moc PV, moc oddawana do sieci, energia wyprodukowana |
| `car_charger` | moc ładowania i energia naładowana |
| `water_meter`, `gas_meter`, `heat_meter` | czujniki objętości i przepływu; licznik ciepła dodaje temperaturę zasilania i powrotu (jego energię czyta wspólny opis) |
| `heat_pump` | zapotrzebowanie cieplne (`none`, `heat`, `cool`), temperatury, `electric_heater_active` i diagnostyczny czujnik binarny `enabled`. Tylko odczyt: bez encji climate, bo API nie ma udokumentowanego zapisu sprawdzonego na sprzęcie |
| `common_dhw_main` | temperatury i czujnik binarny `heat_demand`, tylko odczyt z tego samego powodu |

Jednostki wg API: moc w mW, energia w Wh, objętości i przepływy w 0,01 m³ i 0,01 m³/h, temperatury w 0,1 °C; czujniki je przeliczają. Zapis sprawdzono na centrali testowej dla klimatyzatora (`state`, `mode`, `fan_speed`, razem i osobno) i siłownika grzejnikowego (`opening`); każdą wartość przywrócono.

Diagnostyka wymienia urządzenia pod `cdm_devices`; wartości pod kluczami podobnymi do poświadczeń są zasłaniane na każdej głębokości.

## Dostępność urządzeń

Wszystkie encje Sinum używają `available = bool(self._device)`. Gdy centrala jest niedostępna i koordynator wraca do cache, wszystkie encje pozostają dostępne ze stanem z cache. Jeśli cache jest pusty (świeży restart HA z niedostępną centralą), encje pokazują `unavailable`.

Gdy urządzenie zostanie trwale usunięte z centrali, encje HA dla tego urządzenia są automatycznie usuwane z rejestru encji i rejestru urządzeń przy kolejnym udanym odświeżeniu koordynatora. Tak samo znikają urządzenia nadrzędne (sterowniki i moduły z listy urządzeń nadrzędnych centrali) razem z encjami łączności, problemu i aktualizacji, gdy odświeżenie odczyta niepustą listę, na której ich już nie ma; nieudany odczyt niczego nie usuwa.

## Nazwy urządzeń w konfiguracji z wieloma centralami

Gdy skonfigurowana jest tylko jedna centrala Sinum, nazwy urządzeń wyświetlane są bez prefiksu (np. `Energy Meter 1`). Gdy aktywne są dwie lub więcej central, nazwa centrali jest automatycznie dodawana jako prefiks do każdej nazwy urządzenia (np. `tablica-wtp: Energy Meter 1`), aby zapobiec kolizjom między identycznie nazwanymi urządzeniami na różnych centralach.

Prefiks jest dodawany dynamicznie — pojawia się gdy tylko załadowany zostanie drugi wpis konfiguracji centrali i znika, gdy liczba powróci do jednej (po restarcie HA).
