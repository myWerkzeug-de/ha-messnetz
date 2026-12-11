"""Einrichtung über die Oberfläche von Home Assistant.

Je Messgerät: Stationsschlüssel von myWerkzeug.de, Messgerät aus Home Assistant und Häkchen, ob Frequenz und/oder Spannung gemeldet
werden. Die passenden Sensoren des Geräts werden selbst gefunden; nur wenn es mehrere gibt (z. B. drei Phasen), wird nachgefragt.
Bis zu zehn Messgeräte in einer Integration, je Messgerät auf Wunsch ein eigener Kartenpunkt (Breite, Länge). Der Schlüssel wird beim Empfang geprüft, bevor etwas gespeichert wird.
"""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_BREITE,
    CONF_LAENGE,
    ORT_BREITE,
    ORT_LAENGE,
    CONF_FREQUENZ,
    CONF_GERAET,
    CONF_GERAETE,
    CONF_MELDE_FREQUENZ,
    CONF_MELDE_SPANNUNG,
    CONF_NAME,
    CONF_SCHLUESSEL,
    CONF_SPANNUNG,
    CONF_STANDORT,
    CONF_TAKT,
    DOMAIN,
    MAX_GERAETE,
    SEITE_MESSNETZ,
    SEITE_MITMACHEN,
    SEITE_STATIONEN,
    TAKT_MAX,
    TAKT_MIN,
    TAKT_STANDARD,
)
from .melder import schluessel_pruefen

SCHLUESSEL_MUSTER = re.compile(r"^mw_[0-9a-f]{40}$")
LINKS = {"mitmachen": SEITE_MITMACHEN, "stationen": SEITE_STATIONEN, "messnetz": SEITE_MESSNETZ}
EINHEIT = {SensorDeviceClass.FREQUENCY: ("Hz", "mHz", "kHz"), SensorDeviceClass.VOLTAGE: ("V", "kV")}


def sensoren_des_geraets(hass: HomeAssistant, geraet_id: str, art: SensorDeviceClass) -> list[str]:
    """Sensoren eines Geräts mit passender Geräteklasse (oder passender Einheit, falls die Klasse fehlt), deaktivierte ausgenommen."""
    treffer = []
    for e in er.async_entries_for_device(er.async_get(hass), geraet_id):
        if e.domain != "sensor" or e.disabled_by is not None:
            continue
        klasse = e.device_class or e.original_device_class
        einheit = e.unit_of_measurement or ((s := hass.states.get(e.entity_id)) and s.attributes.get("unit_of_measurement"))
        if klasse == art or (klasse is None and einheit in EINHEIT[art]):
            treffer.append(e.entity_id)
    return sorted(treffer)


def _name(hass: HomeAssistant, entity_id: str) -> str:
    s = hass.states.get(entity_id)
    return f"{s.name if s else entity_id} ({s.state} {s.attributes.get('unit_of_measurement', '')})".strip() if s else entity_id


def _ort_felder(vorgabe: dict[str, Any]) -> dict[Any, Any]:
    """Freiwillige Felder Breite und Länge (nur Europa, wie beim Empfang)."""
    felder: dict[Any, Any] = {}
    for feld, (lo, hi) in ((CONF_BREITE, ORT_BREITE), (CONF_LAENGE, ORT_LAENGE)):
        felder[vol.Optional(feld, description={"suggested_value": vorgabe.get(feld)})] = selector.NumberSelector(
            selector.NumberSelectorConfig(min=lo, max=hi, step="any", unit_of_measurement="°", mode=selector.NumberSelectorMode.BOX)
        )
    return felder


def ort_pruefen(eingabe: dict[str, Any]) -> tuple[float | None, float | None, str | None]:
    """Breite und Länge nur zusammen; beide leer heißt: kein eigener Punkt."""
    b, l = eingabe.get(CONF_BREITE), eingabe.get(CONF_LAENGE)
    if b in (None, "") and l in (None, ""):
        return None, None, None
    if b in (None, "") or l in (None, ""):
        return None, None, "ort_unvollstaendig"
    b, l = float(b), float(l)
    if not (ORT_BREITE[0] <= b <= ORT_BREITE[1] and ORT_LAENGE[0] <= l <= ORT_LAENGE[1]):
        return None, None, "ort_ausserhalb"
    return b, l, None


