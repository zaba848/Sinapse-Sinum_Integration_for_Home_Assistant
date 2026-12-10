# Mostek Home Assistant

Integracja instaluje w każdej podłączonej centrali jedno **urządzenie niestandardowe**: **Home Assistant bridge**. Jest napisane w Lua (`lua_scripts/ha_bridge_device.lua`) i działa w obie strony bez żadnego adresu, portu ani webhooka:

- **Home Assistant do centrali**: powiadomienia push (`notify`) i wywołania Twoich własnych funkcji Lua (`call`). Integracja wysyła je jako polecenia urządzenia (`POST /api/v1/devices/virtual/<id>/command/<nazwa>`).
- **Centrala do Home Assistanta**: skrypt w centrali zapisuje zdarzenie do mostka, a Home Assistant odbiera je przez WebSocket, który i tak czyta.

API centrali nie ma endpointu REST do powiadomień push (firmware 1.26); mostek to sposób, w jaki `notify.*` i `sinum.send_notification` docierają do aplikacji Sinum.

## Co jest instalowane

| Element | Szczegóły |
|---|---|
| Urządzenie | urządzenie niestandardowe `Home Assistant bridge`, wariant `generic`, rozpoznawane po `integration_uid` (`ha-bridge`), więc kilka instancji Home Assistanta dzieli jeden mostek |
| Instalacja | przy starcie, dla każdego wpisu, nowego i istniejącego (opcja **Zainstaluj mostek Home Assistant w centrali**, domyślnie włączona) |
| Aktualizacja | kod Lua i wersja są podmieniane, gdy integracja ma nowszy mostek; Twoje rozszerzenie `ha_functions` i wszystko, co dodasz do elementów, zostaje |
| Bezpieczeństwo | każdy handler łapie własne błędy, urządzenie nigdy nie jest banowane, powiadomienia są ograniczone do 10 na minutę |
| Usunięcie | nigdy samoczynne. Usługa `sinum.remove_bridge` albo usunięcie urządzenia w aplikacji Sinum (najpierw wyłącz opcję, inaczej kolejny start zainstaluje je znowu). Przy wyłączonej opcji encje i urządzenie mostka znikają też z Home Assistanta |

Centrala, która odrzuci urządzenie (starszy firmware, token bez prawa zapisu), kosztuje jedno ostrzeżenie w logu i nic więcej; reszta działa. Sprawdzone na firmware 1.26.0-alpha.7, alpha.9 i alpha.10.

Home Assistant śledzi urządzenie w centrali: gdy usuniesz je w aplikacji Sinum, kolejne odpytanie (domyślnie co 30 s) to zauważy, powiadomienia wrócą na endpoint REST, a `sinum.install_bridge` zainstaluje mostek znowu. Urządzenie odtworzone pod innym id zostanie podjęte tak samo. Zanim integracja utworzy mostek, pyta centralę o aktualną listę, więc centrala wolno wstająca nie skończy z dwoma mostkami.

## Home Assistant do centrali

### Powiadomienia

`notify.<centrala>_notification` i usługa `sinum.send_notification` idą przez mostek:

```yaml
service: sinum.send_notification
data:
  title: "Drzwi wejściowe"          # do 65 znaków
  message: "Otwarte od 10 minut."   # do 500 znaków
  level: warning                    # info (domyślnie), warning lub error
  users: [1, 3]                     # identyfikatory użytkowników Sinum; wszyscy, gdy pominięte
```

Centrala odpowiada, zanim handler Lua się wykona, więc odrzucone powiadomienie (na przykład przez limit) widać w czujniku **Status** urządzenia mostka, a nie jako błąd wywołania usługi. Bez mostka integracja wraca do starego endpointu REST, którego firmware 1.26 nie ma; ten endpoint nie adresuje użytkowników, więc wywołanie z `users` kończy się błędem zamiast trafić do wszystkich.

### Wywoływanie własnych funkcji Lua

Mostek ma rozszerzenie Lua o nazwie `ha_functions` (aplikacja Sinum: rozszerzenia Lua urządzenia). Zaczyna od jednego przykładu, `ping`. Dopisuj własne funkcje do zwracanej tabeli; integracja nigdy jej nie nadpisuje:

```lua
return {
  ping = function(argument)
    return "pong " .. tostring(argument)
  end,
  garaz = function(argument)
    virtual[40]:call("open")   -- dowolny kod Lua centrali
    return "otwieram"
  end,
}
```

Wywołanie z Home Assistanta (tylko administratorzy), wynik w czujniku **Status**:

```yaml
service: sinum.call_hub_function
data:
  function: ping
  argument: "z Home Assistanta"
```

## Centrala do Home Assistanta

Skrypt w centrali (scena, automatyzacja albo inne urządzenie niestandardowe) wysyła zdarzenie, wywołując mostek. `<id>` widać jako `bridge.device_id` w diagnostyce integracji:

```lua
virtual[<id>]:call("event", JSON:encode({
  name = "dzwonek",
  payload = { pietro = 2 },
}))
```

Encja **Zdarzenie z centrali** (`event.home_assistant_bridge_hub_event`) wyzwala `hub_event` z atrybutami `name`, `payload`, `seq` i `time`. Ładunek, który nie mieści się w 512 znakach elementu tekstowego, jest odrzucany, a zdarzenie dostaje `truncated: true`.

```yaml
trigger:
  - platform: state
    entity_id: event.home_assistant_bridge_hub_event
condition:
  - "{{ trigger.to_state.attributes.name == 'dzwonek' }}"
```

## Encje i usługi

| Encja | Do czego |
|---|---|
| `sensor.home_assistant_bridge_status` (diagnostyczny) | wynik ostatniego polecenia: `#<n> <polecenie> ok albo error: <szczegół>` |
| `event.home_assistant_bridge_hub_event` | zdarzenia wysyłane przez skrypty centrali |

| Usługa | Do czego |
|---|---|
| `sinum.send_notification` | powiadomienie przez mostek (`level`, `users`) |
| `sinum.call_hub_function` | uruchomienie funkcji z `ha_functions` (tylko administratorzy) |
| `sinum.install_bridge` / `sinum.remove_bridge` | instalacja lub usunięcie urządzenia i przełączenie opcji (tylko administratorzy); wpis się przeładowuje |

## Ograniczenia, które warto znać

- Centrala ignoruje zapis elementu tekstowego o wartości równej obecnej, dlatego każde zdarzenie ma licznik (`seq`).
- Argument polecenia to jeden napis JSON; bardzo długie działają (próbowano 4000 znaków), ale obiekt lub tablica zamiast napisu jest przez centralę ignorowana.
- Element statusu pokazuje tylko ostatnie polecenie; dwa polecenia w krótkim odstępie nadpisują się.
- Plik diagnostyczny pokazuje id i wersję mostka, ale nigdy kodu Lua urządzenia niestandardowego (Twój może zawierać klucze albo PIN-y); podaje tylko jego długość.
