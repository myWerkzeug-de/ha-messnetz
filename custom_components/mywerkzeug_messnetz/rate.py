"""Gemessene Update-Rate von Sensoren aus dem Verlauf (Recorder) der letzten 24 Stunden, für die Auswahl im Einrichtungsassistenten."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import HOECHSTALTER_MAX, HOECHSTALTER_STUFEN, RATE_GELB_S, RATE_GRUEN_S, WERT_HOECHSTALTER_S

_LOGGER = logging.getLogger(__name__)
TAG_S = 86400


async def mittlere_abstaende(hass: HomeAssistant, ids: list[str]) -> dict[str, float | None]:
    """Mittlerer Abstand zwischen zwei Werten je Sensor in Sekunden (None: kein Verlauf). Ohne Recorder leer."""
    if not ids or "recorder" not in hass.config.components:
        return {}
    try:
        from homeassistant.components.recorder import get_instance, history
    except ImportError:
        return {}
    ende = dt_util.utcnow()
    start = ende - timedelta(seconds=TAG_S)

    def lesen() -> dict:
        return history.get_significant_states(
            hass, start, ende, list(ids), significant_changes_only=False, minimal_response=True, no_attributes=True, include_start_time_state=False
        )

    try:
        daten = await get_instance(hass).async_add_executor_job(lesen)
    except Exception as err:  # Verlauf nicht lesbar: ohne Rate weiter
        _LOGGER.debug("Verlauf für Update-Rate nicht lesbar: %s", err)
        return {}
    return {e: (TAG_S / len(daten.get(e, []))) if len(daten.get(e, [])) >= 2 else None for e in ids}


def dauer_text(s: float | None) -> str:
    if s is None:
        return "kein Verlauf"
    if s < 90:
        return f"alle {round(s)} s"
    if s < 5400:
        return f"alle {round(s / 60)} min"
    return f"alle {round(s / 3600, 1):g} h".replace(".", ",")


def ampel(s: float | None) -> str:
    if s is None:
        return "⚪"
    return "🟢" if s <= RATE_GRUEN_S else ("🟡" if s <= RATE_GELB_S else "🔴")


def hoechstalter_vorschlag(s: float | None) -> int:
    """Passendes Höchstalter: bei häufigen Meldungen 5 min, sonst die kleinste Stufe ab dem doppelten Abstand, höchstens 6 h."""
    if s is None or s <= WERT_HOECHSTALTER_S * 0.8:
        return WERT_HOECHSTALTER_S
    for stufe in HOECHSTALTER_STUFEN:
        if stufe >= 2 * s:
            return stufe
    return HOECHSTALTER_MAX
