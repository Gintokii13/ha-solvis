# Funktionsweise

Diese Integration liest eine Solvis-Anlage mit SolvisControl 3 (SC-3) auf zwei
Wegen:

- **SolvisPortal (Cloud)** – immer: Zähler, Meldungen mit Klartext,
  Wärmepumpen-Details, Zeitprogramme, Verlauf nachladen.
- **Modbus TCP (lokal)** – optional: Messwerte alle 15 s, Parameter direkt aus der
  Steuerung, Änderungen sofort an die Steuerung.

Jeder Wert erscheint nur einmal. Bietet die Steuerung ihn lokal an, kommt er von
dort, sonst aus dem Portal. Welche Werte es gibt, steht in
[werte-vergleich.md](werte-vergleich.md).

```
                         ┌──────── Modbus TCP, alle 15 s (optional) ────────┐
                         │                                                  ▼
Home Assistant (Integration „solvis“)                                SolvisControl 3
                         │                                                  │
                         └── HTTPS, alle 2 bzw. 30 Min. ──▶ SolvisPortal ◀──┘
                                                              (Upload durch Solvis)
```

---

## 1. Portal (Cloud)

1. **Anmeldung:** Login mit dem Portal-Konto über AWS Cognito (SRP-Verfahren, das
   Passwort wird nicht im Klartext übertragen). Das Token wird gegen kurzlebige
   AWS-Zugangsdaten getauscht; jede Anfrage ist signiert (AWS SigV4). Konten mit
   Zwei-Faktor-Anmeldung werden nicht unterstützt.
2. **Abfragen:**
   - **alle 2 Minuten:** letzte Logging-Zeile (alle Fühler, Ausgänge,
     Wärmepumpe, Heizstab, PV2Heat im Minutenraster), Zähler und Signale
   - **alle 30 Minuten:** Parameter, Zeitprogramme und Meldungen der letzten 14 Tage
3. **Entschlüsseln (in Home Assistant):** Das Portal liefert nur Zahlenlisten. Was
   welche Position bedeutet, legt das Datenmodell der Portal-Webseite fest. Die
   nötigen Teile davon liegen in `custom_components/solvis/model/`:
   Spaltenzuordnung je Firmware, Skalierung, Einheiten, deutsche Namen.
4. **Meldungen:** Meldungscodes (z. B. `[27, 2, 0, 1]`) werden nach der Logik der
   Portal-Webseite firmwareabhängig in Klartext übersetzt, z. B. „Die
   PV2Heat-Station meldet folgende Störung: Leistungsmesser verstellt“. Der Sensor
   „Letzte Meldung“ zeigt diesen Text und als Attribute u. a. `active`,
   `count_24h` und die letzten 10 Meldungen.
5. **Schreiben:** Ohne lokalen Zugang gehen Endkunden-Parameter (z. B.
   Warmwasser-Soll, Betriebsart Heizkreis) und „Warmwasser nachheizen“ als
   Auftrag ans Portal, das sie an die Heizung weitergibt.
6. **Verlauf nachladen:** Die Aktion `solvis.import_history` holt die
   Mitternachts-Zählerstände von bis zu 365 Tagen und schreibt sie in die
   Langzeitstatistik. Vorhandene Werte werden nie überschrieben.

## 2. Lokal (Modbus TCP, optional)

Einrichtung: an der SC-3 *Sonstiges → Modbus → SmartHome/GLT* auf „schreiben“
stellen (Installateur-Menü; „lesen“ reicht nur für Werte), dann in Home Assistant
unter *Solvis → Konfigurieren* die IP-Adresse der Steuerung eintragen.

- **Parameter:** Die SC-3 stellt ihre Parameter als Holding-Register bereit, an
  der Adresse `Gruppe × 256 + Index` – dieselben Gruppe/Index-Paare, die auch das
  Portal überträgt. Deshalb entschlüsselt die Integration sie mit demselben
  Datenmodell, eine zweite Registerliste ist nicht nötig. Beim Start prüft sie
  einmal, welche Register die Firmware beantwortet (rund 2 s), danach liest sie
  alle in wenigen Blöcken (unter 0,1 s pro Abfrage).
