"""Je Messgerät ein Status-Sensor: zeigt, ob die Meldungen ankommen. Das Gerät verlinkt auf myWerkzeug.de."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MessnetzEintrag
from .const import DOMAIN, SEITE_MESSNETZ
from .melder import ZUSTAENDE, Melder


async def async_setup_entry(hass: HomeAssistant, entry: MessnetzEintrag, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([MessnetzStatus(m) for m in entry.runtime_data])


class MessnetzStatus(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ZUSTAENDE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_should_poll = False
    # Zähler und Zeitpunkt ändern sich bei jeder Meldung: nicht in die Datenbank von Home Assistant schreiben
    _unrecorded_attributes = frozenset({"letzte_meldung", "gesendet_seit_start"})

    def __init__(self, melder: Melder) -> None:
        self._melder = melder
        self._attr_unique_id = f"{melder.kennung}_status"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, melder.kennung)},
            name=f"Messstation {melder.name}",
            manufacturer="myWerkzeug.de",
            model="Mitmach-Messnetz",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=SEITE_MESSNETZ,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._melder.hoeren(self.async_write_ha_state))

    @property
    def native_value(self) -> str:
        return self._melder.zustand

    @property
    def extra_state_attributes(self) -> dict:
        m = self._melder
        return {
            "letzte_meldung": m.letzte_meldung.isoformat() if m.letzte_meldung else None,
            "gesendet_seit_start": m.gesendet,
            "fehler": m.fehler,
            "frequenz": "gesendet" if m.frequenz_grund is None else m.frequenz_grund,
            "spannung": "gesendet" if m.spannung_grund is None else m.spannung_grund,
        }
