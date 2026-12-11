<p align="center"><img src="custom_components/mywerkzeug_messnetz/brand/logo.png" alt="myWerkzeug.de" height="64"></p>

# myWerkzeug Mitmach-Messnetz für Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)

Melde die **Netzfrequenz** und die **Spannung** deiner Messsteckdose oder deines Energiezählers aus Home Assistant an das
[Mitmach-Messnetz](https://www.mywerkzeug.de/netz/messnetz/) von [myWerkzeug.de](https://www.mywerkzeug.de/). Haushalte in ganz
Deutschland messen gemeinsam, wie stabil das Stromnetz gerade ist. Jede Station wird laufend mit der Referenzmessung Freiburg
(Energy-Charts, Fraunhofer ISE) verglichen und erscheint sofort auf der Karte.

## Funktionen

- Einrichtung komplett über die Oberfläche, kein YAML
- Messgerät auswählen, Frequenz und Spannung einzeln an- oder abschalten; passende Sensoren werden selbst gefunden
- Bis zu **zehn Messgeräte**, jedes mit eigener Station
- Schlüssel wird beim Einrichten direkt geprüft
- Status-Sensor je Station zeigt, ob die Meldungen ankommen
- Sendetakt einstellbar (Standard 10 Sekunden), Messgeräte später bearbeiten (anderes Gerät oder andere Sensoren, Name, Kartenpunkt), hinzufügen oder entfernen
- Je Messgerät ein eigener Kartenpunkt (Breite, Länge) oder der grobe Zuhause-Standort, beides auf etwa 10 km vergröbert, damit die Station auf der Karte erscheint
- **Assistent mit Update-Rate:** Geräte und Sensoren sortiert nach der gemessenen Update-Rate der letzten 24 Stunden, mit Ampel; am Ende eine Prüfseite, die bei selten meldenden Geräten häufiger meldende Sensoren aus deinem Home Assistant vorschlägt
- **Auch für Geräte, die nur bei Änderung melden** (z. B. HomeMatic IP): ältere Werte bis zum einstellbaren Höchstalter (bis 6 Stunden, „Automatisch“ nach Update-Rate) gehen genau einmal mit ihrer Messzeit an myWerkzeug.de und zählen für Archiv und Genauigkeit, nie als Live-Wert
- Reparaturhinweis in Home Assistant, wenn ein Messgerät über eine Stunde keinen neuen Wert hatte
- **Live-Karte im Dashboard** wie auf der Website: `type: custom:mywerkzeug-messnetz-karte`, dazu die Sensoren „Netzfrequenz Freiburg“ und „Community-Mittel“
- Updates über HACS
- Keine zusätzlichen Python-Pakete

## Live-Karte im Dashboard

Die Karte ist nach der Installation sofort verfügbar, ohne zusätzliche Ressource. Im Dashboard „Karte hinzufügen“ → „Mitmach-Messnetz“
oder per YAML:

```yaml
type: custom:mywerkzeug-messnetz-karte
```

<img src="docs/ha-karte.webp" alt="Live-Karte des Mitmach-Messnetzes in Home Assistant" width="520">

## So sieht das Messnetz mit vielen Stationen aus

<img src="docs/messnetz-beispiel.webp" alt="Karte des Mitmach-Messnetzes mit 100, 200 und 300 simulierten Stationen" width="900">

*Beispiel mit simulierten Stationen, keine echten Messungen. Nahe Stationen werden zu Gruppen zusammengefasst; der Ring zeigt, wie viele davon
wie Freiburg (grün), etwas daneben (gelb) oder weit daneben (rot) messen. Die echte Karte: [myWerkzeug.de/netz/messnetz](https://www.mywerkzeug.de/netz/messnetz/)*

## Installation

### Über HACS (empfohlen)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=myWerkzeug-de&repository=ha-messnetz&category=integration)

1. Auf den Knopf oben klicken, oder in HACS → ⋮ → *Benutzerdefinierte Repositories* die Adresse
   `https://github.com/myWerkzeug-de/ha-messnetz` als Typ *Integration* hinzufügen.
2. „myWerkzeug Mitmach-Messnetz“ herunterladen.
3. Home Assistant neu starten.

Updates erscheinen danach automatisch in HACS.

### Von Hand

Den Ordner `custom_components/mywerkzeug_messnetz` nach `config/custom_components/` kopieren und Home Assistant neu starten.
Alternativ das ZIP von [www.mywerkzeug.de/netz/mitmachen](https://www.mywerkzeug.de/netz/mitmachen/#home-assistant) im Ordner
`config/` entpacken.

## Einrichtung

1. Für jedes Messgerät auf myWerkzeug.de unter [Meine Messstationen](https://www.mywerkzeug.de/konto/messstationen.php) eine Station
   anlegen (kostenloses Konto) und den Schlüssel kopieren.
2. [![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=mywerkzeug_messnetz)
   oder *Einstellungen → Geräte & Dienste → Integration hinzufügen → myWerkzeug Mitmach-Messnetz*.
3. Schlüssel einfügen, Messgerät wählen und ankreuzen, was gemeldet werden soll. Bei Geräten mit mehreren Phasen wählst du den
   Sensor aus. Danach ein weiteres Messgerät hinzufügen oder fertig.

| Messgerät wählen | Sensor zuordnen |
|---|---|
| <img src="docs/ha-1-geraet.webp" alt="Messgerät wählen" width="420"> | <img src="docs/ha-3-zuordnen.webp" alt="Sensoren zuordnen" width="420"> |
| **Weiteres Messgerät oder fertig** | **Stationen in Home Assistant** |
| <img src="docs/ha-2-weiter.webp" alt="Weiteres Messgerät hinzufügen" width="420"> | <img src="docs/ha-4-fertig.webp" alt="Stationen in Home Assistant" width="420"> |

## Geeignete Geräte

Jedes Gerät in Home Assistant, das einen Sensor für die Netzfrequenz (Geräteklasse *frequency*, Hz) und/oder die Spannung
(Geräteklasse *voltage*, V) liefert, zum Beispiel Shelly-Geräte der Generationen 2 und 3 mit Leistungsmessung, Energiezähler wie der
Shelly Pro 3EM oder ESPHome-Geräte mit Messchip. Günstige Messsteckdosen messen weniger genau als Laborgeräte; ein gleichbleibender
Versatz wird auf myWerkzeug.de herausgerechnet, bewertet wird die Streuung (Genauigkeitsampel).

Am besten eignen sich Geräte, die **mindestens alle 5 Minuten** einen Wert liefern (im Assistenten 🟢), etwa Shelly-Messsteckdosen,
Energiezähler, ESPHome-Geräte oder viele Wechselrichter. Manche Geräte melden nur bei einer Änderung, zum Beispiel die
HomeMatic-IP-Schaltsteckdose HmIP-PSM-2. Sie funktionieren auch, erscheinen live auf der Karte aber nur kurz nach jeder Meldung.

## Was gesendet wird

Nur Messwerte: `{"hz": 49.987, "v": 231.4}` mit dem Stationsschlüssel an `https://www.mywerkzeug.de/api/netz_messung.php`.
Werte bis 5 Minuten gehen im Sendetakt als Live-Wert. Ältere Werte bis zum Höchstalter des Messgeräts gehen genau einmal mit ihrer
Messzeit (`"ts"`, Unix-Sekunden). Ältere oder unplausible Werte (Frequenz außerhalb 47–53 Hz, Spannung außerhalb 180–270 V) werden
nicht gesendet. Für die Karte holt die Integration alle 30 Sekunden die öffentlichen Messnetz-Daten (ohne Schlüssel). Nach einem abgelehnten Schlüssel oder einer pausierten Station wartet die Integration 5 Minuten bis zum nächsten Versuch.
Nur wenn du unter „Konfigurieren → Messgerät bearbeiten“ einen Punkt einträgst oder unter „Sendetakt und Standort“ den Zuhause-Standort einschaltest,
kommen `breite` und `laenge` dazu, **vor dem Senden auf 0,1° gerundet** (rund 10 km), höchstens einmal pro Stunde. Ein eigener Kartenpunkt hat Vorrang.
Auf myWerkzeug.de wählst du unter „Meine Messstationen“ je Station, ob der Punkt vom Messgerät übernommen wird oder ob du ihn dort selbst eingibst.
Auf der Karte erscheinen nur der selbst gewählte Name, ein grober Ort (auf etwa 10 km gerundet) und die Messwerte.

## Voraussetzungen

Home Assistant 2024.12 oder neuer. Das eigene Logo zeigt Home Assistant ab Version 2026.3.

## Links

- Mitmach-Messnetz: <https://www.mywerkzeug.de/netz/messnetz/>
- Anleitung: <https://www.mywerkzeug.de/netz/mitmachen/>
- Das Netz live: <https://www.mywerkzeug.de/netz/>
- Fragen und Hinweise: <https://www.mywerkzeug.de/kontakt/>

---

*English:* Home Assistant integration that reports grid frequency and voltage from up to three measuring devices to the community
measurement network of [myWerkzeug.de](https://www.mywerkzeug.de/netz/messnetz/). Install via HACS (custom repository), then add the
integration and paste the station key from myWerkzeug.de.
