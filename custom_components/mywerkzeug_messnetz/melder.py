"""Liest die gewählten Sensoren im Takt und sendet sie an den Empfang von myWerkzeug."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

import aiohttp

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import (
    ADRESSE,
    CONF_FREQUENZ,
    CONF_GERAET,
    CONF_MELDE_FREQUENZ,
    CONF_MELDE_SPANNUNG,
    CONF_NAME,
    CONF_SCHLUESSEL,
    CONF_SPANNUNG,
    HZ_MAX,
    HZ_MIN,
    PAUSE_NACH_ABLEHNUNG_S,
    STANDORT_ALLE_S,
    CONF_BREITE,
    CONF_LAENGE,
    V_MAX,
    V_MIN,
    WERT_HOECHSTALTER_S,
    CONF_HOECHSTALTER,
    DOMAIN,
    REPARATUR_NACH_S,
)

_LOGGER = logging.getLogger(__name__)

# Zustände des Status-Sensors (Übersetzungen in translations/*.json)
ZUSTAENDE = ["bereit", "gesendet", "wartet", "kein_wert", "schluessel_falsch", "pausiert", "abgelehnt", "zu_schnell", "server", "keine_verbindung"]


def wert_pruefen(
    zustand: State | None, jetzt: datetime, grenze: tuple[float, float], mhz_moeglich: bool = False, hoechstalter: int = WERT_HOECHSTALTER_S
) -> tuple[float | None, str | None, datetime | None]:
    """Gibt (Wert, None, Messzeit) zurück, wenn der Sensorwert plausibel und höchstens `hoechstalter` Sekunden alt ist, sonst (None, Grund, Messzeit)."""
    if zustand is None:
        return None, "Sensor nicht gefunden", None
    if zustand.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None, "Sensor nicht verfügbar", None
    try:
        wert = float(str(zustand.state).strip().replace(",", "."))   # auch Dezimalkomma, z. B. aus Vorlagen-Sensoren
    except (TypeError, ValueError):
        return None, "keine Zahl", None
    einheit = (zustand.attributes.get("unit_of_measurement") or "").strip()
    if mhz_moeglich and einheit == "mHz":
        wert /= 1000.0
    elif einheit == "kV":
        wert *= 1000.0
    gemeldet = getattr(zustand, "last_reported", None) or zustand.last_updated
    if (jetzt - gemeldet).total_seconds() > hoechstalter:
        return None, "älter als erlaubt", gemeldet
    if not grenze[0] <= wert <= grenze[1]:
        return None, "außerhalb des gültigen Bereichs", gemeldet
    return round(wert, 4), None, gemeldet


def wert_lesen(
    zustand: State | None, jetzt: datetime, grenze: tuple[float, float], mhz_moeglich: bool = False, hoechstalter: int = WERT_HOECHSTALTER_S
) -> float | None:
    """Gibt den Sensorwert zurück, wenn er plausibel und nicht zu alt ist, sonst None."""
    return wert_pruefen(zustand, jetzt, grenze, mhz_moeglich, hoechstalter)[0]


def auswahl(werte: dict[str, tuple[float, datetime]], gesendet: dict[str, datetime], jetzt: datetime) -> tuple[dict[str, float], int | None]:
    """Was in diesem Takt gesendet wird (rein). werte: Feld → (Wert, Messzeit) aller gültigen Werte.

    Werte bis WERT_HOECHSTALTER_S gehen wie bisher in jedem Takt ohne Messzeit (live). Ältere gehen genau einmal je neuer Messung,
    mit Messzeit „ts“ (Unix-Sekunden); Felder, deren Messzeit mehr als 30 s vor der jüngsten liegt, warten auf den nächsten Takt.
    Liefert (Inhalt, ts oder None); leerer Inhalt heißt: nichts Neues.
    """
    frisch = {f: w for f, (w, z) in werte.items() if (jetzt - z).total_seconds() <= WERT_HOECHSTALTER_S}
    if frisch:
        return frisch, None
    neu = {f: (w, z) for f, (w, z) in werte.items() if f not in gesendet or z > gesendet[f]}
    if not neu:
        return {}, None
    juengste = max(z for _, z in neu.values())
    inhalt = {f: w for f, (w, z) in neu.items() if (juengste - z).total_seconds() <= 30}
    return inhalt, int(juengste.timestamp())


def standort_grob(breite: float | None, laenge: float | None) -> tuple[float, float] | None:
    """Zuhause-Standort auf 0,1° gerundet (rund 10 km); nur plausible Werte in Europa, sonst None."""
    if breite is None or laenge is None or (breite == 0 and laenge == 0):
        return None
    if not (34.0 <= breite <= 72.0 and -25.0 <= laenge <= 45.0):
        return None
    return round(float(breite), 1), round(float(laenge), 1)


async def schluessel_pruefen(sitzung: aiohttp.ClientSession, schluessel: str) -> str | None:
    """Fragt den Empfang mit leerer Meldung: 422 heißt Schlüssel gültig (nur Werte fehlen). Liefert None oder einen Fehlerschlüssel."""
    try:
        async with sitzung.post(ADRESSE, json={}, headers={"Authorization": f"Bearer {schluessel}"}, timeout=aiohttp.ClientTimeout(total=10)) as antwort:
            code = antwort.status
    except (aiohttp.ClientError, TimeoutError):
        return "keine_verbindung"
    if code in (200, 422, 429):
        return None
    if code == 401:
        return "schluessel_falsch"
    if code == 423:
        return "station_pausiert"
    return "server"


class Melder:
    """Ein Messgerät: sendet im eingestellten Takt eine Meldung {"hz": …, "v": …} mit seinem Stationsschlüssel."""

    def __init__(self, hass: HomeAssistant, geraet: dict, takt: int, standort: bool = False) -> None:
        self.hass = hass
        self._schluessel: str = geraet[CONF_SCHLUESSEL]
        self.name: str = geraet.get(CONF_NAME) or "Messgerät"
        self.geraet_id: str | None = geraet.get(CONF_GERAET)
        self.kennung = hashlib.sha256(self._schluessel.encode()).hexdigest()[:16]   # stabile ID ohne Teile des Schlüssels
        self._frequenz: str | None = (geraet.get(CONF_FREQUENZ) or None) if geraet.get(CONF_MELDE_FREQUENZ, True) else None
        self._spannung: str | None = (geraet.get(CONF_SPANNUNG) or None) if geraet.get(CONF_MELDE_SPANNUNG, True) else None
        self._takt = takt
        self._standort = standort
        # Eigener Kartenpunkt des Messgeräts hat Vorrang vor dem Zuhause-Standort (Optionen → Standort je Messgerät)
        self._eigener_ort = standort_grob(geraet.get(CONF_BREITE), geraet.get(CONF_LAENGE))
        self._standort_gesendet: datetime | None = None
        self._abmelden: Callable[[], None] | None = None
        self._laeuft = False
        self._pause_bis: datetime | None = None
        self._hoerer: list[Callable[[], None]] = []
        self.zustand = "bereit"
        self.letzte_meldung: datetime | None = None
        self.gesendet = 0
        self.fehler: str | None = None
        self.frequenz_grund: str | None = None   # warum die Frequenz zuletzt nicht mitging (None = gesendet)
        self.spannung_grund: str | None = None
        self.hoechstalter = int(geraet.get(CONF_HOECHSTALTER, WERT_HOECHSTALTER_S))
        self.wert_alter_s: int | None = None      # Alter des jüngsten gültigen Sensorwerts
        self._gesendet_zeit: dict[str, datetime] = {}   # Messzeit je Feld, die zuletzt mit „ts“ gesendet wurde
        self._ohne_seit: datetime | None = None   # seit wann nichts gesendet wurde (für den Reparaturhinweis)
        self._entry_id: str | None = None

    @callback
    def hoeren(self, rueckruf: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(rueckruf)
        return lambda: self._hoerer.remove(rueckruf)

    @callback
    def starten(self) -> None:
        self._abmelden = async_track_time_interval(self.hass, self._takt_schlag, timedelta(seconds=self._takt), name=f"myWerkzeug Messnetz {self.name}")

    @callback
    def anhalten(self) -> None:
        if self._abmelden:
            self._abmelden()
            self._abmelden = None

    def _melden(self, zustand: str, fehler: str | None = None) -> None:
        self.zustand = zustand
        self.fehler = fehler
        for rueckruf in list(self._hoerer):
            rueckruf()

    def _ohne_wert(self, jetzt: datetime, zustand: str) -> None:
        """Nichts Neues zu senden: Zustand setzen und nach REPARATUR_NACH_S einen Reparaturhinweis zeigen."""
        if self._ohne_seit is None:
            self._ohne_seit = jetzt
        elif (jetzt - self._ohne_seit).total_seconds() >= REPARATUR_NACH_S:
            self._hinweis(True)
        self._melden(zustand)

    def _hinweis(self, an: bool) -> None:
        """Reparaturhinweis „Messgerät meldet zu selten“ (Einstellungen → Reparaturen) setzen oder entfernen."""
        kennung = f"selten_{self.kennung}"
        if an:
            ir.async_create_issue(
                self.hass, DOMAIN, kennung, is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key="selten",
                translation_placeholders={"name": self.name, "stunden": str(round(self.hoechstalter / 3600, 1)).replace(".", ",")},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, kennung)

    async def _takt_schlag(self, _jetzt: datetime) -> None:
        if self._laeuft:
            return
        jetzt = dt_util.utcnow()
        if self._pause_bis and jetzt < self._pause_bis:
            return
        self._laeuft = True
        try:
            await self._senden(jetzt)
        finally:
            self._laeuft = False

    async def _senden(self, jetzt: datetime) -> None:
        werte: dict[str, tuple[float, datetime]] = {}
        zeiten: list[datetime] = []
        for feld, sensor, grenze, mhz, attr in (("hz", self._frequenz, (HZ_MIN, HZ_MAX), True, "frequenz_grund"), ("v", self._spannung, (V_MIN, V_MAX), False, "spannung_grund")):
            if not sensor:
                setattr(self, attr, "nicht gewählt")
                continue
            w, grund, zeit = wert_pruefen(self.hass.states.get(sensor), jetzt, grenze, mhz, self.hoechstalter)
            setattr(self, attr, grund)
            if zeit is not None:
                zeiten.append(zeit)
            if w is not None and zeit is not None:
                werte[feld] = (w, zeit)
        self.wert_alter_s = int((jetzt - max(zeiten)).total_seconds()) if zeiten else None
        inhalt, ts = auswahl(werte, self._gesendet_zeit, jetzt)
        if not inhalt:
            if werte:
                for attr, feld in (("frequenz_grund", "hz"), ("spannung_grund", "v")):
                    if feld in werte:
                        setattr(self, attr, "schon gesendet, wartet auf neuen Wert")
            self._ohne_wert(jetzt, "wartet" if werte else "kein_wert")
            return
        if ts is not None:
            inhalt["ts"] = ts
        mit_ort = False
        if (self._eigener_ort or self._standort) and (self._standort_gesendet is None or (jetzt - self._standort_gesendet).total_seconds() >= STANDORT_ALLE_S):
            ort = self._eigener_ort or standort_grob(self.hass.config.latitude, self.hass.config.longitude)
            if ort is not None:
                inhalt["breite"], inhalt["laenge"] = ort
                mit_ort = True
        sitzung = async_get_clientsession(self.hass)
        try:
            async with sitzung.post(
                ADRESSE,
                json=inhalt,
                headers={"Authorization": f"Bearer {self._schluessel}"},
                timeout=aiohttp.ClientTimeout(total=8),
            ) as antwort:
                code = antwort.status
                try:
                    daten = await antwort.json(content_type=None)
                except (aiohttp.ContentTypeError, ValueError):
                    daten = {}
        except (aiohttp.ClientError, TimeoutError) as err:
            self._melden("keine_verbindung", str(err) or type(err).__name__)
            return
        fehler = daten.get("fehler") if isinstance(daten, dict) else None
        if code == 200:
            self._pause_bis = None
            if ts is not None:
                for feld in ("hz", "v"):
                    if feld in inhalt:
                        self._gesendet_zeit[feld] = werte[feld][1]
            self._ohne_seit = None
            self._hinweis(False)
            self.gesendet += 1
            if mit_ort:
                self._standort_gesendet = jetzt
            self.letzte_meldung = jetzt
            self._melden("gesendet")
        elif code in (401, 423):
            self._pause_bis = jetzt + timedelta(seconds=PAUSE_NACH_ABLEHNUNG_S)
            _LOGGER.warning("myWerkzeug Messnetz %s: %s (nächster Versuch in %s s)", self.name, fehler or code, PAUSE_NACH_ABLEHNUNG_S)
            self._melden("schluessel_falsch" if code == 401 else "pausiert", fehler)
        elif code == 429:
            self._melden("zu_schnell", fehler)
        elif code == 422:
            self._melden("abgelehnt", fehler)
        else:
            self._melden("server", fehler or f"HTTP {code}")
