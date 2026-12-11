"""Öffentliche Daten des Mitmach-Messnetzes (alle Stationen, Referenz Freiburg) für die Karte in Home Assistant.

Holt https://www.mywerkzeug.de/api/netz.php?teil=messnetz alle 30 Sekunden, ohne Schlüssel. Es sind dieselben Daten wie auf
www.mywerkzeug.de/netz/messnetz/: nur öffentliche Felder, Kartenpunkte auf rund 10 km gerundet.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DATEN_ADRESSE, DATEN_TAKT_S

_LOGGER = logging.getLogger(__name__)


def mittel(stationen: list[dict[str, Any]]) -> tuple[float | None, int]:
    """Community-Mittel der frischen Frequenzwerte (rein), wie auf der Website ab zwei Stationen."""
    hz = [s["hz"] for s in stationen if isinstance(s.get("hz"), (int, float))]
    return (round(sum(hz) / len(hz), 4) if len(hz) > 1 else None), len(hz)


class Netzdaten(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(hass, _LOGGER, name="myWerkzeug Messnetz Karte", update_interval=timedelta(seconds=DATEN_TAKT_S))

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            async with async_get_clientsession(self.hass).get(DATEN_ADRESSE, timeout=aiohttp.ClientTimeout(total=15)) as antwort:
                if antwort.status != 200:
                    raise UpdateFailed(f"HTTP {antwort.status}")
                daten = await antwort.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(str(err) or type(err).__name__) from err
        m = (daten or {}).get("messnetz") or {}
        stationen = [s for s in m.get("stationen") or [] if isinstance(s, dict)]
        mi, n = mittel(stationen)
        return {"t": m.get("t"), "aktiv": m.get("aktiv", len(stationen)), "frisch": m.get("frisch", n), "referenz": m.get("referenz"), "mittel_hz": mi, "stationen": stationen}
