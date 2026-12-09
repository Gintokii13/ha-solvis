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
