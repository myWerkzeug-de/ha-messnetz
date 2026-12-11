"""Je Messgerät ein Status-Sensor: zeigt, ob die Meldungen ankommen. Das Gerät verlinkt auf myWerkzeug.de."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfFrequency
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MessnetzEintrag
from .const import DOMAIN, SEITE_MESSNETZ
from .melder import ZUSTAENDE, Melder
from .netzdaten import Netzdaten


async def async_setup_entry(hass: HomeAssistant, entry: MessnetzEintrag, async_add_entities: AddEntitiesCallback) -> None:
    netz: Netzdaten = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MessnetzStatus(m) for m in entry.runtime_data] + [NetzReferenz(netz), NetzMittel(netz)])


class MessnetzStatus(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ZUSTAENDE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_should_poll = False
    # Zähler und Zeitpunkt ändern sich bei jeder Meldung: nicht in die Datenbank von Home Assistant schreiben
    _unrecorded_attributes = frozenset({"letzte_meldung", "gesendet_seit_start", "wert_alter_s"})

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
            "wert_alter_s": m.wert_alter_s,
            "hoechstalter_s": m.hoechstalter,
        }


_NETZ_GERAET = DeviceInfo(
    identifiers={(DOMAIN, "netz")}, name="Mitmach-Messnetz", manufacturer="myWerkzeug.de", model="Live-Daten aller Stationen",
    entry_type=DeviceEntryType.SERVICE, configuration_url=SEITE_MESSNETZ,
)


class NetzReferenz(CoordinatorEntity[Netzdaten], SensorEntity):
    """Netzfrequenz der Referenz Freiburg (Energy-Charts), wie auf der Website; 1 bis 3 Minuten verzögert."""

    _attr_has_entity_name = True
    _attr_translation_key = "referenz"
    _attr_device_class = SensorDeviceClass.FREQUENCY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfFrequency.HERTZ
    _attr_suggested_display_precision = 3
    _attr_unique_id = "netz_referenz_freiburg"
    _attr_device_info = _NETZ_GERAET
    _unrecorded_attributes = frozenset({"alter_s"})

    @property
    def native_value(self) -> float | None:
        r = (self.coordinator.data or {}).get("referenz") or {}
        return r.get("hz")

    @property
    def extra_state_attributes(self) -> dict:
        r = (self.coordinator.data or {}).get("referenz") or {}
        return {"alter_s": r.get("alter_s")}


class NetzMittel(CoordinatorEntity[Netzdaten], SensorEntity):
    """Community-Mittel aller frischen Stationen; die Attribute tragen alle Stationen für die Karte (nicht in der Datenbank)."""

    _attr_has_entity_name = True
    _attr_translation_key = "mittel"
    _attr_device_class = SensorDeviceClass.FREQUENCY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfFrequency.HERTZ
    _attr_suggested_display_precision = 3
    _attr_unique_id = "netz_community_mittel"
    _attr_device_info = _NETZ_GERAET
    _unrecorded_attributes = frozenset({"stationen", "referenz", "aktiv", "frisch", "t", "messnetz_karte"})

    @property
    def native_value(self) -> float | None:
        return (self.coordinator.data or {}).get("mittel_hz")

    @property
    def extra_state_attributes(self) -> dict:
        d = self.coordinator.data or {}
        return {"messnetz_karte": True, "t": d.get("t"), "aktiv": d.get("aktiv"), "frisch": d.get("frisch"), "referenz": d.get("referenz"), "stationen": d.get("stationen", [])}
