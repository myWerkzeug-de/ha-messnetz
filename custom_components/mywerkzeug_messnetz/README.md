# myWerkzeug Mitmach-Messnetz für Home Assistant

![myWerkzeug.de](brand/logo.png)

Meldet Netzfrequenz und Spannung von bis zu zehn Messgeräten (Messsteckdosen, Energiezähler) aus Home Assistant an das
[Mitmach-Messnetz](https://www.mywerkzeug.de/netz/messnetz/) von myWerkzeug.de. Die Stationen erscheinen sofort auf der Karte und werden mit der Referenz Freiburg (Energy-Charts, Fraunhofer ISE) verglichen.

## Installation

**Über HACS:** HACS → Benutzerdefinierte Repositories → dieses Repository als „Integration“ hinzufügen → „myWerkzeug Mitmach-Messnetz“
installieren → Home Assistant neu starten.

**Von Hand:** ZIP von [www.mywerkzeug.de/netz/mitmachen/](https://www.mywerkzeug.de/netz/mitmachen/#home-assistant) im Ordner
`config/` entpacken und Home Assistant neu starten.

## Einrichtung

1. Je Messgerät eine Station anlegen: [Meine Messstationen](https://www.mywerkzeug.de/konto/messstationen.php) (kostenloses Konto), Schlüssel kopieren.
2. Einstellungen → Geräte & Dienste → Integration hinzufügen → „myWerkzeug Mitmach-Messnetz“.
3. Schlüssel einfügen, Messgerät wählen, ankreuzen, ob Frequenz und/oder Spannung gemeldet wird. Die Sensoren werden selbst gefunden;
   bei mehreren Phasen fragt die Einrichtung nach. Danach „Weiteres Messgerät hinzufügen“ (bis zehn) oder „Fertig“.

Jede Station erscheint als eigenes Gerät mit einem Status-Sensor. Unter „Konfigurieren“: Sendetakt (Standard 10 s), Messgerät bearbeiten (anderes Gerät oder andere Sensoren, Name,
Kartenpunkt), grober Zuhause-Standort (freiwillig), Messgerät hinzufügen oder entfernen.

## Was gesendet wird

Nur `{"hz": …, "v": …}` mit dem Stationsschlüssel, auf Wunsch höchstens einmal pro Stunde dazu `breite`/`laenge` (eigener Kartenpunkt des Messgeräts oder Zuhause-Standort), vorher auf 0,1° (rund 10 km) gerundet, an `https://www.mywerkzeug.de/api/netz_messung.php`. Werte, die älter als 5 Minuten
oder unplausibel sind (Frequenz außerhalb 47–53 Hz, Spannung außerhalb 180–270 V), werden nicht gesendet. Nach abgelehntem Schlüssel
oder pausierter Station wartet die Integration 5 Minuten bis zum nächsten Versuch.

Ab Home Assistant 2024.12 (eigenes Logo ab 2026.3). Keine zusätzlichen Python-Pakete.