class _GeraetSchritte:
    """Gemeinsame Schritte für Einrichtung und Optionen: Messgerät wählen, Sensoren zuordnen."""

    hass: HomeAssistant
    _liste: list[dict[str, Any]]
    _neu: dict[str, Any]
    _kandidaten: dict[str, list[str]]

    def _geraet_schema(self, vorgabe: dict[str, Any], mit_schluessel: bool = True) -> vol.Schema:
        schluessel = {
            vol.Required(CONF_SCHLUESSEL, default=vorgabe.get(CONF_SCHLUESSEL, vol.UNDEFINED)): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            )
        } if mit_schluessel else {}
        return vol.Schema(
            {
                **schluessel,
                vol.Optional(CONF_GERAET, description={"suggested_value": vorgabe.get(CONF_GERAET)}): selector.DeviceSelector(
                    selector.DeviceSelectorConfig(
                        entity=[
                            selector.EntityFilterSelectorConfig(domain="sensor", device_class=SensorDeviceClass.FREQUENCY),
                            selector.EntityFilterSelectorConfig(domain="sensor", device_class=SensorDeviceClass.VOLTAGE),
                        ]
                    )
                ),
                vol.Required(CONF_MELDE_FREQUENZ, default=vorgabe.get(CONF_MELDE_FREQUENZ, True)): selector.BooleanSelector(),
                vol.Required(CONF_MELDE_SPANNUNG, default=vorgabe.get(CONF_MELDE_SPANNUNG, True)): selector.BooleanSelector(),
                vol.Optional(CONF_NAME, description={"suggested_value": vorgabe.get(CONF_NAME)}): selector.TextSelector(),
                **_ort_felder(vorgabe),
            }
        )

    async def _geraet_pruefen(self, eingabe: dict[str, Any], schluessel: str | None = None) -> dict[str, str]:
        """Neues Messgerät prüfen; mit `schluessel` (Bearbeiten) bleibt der bekannte Schlüssel und wird nicht neu geprüft."""
        fehler: dict[str, str] = {}
        k = schluessel or str(eingabe.get(CONF_SCHLUESSEL, "")).strip()
        self._neu = {**eingabe, CONF_SCHLUESSEL: k}
        if schluessel is None and not SCHLUESSEL_MUSTER.match(k):
            return {CONF_SCHLUESSEL: "schluessel_format"}
        if schluessel is None and any(g[CONF_SCHLUESSEL] == k for g in self._liste):
            return {CONF_SCHLUESSEL: "schluessel_doppelt"}
        if not eingabe.get(CONF_MELDE_FREQUENZ) and not eingabe.get(CONF_MELDE_SPANNUNG):
            return {"base": "nichts_gewaehlt"}
        b, l, f_ort = ort_pruefen(eingabe)
        if f_ort:
            return {CONF_BREITE: f_ort}
        self._neu[CONF_BREITE], self._neu[CONF_LAENGE] = b, l
        self._kandidaten = {}
        if geraet := eingabe.get(CONF_GERAET):
            if eingabe.get(CONF_MELDE_FREQUENZ):
                self._kandidaten[CONF_FREQUENZ] = sensoren_des_geraets(self.hass, geraet, SensorDeviceClass.FREQUENCY)
                if not self._kandidaten[CONF_FREQUENZ]:
                    fehler[CONF_MELDE_FREQUENZ] = "keine_frequenz"
            if eingabe.get(CONF_MELDE_SPANNUNG):
                self._kandidaten[CONF_SPANNUNG] = sensoren_des_geraets(self.hass, geraet, SensorDeviceClass.VOLTAGE)
                if not self._kandidaten[CONF_SPANNUNG]:
                    fehler[CONF_MELDE_SPANNUNG] = "keine_spannung"
            if not self._neu.get(CONF_NAME):
                d = dr.async_get(self.hass).async_get(geraet)
                self._neu[CONF_NAME] = (d.name_by_user or d.name) if d else "Messgerät"
        if fehler:
            return fehler
        if schluessel is not None:
            return {}
        if (f := await schluessel_pruefen(async_get_clientsession(self.hass), k)) is not None:
            return {CONF_SCHLUESSEL if f in ("schluessel_falsch", "station_pausiert") else "base": f}
        return {}

    def _braucht_zuordnung(self) -> bool:
        if not self._neu.get(CONF_GERAET):
            return True
        for art, liste in self._kandidaten.items():
            if len(liste) == 1:
                self._neu[art] = liste[0]
        return any(len(liste) > 1 for liste in self._kandidaten.values())

    def _zuordnen_schema(self) -> vol.Schema:
        felder: dict[Any, Any] = {}
        for art, melde, klasse in ((CONF_FREQUENZ, CONF_MELDE_FREQUENZ, SensorDeviceClass.FREQUENCY), (CONF_SPANNUNG, CONF_MELDE_SPANNUNG, SensorDeviceClass.VOLTAGE)):
            if not self._neu.get(melde):
                continue
            if self._neu.get(CONF_GERAET):
                liste = self._kandidaten.get(art, [])
                if len(liste) > 1:
                    felder[vol.Required(art, default=liste[0])] = selector.SelectSelector(
                        selector.SelectSelectorConfig(options=[selector.SelectOptionDict(value=e, label=_name(self.hass, e)) for e in liste])
                    )
            else:
                felder[vol.Required(art)] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class=klasse))
        if not self._neu.get(CONF_GERAET):
            felder[vol.Required(CONF_NAME, default=self._neu.get(CONF_NAME) or "Messgerät")] = selector.TextSelector()
        return vol.Schema(felder)

    def _uebernehmen(self, eingabe: dict[str, Any] | None = None) -> None:
        g = {**self._neu, **(eingabe or {})}
        eintrag = (
            {
                CONF_SCHLUESSEL: g[CONF_SCHLUESSEL],
                CONF_NAME: str(g.get(CONF_NAME) or "Messgerät")[:40],
                CONF_GERAET: g.get(CONF_GERAET),
                CONF_MELDE_FREQUENZ: bool(g.get(CONF_MELDE_FREQUENZ)),
                CONF_MELDE_SPANNUNG: bool(g.get(CONF_MELDE_SPANNUNG)),
                CONF_FREQUENZ: g.get(CONF_FREQUENZ) if g.get(CONF_MELDE_FREQUENZ) else None,
                CONF_SPANNUNG: g.get(CONF_SPANNUNG) if g.get(CONF_MELDE_SPANNUNG) else None,
                CONF_BREITE: self._neu.get(CONF_BREITE),
                CONF_LAENGE: self._neu.get(CONF_LAENGE),
            }
        )
        if getattr(self, "_ersetzen", None) is not None:
            self._liste[self._ersetzen] = eintrag   # Bearbeiten: an derselben Stelle, gleicher Schlüssel
        else:
            self._liste.append(eintrag)


