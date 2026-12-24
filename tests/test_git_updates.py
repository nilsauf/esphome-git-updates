"""Git Sources on the update entity: discovery, Latest Commits, seeding and recording.

The Device Builder is the fake `/ws` server, answering `devices/get_config`
from a files map; each Git Source's remote is a real repository on disk.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.esphome_git_updates.connection import protocol_issue_id
from custom_components.esphome_git_updates.const import DOMAIN
from fake_device_builder import FakeDeviceBuilder, serve, server_info
from git_repo import GitRepo
from stored_record import stored_record
from tracked_config import (
    CONFIGURATION,
    ENTITY_ID,
    OTA,
    add_sensor,
    install,
    linked_device,
    sensor_options,
    set_up,
    tick,
)


def _config(*sources: str) -> str:
    """A Tracked Config whose external components come from *sources* (remote URLs)."""
    entries = "".join(
        f"  - source:\n      type: git\n      url: {url}\n    refresh: always\n" for url in sources
    )
    return f"esphome:\n  name: host-node\n{OTA}external_components:\n{entries}"


@pytest.fixture
async def builder(marsrelay: GitRepo) -> AsyncIterator[FakeDeviceBuilder]:
    """A Device Builder with ESPHome 2026.10.1 whose config tracks marsrelay's main."""
    async with serve(
        [server_info(esphome_version="2026.10.1")],
        {CONFIGURATION: _config(marsrelay.url)},
    ) as (_, fake):
        yield fake


def _state(hass: HomeAssistant) -> Any:
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    return state


async def test_firmware_tracks_the_reported_commit_for_the_selected_source_only(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    tmp_path: Path,
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, " deadbee ")
    sensors = GitRepo(tmp_path / "sensors")
    builder.files[CONFIGURATION] = _config(marsrelay.url, sensors.url)
    await set_up(hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url))

    latest = marsrelay.latest_commit()[:7]
    other = sensors.latest_commit()[:7]
    state = _state(hass)
    assert state.state == STATE_ON
    assert (
        state.attributes["installed_version"] == f"2026.10.1 (marsrelay deadbee, sensors {other})"
    )
    assert state.attributes["latest_version"] == f"2026.10.1 (marsrelay {latest}, sensors {other})"
    assert state.attributes["release_summary"] == f"marsrelay deadbee → {latest}"

    # A new reading takes effect before the next poll can see the other push.
    sensors.push()
    hass.states.async_set(sensor.entity_id, latest, {"commit": "deadbee"})
    await hass.async_block_till_done()
    state = _state(hass)
    assert state.state == STATE_OFF
    assert (
        state.attributes["installed_version"] == f"2026.10.1 (marsrelay {latest}, sensors {other})"
    )
    assert state.attributes["latest_version"] == state.attributes["installed_version"]
    assert state.attributes["release_summary"] is None


async def test_firmware_shows_a_mismatch_beyond_the_first_seven_digits(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    device = linked_device(hass, domain="mqtt")
    latest = marsrelay.latest_commit()
    reported = latest[:9] + ("1" if latest[9] == "0" else "0")
    sensor = add_sensor(hass, device, reported)
    await set_up(hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url))

    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {reported})"
    assert state.attributes["latest_version"] == f"2026.10.1 (marsrelay {latest[:10]})"
    assert state.attributes["release_summary"] == f"marsrelay {reported} → {latest[:10]}"


def _private_repository(monkeypatch: pytest.MonkeyPatch, local_url: str) -> str:
    """Redirect a private repository URL to a local test remote."""
    private = "https://deploy:password@git.example/team/private.git?token=secret"
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{local_url}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", private)
    return private


