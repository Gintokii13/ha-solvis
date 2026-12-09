# Solvis for Home Assistant

Custom integration for Solvis heating systems with a SolvisControl 3 controller,
based on the SolvisPortal (cloud).

## Features

- All logging values of the controller (temperatures, outputs, heat pump, heating
  element, PV2Heat …) in minute resolution
- All counters with full resolution, including heat energy and run time of the
  electrical heating element, heat and electrical energy of the heat pump,
  starts, solar and hot water heat
- Control parameters (read-only, diagnostic) and writable end-user parameters
  (e.g. hot water set point, heating circuit operating mode)
- Button to start hot water reheating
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

## Notes

- The SolvisPortal API is not documented publicly; it may change without notice.
- Writing is limited to parameters that end users can change in the portal.
  It can be switched off in the integration options.
- Data in the portal lags a few minutes behind the controller.

## Documentation (German)

- [Funktionsweise und Vergleich mit Solvis Control](docs/funktionsweise.md) – how the
  integration works, what runs locally and what in the cloud
- [Werte-Vergleich](docs/werte-vergleich.md) – which values this integration and
  [Solvis Control](https://github.com/LarsK1/hass_solvis_control) provide

## Development

```
pip install pytest-homeassistant-custom-component pycognito boto3
pytest
```