class MessnetzConfigFlow(_GeraetSchritte, ConfigFlow, domain=DOMAIN):
    VERSION = 2

    def __init__(self) -> None:
        self._liste = []
        self._neu = {}
        self._kandidaten = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._geraet_pruefen(user_input)
            if not fehler:
                return await self.async_step_zuordnen() if self._braucht_zuordnung() else self._fertig_oder_weiter()
        return self.async_show_form(
            step_id="user", data_schema=self._geraet_schema(user_input or {}), errors=fehler,
            description_placeholders={**LINKS, "nummer": str(len(self._liste) + 1), "max": str(MAX_GERAETE)},
        )

    async def async_step_zuordnen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._uebernehmen(user_input)
            return self._weiter()
        return self.async_show_form(step_id="zuordnen", data_schema=self._zuordnen_schema(), description_placeholders={"name": self._neu.get(CONF_NAME) or ""})

    def _fertig_oder_weiter(self) -> ConfigFlowResult:
        self._uebernehmen()
        return self._weiter()

    def _weiter(self) -> ConfigFlowResult:
        if len(self._liste) >= MAX_GERAETE:
            return self._anlegen()
        return self._menue()

    async def async_step_weiter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._menue()

    def _menue(self) -> ConfigFlowResult:
        return self.async_show_menu(step_id="weiter", menu_options=["user", "fertig"], description_placeholders={"anzahl": str(len(self._liste)), "max": str(MAX_GERAETE)})

    async def async_step_fertig(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._anlegen()

    def _anlegen(self) -> ConfigFlowResult:
        return self.async_create_entry(title="myWerkzeug Mitmach-Messnetz", data={CONF_GERAETE: self._liste}, options={CONF_TAKT: TAKT_STANDARD})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MessnetzOptionsFlow()


class MessnetzOptionsFlow(_GeraetSchritte, OptionsFlow):
    """Optionen: Sendetakt, Messgerät bearbeiten (Gerät, Sensoren, Name, Kartenpunkt), hinzufügen (bis zehn) oder entfernen."""

    def __init__(self) -> None:
        self._ersetzen: int | None = None
        self._neu = {}
        self._kandidaten = {}
        self._liste = []

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._liste = [dict(g) for g in self.config_entry.data.get(CONF_GERAETE, [])]
        menue = ["takt", "bearbeiten"] + (["hinzufuegen"] if len(self._liste) < MAX_GERAETE else []) + (["entfernen"] if len(self._liste) > 1 else [])
        return self.async_show_menu(step_id="init", menu_options=menue, description_placeholders={"anzahl": str(len(self._liste)), "max": str(MAX_GERAETE), **LINKS})

    async def async_step_takt(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={**self.config_entry.options, CONF_TAKT: int(user_input[CONF_TAKT]), CONF_STANDORT: bool(user_input.get(CONF_STANDORT, False))})
        schema = vol.Schema(
            {
                vol.Required(CONF_TAKT, default=self.config_entry.options.get(CONF_TAKT, TAKT_STANDARD)): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=TAKT_MIN, max=TAKT_MAX, step=1, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX)
                ),
                vol.Required(CONF_STANDORT, default=bool(self.config_entry.options.get(CONF_STANDORT, False))): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="takt", data_schema=schema, description_placeholders=LINKS)

    async def async_step_bearbeiten(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Messgerät bearbeiten: anderes Gerät oder andere Sensoren, Name, Kartenpunkt. Der Stationsschlüssel bleibt."""
        if len(self._liste) == 1:
            self._ersetzen = 0
            return await self.async_step_aendern()
        if user_input is not None:
            self._ersetzen = int(user_input["welches"])
            return await self.async_step_aendern()
        optionen = [selector.SelectOptionDict(value=str(i), label=g.get(CONF_NAME) or f"Messgerät {i + 1}") for i, g in enumerate(self._liste)]
        return self.async_show_form(step_id="bearbeiten", data_schema=vol.Schema({vol.Required("welches"): selector.SelectSelector(selector.SelectSelectorConfig(options=optionen))}))

    async def async_step_aendern(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        alt = self._liste[self._ersetzen]
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._geraet_pruefen(user_input, schluessel=alt[CONF_SCHLUESSEL])
            if not fehler:
                if self._braucht_zuordnung():
                    return await self.async_step_zuordnen()
                self._uebernehmen()
                return self._speichern()
        vorgabe = user_input or {
            CONF_GERAET: alt.get(CONF_GERAET), CONF_NAME: alt.get(CONF_NAME), CONF_BREITE: alt.get(CONF_BREITE), CONF_LAENGE: alt.get(CONF_LAENGE),
            CONF_MELDE_FREQUENZ: alt.get(CONF_MELDE_FREQUENZ, True), CONF_MELDE_SPANNUNG: alt.get(CONF_MELDE_SPANNUNG, True),
        }
        return self.async_show_form(step_id="aendern", data_schema=self._geraet_schema(vorgabe, mit_schluessel=False), errors=fehler)

    async def async_step_hinzufuegen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = await self._geraet_pruefen(user_input)
            if not fehler:
                if self._braucht_zuordnung():
                    return await self.async_step_zuordnen()
                self._uebernehmen()
                return self._speichern()
        return self.async_show_form(
            step_id="hinzufuegen", data_schema=self._geraet_schema(user_input or {}), errors=fehler,
            description_placeholders={**LINKS, "nummer": str(len(self._liste) + 1), "max": str(MAX_GERAETE)},
        )

    async def async_step_zuordnen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._uebernehmen(user_input)
            return self._speichern()
        return self.async_show_form(step_id="zuordnen", data_schema=self._zuordnen_schema(), description_placeholders={"name": self._neu.get(CONF_NAME) or ""})

    async def async_step_entfernen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._liste = [g for i, g in enumerate(self._liste) if str(i) != user_input["welches"]]
            return self._speichern()
        optionen = [selector.SelectOptionDict(value=str(i), label=g.get(CONF_NAME) or f"Messgerät {i + 1}") for i, g in enumerate(self._liste)]
        return self.async_show_form(step_id="entfernen", data_schema=vol.Schema({vol.Required("welches"): selector.SelectSelector(selector.SelectSelectorConfig(options=optionen))}))

    def _speichern(self) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(self.config_entry, data={CONF_GERAETE: self._liste})
        return self.async_create_entry(data=dict(self.config_entry.options))
