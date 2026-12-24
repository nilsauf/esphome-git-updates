"""Set up one Tracked Config against the fake Device Builder, and drive it.

Shared by the tests that run the integration with Git Sources.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_get_persistent_notifications,
)

from custom_components.esphome_git_updates.const import DOMAIN
from custom_components.esphome_git_updates.git_sources import GitSource
from custom_components.esphome_git_updates.options import CONF_INSTALLED_GIT_SENSORS
from custom_components.esphome_git_updates.sensor_selections import SensorSelections
from fake_device_builder import FakeDeviceBuilder, install_transcript

ENTITY_ID = "update.host_node_firmware"
CONFIGURATION = "host-node.yaml"
# The `ota:` block that lets the Device Builder upload over the air.
OTA = "ota:\n  - platform: esphome\n"


def linked_device(
    hass: HomeAssistant, *, domain: str = "esphome", sw_version: str = "2026.10.1"
) -> dr.DeviceEntry:
    """A device on which to set up the Tracked Config and its sensors."""
    entry = MockConfigEntry(domain=domain)
    entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(domain, entry.entry_id)},
        name="host-node",
        sw_version=sw_version,
    )


def add_sensor(
    hass: HomeAssistant, device: dr.DeviceEntry, state: str | None, name: str = "git_commit"
) -> er.RegistryEntry:
    """Register a sensor on the device, optionally with an initial reading."""
    entry = hass.config_entries.async_get_known_entry(device.config_entry_id)
    sensor = er.async_get(hass).async_get_or_create(
        "sensor", entry.domain, name, config_entry=entry, device_id=device.id
    )
    if state is not None:
        hass.states.async_set(sensor.entity_id, state)
    return sensor


def sensor_options(
    sensor: er.RegistryEntry, url: str, ref: str | None = None
) -> dict[str, dict[str, str]]:
    """Options for an entry with one Installed Git Sensor selected during setup."""
    selected = SensorSelections({}).options_for({GitSource("", url, ref): sensor.id})
    return {CONF_INSTALLED_GIT_SENSORS: selected}


async def set_up(
    hass: HomeAssistant,
    fake: FakeDeviceBuilder,
    *,
    options: dict[str, Any] | None = None,
    **data: str,
) -> MockConfigEntry:
    """Set up the entry `tracked` for CONFIGURATION on *fake*, with any further *data*
    and its *options*."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="host-node",
        unique_id=CONFIGURATION,
        data={"url": fake.url, "configuration": CONFIGURATION, **data},
        options=options or {},
        entry_id="tracked",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def press_install(hass: HomeAssistant) -> None:
    await hass.services.async_call("update", "install", {"entity_id": ENTITY_ID}, blocking=True)
    await hass.async_block_till_done()


async def install(hass: HomeAssistant, fake: FakeDeviceBuilder, fixture: str) -> None:
    """Press Install against a captured Install, then go back to answering polls."""
    polls = fake.transcript
    fake.transcript = install_transcript(fixture, CONFIGURATION)
    try:
        await press_install(hass)
    finally:
        assert fake.mismatches == []
        fake.transcript = polls


async def tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float) -> None:
    """Move time on by *minutes* and let the polls that fall due run."""
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def notifications(hass: HomeAssistant) -> list[persistent_notification.Notification]:
    """The persistent notifications shown, such as an Install's outcome."""
    return list(async_get_persistent_notifications(hass).values())
