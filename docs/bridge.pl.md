# Mostek Home Assistant

Integracja instaluje w każdej podłączonej centrali jedno **urządzenie niestandardowe**: **Home Assistant bridge**. Jest napisane w Lua (`lua_scripts/ha_bridge_device.lua`) i działa w obie strony bez żadnego adresu, portu ani webhooka:

- **Home Assistant do centrali**: powiadomienia push (`notify`) i wywołania Twoich własnych funkcji Lua (`call`). Integracja wysyła je jako polecenia urządzenia (`POST /api/v1/devices/virtual/<id>/command/<nazwa>`).
- **Centrala do Home Assistanta**: skrypt w centrali zapisuje zdarzenie do mostka, a Home Assistant odbiera je przez transport WebSocket (domyślnie włączony).

API centrali nie ma endpointu REST do powiadomień push (firmware 1.26); mostek to sposób, w jaki `notify.*` i `sinum.send_notification` docierają do aplikacji Sinum.

## Co jest instalowane

| Element | Szczegóły |
|---|---|
| Urządzenie | urządzenie niestandardowe `Home Assistant bridge`, wariant `generic`, rozpoznawane po `integration_uid` (`ha-bridge`), więc kilka instancji Home Assistanta dzieli jeden mostek |
| Instalacja | przy starcie, dla każdego wpisu, nowego i istniejącego (opcja **Zainstaluj mostek Home Assistant w centrali**, domyślnie włączona) |
| Aktualizacja | kod Lua i wersja są podmieniane, gdy integracja ma nowszy mostek; Twoje rozszerzenie `ha_functions` i wszystko, co dodasz do elementów, zostaje |
| Bezpieczeństwo | każdy handler łapie własne błędy, urządzenie nigdy nie jest banowane, powiadomienia są ograniczone do 10 na minutę |
| Usunięcie | nigdy samoczynne. Usługa `sinum.remove_bridge` albo usunięcie urządzenia w aplikacji Sinum (najpierw wyłącz opcję, inaczej kolejny start zainstaluje je znowu). W obu przypadkach razem z urządzeniem znika Twoje rozszerzenie `ha_functions`: zachowaj kopię swojego kodu. Nowa instalacja przywraca tylko przykład `ping`. Przy wyłączonej opcji encje i urządzenie mostka znikają też z Home Assistanta |

Centrala, która odrzuci urządzenie (starszy firmware, token bez prawa zapisu), kosztuje jedno ostrzeżenie w logu i nic więcej; reszta działa.

Home Assistant śledzi urządzenie w centrali: gdy usuniesz je w aplikacji Sinum, kolejne odpytanie (domyślnie co 30 s) to zauważy, powiadomienia wrócą na endpoint REST, a `sinum.install_bridge` zainstaluje nowy mostek. Urządzenie odtworzone pod innym id zostanie podjęte tak samo. Zanim integracja utworzy mostek, pyta centralę o aktualną listę, więc centrala wolno wstająca nie skończy z dwoma mostkami.

Test na prawdziwej centrali z firmware 1.26.0-alpha.7, alpha.9 i alpha.10 zainstalował mostek, wysłał powiadomienie do jednego użytkownika, odebrał zdarzenie wysłane poleceniem przez API REST, uruchomił funkcję Lua, przekroczył limit powiadomień i usunął urządzenie. Przejęcie istniejącego mostka po restarcie, śledzenie urządzenia usuniętego w aplikacji Sinum, zdarzenia wysyłane ze skryptów Lua centrali i centralę, która odrzuca urządzenie, sprawdzają tylko testy jednostkowe.

## Home Assistant do centrali

### Powiadomienia

`notify.<centrala>_notification` i usługa `sinum.send_notification` idą przez mostek:

```yaml
service: sinum.send_notification
data:
  title: "Drzwi wejściowe"          # do 65 bajtów
  message: "Otwarte od 10 minut."   # do 500 bajtów
  level: warning                    # info (domyślnie), warning lub error
  users: [1, 3]                     # identyfikatory użytkowników Sinum; wszyscy, gdy pominięte
  entry_id: "<id wpisu konfiguracji>"   # tylko ta centrala; każda załadowana, gdy pominięte
```

Bez `entry_id` usługa wysyła przez każdą załadowaną centralę, z nim tylko przez tę jedną. Identyfikatory użytkowników Sinum należą do jednej centrali, więc przy kilku centralach podawaj `entry_id`, gdy używasz `users`.

Centrala odpowiada, zanim handler Lua się wykona, więc odrzucone powiadomienie (na przykład przez limit) widać w czujniku **Status** urządzenia mostka, a nie jako błąd wywołania usługi. Pusty tytuł idzie jako „Sinum”, bo mostek odrzuca powiadomienie bez tytułu. Błędy centrali i połączenia, także odrzucony token, kończą wywołanie czytelnym błędem, który `continue_on_error` w automatyzacji może pominąć. Bez mostka integracja wraca do starego endpointu REST. Ten endpoint nie adresuje użytkowników, więc wywołanie z `users` kończy się błędem zamiast trafić do wszystkich. W centrali bez tego endpointu (firmware 1.26) wywołanie kończy się błędem, który wskazuje mostek: włącz go w opcjach albo wywołaj `sinum.install_bridge`.

