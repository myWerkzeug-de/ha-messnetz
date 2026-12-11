"""myWerkzeug Mitmach-Messnetz: meldet Netzfrequenz und Spannung von bis zu zehn Messgeräten aus Home Assistant
an www.mywerkzeug.de/netz/messnetz/. Anleitung: https://www.mywerkzeug.de/netz/mitmachen/
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CONF_HOECHSTALTER, CONF_HOECHSTALTER_AUTO, CONF_FREQUENZ, CONF_GERAETE, CONF_MELDE_FREQUENZ, CONF_MELDE_SPANNUNG, CONF_NAME, CONF_SCHLUESSEL, CONF_SPANNUNG, CONF_STANDORT, CONF_TAKT, TAKT_STANDARD, WERT_HOECHSTALTER_S
from .const import DOMAIN, KARTE_URL
from .melder import Melder
from .netzdaten import Netzdaten

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.SENSOR]

type MessnetzEintrag = ConfigEntry[list[Melder]]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte „custom:mywerkzeug-messnetz-karte“ bereitstellen: Datei ausliefern und im Dashboard laden (ohne extra Ressource)."""
    if getattr(hass, "http", None) is None:
        return True
    try:
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig

        datei = Path(__file__).parent / "www" / "messnetz-karte.js"
        version = json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8")).get("version", "1")
        await hass.http.async_register_static_paths([StaticPathConfig(KARTE_URL, str(datei), True)])
        add_extra_js_url(hass, f"{KARTE_URL}?v={version}")
    except Exception as err:  # ohne Karte weiter melden
        _LOGGER.warning("Messnetz-Karte konnte nicht bereitgestellt werden: %s", err)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MessnetzEintrag) -> bool:
    takt = int(entry.options.get(CONF_TAKT, TAKT_STANDARD))
    standort = bool(entry.options.get(CONF_STANDORT, False))
    entry.runtime_data = [Melder(hass, g, takt, standort) for g in entry.data.get(CONF_GERAETE, [])]
    netz = Netzdaten(hass)
    await netz.async_refresh()   # ohne Verbindung trotzdem starten; die Karte zeigt dann „keine Daten“
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = netz
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for melder in entry.runtime_data:
        melder.starten()
        entry.async_on_unload(melder.anhalten)
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MessnetzEintrag) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return ok


async def _neu_laden(hass: HomeAssistant, entry: MessnetzEintrag) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 (ein Schlüssel, zwei Sensoren) in die Geräteliste von Version 2 überführen, Version 2 um das Höchstalter ergänzen."""
    if entry.version == 1:
        alt = {**entry.data, **entry.options}
        geraet = {
            CONF_SCHLUESSEL: alt.get(CONF_SCHLUESSEL, ""),
            CONF_NAME: entry.title.removeprefix("Messstation ") or "Messgerät",
            CONF_FREQUENZ: alt.get(CONF_FREQUENZ),
            CONF_SPANNUNG: alt.get(CONF_SPANNUNG),
            CONF_MELDE_FREQUENZ: bool(alt.get(CONF_FREQUENZ)),
            CONF_MELDE_SPANNUNG: bool(alt.get(CONF_SPANNUNG)),
        }
        hass.config_entries.async_update_entry(
            entry, data={CONF_GERAETE: [geraet]}, options={CONF_TAKT: int(alt.get(CONF_TAKT, TAKT_STANDARD))},
            title="myWerkzeug Mitmach-Messnetz", version=2,
        )
    if entry.version == 2:
        # Version 3 (Integration 1.1): Höchstalter je Messgerät; vorhandene Messgeräte behalten 5 Minuten wie bisher
        geraete = [{**g, CONF_HOECHSTALTER: int(g.get(CONF_HOECHSTALTER, WERT_HOECHSTALTER_S)), CONF_HOECHSTALTER_AUTO: bool(g.get(CONF_HOECHSTALTER_AUTO, False))} for g in entry.data.get(CONF_GERAETE, [])]
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_GERAETE: geraete}, version=3)
    return True
