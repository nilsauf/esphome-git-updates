"""Choosing Installed Git Sensors for the Linked Device (ADR-0008)."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import ConfigEntryBaseFlow, ConfigFlowResult
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN
from .git_sources import GitSource, RefKind, is_commit_hash, without_userinfo
from .linked_device import eligible_sensors
from .version_tags import is_version_tag


def _expected(source: GitSource, versions: bool | None, value: str) -> tuple[str, bool]:
    """Prefer what the Source follows, using ref syntax until its remote answers."""
    if versions or (versions is None and source.kind is RefKind.TAG):
        return "version", is_version_tag(value)
    if versions is None and source.kind is RefKind.UNSET and source.written_at:
        # Only a poll can tell whether versions are available.
        return "either", is_commit_hash(value) or is_version_tag(value)
    return "commit", is_commit_hash(value)


class SensorFlow(ConfigEntryBaseFlow):
    """The sensor choices shared by setup and Configure."""

    @abstractmethod
    def _finish_sensors(self, selections: dict[str, str] | None = None) -> ConfigFlowResult:
        """Complete the flow."""

    async def async_prepare_sensors(
        self,
        device_id: str,
        sources: Mapping[GitSource, bool | None],
        selections: Mapping[str, str] | None = None,
    ) -> None:
        """Name each picker after the repository and ref it describes."""
        self._sensor_device = device_id
        self._versions = sources
        self._translations = await async_get_translations(
            self.hass, self.hass.config.language, "common", {DOMAIN}
        )
        unset = self._text("unset_ref")
        self._sources = {
            f"{index}. {without_userinfo(source.url)} @ {source.ref or unset}": source
            for index, source in enumerate(sources, 1)
        }
        # A previously confirmed Tag Ref still has its repository-wide choice
        # after a restart while the remote is unavailable.
        self._keys: dict[GitSource, str] = {}
        for source, versions in sources.items():
            keys = source.sensor_keys(versions)
            self._keys[source] = next(
                (key for key in keys if selections and key in selections), keys[0]
            )
        registry = er.async_get(self.hass)
        self._picked = {
            label: sensor
            for label, source in self._sources.items()
            if selections
            and (saved := selections.get(self._keys[source]))
            and (sensor := registry.async_get(saved)) is not None
            and sensor.id == saved
        }

    def _text(self, key: str) -> str:
        return self._translations[f"component.{DOMAIN}.common.{key}"]

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer one optional picker per distinct Git Source."""
        sensors = eligible_sensors(self.hass, self._sensor_device)
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input:
                return self._finish_sensors()
            self._picked = {
                key: sensors[entity_id]
                for key, entity_id in user_input.items()
                if entity_id in sensors and sensors[entity_id].id == self._offered.get(entity_id)
            }
            if len(self._picked) != len(user_input):
                errors["base"] = "ineligible_sensor"
            elif len(set(user_input.values())) != len(user_input):
                errors["base"] = "duplicate_sensor"
            else:
                return await self.async_step_sensor_preview()
        return self._sensor_form(sensors, errors)

    def _sensor_form(
        self, sensors: dict[str, er.RegistryEntry], errors: dict[str, str]
    ) -> ConfigFlowResult:
        # A replacement can take over a prefilled name while this form is open.
        self._offered = {entity_id: sensor.id for entity_id, sensor in sensors.items()}
        picker = EntitySelector(EntitySelectorConfig(include_entities=list(sensors)))
        schema = probatio.Schema(
            {probatio.Optional(key): picker for key in self._sources if sensors}
        )
        entity_ids = {sensor.id: sensor.entity_id for sensor in sensors.values()}
        selected = {
            key: entity_ids[sensor.id]
            for key, sensor in self._picked.items()
            if sensor.id in entity_ids
        }
        return self.async_show_form(
            step_id="sensors",
            errors=errors,
            data_schema=self.add_suggested_values_to_schema(schema, selected),
        )

    async def async_step_sensor_preview(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Preview each chosen sensor before saving."""
        lines = []
        for label, sensor in self._picked.items():
            state = self.hass.states.get(sensor.entity_id)
            value = state.state.strip() if state else ""
            source = self._sources[label]
            expected, valid = _expected(source, self._versions[source], value)
            reading = value or self._text("no_reading")
            warning = "" if valid else f" **{self._text('fallback')}**"
            lines.append(
                f"- `{label}` · `{sensor.entity_id}` · `{reading}` · {self._text(expected)}{warning}"
            )
        return self.async_show_menu(
            step_id="sensor_preview",
            menu_options=["save_sensors", "sensors"],
            description_placeholders={"readings": "\n".join(lines)},
        )

    async def async_step_save_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Save the registry identity, which survives entity renames."""
        sensors = eligible_sensors(self.hass, self._sensor_device)
        eligible = {entry.id for entry in sensors.values()}
        if any(sensor.id not in eligible for sensor in self._picked.values()):
            return self._sensor_form(sensors, {"base": "ineligible_sensor"})
        return self._finish_sensors(
            {self._keys[self._sources[key]]: sensor.id for key, sensor in self._picked.items()}
        )
