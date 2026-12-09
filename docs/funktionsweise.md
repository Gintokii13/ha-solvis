# Funktionsweise und Vergleich mit Solvis Control

Diese Integration liest eine Solvis-Anlage mit SolvisControl 3 (SC-3) über das
**SolvisPortal** aus. Für dieselben Anlagen gibt es die Community-Integration
[Solvis Control](https://github.com/LarsK1/hass_solvis_control) von LarsK1, die
**lokal per Modbus** arbeitet. Beide lassen sich parallel betreiben und ergänzen
sich.

| | Diese Integration | Solvis Control (LarsK1) |
|---|---|---|
| Domain | `solvis` | `solvis_control` |
| Datenweg | Cloud: SC-3 → SolvisPortal → Home Assistant | Lokal: Home Assistant ↔ SC-3 per Modbus TCP |

Welche Werte welche Integration liefert, steht in [werte-vergleich.md](werte-vergleich.md).

---

## 1. Wie diese Integration arbeitet

Die SC-3 überträgt ihre Daten von sich aus ins SolvisPortal (solvisportal.de,
betrieben bei AWS in Frankfurt). Die Integration spricht **nicht mit der Heizung**,
sondern mit dieser Portal-Cloud – genauso, wie es die Portal-Webseite im Browser tut.

```
SolvisControl 3 ──(Internet, Upload durch Solvis)──▶ SolvisPortal (AWS)
                                                        ▲
                                                        │ HTTPS, alle 2 bzw. 30 Min.
Home Assistant (Integration „solvis“) ──────────────────┘
        │
        └─ entschlüsselt, benennt und speichert alles lokal in Home Assistant
```

### Ablauf

1. **Anmeldung (Cloud):** Login mit dem Portal-Konto über AWS Cognito
   (SRP-Verfahren, das Passwort wird nicht im Klartext übertragen). Das Token wird
   gegen kurzlebige AWS-Zugangsdaten getauscht; jede Anfrage ist signiert (AWS SigV4).
   Konten mit Zwei-Faktor-Anmeldung werden nicht unterstützt.
2. **Abfragen (Cloud):**
   - **alle 2 Minuten:** letzte Logging-Zeile (alle Fühler, Ausgänge,
     Wärmepumpe, Heizstab, PV2Heat im Minutenraster), Zähler und Signale
     (z. B. Verbindungsstatus, aktiver Wärmeerzeuger-Modus)
   - **alle 30 Minuten:** Parameter, Zeitprogramme und Meldungen der letzten 14 Tage
3. **Entschlüsseln (lokal):** Das Portal liefert nur Zahlenlisten. Was welche
   Position bedeutet, legt das Datenmodell der Portal-Webseite fest. Die nötigen
   Teile davon liegen in `custom_components/solvis/model/` und werden in Home
   Assistant angewendet: Spaltenzuordnung je Firmware, Skalierung, Einheiten,
   deutsche Namen.
4. **Meldungen (lokal):** Meldungscodes (z. B. `[27, 2, 0, 1]`) werden nach der
   Logik der Portal-Webseite firmwareabhängig in Klartext übersetzt, z. B. „Die
   PV2Heat-Station meldet folgende Störung: Leistungsmesser verstellt“. Der Sensor
   „Letzte Meldung“ zeigt diesen Text und als Attribute u. a. `active`,
   `count_24h` und die letzten 10 Meldungen.
5. **Schreiben (Cloud):** Endkunden-Parameter (z. B. Warmwasser-Soll,
   Betriebsart Heizkreis) und „Warmwasser nachheizen“ gehen als
   Auftrag ans Portal, das sie an die Heizung weitergibt. Abschaltbar in den
   Optionen der Integration.
6. **Verlauf nachladen (Cloud → lokal):** Die Aktion `solvis.import_history` holt
   die Mitternachts-Zählerstände von bis zu 365 Tagen aus dem Portal und schreibt
   sie in die Langzeitstatistik. Vorhandene Werte werden nie überschrieben.
7. **Anlagen-Schema-Karte (lokal):** `custom:solvis-schema-card` wird von Home
   Assistant selbst ausgeliefert und automatisch als Dashboard-Ressource
   eingetragen, damit sie wie andere eigene Karten vor dem Dashboard geladen ist.

### Gut zu wissen

- Die Daten im Portal hinken der Heizung einige Minuten hinterher.
- Ohne Internet oder bei Störungen des Portals gibt es keine neuen Werte.
- Die Portal-Schnittstelle ist nicht öffentlich dokumentiert und kann sich ohne
  Ankündigung ändern.
- **Firmware-Updates der SC-3 können die Logging-Zeile verlängern.** Neue Werte
  hängt die SC-3 hinten an; die Integration ordnet wie die Portal-Webseite nach
  Position zu und ignoriert unbekannte Werte am Ende. Nur wenn eine Zeile
  *kürzer* ist als das Modell, steht im Log eine Warnung („values may be
  misassigned“); dann muss das Modell aus der aktuellen Portal-Webseite
  nachgezogen werden.

---

## 2. Wie Solvis Control (LarsK1) arbeitet

- Verbindet sich **direkt im Heimnetz per Modbus TCP** mit der SC-3 (SC-2 nur mit
  SolvisRemote). Die Verbindung wird nur kurz zum Abfragen aufgebaut.
- Drei einstellbare Abfrage-Intervalle, standardmäßig 10 s, 30 s und 300 s.
- Schreiben geht nur, wenn an der SC-3 im Installateur-Menü unter
  Sonstiges → Modbus → SmartHome/GLT der Modus „schreiben“ gesetzt ist.
- Liest die Register, die Solvis über Modbus freigibt.
- Das Projekt nennt eine Liste unterstützter Firmware-Versionen; neuere Versionen
  sind dort ggf. noch nicht geprüft.

---

## 3. Unterschiede

| Merkmal | Diese Integration (`solvis`) | Solvis Control (`solvis_control`) |
|---|---|---|
| Datenweg | ☁️ SC-3 → SolvisPortal → HA | 🏠 HA ↔ SC-3 per Modbus TCP |
| Internet nötig | ja | nein |
| Anmeldung | Portal-Konto (ohne 2FA) | IP-Adresse der SC-3, kein Konto |
| Voraussetzung an der Heizung | Anlage im SolvisPortal registriert | Modbus an der SC-3 freigeschaltet |
| Aktualität | alle 2 Min., Portal-Daten einige Min. alt | 10 s / 30 s / 300 s (einstellbar), nahezu live |
| Messwerte | komplette Logging-Zeile des Portals | per Modbus freigegebene Register |
| Zähler | alle Portal-Zähler (Wärmemengen, Laufzeiten, Starts) | Wärmemengen und Leistungen aus den Modbus-Registern |
| Meldungen | Verlauf 14 Tage mit Klartext, Zeitpunkt, `count_24h` | Anzahl (Modbus kennt die letzten 10 Codes, ohne Text) |
| Wärmepumpen-Details | Drücke, Heiß-/Sauggas, Verdichter, Expansionsventil u. a. | soweit per Modbus freigegeben |
| Schreiben | ☁️ Endkunden-Parameter und Nachheizen – über das Portal, verzögert | 🏠 freigegebene Register direkt, sofort |
| Rückwirkender Verlauf | ✅ Import der Tageszähler in die HA-Statistik | ❌ erst ab Einrichtung |
| Firmware-Abhängigkeit | Datenmodell der Portal-Webseite | Registerliste |
| Ausfallrisiko | Internet, Portal, Portal-Änderungen | Heimnetz, Modbus-Einstellung |

---

## 4. Was läuft wo – lokal oder Cloud?

| Schritt | Diese Integration | Solvis Control |
|---|---|---|
| Daten von der Heizung holen | ☁️ Portal | 🏠 Modbus im Heimnetz |
| Anmeldung | ☁️ AWS Cognito | – |
| Werte entschlüsseln, skalieren, benennen | 🏠 Home Assistant | 🏠 Home Assistant |
| Meldungen in Klartext übersetzen | 🏠 Home Assistant | – |
| Verlauf und Statistik speichern | 🏠 Recorder | 🏠 Recorder |
| Verlauf nachladen | ☁️ holen, 🏠 speichern | – |
| Schreiben | ☁️ über das Portal | 🏠 direkt per Modbus |

---

## 5. Empfehlung bei Parallelbetrieb

- **Steuern und schnelle Werte:** Solvis Control (lokal, sofort, ohne Internet).
- **Meldungen, Detailwerte, Zähler, Langzeitverlauf:** diese Integration.
- **Nach einem Firmware-Update der SC-3** beide prüfen: hier auf eine Log-Warnung
  zur Spaltenzahl achten, bei Solvis Control auf unplausible Werte.
