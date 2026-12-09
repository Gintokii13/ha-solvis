# Werte-Vergleich: diese Integration vs. Solvis Control (LarsK1)

Welche Werte liefert welche Integration? Grundlage sind das Datenmodell dieser
Integration (`custom_components/solvis/model/`) und die veröffentlichte
Modbus-Registerliste von
[Solvis Control](https://github.com/LarsK1/hass_solvis_control/blob/main/supported-entities.md).
Welche Werte tatsächlich als Entität erscheinen, hängt bei beiden von Anlagentyp,
Firmware und Konfiguration ab.

Legende: ✅ vorhanden · ✏️ auch schreibbar · ➖ nicht vorhanden · ☁️ über das Portal · 🏠 lokal per Modbus

## Messwerte

| Wert | Diese Integration ☁️ | Solvis Control 🏠 |
|---|---|---|
| Temperaturfühler S1–S16 | ✅ | ✅ |
| Volumenstrom S17–S18 | ✅ | ✅ |
| Raumfühler RF1–RF3 | ✅ | ✏️ (Raumtemperatur an die SC-3 übergeben) |
| Analogeingänge | ✅ I1–I3 | ✅ |
| Fehlereingang / Anlagendruck | ✅ Anlagendruck | ✅ Fehlereingang |
| Relaisausgänge A1–A14 | ✅ | ✅ |
| Analogausgänge (PWM / 0–10 V) | ✅ O1–O3, Solar-, Lade- und WW-Pumpe | ✅ O1–O6 |
| Anforderung Heizkreis 1–3 | ✅ | ➖ |
| Solar-Zieltemperaturen | ✅ | ➖ |
| Wärmepumpe: thermische und elektrische Leistung | ✅ | ✅ |
| Wärmepumpe: Status, Betriebsart, Verdichterdrehzahl | ✅ | ➖ |
| Wärmepumpe: Vor-/Rücklauf, Verdampfer, Heiß-/Sauggas, Überhitzung | ✅ | ➖ |
| Wärmepumpe: Hoch-/Niederdruck, Expansionsventile, Volumenstrom | ✅ | ➖ |
| Heizstab: Stufe, Automatik, aktuelle Leistung | ✅ | ➖ (nur über Ausgänge) |
| PV2Heat: aktuelle Leistung, ungenutzter PV-Überschuss | ✅ | ✅ (elektrische Leistung) |
| Brenner (Hybrid) | ✅ | ✅ (über Wärmeerzeuger-Werte) |
| SolvisTom-Fühler T1–T4 | ✅ | ➖ |
| SmartGrid- / SPiNE-Status | ✅ | ➖ |
| Heizkreis-Hydraulik (Volumenstrom, Druck, Soll-/Istleistung) | ✅ | ➖ |
| Warmwasser- und Zählerleistung | ➖ | ✅ |
| Signale (Verbindungsstatus, aktiver Wärmeerzeuger-Modus) | ✅ | ➖ |
| Firmware-Versionen | ✅ | ✅ (als Update-Entitäten) |

## Zähler

| Wert | Diese Integration ☁️ | Solvis Control 🏠 |
|---|---|---|
| Wärmemenge Solar, Warmwasser, Heizkreise | ✅ | ✅ |
| Wärmemenge Wärmeerzeuger / Wärmepumpe | ✅ | ✅ |
| Elektrische Energie Wärmepumpe | ✅ | ➖ (nur über einen Integrations-Helfer aus der Leistung) |
| Wärmemenge, Laufzeit und Starts PV2Heat | ✅ | ✅ (nur Wärmemenge) |
| Laufzeit und Starts Wärmepumpe | ✅ | ➖ |
| Laufzeit / Starts Brenner bzw. Heizstab | ✅ | ➖ |
| Laufzeit Solarpumpen | ✅ | ✅ |
| Wärmemengenzähler (Meter) | ➖ | ✅ |
| Rückwirkender Import der Tageszähler | ✅ (`solvis.import_history`) | ➖ |

## Einstellungen und Steuerung

| Wert | Diese Integration ☁️ | Solvis Control 🏠 |
|---|---|---|
| Warmwasser-Soll | ✏️ | ✏️ |
| Betriebsart Heizkreis 1–3 | ✏️ | ✏️ |
| Raumsolltemperaturen Tag / Absenkung | ✏️ | ✏️ |
| Heizkurve (Punkte, Steilheit), Vorlaufart | ✅ teilweise lesend (z. B. Steilheit) | ✏️ |
| Urlaubsfunktion | ✏️ | ✏️ |
| Zirkulation (Modus, Solltemperatur) | ✏️ | ✏️ (Modus, Zeitprogramm) |
| Wochenprogramme Heizkreise, Warmwasser, Zirkulation | ✅ lesend (Diagnose) | ✏️ |
| Weitere Endkunden-Parameter (z. B. PV2Heat-Funktion, Silent Mode, Notbetrieb, Signalton) | ✏️ (standardmäßig deaktiviert) | ➖ |
| Alle übrigen Parameter (rund 900, nur Anzeige) | ✅ lesend, standardmäßig deaktiviert | ➖ |
| Bivalenztemperaturen Hybrid-WP | ✅ | ✅ lesend |
| Warmwasser nachheizen | ✏️ (Button + Status) | ✏️ |

## Meldungen

| Wert | Diese Integration ☁️ | Solvis Control 🏠 |
|---|---|---|
| Anzahl Meldungen | ✅ (`count_24h`, `count_14_days`) | ✅ |
| Meldungscodes | ✅ letzte 14 Tage | ✅ letzte 10 (Registerliste) |
| Klartext der Meldung | ✅ | ➖ |
| Kommen / Gehen mit Zeitpunkt | ✅ | ✅ Zeitpunkt |

## Faustregel

- **Steuern und schnelle Werte:** Solvis Control – lokal, im Sekundentakt, ohne Internet.
- **Wärmepumpen-Details, vollständige Zähler, Meldungstexte, Langzeitverlauf:** diese Integration.
