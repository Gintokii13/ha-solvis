# Umstieg von Solvis Control (LarsK1)

Mit eingetragener IP-Adresse liest diese Integration die SC-3 lokal per Modbus
und ersetzt damit [Solvis Control](https://github.com/LarsK1/hass_solvis_control).
Diese Seite zeigt, welche Entität dort welcher Entität hier entspricht, und wie
der Wechsel ohne Bruch in Automationen und Verläufen gelingt.

Namen sind die deutschen Entitätsnamen. Die Entitäts-IDs hängen vom Gerätenamen
ab und unterscheiden sich je Installation.

## Zuordnung

### Temperaturen und Volumenströme

| Solvis Control | Diese Integration | Anmerkung |
|---|---|---|
| Warmwasserpuffer Temperatur (S1) | Speicher oben | |
| Warmwassertemperatur (S2) | Warmwasser | |
| Speicherreferenztemperatur (S3) | Speicherreferenz | |
| Heizungspuffer oben Temperatur (S4) | Heizungspuffer oben | |
| Solar-Temperaturen (S5–S8) | Fühlername laut Portal (z. B. „S6“) | nur angeschlossene Fühler aktiv |
| Heizungspuffer unten Temperatur (S9) | Heizungspuffer unten | |
| Außentemperatur (S10) | Außentemperatur | |
| Zirkulation Temperatur (S11) | Zirkulation | |
| HKR1/HKR2 Vorlauftemperatur (S12/S13) | Vorlauf Heizkreis 1/2 | |
| Temperatursensor S14/S16 | Name laut Portal (z. B. „Temperatur Umschaltventil“) | |
| Kaltwassertemperatur (S15) | Kaltwasser | |
| Solar Volumenstrom (S17) | Volumenstrom S17 (Name laut Portal) | l/h |
| Warmwasser Volumenstrom (S18) | Volumenstromgeber-Warmwasser | l/min |

### Ausgänge

| Solvis Control | Diese Integration | Anmerkung |
|---|---|---|
| Zirkulationspumpe (A1) | Pumpe Zirkulation | Prozent statt an/aus |
| Wärmepumpe Ladepumpe (A2) | Ladepumpe WP | Prozent |
| HKR1–3 Pumpe (A3–A5) | Pumpe Heizkreis 1–3 | Prozent |
| Mischer auf/zu (A6–A11), Brennerstatus (A12), Heizstab Stufe 2 & 3 (A13), Umschaltventil (A14) | Ausgang mit Namen laut Portal | standardmäßig nur aktiv, wenn belegt |
| Brennermodulation (O1), Solarpumpen (O2/O3) | Analogausgänge laut Portal | |
| Wärmepumpe Ladepumpe (O4) | Ladepumpe WP (zweite Entität gleichen Namens) | |
| Warmwasserpumpe (O5) | Pumpe Warmwasser | |
| Modus O1–O6 | Parameter-Sensoren der Ausgänge | Diagnose, standardmäßig deaktiviert |

### Leistungen und Zähler

| Solvis Control | Diese Integration | Anmerkung |
|---|---|---|
| Wärmepumpe Leistung thermisch | therm. Leistung WP | kW; in den Entitätseinstellungen auf W umstellbar |
| Wärmepumpe Leistungsaufnahme elektrisch | elektr. Leistung WP | kW; auf W umstellbar |
| PV2Heat Leistung elektrisch | Aktuelle Leistung PV2Heat | W |
| Wärmemengen (Solar, WP, Brenner, PV2Heat, Warmwasser, Heizkreise) | Wärmemenge … | aus dem Portal, 0,1 kWh statt 10 kWh |
| – | Elektrische Energie Wärmepumpe, Laufzeiten, Starts | nur hier |
| Wärmeerzeuger 2 Leistung, Warmwasser Leistung, Wärmemengenzähler Leistung | – | nicht vorhanden |
| Gespeicherte Energie Schichtenspeicher | – | nicht vorhanden |

### Einstellungen und Steuerung

| Solvis Control | Diese Integration | Anmerkung |
|---|---|---|
| Warmwasser Solltemperatur | Sollwert | |
| HKR1–3 Betriebsart (Zahl) | Betriebsart Heizkreis 1–3 | Klartext („Auto“, „Eco“ …) statt Zahl |
| HKR Fix Vorlauf Tag-/Absenk-Temperatur | Fix-Vorlauf Tag / Fix-Vorlauf Absenk | |
| HKR Heizkurve Tag-Temperatur 1–3, Absenk-Temperatur | Tag-Temp. Zeitfenster 1–3, Absenk-Temperatur | |
| HKR Heizkurve Steilheit | Steilheit | |
| HKR Warmwasser Vorrang (Schalter) | Warmwasser-Vorrang (Auswahl Ein/Aus) | |
| HKR Vorlaufart | Parameter-Sensor des Heizkreises | Diagnose |
| Warmwasser Nachheizung Start | Warmwasser Nachheizung (Schalter) | zusätzlich Button und Status |
| Zirkulation Betriebsart (Zahl) | Parameter Modus Zirkulation | Klartext, Diagnose |
| Bivalenztemperaturen Hybrid-WP | gleichnamige Einstellungen | |
| HKR Raumtemperatur schreiben | – | nicht vorhanden |

Nur für Heizkreis 1 sind die Heizkreis-Einstellungen standardmäßig aktiv; die
übrigen lassen sich in den Entitätseinstellungen einschalten.

### Diagnose

| Solvis Control | Diese Integration |
|---|---|
| Meldungen Anzahl | Anzahl Meldungen (dazu „Letzte Meldung“ im Klartext) |
| DigIn Fehler | Störung Digitaleingang |
| Firmware SC / NBG (Update-Entitäten) | Firmware SC / NBG (Sensoren) |
| Heizkreise Anzahl | Parameter-Sensor (Diagnose) |

## Wechsel ohne Bruch

1. Diese Integration einrichten und unter *Konfigurieren* die IP-Adresse der SC-3
   eintragen. Beide Integrationen können kurz parallel laufen.
2. Verbraucher der Solvis-Control-Entitäten suchen: Automationen, Skripte,
   Vorlagen, Helfer (z. B. Riemann-Integrale, Schwellwerte), Thermostate,
   HomeKit-Filter, Energie-Dashboard, Dashboards.
3. Solvis Control entfernen. Dadurch werden seine Entitäts-IDs frei.
4. Den Entitäten dieser Integration, die von Logik genutzt werden, die alten IDs
   geben (Entitätseinstellungen → Entitäts-ID). Verbraucher arbeiten dann ohne
   Änderung weiter, und Verlauf und Statistik setzen auf der alten Historie auf.
   Bei Leistungen die Anzeigeeinheit auf W stellen, wenn Vorlagen mit Watt rechnen.
5. Vorlagen, die Zahlencodes von Solvis Control auswerten (Betriebsart,
   Zirkulationsmodus), auf die Klartext-Entitäten umstellen.
6. Dashboards prüfen: Karten auf nicht mehr vorhandene Entitäten zeigen
   „Entität nicht gefunden“.