async def test_a_sensor_outage_restores_the_seed_and_warns_once_until_recovery(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    private = _private_repository(monkeypatch, marsrelay.url)
    builder.files[CONFIGURATION] = _config_at(private, "main")
    device = linked_device(hass)
    sensor = add_sensor(hass, device, None)

    def warnings() -> list[str]:
        return [
            record.getMessage()
            for record in caplog.records
            if record.levelname == "WARNING" and "Installed Git Sensor" in record.getMessage()
        ]

    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, private, "main")
    )
    assert _state(hass).state == STATE_OFF
    assert len(warnings()) == 1
    assert "private" in warnings()[0] and "host-node" in warnings()[0]
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    for secret in ("deploy", "password", "token=secret"):
        assert secret not in warnings()[0] and secret not in json.dumps(diagnostics)

    for invalid in (STATE_UNKNOWN, STATE_UNAVAILABLE, "v1.2", ""):
        hass.states.async_set(sensor.entity_id, invalid, {"commit": "deadbee"})
        await hass.async_block_till_done()
        assert _state(hass).state == STATE_OFF
    await tick(hass, freezer, 30.1)
    assert len(warnings()) == 1

    hass.states.async_set(sensor.entity_id, "deadbee")
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_ON
    hass.states.async_remove(sensor.entity_id)
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF
    assert len(warnings()) == 2

    hass.states.async_set(sensor.entity_id, "deadbee")
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set(sensor.entity_id, STATE_UNKNOWN)
    await hass.async_block_till_done()
    assert len(warnings()) == 2


async def test_firmware_follows_a_renamed_sensor_before_and_after_reload(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    entity_registry: er.EntityRegistry,
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url)
    )
    latest = marsrelay.latest_commit()
    renamed = entity_registry.async_update_entity(
        sensor.entity_id, new_entity_id="sensor.installed_commit"
    )
    hass.states.async_set(renamed.entity_id, latest)
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF

    hass.states.async_set(renamed.entity_id, "abc1234")
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"
    hass.states.async_set(sensor.entity_id, latest)
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"
    hass.states.async_set(renamed.entity_id, latest)
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF


async def test_only_the_original_sensor_can_restore_a_removed_selection(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    entity_registry: er.EntityRegistry,
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url)
    )
    assert _state(hass).state == STATE_ON

    entity_registry.async_remove(sensor.entity_id)
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF
    assert hass.states.is_state(sensor.entity_id, "deadbee")

    hass.states.async_remove(sensor.entity_id)
    replacement = add_sensor(hass, device, "abc1234", "replacement")
    assert replacement.entity_id == sensor.entity_id and replacement.id != sensor.id
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF
    assert await hass.config_entries.async_reload(entry.entry_id)
    entity_registry.async_update_entity(replacement.entity_id, name="Git commit")
    hass.states.async_set(replacement.entity_id, "c0ffee0")
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF

    # Home Assistant restores the original registry entry under a free entity ID.
    restored = add_sensor(hass, device, "abcdef0")
    assert restored.id == sensor.id and restored.entity_id != sensor.entity_id
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay abcdef0)"


async def test_a_moved_or_disabled_sensor_falls_back_until_eligible_again(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    entity_registry: er.EntityRegistry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    device = linked_device(hass, domain="mqtt")
    other = linked_device(hass, domain="mqtt")
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url)
    )
    warning = "Installed Git Sensor for marsrelay"
    seed = f"2026.10.1 (marsrelay {marsrelay.latest_commit()[:7]})"

    entity_registry.async_update_entity(sensor.entity_id, device_id=other.id)
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == seed
    assert caplog.text.count(warning) == 1
    hass.states.async_set(sensor.entity_id, "abc1234")
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == seed
    assert caplog.text.count(warning) == 1

    entity_registry.async_update_entity(sensor.entity_id, device_id=device.id)
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"
    entity_registry.async_update_entity(sensor.entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == seed
    assert caplog.text.count(warning) == 2
    entity_registry.async_update_entity(sensor.entity_id, disabled_by=None)
    await hass.async_block_till_done()
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"

    assert await hass.config_entries.async_unload(entry.entry_id)
    entity_registry.async_update_entity(sensor.entity_id, device_id=other.id)
    await hass.async_block_till_done()
    assert caplog.text.count(warning) == 2


async def test_a_push_is_offered_as_an_update_at_the_next_30_minute_poll(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    installed = marsrelay.latest_commit()
    await set_up(hass, builder)
    pushed = marsrelay.push()

    await tick(hass, freezer, 29)
    assert _state(hass).state == STATE_OFF

    # The coordinator spreads refreshes by up to a second.
    await tick(hass, freezer, 1.1)

    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {installed[:7]})"
    assert state.attributes["latest_version"] == f"2026.10.1 (marsrelay {pushed[:7]})"
    assert state.attributes["release_summary"] == (f"marsrelay {installed[:7]} → {pushed[:7]}")


async def test_a_changed_git_poll_interval_takes_effect_without_a_restart(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await set_up(hass, builder)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"clean_build": False, "git_poll_interval": 5, "upload_address": "OTA"}
    )
    await hass.async_block_till_done()
    pushed = marsrelay.push()

    await tick(hass, freezer, 5.1)

    assert _state(hass).attributes["latest_version"] == f"2026.10.1 (marsrelay {pushed[:7]})"


