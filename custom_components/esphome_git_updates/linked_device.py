"""The Linked Device: the ESPHome or MQTT device a Tracked Config's update entity sits on
(ADR-0005), and that reports the Installed ESPHome Version (ADR-0003)."""

from __future__ import annotations

import logging
from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE_ID, STATE_UNAVAILABLE
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_track_entity_registry_updated_event,
    async_track_state_change_event,
)

from .git_sources import GitSource, SensorFormat
from .sensor_selections import SensorSelections

_LOGGER = logging.getLogger(__name__)


def eligible_sensors(hass: HomeAssistant, device_id: str) -> dict[str, er.RegistryEntry]:
    """Enabled sensors on the Linked Device, including those with no state yet."""
    return {
        entry.entity_id: entry
        for entry in er.async_entries_for_device(er.async_get(hass), device_id)
        if entry.domain == "sensor"
    }


class InstalledGitSensors:
    """The sensors selected on this Tracked Config's Linked Device (ADR-0008)."""

    def __init__(
        self, hass: HomeAssistant, device_id: str | None, changed: Callable[[], None]
    ) -> None:
        self._hass = hass
        self._device_id = device_id
        self._changed = changed
        self._selections = SensorSelections({})
        self._unsubscribers: list[Callable[[], None]] = []

    @callback
    def async_select(self, selections: SensorSelections) -> None:
        """Track the chosen sensors and immediately apply their current states."""
        self.async_close()
        self._selections = selections
        registry = er.async_get(self._hass)
        entities = [
            sensor.entity_id
            for registry_id in selections.registry_ids
            if (sensor := registry.async_get(registry_id)) is not None
        ]
        if entities:
            self._unsubscribers.append(
                async_track_state_change_event(self._hass, entities, self._state_changed)
            )
            self._unsubscribers.append(
                async_track_entity_registry_updated_event(
                    self._hass, entities, self._registry_changed
                )
            )
        if len(entities) < len(selections.registry_ids):
            # HA can restore a removed registry entry under a different entity ID.
            self._unsubscribers.append(
                self._hass.bus.async_listen(
                    er.EVENT_ENTITY_REGISTRY_UPDATED,
                    self._registry_changed,
                    event_filter=self._is_restored,
                )
            )
        self._changed()

    @callback
    def async_close(self) -> None:
        """Stop listening when the entry unloads."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()

    @callback
    def _registry_changed(self, event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        """Resolve the saved registry IDs again so both listeners follow renames."""
        self.async_select(self._selections)

    @callback
    def _is_restored(self, data: er.EventEntityRegistryUpdatedData) -> bool:
        if data["action"] != "create":
            return False
        sensor = er.async_get(self._hass).async_get(data["entity_id"])
        return sensor is not None and sensor.id in self._selections.registry_ids

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        self._changed()

    def confirmed_tag(self, source: GitSource) -> bool:
        """Whether this exact Tag Ref has a confirmed choice."""
        return self._selections.confirmed_tag(source)

    def read(self, source: GitSource, expected: SensorFormat) -> str | None:
        """None without a selection, an empty state if the sensor cannot be read."""
        registry_id = self._selections.registry_id(source, expected)
        if registry_id is None:
            return None
        sensor = er.async_get(self._hass).async_get(registry_id)
        if (
            sensor is None
            or sensor.id != registry_id
            or self._device_id is None
            or sensor.device_id != self._device_id
            or sensor.domain != "sensor"
            or sensor.disabled
        ):
            return ""
        state = self._hass.states.get(sensor.entity_id)
        return state.state if state else ""


class LinkedDevice:
    """A Tracked Config's Linked Device, read from the registries whenever asked."""

    def __init__(self, hass: HomeAssistant, device_id: str) -> None:
        self._hass = hass
        self.device_id = device_id

    @classmethod
    def of(cls, hass: HomeAssistant, entry: ConfigEntry) -> LinkedDevice | None:
        """The entry's Linked Device; None when none was picked or it is gone."""
        device_id: str | None = entry.data.get(CONF_DEVICE_ID)
        if device_id is None:
            return None
        if dr.async_get(hass).async_get(device_id) is None:
            _LOGGER.warning(
                "%s: its Linked Device no longer exists; "
                "the update entity gets a device of its own",
                entry.title,
            )
            return None
        return cls(hass, device_id)

    @property
    def device_entry(self) -> dr.AnyDeviceEntry | None:
        return dr.async_get(self._hass).async_get(self.device_id)

    @property
    def sw_version(self) -> str | None:
        """The firmware version the device reports in the registry."""
        device = self.device_entry
        return device.sw_version if isinstance(device, dr.DeviceEntry) else None

    def is_offline(self, own_entity_id: str | None) -> bool:
        """Whether every entity the device has, other than *own_entity_id*, is unavailable.

        A device with no other entity gives no sign either way, so it is not offline.
        """
        entities = [
            entity.entity_id
            for entity in er.async_entries_for_device(er.async_get(self._hass), self.device_id)
            if entity.entity_id != own_entity_id
        ]
        return bool(entities) and all(
            (state := self._hass.states.get(entity_id)) is None or state.state == STATE_UNAVAILABLE
            for entity_id in entities
        )
