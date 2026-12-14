# Einrichtung für Installateure und mehrere Anlagen

Kurzanleitung, wie die Integration bei einer oder mehreren Solvis-Anlagen
eingerichtet wird und welche Betriebsart sich wofür eignet.

## Cloud und Modbus im Überblick

| | Cloud (SolvisPortal) | Lokal (Modbus TCP) |
|---|---|---|
| Voraussetzung | Portal-Login ohne Zwei-Faktor-Anmeldung | Home Assistant im selben Netz wie der Regler (oder per VPN) |
| Reichweite | von überall, auch für Fernwartung | nur im lokalen Netz |
| Aktualität | Minuten verzögert | alle 15 s |
| Schreiben | Parameter, die Endkunden im Portal ändern dürfen | zusätzlich Installer-Parameter der Heizkreise |
| Pflicht | ja, wird immer gebraucht | nein, optional zusätzlich |

Die Cloud-Anbindung bleibt auch mit Modbus bestehen: Zähler, Meldungen und
Wärmepumpen-Details kommen weiterhin vom Portal, und beim Start von Home Assistant
muss das Portal erreichbar sein. Modbus ersetzt also nicht die Cloud, es ergänzt sie.

## Einrichtung einer Anlage

1. Integration installieren (siehe [README](../README.md#installation)) und Home
   Assistant neu starten.
2. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Solvis*, E-Mail und
   Passwort des SolvisPortals eingeben. Hat das Konto mehrere Anlagen, folgt eine
   Auswahl.
3. Optional lokal: am Regler Modbus TCP einschalten (*Sonstiges → Modbus →
   SmartHome/GLT*, Modus *Schreiben* nur, wenn Parameter geändert werden sollen).
   Die IP-Adresse des Reglers und Port 502 fragt die Einrichtung im letzten
   Schritt ab; leer lassen heißt nur Portal. Nachtragen oder ändern geht jederzeit
   unter *Solvis → Konfigurieren*. Die Verbindung wird beim Speichern geprüft.

## Mehrere Anlagen

- Jede Anlage ist ein eigener Eintrag mit eigener Geräte-ID. Entitäten, Geräte und
  Einstellungen (Modbus-Adresse, Schreibfreigabe) sind pro Anlage getrennt.
- Eine weitere Anlage wird durch erneutes Hinzufügen der Integration angelegt, mit
  demselben oder einem anderen Portal-Login. Dieselbe Anlage lässt sich nicht
  doppelt anlegen.
- Die Entity-IDs entstehen aus der Anlagenbezeichnung im Portal. Die Bezeichnungen
  sollten daher eindeutig sein, sonst werden Entitäten mit `_2` nummeriert.

## Zwei Betriebsmodelle

**Ein Home Assistant pro Kunde.** Der Kunde behält sein eigenes Portal-Login, es
liegen keine fremden Zugangsdaten zentral. Cloud und Modbus lassen sich zusammen
nutzen, weil Home Assistant im Netz des Kunden steht. Der Installateur bekommt
Zugriff über Home Assistant Cloud, VPN oder einen eigenen Fernzugang.

**Ein zentraler Home Assistant des Installateurs.** Alle Anlagen erscheinen in einer
Installation und lassen sich in einem Dashboard vergleichen. Die Anlagen laufen nur
über die Cloud, weil der Regler im Kundennetz von außen nicht erreichbar ist. Die
Zugangsdaten werden im Home Assistant des Installateurs gespeichert.

## Grenzen

- Aufgelistet werden die Anlagen, die dem verwendeten Portal-Konto gehören. Ob vom
  Kunden freigegebene Anlagen dort ebenfalls erscheinen, ist nicht geprüft.
- Die Schnittstelle des SolvisPortals ist nicht öffentlich dokumentiert und kann
  sich ohne Ankündigung ändern. Für den geschäftlichen Einsatz gibt es keine Zusage.
- Das Portal-Login unterstützt keine Zwei-Faktor-Anmeldung.
