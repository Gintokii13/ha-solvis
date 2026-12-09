# Werte-Vergleich: diese Integration vs. Solvis Control (LarsK1)

Welche Werte liefert welche Integration? Grundlage sind das Datenmodell dieser
Integration (`custom_components/solvis/model/`) und die veröffentlichte
Modbus-Registerliste von
[Solvis Control](https://github.com/LarsK1/hass_solvis_control/blob/main/supported-entities.md).
Welche Werte tatsächlich als Entität erscheinen, hängt bei beiden von Anlagentyp,
Firmware und Konfiguration ab.

Zum Wechsel von Solvis Control siehe [umstieg-von-solvis-control.md](umstieg-von-solvis-control.md).

Legende: ✅ vorhanden · ✏️ auch schreibbar · ➖ nicht vorhanden · ☁️ über das Portal · 🏠 lokal per Modbus

Diese Integration liest das Portal und – wenn eine IP-Adresse eingetragen ist –
zusätzlich die Steuerung per Modbus. Mit 🏠 markierte Werte kommen dann lokal.

## Messwerte

| Wert | Diese Integration ☁️/🏠 | Solvis Control 🏠 |
|---|---|---|
| Temperaturfühler S1–S16 | ✅ 🏠 | ✅ |
| Volumenstrom S17–S18 | ✅ 🏠 | ✅ |
| Raumfühler RF1–RF3 | ✅ | ✏️ (Raumtemperatur an die SC-3 übergeben) |
| Analogeingänge | ✅ I1–I3 | ✅ |
| Fehlereingang / Anlagendruck | ✅ Anlagendruck, Fehlereingang 🏠 | ✅ Fehlereingang |
| Relaisausgänge A1–A14 | ✅ 🏠 | ✅ |
| Analogausgänge (PWM / 0–10 V) | ✅ O1–O5 🏠 | ✅ O1–O6 |
| Anforderung Heizkreis 1–3 | ✅ | ➖ |
| Solar-Zieltemperaturen | ✅ | ➖ |
| Wärmepumpe: thermische und elektrische Leistung | ✅ 🏠 | ✅ |
| Wärmepumpe: Status, Betriebsart, Verdichterdrehzahl | ✅ | ➖ |
| Wärmepumpe: Vor-/Rücklauf, Verdampfer, Heiß-/Sauggas, Überhitzung | ✅ | ➖ |
| Wärmepumpe: Hoch-/Niederdruck, Expansionsventile, Volumenstrom | ✅ | ➖ |
| Heizstab: Stufe, Automatik, aktuelle Leistung | ✅ | ➖ (nur über Ausgänge) |
| PV2Heat: aktuelle Leistung, ungenutzter PV-Überschuss | ✅ (Leistung 🏠) | ✅ (elektrische Leistung) |
| Brenner (Hybrid) | ✅ | ✅ (über Wärmeerzeuger-Werte) |
| SolvisTom-Fühler T1–T4 | ✅ | ➖ |
| SmartGrid- / SPiNE-Status | ✅ | ➖ |
| Heizkreis-Hydraulik (Volumenstrom, Druck, Soll-/Istleistung) | ✅ | ➖ |
| Warmwasser- und Zählerleistung | ➖ | ✅ |
| Signale (Verbindungsstatus, aktiver Wärmeerzeuger-Modus) | ✅ | ➖ |
| Firmware-Versionen | ✅ (SC und NBG 🏠) | ✅ (als Update-Entitäten) |

## Zähler

| Wert | Diese Integration ☁️/🏠 | Solvis Control 🏠 |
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

| Wert | Diese Integration ☁️/🏠 | Solvis Control 🏠 |
|---|---|---|
| Warmwasser-Soll | ✏️ | ✏️ |
| Betriebsart Heizkreis 1–3 | ✏️ | ✏️ |
| Raumsolltemperaturen Tag / Absenkung | ✏️ | ✏️ |
| Heizkurve (Punkte, Steilheit), feste Vorlauftemperaturen, Warmwasser-Vorrang | ✏️ 🏠 (ohne lokalen Zugang nur lesend) | ✏️ |
| Urlaubsfunktion | ✏️ | ✏️ |
| Zirkulation (Modus, Solltemperatur) | ✏️ | ✏️ (Modus, Zeitprogramm) |
| Wochenprogramme Heizkreise, Warmwasser, Zirkulation | ✅ lesend (Diagnose) | ✏️ |
| Weitere Endkunden-Parameter (z. B. PV2Heat-Funktion, Silent Mode, Notbetrieb, Signalton) | ✏️ (standardmäßig deaktiviert) | ➖ |
| Alle übrigen Parameter (rund 900, nur Anzeige) | ✅ lesend (🏠 alle 15 s), standardmäßig deaktiviert | ➖ |
| Bivalenztemperaturen Hybrid-WP | ✅ | ✅ lesend |
| Warmwasser nachheizen | ✏️ (Button + Status, Schalter 🏠) | ✏️ |

## Meldungen

| Wert | Diese Integration ☁️/🏠 | Solvis Control 🏠 |
|---|---|---|
| Anzahl Meldungen | ✅ (`count_24h`, `count_14_days`, aktuell anstehend 🏠) | ✅ |
| Meldungscodes | ✅ letzte 14 Tage | ✅ letzte 10 (Registerliste) |
| Klartext der Meldung | ✅ | ➖ |
| Kommen / Gehen mit Zeitpunkt | ✅ | ✅ Zeitpunkt |

## Faustregel

- Mit eingetragener IP-Adresse deckt diese Integration beides ab: schnelle lokale
  Werte und Steuerung, dazu Wärmepumpen-Details, vollständige Zähler,
  Meldungstexte und Langzeitverlauf aus dem Portal.
- Nur in Solvis Control: Raumtemperatur an die SC-3 übergeben, Speicher-Energie,
  SC-2-Unterstützung.
