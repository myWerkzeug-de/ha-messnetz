"""myWerkzeug Mitmach-Messnetz: meldet Netzfrequenz und Spannung von bis zu zehn Messgeräten aus Home Assistant
an www.mywerkzeug.de/netz/messnetz/. Anleitung: https://www.mywerkzeug.de/netz/mitmachen/
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_FREQUENZ, CONF_GERAETE, CONF_MELDE_FREQUENZ, CONF_MELDE_SPANNUNG, CONF_NAME, CONF_SCHLUESSEL, CONF_SPANNUNG, CONF_STANDORT, CONF_TAKT, TAKT_STANDARD
from .melder import Melder

PLATFORMS = [Platform.SENSOR]

type MessnetzEintrag = ConfigEntry[list[Melder]]


async def async_setup_entry(hass: HomeAssistant, entry: MessnetzEintrag) -> bool:
    takt = int(entry.options.get(CONF_TAKT, TAKT_STANDARD))
    standort = bool(entry.options.get(CONF_STANDORT, False))
    entry.runtime_data = [Melder(hass, g, takt, standort) for g in entry.data.get(CONF_GERAETE, [])]
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for melder in entry.runtime_data:
        melder.starten()
        entry.async_on_unload(melder.anhalten)
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MessnetzEintrag) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _neu_laden(hass: HomeAssistant, entry: MessnetzEintrag) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 (ein Schlüssel, zwei Sensoren) in die Geräteliste von Version 2 überführen."""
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
    return True
