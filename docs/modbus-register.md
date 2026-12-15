# Modbus-Register: was die Integration nutzt

Abgleich mit der offiziellen Modbus-Registerliste von Solvis für die
SolvisControl 3. Grundsatz: Ein Wert kommt lokal, wenn er dort zuverlässig und
schneller verfügbar ist. Liefert das Portal ihn besser (Klartext, plausible Zähler),
bleibt er beim Portal.

## Genutzt

| Register | Inhalt | Quelle in der Integration |
|---|---|---|
| 32770–32771 | Firmware SC-3 und Netzbaugruppe | lokal |
| 33024–33041 | Fühler S1–S18 | lokal, sonst Portal |
| 33280–33298 | Ausgänge A1–A14, O1–O5 | lokal, sonst Portal |
| 33544, 33545 | Wärmepumpe thermische / elektrische Leistung | lokal, sonst Portal |
| 33548 | PV2Heat elektrische Leistung | lokal, sonst Portal |
| 33792 | Anzahl aktive Meldungen | lokal |
| Gruppe × 256 + Index | Parameter, u. a. Warmwasser-Sollwert (2305) und Betriebsart der Heizkreise (2818, 3074, 3330) | lokal lesen und schreiben, sonst Portal |
| 33045 | Störung Digitaleingang (nicht in der offiziellen Liste) | lokal |
| 2322 | Warmwasser nachheizen (nicht in der offiziellen Liste) | lokal, sonst Portal |

## Bei neuerer Firmware

Diese Register beantwortet Firmware 3.24 noch nicht („ungültige Adresse“). Die
Integration nutzt sie, sobald die Steuerung sie anbietet.

| Register | Inhalt | In der Integration |
|---|---|---|
| 34304–34306 | Raumfühler Heizkreis 1–3 | Temperatursensor aus Home Assistant, in den Optionen wählbar; Schreibzugriff muss in der Steuerung freigegeben sein |
| 34316–34320 | Vorlauf, Rücklauf, Spreizung, Volumenstrom, Leistung des Heizkreises | Sensoren, wenn die Steuerung beim Start antwortet; standardmäßig deaktiviert, weil nur ein SolvisLeo diese Werte misst (andere Systeme haben keinen Rücklauffühler im Heizkreis) |
| 34560–34569 | Energiemanager: Überschuss, PV-Leistung, Hausverbrauch, Einspeisung, Netzbezug (je 32 Bit, W) | Leistungssensoren aus Home Assistant, in den Optionen wählbar; negative Werte werden als 0 gesendet |
| 34570 | Verbindungsstatus Energiemanager | Diagnose-Sensor, wenn die Steuerung beim Start antwortet |

Gesendet wird alle 15 s, solange Änderungen in den Optionen erlaubt sind.

## Bewusst beim Portal

| Register | Inhalt | Warum Portal |
|---|---|---|
| 33536–33542 | Wärmemengen | Portal liefert dieselben Zähler mit Tageswerten und Verlauf |
| 33552–33556 | Laufzeiten | lokal teilweise unplausibel (z. B. Laufzeit Wärmepumpe 0) |
| 33543, 33546, 33547, 33549–33551 | weitere Leistungen | lokal teilweise unplausibel, nicht gegen Messwerte bestätigt |
| 33793–33842 | Details der Meldungen | Portal liefert die Meldungen im Klartext |
| 34048 ff. | Wochenpläne | Portal liefert die Zeitprogramme vollständig |

## Nicht genutzt

| Register | Inhalt | Grund |
|---|---|---|
| 32768–32769 | Systemzeit | kein Nutzen im Alltag |
| 33042–33044 | Analogeingänge Ain1–Ain3 | in üblichen Anlagen nicht belegt |
| 33557–33558 | Alsonic-Durchfluss und -Temperatur | nur mit Frischwasserstation mit Alsonic-Geber |
| 34307–34309 | Anforderungstemperatur Heizkreis 1–3 | kommt aus dem Portal |
