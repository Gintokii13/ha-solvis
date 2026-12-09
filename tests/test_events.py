"""Event texts as shown by the portal."""

from custom_components.solvis.definitions import Definitions, Version


def test_describe_event() -> None:
    defs = Definitions.load()
    new, old = Version.parse("MA3.24.15"), Version.parse("MA3.19.47")
    prefix = "Die PV2Heat-Station meldet folgende Störung:"
    assert defs.describe_event([27, 2, 0, 1], new) == f"{prefix} Leistungsmesser verstellt"
    assert defs.describe_event([27, 2, 0, 1], old) == f"{prefix} Leistungsmesser prüfen"
    assert defs.describe_event([27, 10, 2, 1], new) == f"{prefix} T1 Kurzschluss"
    assert defs.describe_event([0, 4, 31947, 1], new) == (
        "Neustart durch Software-Reset. Software-Update von 3.19.47 auf 3.24.15."
    )
    assert defs.describe_event([46, 0, 0, 1], new).startswith(defs.event_text("leakage")[:10])
    assert defs.describe_event([99, 5, 6, 1], new) == "Meldung 99 (5/6)"


def test_longer_logging_row_is_not_a_warning(caplog) -> None:
    """Firmware 3.24 appends columns the model does not know; positions stay valid."""
    from custom_components.solvis.definitions import logging_columns

    defs = Definitions.load()
    version = Version.parse("MA3.24.15")
    ctx = {"systemType": "hp"}
    known = logging_columns(defs, version, ctx)
    cols = logging_columns(defs, version, ctx, len(known) + 10)
    assert cols == known
    assert not [r for r in caplog.records if r.levelname == "WARNING"]
    logging_columns(defs, version, ctx, len(known) - 1)
    assert [r for r in caplog.records if r.levelname == "WARNING"]
