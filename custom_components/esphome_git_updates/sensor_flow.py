"""Choosing Installed Git Sensors for the Linked Device (ADR-0008)."""

from __future__ import annotations

from abc import abstractmethod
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


def _expected(source: GitSource, value: str) -> tuple[str, bool]:
    """The expected format and whether the reading fits it, before the first poll."""
    if source.kind is RefKind.TAG:
        return "version", is_version_tag(value)
    if source.kind is RefKind.UNSET and source.written_at:
        # Only a poll can tell whether versions are available.
        return "either", is_commit_hash(value) or is_version_tag(value)
    return "commit", is_commit_hash(value)


class SensorFlow(ConfigEntryBaseFlow):
    """The sensor choices shared by setup and Configure."""

    @abstractmethod
    def _finish_sensors(self, selections: dict[str, str] | None = None) -> ConfigFlowResult:
        """Complete the flow."""

    async def async_choose_sensors(
        self, device_id: str, sources: tuple[GitSource, ...]
    ) -> ConfigFlowResult:
        """Name each picker after the repository and ref it describes."""
        self._sensor_device = device_id
        self._picked: dict[str, er.RegistryEntry] = {}
        self._translations = await async_get_translations(
            self.hass, self.hass.config.language, "common", {DOMAIN}
        )
        unset = self._text("unset_ref")
        self._sources = {
            f"{index}. {without_userinfo(source.url)} @ {source.ref or unset}": source
            for index, source in enumerate(sources, 1)
        }
        return await self.async_step_sensors()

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
                if entity_id in sensors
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
            expected, valid = _expected(self._sources[label], value)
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
            {self._sources[key].sensor_key: sensor.id for key, sensor in self._picked.items()}
        )