- **Messwerte:** Fühler S1–S18, Ausgänge A1–A14 und O1–O5, Wärmepumpen-Leistungen
  und PV2Heat-Leistung kommen als Input-Register und ersetzen den Wert aus der
  Portal-Zeile. Die Entität bleibt dieselbe, nur die Quelle wechselt.
- **Schreiben:** Änderungen gehen direkt an die Steuerung und werden sofort
  zurückgelesen. Lehnt die Steuerung einen Wert ab, nimmt die Integration den
  Weg über das Portal, sofern das Portal die Änderung erlaubt. Bei Parametern,
  die sich ein Register mit anderen Einstellungen teilen, bleiben die übrigen
  Bits unverändert.
- **Zusätzlich lokal:** Einstellungen der Heizkreise auf Installateur-Ebene
  (Heizkurve, Steilheit, feste Vorlauftemperaturen, Warmwasser-Vorrang u. a.),
  Schalter „Warmwasser Nachheizung“, „Störung Digitaleingang“, Anzahl Meldungen,
  Firmware SC und NBG.
- **Neuere Firmware:** Antwortet die Steuerung auf die Register ab 34304, gibt es
  zusätzlich Vorlauf, Rücklauf, Spreizung, Volumenstrom und Leistung des
  Heizkreises. In einem zweiten Schritt der Optionen lassen sich Sensoren aus
  Home Assistant wählen, deren Werte alle 15 s an die Steuerung gehen: Raumtemperatur
  je Heizkreis und die Werte des Energiemanagers (PV-Überschuss, PV-Leistung,
  Hausverbrauch, Einspeisung, Netzbezug). Lehnt die Steuerung ein Register ab, wird
  es bis zum nächsten Neustart nicht mehr gesendet und im Log vermerkt.
- **Registerliste:** Welche Register der offiziellen Solvis-Liste genutzt werden
  und welche bewusst nicht, steht in [modbus-register.md](modbus-register.md).
- **Ohne Internet:** Laufende lokale Werte und Schalter arbeiten weiter. Beim
  Start von Home Assistant wird das Portal noch gebraucht, weil es die
  Logging-Sensoren festlegt.

## 3. Was läuft wo?

| Schritt | Cloud ☁️ | Lokal 🏠 |
|---|---|---|
| Messwerte | Logging-Zeile, Minutenraster | Fühler, Ausgänge, Leistungen alle 15 s |
| Parameter lesen | alle 30 Min. | alle 15 s |
| Parameter schreiben | Endkunden-Parameter, verzögert | zusätzlich Heizkreis-Einstellungen, sofort |
| Zähler, Meldungstexte, Wärmepumpen-Details | ✅ | – |
| Verlauf nachladen | holen | speichern im Recorder |
| Werte entschlüsseln und benennen | – | in Home Assistant |

## 4. Gut zu wissen

- Die Daten im Portal hinken der Heizung einige Minuten hinterher.
- Die Portal-Schnittstelle ist nicht öffentlich dokumentiert und kann sich ohne
  Ankündigung ändern.
- Zähler bleiben beim Portal: Modbus liefert Wärmemengen nur in 10-kWh-Schritten.
- **Firmware-Updates der SC-3 können die Logging-Zeile verlängern.** Neue Werte
  hängt die SC-3 hinten an; die Integration ordnet wie die Portal-Webseite nach
  Position zu und ignoriert unbekannte Werte am Ende. Nur wenn eine Zeile
  *kürzer* ist als das Modell, steht im Log eine Warnung („values may be
  misassigned“); dann muss das Modell aus der aktuellen Portal-Webseite
  nachgezogen werden.
