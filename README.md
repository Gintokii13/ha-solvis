<p align="center"><img src="docs/images/icon.png" width="96" alt=""></p>

# Solvis for Home Assistant

Custom integration for Solvis heating systems with a SolvisControl 3 controller.
It reads the SolvisPortal (cloud) and, optionally, the controller itself in the
local network (Modbus TCP).

![Plant schema card with example values](docs/images/schema-card.png)

> Community project, not affiliated with or endorsed by Solvis. "Solvis" and
> "SolvisControl" are names of their respective owner and are used here only to
> say which systems the integration works with.

## Features

- All logging values of the controller (temperatures, outputs, heat pump, heating
  element, PV2Heat …) in minute resolution
- All counters with full resolution, including heat energy and run time of the
  electrical heating element, heat and electrical energy of the heat pump,
  starts, solar and hot water heat
- Control parameters (read-only, diagnostic) and writable end-user parameters
  (e.g. hot water set point, heating circuit operating mode)
- Button to start hot water reheating
- Optional local access (Modbus TCP): live values every 15 s, parameters read
  from the controller, changes written directly, installer settings of the
  heating circuits (curve, slope, fixed flow temperatures, hot water priority),
  reheating switch, digital input fault, firmware versions
- Device events (messages) in plain German text, as shown by the portal
- Diagnostics download with the raw portal data

## Installation

The repository is not part of the store catalog; add it by link.

**Marketplace (Home Assistant 2026.11 and later)**

1. *Settings → Marketplace*. Accept the notice and connect a GitHub account
   (required for custom repositories).
2. *Add from link* → `https://github.com/Gintokii13/ha-solvis`.
3. Install *Solvis* and restart Home Assistant.

**HACS (older Home Assistant):** add the repository as a custom repository of
type *Integration*, install, restart.

**Manual:** copy `custom_components/solvis` into `config/custom_components` and
restart.

Then add the integration *Solvis* under *Settings → Devices & services* and log in
with your SolvisPortal account. Multi-factor authentication on the portal account
is not supported.

The system schema card (`custom:solvis-schema-card`) is registered as a dashboard
resource automatically (YAML resource mode: loaded as extra module instead).
Two dropdowns on the card switch the system (shown with more than one) and the
view (automatic, heat pump, burner, heat pump + burner); each device remembers
its choice. The card finds out which parts the system has (heat pump, gas or oil burner,
solar, up to three heating circuits) from the values it reports. In the card
editor every part can also be chosen by hand, and with more than one system the
*Anlage* field picks which one to show. In YAML:

```yaml
type: custom:solvis-schema-card
title: Anlage
device_id: 0123456789abcdef0123456789abcdef  # optional, with more than one system
heat_source: auto        # auto | heat_pump | burner | hybrid
solar: auto              # auto | "yes" | "no"
heating_circuits: auto   # auto | "1" | "2" | "3"
```

The schema is a simplified view, not an exact hydraulic plan.

## Local access (optional)

1. On the controller enable Modbus TCP: *Other → Modbus → SmartHome/GLT*, mode
   *write* (installer menu). *Read* is enough for values only.
2. Enter the IP address of the controller (port 502) in the last step of the
   setup, or later under *Settings → Devices & services → Solvis → Configure*.

Values the controller offers locally then come from the controller every 15 s;
everything else (counters, messages, heat pump details) still comes from the
portal. Once running, the local values keep working without internet. The portal
is still needed when Home Assistant starts.

Newer controller firmware (after 3.24) offers more registers. The integration uses
them when the controller answers: heating circuit flow, return, spread, volume flow
and power as sensors, and, in a second options step, Home Assistant sensors whose
values are sent to the controller every 15 s: room temperature per heating circuit
and the energy manager values (PV surplus, PV power, house consumption, feed-in,
grid import). Older firmware simply ignores them.

## Notes

- The SolvisPortal API is not documented publicly; it may change without notice.
- Through the portal, writing is limited to parameters that end users can change
  there. Locally, the installer settings of the heating circuits are writable too.
  Writing can be switched off in the integration options.
- Data in the portal lags a few minutes behind the controller.

## Documentation (German)

- [Funktionsweise](docs/funktionsweise.md) – how the integration works, what runs
  locally and what in the cloud
- [Werte-Vergleich](docs/werte-vergleich.md) – which values this integration and
  [Solvis Control](https://github.com/LarsK1/hass_solvis_control) provide
- [Modbus-Register](docs/modbus-register.md) – which registers of the official
  Solvis list are used, and why some stay with the portal
- [Einrichtung](docs/einrichtung.md) – Cloud und Modbus, mehrere Anlagen, Betrieb
  für Installateure
- [Umstieg von Solvis Control](docs/umstieg-von-solvis-control.md) – which entity
  replaces which, and how to switch without breaking automations or history

## Development

```
pip install pytest-homeassistant-custom-component pycognito boto3
pytest
```