### Wywoływanie własnych funkcji Lua

Mostek ma rozszerzenie Lua o nazwie `ha_functions` (aplikacja Sinum: rozszerzenia Lua urządzenia). Zaczyna od jednego przykładu, `ping`. Dopisuj własne funkcje do zwracanej tabeli; aktualizacje mostka nigdy jej nie zmieniają:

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

Usunięcie mostka (`sinum.remove_bridge` albo usunięcie urządzenia w aplikacji Sinum) kasuje razem z nim to rozszerzenie, a nowa instalacja przywraca tylko `ping`. Trzymaj kopię swojego kodu.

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

Id zmienia się przy każdym ponownym utworzeniu mostka: po `sinum.remove_bridge` i nowej instalacji, po usunięciu urządzenia w aplikacji Sinum albo gdy inna instancja Home Assistanta zainstaluje go od nowa. Home Assistant sam przechodzi na nowe id; w skryptach centrali popraw `virtual[<id>]` ręcznie.

Encja **Zdarzenie z centrali** (`event.home_assistant_bridge_hub_event`) wyzwala `hub_event` z atrybutami `name`, `payload`, `seq` i `time`. Gdy zdarzenie zapisane jako JSON (`name`, `payload`, `seq` i `time`) ma więcej niż 512 znaków, ładunek jest odrzucany, a zdarzenie dostaje `truncated: true`. Centrala zapisuje w tym JSON-ie każdą literę spoza ASCII jako sześcioznakową sekwencję (`ż` to `\u017c`), więc polski tekst szybciej wypełnia 512 znaków.

```yaml
trigger:
  - platform: state
    entity_id: event.home_assistant_bridge_hub_event
condition:
  - "{{ trigger.to_state.attributes.name == 'dzwonek' }}"
```

Zdarzenia docierają do Home Assistanta tylko przez transport WebSocket (opcja **Włącz transport WebSocket w czasie rzeczywistym**, domyślnie włączona). Odpytywanie i most MQTT ich nie dostarczają: przy wyłączonej opcji encja **Zdarzenie z centrali** istnieje, ale nigdy nie wyzwala zdarzenia. Zdarzenie wysłane, gdy WebSocket jest rozłączony, na przykład w trakcie ponownego łączenia, przepada: odpytywanie nie odtwarza zdarzeń.

## Encje i usługi

| Encja | Do czego |
|---|---|
| `sensor.home_assistant_bridge_status` (diagnostyczny) | wynik ostatniego polecenia: `#<n> <polecenie> ok albo error: <szczegół>` |
| `event.home_assistant_bridge_hub_event` | zdarzenia wysyłane przez skrypty centrali |

| Usługa | Do czego |
|---|---|
| `sinum.send_notification` | powiadomienie przez mostek (`level`, `users`); z `entry_id` tylko przez tę centralę, bez niego przez każdą załadowaną |
| `sinum.call_hub_function` | uruchomienie funkcji z `ha_functions` (tylko administratorzy) |
| `sinum.install_bridge` / `sinum.remove_bridge` | instalacja lub usunięcie urządzenia i przełączenie opcji (tylko administratorzy); wpis się przeładowuje. Usunięcie urządzenia kasuje też Twój kod w `ha_functions` |

## Ograniczenia, które warto znać

- Centrala ignoruje zapis elementu tekstowego o wartości równej obecnej, dlatego każde zdarzenie ma licznik (`seq`).
- Argument polecenia to jeden napis JSON; bardzo długie działają (próbowano 4000 znaków), ale obiekt lub tablica zamiast napisu jest przez centralę ignorowana.
- Limity powiadomienia liczą bajty tekstu UTF-8, a nie znaki: tytuł 65, treść 500. Centrala odrzuca dłuższe powiadomienie (zmierzone na firmware 1.26.0), więc mostek przycina tekst. Polska litera ze znakiem diakrytycznym (ą, ł, ż i inne) zajmuje dwa bajty, więc polski tytuł zostaje ucięty wcześniej, przy 32 takich literach; cięcie nigdy nie rozdziela litery. Własne limity mostka też liczą bajty: nazwa zdarzenia 64, wynik funkcji 200.
- Element tekstowy centrali mieści 512 znaków (polska litera liczy się tam raz); dłuższą wartość centrala odrzuca.
- Element statusu pokazuje tylko ostatnie polecenie; dwa polecenia w krótkim odstępie nadpisują się.
- Gdy element Event zostanie usunięty lub zmieniony w aplikacji Sinum, zdarzenie z centrali, którego nie da się zapisać, pokazuje się jako błąd w Status, zamiast przepaść bez śladu (od wersji mostka 1.0.1). Usunięte elementy wracają przy następnej aktualizacji mostka.
- Plik diagnostyczny pokazuje id i wersję mostka, ale nigdy kodu Lua urządzenia niestandardowego (Twój może zawierać klucze albo PIN-y); podaje tylko jego długość.
