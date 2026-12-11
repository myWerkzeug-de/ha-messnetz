"""Konstanten der Integration myWerkzeug Mitmach-Messnetz."""

DOMAIN = "mywerkzeug_messnetz"
ADRESSE = "https://www.mywerkzeug.de/api/netz_messung.php"
SEITE_MITMACHEN = "https://www.mywerkzeug.de/netz/mitmachen/"
SEITE_MESSNETZ = "https://www.mywerkzeug.de/netz/messnetz/"
SEITE_STATIONEN = "https://www.mywerkzeug.de/konto/messstationen.php"

# Einträge im Konfigurationseintrag (Version 3, seit 1.1 mit Höchstalter je Messgerät): Liste von Messgeräten, je mit eigenem Stationsschlüssel
CONF_GERAETE = "geraete"
CONF_SCHLUESSEL = "schluessel"
CONF_GERAET = "geraet"           # Geräte-ID in Home Assistant (kann fehlen, wenn nur Sensoren gewählt wurden)
CONF_NAME = "name"
CONF_FREQUENZ = "frequenz_sensor"
CONF_SPANNUNG = "spannung_sensor"
CONF_MELDE_FREQUENZ = "frequenz"
CONF_MELDE_SPANNUNG = "spannung"
CONF_TAKT = "takt"

MAX_GERAETE = 10
# Standort von Home Assistant mitsenden (Optionen, Standard aus); auf 0,1° gerundet (rund 10 km), höchstens einmal je Stunde
CONF_STANDORT = "standort"
# Eigener Kartenpunkt je Messgerät (Version 2.3): hat Vorrang vor dem Zuhause-Standort, ebenfalls auf 0,1° gerundet gesendet
CONF_BREITE = "breite"
CONF_LAENGE = "laenge"
ORT_BREITE = (34.0, 72.0)
ORT_LAENGE = (-25.0, 45.0)
STANDORT_ALLE_S = 3600
TAKT_STANDARD = 10
TAKT_MIN = 5
TAKT_MAX = 300

# Grenzen wie beim Empfang (api/netz_messung.php); Werte außerhalb werden gar nicht erst gesendet
HZ_MIN, HZ_MAX = 47.0, 53.0
V_MIN, V_MAX = 180.0, 270.0

# Ein Sensorwert, der länger nicht gemeldet wurde, gilt als veraltet und wird nicht gesendet
WERT_HOECHSTALTER_S = 300
# Nach abgelehntem Schlüssel oder pausierter Station erst nach dieser Pause wieder versuchen
PAUSE_NACH_ABLEHNUNG_S = 300

# Version 1.1 (Thomas 2026-12-11): Geräte, die nur bei Änderung melden (z. B. HmIP-PSM-2), dürfen ältere Werte schicken.
# Bis WERT_HOECHSTALTER_S geht ein Wert wie bisher live (jeder Takt); ältere Werte bis zum Höchstalter des Messgeräts gehen genau
# einmal je neuer Messung mit ihrer Messzeit „ts“ an den Empfang (dort nur Archiv, Genauigkeit und „letzter Messwert“, nie live).
CONF_HOECHSTALTER = "hoechstalter"
CONF_HOECHSTALTER_AUTO = "hoechstalter_auto"
HOECHSTALTER_STUFEN = (300, 900, 1800, 3600, 7200, 14400, 21600)
HOECHSTALTER_MIN, HOECHSTALTER_MAX = 60, 21600
# Ampel der gemessenen Update-Rate (mittlerer Abstand in den letzten 24 h)
RATE_GRUEN_S = 300
RATE_GELB_S = 1800
# So lange ohne gesendeten Wert: Reparaturhinweis in Home Assistant
REPARATUR_NACH_S = 3600

# Karte in Home Assistant (Version 1.1): öffentliche Messnetz-Daten wie auf der Website
DATEN_ADRESSE = "https://www.mywerkzeug.de/api/netz.php?teil=messnetz"
DATEN_TAKT_S = 30
KARTE_URL = "/mywerkzeug_messnetz/messnetz-karte.js"
