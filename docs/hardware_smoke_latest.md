# Hardware Smoke Test (Latest)

Generated: 2026-12-09 14:57:41Z

| Hub | Login | /info | /devices/wtp | /devices/sbus | /devices/virtual | /devices/lora | /devices/slink | /devices/modbus |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| WTP | TOKEN | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| SBUS2 | TOKEN | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| KLIMAK | TOKEN | 200 | 200 | 200 | 200 | 200 | 200 | 200 |

## Result

PASS

## Hubs not covered in this run

| Hub | Why |
|---|---|
| SBUS (sinum-tablica-sbus-1) | The address in the lab list now answers as another device (a Wi-Fi RS module): the board moved |
| VIDEO (tablica-video-nowa) | No TCP connection (offline) |
| LORA (sinum-lora) | Not part of the lab list on this day |

The three hubs above ran firmware 1.26.0-alpha.7 (SBUS2), alpha.9 (WTP) and alpha.10 (KLIMAK). Live end-to-end checks through Home Assistant: see `HARDWARE_TEST_PLAN.md`.