async def test_a_git_poll_interval_set_before_setup_is_used_from_the_start(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    await set_up(hass, builder, options={"git_poll_interval": 10})
    pushed = marsrelay.push()

    await tick(hass, freezer, 10.1)

    assert _state(hass).attributes["latest_version"] == f"2026.10.1 (marsrelay {pushed[:7]})"


async def _installed_commit(hass: HomeAssistant, repo: GitRepo) -> str | None:
    """The Installed Commit recorded for *repo*'s default branch."""
    return (await stored_record(hass, "tracked")).installed_commit(f"{repo.url}@HEAD")


async def test_an_install_records_the_latest_commits_read_again_when_it_was_pressed(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    await set_up(hass, builder)
    marsrelay.push()
    await tick(hass, freezer, 30.1)
    assert _state(hass).state == STATE_ON
    # Pushed after the last poll: Install reads the Git Sources again first.
    pressed_for = marsrelay.push()

    await install(hass, builder, "install_clean_success")

    assert await _installed_commit(hass, marsrelay) == pressed_for
    assert _state(hass).state == STATE_OFF
    await tick(hass, freezer, 30.1)
    assert _state(hass).state == STATE_OFF


async def test_a_failed_install_records_no_commits(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    seeded = marsrelay.latest_commit()
    await set_up(hass, builder)
    marsrelay.push()
    await tick(hass, freezer, 30.1)

    with pytest.raises(HomeAssistantError):
        await install(hass, builder, "install_compile_failed")

    assert await _installed_commit(hass, marsrelay) == seeded
    assert _state(hass).state == STATE_ON


async def test_a_refused_include_read_is_a_repair_issue_until_the_include_resolves(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    builder.files[CONFIGURATION] = "packages:\n  base: !include common/base.yaml\n"
    builder.files["common/base.yaml"] = _config(marsrelay.url)
    await set_up(hass, builder)
    common = builder.files.pop("common/base.yaml")

    await tick(hass, freezer, 30.1)

    issue = issue_registry.async_get_issue(DOMAIN, protocol_issue_id("tracked"))
    assert issue is not None
    assert issue.translation_key == "include_refused"
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["file"] == "common/base.yaml"
    # The entity keeps what it knew; the ESPHome version poll is healthy and
    # does not clear the issue.
    assert _state(hass).attributes["latest_version"] == (
        f"2026.10.1 (marsrelay {marsrelay.latest_commit()[:7]})"
    )
    await tick(hass, freezer, 5.1)
    assert issue_registry.async_get_issue(DOMAIN, protocol_issue_id("tracked")) is not None

    builder.files["common/base.yaml"] = common
    await tick(hass, freezer, 30.1)

    assert issue_registry.async_get_issue(DOMAIN, protocol_issue_id("tracked")) is None


async def test_the_yaml_and_its_includes_are_read_from_the_device_builder_but_never_secrets(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    builder.files[CONFIGURATION] = (
        "wifi: !include wifi.yaml\n"
        "external_components:\n"
        "  - source:\n      type: git\n      url: !secret private_repo\n"
        "packages:\n  base: !include base.yaml\n"
    )
    builder.files["wifi.yaml"] = "password: !secret wifi_password\n"
    builder.files["base.yaml"] = _config(marsrelay.url)
    builder.files["secrets.yaml"] = "private_repo: https://example.com/private.git\n"

    await set_up(hass, builder)

    assert sorted(builder.reads) == ["base.yaml", CONFIGURATION, "wifi.yaml"]
    assert _state(hass).attributes["installed_version"] == (
        f"2026.10.1 (marsrelay {marsrelay.latest_commit()[:7]})"
    )
    assert "cannot be tracked" in caplog.text
    assert "!secret private_repo" in caplog.text


async def test_discovery_and_remote_warnings_omit_repository_credentials(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    private = _private_repository(monkeypatch, (tmp_path / "gone").as_uri())
    builder.files[CONFIGURATION] = f"""
external_components:
  - source: {{type: git, url: '{private}'}}
  - source: {{type: git, url: '{private}', ref: !secret private_ref}}
  - source: {{type: git, url: {{password: deploy}}}}
"""
    await set_up(hass, builder)

    warnings = "\n".join(
        record.getMessage() for record in caplog.records if record.levelname == "WARNING"
    )
    assert "flow-style" in warnings and "!secret private_ref" in warnings
    assert "missing or invalid URL" in warnings
    assert "cannot ask the remote" in warnings and "private.git" in warnings
    assert all(secret not in warnings for secret in ("deploy", "password", "token=secret"))


def _config_at(url: str, ref: str) -> str:
    """A Tracked Config with one external component from *url* at *ref*."""
    return (
        f"esphome:\n  name: host-node\n{OTA}external_components:\n  - source:\n"
        f"      type: git\n      url: {url}\n      ref: {ref}\n    refresh: always\n"
    )


async def test_a_non_version_tag_is_a_floating_ref_that_follows_its_commit(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    installed = marsrelay.tag("stable")
    builder.files[CONFIGURATION] = _config_at(marsrelay.url, "stable")
    await set_up(hass, builder)
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == (
        f"2026.10.1 (marsrelay {installed[:7]})"
    )

    marsrelay.push()
    moved = marsrelay.tag("stable")
    await tick(hass, freezer, 30.1)

    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["release_summary"] == f"marsrelay {installed[:7]} → {moved[:7]}"

    await install(hass, builder, "install_clean_success")

    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == f"2026.10.1 (marsrelay {moved[:7]})"
    # The ref is never rewritten.
    assert builder.files[CONFIGURATION] == _config_at(marsrelay.url, "stable")
    await tick(hass, freezer, 30.1)
    assert _state(hass).state == STATE_OFF


async def test_a_pinned_ref_is_never_followed(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    builder.files[CONFIGURATION] = _config_at(marsrelay.url, marsrelay.latest_commit())
    await set_up(hass, builder)

    marsrelay.push()
    await tick(hass, freezer, 30.1)

    state = _state(hass)
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "2026.10.1"


async def test_git_sources_that_cannot_be_read_at_setup_do_not_hold_up_the_esphome_update(
    hass: HomeAssistant, builder: FakeDeviceBuilder, issue_registry: ir.IssueRegistry
) -> None:
    builder.files[CONFIGURATION] = "external_components: [\n"

    await set_up(hass, builder)

    state = _state(hass)
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "2026.10.1"
    assert list(issue_registry.issues) == []


async def test_a_device_builder_that_cannot_be_reached_fails_the_git_poll_without_a_repair_issue(
    hass: HomeAssistant, builder: FakeDeviceBuilder, issue_registry: ir.IssueRegistry
) -> None:
    entry = await set_up(hass, builder)
    git = entry.runtime_data.git_coordinator
    builder.transcript = [{"dir": "close"}]

    await git.async_refresh()

    assert not git.last_update_success
    assert isinstance(git.last_exception, HomeAssistantError)
    assert git.last_exception.translation_domain == DOMAIN
    assert git.last_exception.translation_key == "device_builder_unavailable"
    assert git.last_exception.translation_placeholders is not None
    assert git.last_exception.translation_placeholders["title"] == "host-node"
    assert git.last_exception.translation_placeholders["error"].startswith(
        "cannot reach the Device Builder: "
    )
    assert list(issue_registry.issues) == []


async def test_a_yaml_that_cannot_be_parsed_fails_the_git_poll_with_a_translated_error(
    hass: HomeAssistant, builder: FakeDeviceBuilder
) -> None:
    entry = await set_up(hass, builder)
    git = entry.runtime_data.git_coordinator
    builder.files[CONFIGURATION] = "external_components: [https://user:password@git.example/x\n"

    await git.async_refresh()

    assert isinstance(git.last_exception, HomeAssistantError)
    assert git.last_exception.translation_domain == DOMAIN
    assert git.last_exception.translation_key == "git_sources_unreadable"
    assert git.last_exception.translation_placeholders is not None
    assert git.last_exception.translation_placeholders["configuration"] == CONFIGURATION
    assert git.last_exception.translation_placeholders["error"]
    assert "password" not in git.last_exception.translation_placeholders["error"]


async def test_a_configuration_the_device_builder_no_longer_has_fails_the_git_poll_translated(
    hass: HomeAssistant, builder: FakeDeviceBuilder
) -> None:
    entry = await set_up(hass, builder)
    git = entry.runtime_data.git_coordinator
    del builder.files[CONFIGURATION]

    await git.async_refresh()

    assert isinstance(git.last_exception, HomeAssistantError)
    assert git.last_exception.translation_domain == DOMAIN
    assert git.last_exception.translation_key == "configuration_unreadable"
    assert git.last_exception.translation_placeholders is not None
    assert git.last_exception.translation_placeholders["configuration"] == CONFIGURATION
    assert git.last_exception.translation_placeholders["error"]


async def test_a_renamed_entry_logs_under_its_new_title(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    entry = await set_up(hass, builder)
    hass.config_entries.async_update_entry(entry, title="garden-node")
    await hass.async_block_till_done()
    marsrelay.path.rename(marsrelay.path.with_name("gone"))

    await entry.runtime_data.git_coordinator.async_refresh()

    assert "garden-node: cannot get the Latest Commit of marsrelay" in caplog.text


async def test_a_configuration_the_device_builder_no_longer_has_is_not_protocol_drift(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
) -> None:
    await set_up(hass, builder)
    del builder.files[CONFIGURATION]

    await tick(hass, freezer, 30.1)

    assert list(issue_registry.issues) == []


def _config_on_tag(url: str, ref: str, *, refresh: bool = True) -> str:
    """A Tracked Config with one external component from *url* at the Tag Ref *ref*."""
    refresh_line = "    refresh: always\n" if refresh else ""
    return (
        f"esphome:\n  name: host-node\n{OTA}external_components:\n  - source:\n"
        f"      type: git\n      url: {url}\n      ref: {ref}\n{refresh_line}"
    )


async def test_the_composite_version_shows_tag_refs_by_version_and_branches_by_short_sha(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    tmp_path: Path,
    freezer: FrozenDateTimeFactory,
) -> None:
    sensors = GitRepo(tmp_path / "sensors")
    sensors.tag("v1.0.0")
    builder.files[CONFIGURATION] = _config(marsrelay.url) + (
        f"  - source:\n      type: git\n      url: {sensors.url}\n      ref: v1.0.0\n"
    )
    installed = marsrelay.latest_commit()
    await set_up(hass, builder)
    pushed = marsrelay.push()
    sensors.push()
    sensors.tag("v1.1.0")

    await tick(hass, freezer, 30.1)

    state = _state(hass)
    assert state.attributes["installed_version"] == (
        f"2026.10.1 (marsrelay {installed[:7]}, sensors v1.0.0)"
    )
    assert state.attributes["latest_version"] == (
        f"2026.10.1 (marsrelay {pushed[:7]}, sensors v1.1.0)"
    )
    assert state.attributes["release_summary"] == (
        f"marsrelay {installed[:7]} → {pushed[:7]}; sensors v1.0.0 → v1.1.0"
    )
