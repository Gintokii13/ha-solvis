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

Copy `custom_components/solvis` into your Home Assistant `config/custom_components`
folder (or add this repository to HACS as a custom repository) and restart.
Then add the integration *Solvis* and log in with your SolvisPortal account.

Multi-factor authentication on the portal account is not supported.

## Notes

- The SolvisPortal API is not documented publicly; it may change without notice.
- Writing is limited to parameters that end users can change in the portal.
  It can be switched off in the integration options.
- Data in the portal lags a few minutes behind the controller.

## Development

```
pip install pytest-homeassistant-custom-component pycognito boto3
pytest
```
