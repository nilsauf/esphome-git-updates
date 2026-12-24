"""Install moves a Tag Ref written in the device YAML to the version shown (ADR-0007).

The Device Builder is the fake `/ws` server, whose files map is what
`devices/update_config` writes to; each Git Source's remote is a real
repository on disk.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.esphome_git_updates.git_sources import GitSource
from custom_components.esphome_git_updates.options import CONF_INSTALLED_GIT_SENSORS
from custom_components.esphome_git_updates.sensor_selections import SensorSelections
from fake_device_builder import (
    FakeDeviceBuilder,
    install_transcript,
    job_events,
    queue_install,
    serve,
    server_info,
)
from fake_github import GITHUB_URL, FakeGitHub
from git_repo import GitRepo
from tracked_config import (
    CONFIGURATION,
    ENTITY_ID,
    OTA,
    add_sensor,
    install,
    linked_device,
    notifications,
    press_install,
    sensor_options,
    set_up,
    tick,
)


def _config(url: str, ref: str) -> str:
    """A Tracked Config with one external component from *url* at the Tag Ref *ref*,
    with comments and spacing an Install must keep."""
    return (
        f"# host-node: tracks {ref}\n"
        f"esphome:\n  name: host-node\n{OTA}"
        "external_components:\n"
        "  - source:\n"
        "      type: git\n"
        f"      url: {url}\n"
        f"      ref:  {ref}   # was {ref}\n"
    )


@pytest.fixture
async def builder(marsrelay: GitRepo) -> AsyncIterator[FakeDeviceBuilder]:
    """A Device Builder whose config follows marsrelay at v1.4.0, which has v1.5.0."""
    marsrelay.tag("v1.4.0")
    marsrelay.push()
    marsrelay.tag("v1.5.0")
    async with serve(
        [server_info(esphome_version="2026.10.1")],
        {CONFIGURATION: _config(marsrelay.url, "v1.4.0")},
    ) as (_, fake):
        yield fake


def _state(hass: HomeAssistant) -> Any:
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    return state


def _moved(url: str, old: str, new: str) -> str:
    """The YAML of `_config(url, old)` with only its ref moved to *new*."""
    return _config(url, old).replace(f"ref:  {old}", f"ref:  {new}")


@pytest.mark.parametrize("branch", [None, "v1.5.0", "v1.6.0"])
async def test_an_outage_keeps_the_downgrade_guard_only_for_the_confirmed_tag(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    branch: str | None,
) -> None:
    device = linked_device(hass, sw_version="2026.9.0")
    sensor = add_sensor(hass, device, "v2.0")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.4.0")
    )
    # The last confirmed tag in the YAML can differ from the Installed Tag.
    builder.files[CONFIGURATION] = _config(marsrelay.url, "v1.5.0")
    await tick(hass, freezer, 30.1)

    if branch:
        marsrelay.push(branch)
        builder.files[CONFIGURATION] = _config(marsrelay.url, branch) + "    refresh: always\n"
        if branch == "v1.5.0":
            # A confirmed branch supersedes an earlier tag of the same name.
            await tick(hass, freezer, 30.1)
    marsrelay.path.rename(marsrelay.path.with_name("offline"))
    assert await hass.config_entries.async_reload(entry.entry_id)

    if branch:
        await install(hass, builder, "install_clean_success")
        assert builder.writes == []
    else:
        with pytest.raises(HomeAssistantError) as error:
            await press_install(hass)
        assert error.value.translation_key == "install_refused_downgrade"


@pytest.mark.parametrize("was_branch", [False, True])
async def test_a_confirmed_tag_treats_a_numeric_reading_as_a_version_after_an_offline_reload(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    was_branch: bool,
) -> None:
    ref = "v20261221"
    if was_branch:
        marsrelay.push(ref)
    else:
        marsrelay.tag(ref)
    builder.files[CONFIGURATION] = _config(marsrelay.url, ref) + "    refresh: always\n"
    device = linked_device(hass, sw_version="2026.9.0")
    sensor = add_sensor(hass, device, "20261222")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, ref)
    )
    if was_branch:
        marsrelay.rename_branch("retired")
        marsrelay.tag(ref)
        await tick(hass, freezer, 30.1)

    marsrelay.path.rename(marsrelay.path.with_name("offline"))
    assert await hass.config_entries.async_reload(entry.entry_id)
    with pytest.raises(HomeAssistantError) as error:
        await press_install(hass)
    assert error.value.translation_key == "install_refused_downgrade"
    assert all(value in str(error.value) for value in ("marsrelay", "20261222", ref))
    assert builder.writes == []
    assert builder.mismatches == []
    assert builder.followed == []


@pytest.mark.usefixtures("on_github")
async def test_firmware_installs_the_release_already_in_yaml_when_the_sensor_is_behind(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    fake_github: FakeGitHub,
) -> None:
    marsrelay.tag("v1.2")
    marsrelay.push()
    marsrelay.tag("v1.4")
    fake_github.release("nilsauf/marsrelay", "v1.4")
    builder.files[CONFIGURATION] = _config(GITHUB_URL, "v1.4")
    device = linked_device(hass)
    sensor = add_sensor(hass, device, STATE_UNAVAILABLE)
    await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, GITHUB_URL, "v1.4")
    )
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.4)"

    for equivalent in ("1.4", "1.4.0", "v1.4.0"):
        hass.states.async_set(sensor.entity_id, equivalent, {"version": "v1.2"})
        await hass.async_block_till_done()
        state = _state(hass)
        assert state.state == STATE_OFF
        assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {equivalent})"
        assert state.attributes["latest_version"] == state.attributes["installed_version"]
        assert state.attributes.get("release_summary") is None

    hass.states.async_set(sensor.entity_id, "v1.2")
    await hass.async_block_till_done()
    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.2)"
    assert state.attributes["latest_version"] == "2026.10.1 (marsrelay v1.4)"
    assert state.attributes["release_summary"].startswith("marsrelay v1.2 → v1.4")

    await install(hass, builder, "install_clean_success")
    assert builder.writes == []
    assert builder.files[CONFIGURATION] == _config(GITHUB_URL, "v1.4")
    assert builder.finished


async def test_install_moves_the_tag_ref_to_the_version_shown_and_records_it(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    await set_up(hass, builder)
    assert _state(hass).state == STATE_ON

    await install(hass, builder, "install_clean_success")

    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0")
    state = _state(hass)
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"
    await tick(hass, freezer, 30.1)
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"


@pytest.mark.timeout(10)
async def test_firmware_follows_the_sensor_through_upload_and_reboot_without_retrying(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "v1.4.0")
    await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.4.0")
    )
    builder.transcript = queue_install("compile", "upload")
    uploaded = asyncio.Event()
    builder.waits = {"upload": uploaded}
    builder.jobs = {"compile": job_events(), "upload": job_events(status=None)}
    action = asyncio.create_task(press_install(hass))
    await asyncio.wait_for(builder.waiting.wait(), 2)
    try:
        hass.states.async_set(sensor.entity_id, "v1.3.0")
        # Let HA deliver the state change while the Install action is still pending.
        await asyncio.sleep(0)
        state = _state(hass)
        assert state.attributes["in_progress"] is True
        assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.3.0)"
    finally:
        builder.jobs["upload"] = job_events("INFO OTA successful")
        uploaded.set()
        await action

    state = _state(hass)
    assert state.attributes["in_progress"] is False
    assert state.state == STATE_ON
    assert state.attributes["release_summary"] == "marsrelay v1.3.0 → v1.5.0"

    hass.states.async_set(sensor.entity_id, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"

    hass.states.async_set(sensor.entity_id, "v1.3.0")
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_ON
    hass.states.async_set(sensor.entity_id, "1.5")
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay 1.5)"
    assert builder.mismatches == []
    assert builder.followed == ["compile", "upload"]
    assert builder.writes == [CONFIGURATION]
    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0")


async def test_a_yaml_edited_since_the_pre_install_read_fails_the_install_before_compiling(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "v1.4.0")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.4.0")
    )
    edited = _config(marsrelay.url, "v1.5.0") + "    refresh: always\n"

    def edit(path: str) -> None:
        builder.files[path] = edited

    builder.before_write = edit
    builder.transcript = install_transcript("install_clean_success", CONFIGURATION)
    builder.finished = False

    with pytest.raises(
        HomeAssistantError,
        match=rf"failed in stage \"update YAML\": {CONFIGURATION} changed since it was read",
    ):
        await press_install(hass)

    assert builder.mismatches == []
    # Nothing was compiled: the Install never got to `firmware/install`.
    assert not builder.finished
    assert builder.files[CONFIGURATION] == edited
    [notification] = notifications(hass)
    assert "update YAML" in notification["message"]
    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.4.0)"

    # A branch with the rejected rewrite's name cannot inherit the tag's sensor.
    marsrelay.push("v1.5.0")
    marsrelay.path.rename(marsrelay.path.with_name("offline"))
    hass.states.async_set(sensor.entity_id, "v2.0")
    builder.transcript = [server_info(esphome_version="2026.11.0")]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await install(hass, builder, "install_clean_success")
    assert builder.writes == []


async def test_a_failed_compile_keeps_the_rewritten_yaml_and_a_retry_does_not_rewrite_it(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
) -> None:
    await set_up(hass, builder)

    with pytest.raises(HomeAssistantError, match='failed in stage "compile"'):
        await install(hass, builder, "install_compile_failed")

    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0")
    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.4.0)"
    assert state.attributes["latest_version"] == "2026.10.1 (marsrelay v1.5.0)"

    await install(hass, builder, "install_clean_success")

    assert builder.writes == [CONFIGURATION]
    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0")
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"


@pytest.mark.usefixtures("on_github")
async def test_a_failed_install_keeps_offering_the_release_through_git_and_github_outages(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    fake_github: FakeGitHub,
    freezer: FrozenDateTimeFactory,
) -> None:
    marsrelay.push()
    marsrelay.tag("v1.6.0")
    fake_github.release("nilsauf/marsrelay", "v1.5.0")
    builder.files[CONFIGURATION] = _config(GITHUB_URL, "v1.4.0")
    await set_up(hass, builder)
    with pytest.raises(HomeAssistantError, match='failed in stage "compile"'):
        await install(hass, builder, "install_compile_failed")
    assert builder.files[CONFIGURATION] == _moved(GITHUB_URL, "v1.4.0", "v1.5.0")

    offline = marsrelay.path.rename(marsrelay.path.with_name("offline"))
    fake_github.failure = 503
    await tick(hass, freezer, 30.1)
    assert _state(hass).attributes["latest_version"] == "2026.10.1 (marsrelay v1.5.0)"

    offline.rename(marsrelay.path)
    await tick(hass, freezer, 30.1)
    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.4.0)"
    assert state.attributes["latest_version"] == "2026.10.1 (marsrelay v1.5.0)"

    await install(hass, builder, "install_clean_success")
    assert builder.writes == [CONFIGURATION]
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"


@pytest.mark.parametrize("stage", ["compile", "upload"])
async def test_sensor_loss_after_failure_reveals_the_previous_build_until_a_retry_succeeds(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    stage: str,
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "v1.3.0")
    add_sensor(hass, device, "21", name="temperature")  # The device stays online for the retry.
    await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.4.0")
    )
    await install(hass, builder, "install_clean_success")
    marsrelay.push()
    marsrelay.tag("v1.6.0")
    await tick(hass, freezer, 30.1)
    builder.transcript = queue_install("c1", "u1")
    builder.jobs = {
        "c1": job_events(status="failed" if stage == "compile" else "completed"),
        "u1": job_events(status="failed"),
    }

    with pytest.raises(HomeAssistantError, match=f'failed in stage "{stage}"'):
        await press_install(hass)

    assert builder.followed == (["c1"] if stage == "compile" else ["c1", "u1"])
    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.6.0")
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.3.0)"
    hass.states.async_set(sensor.entity_id, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    assert _state(hass).state == STATE_ON
    assert _state(hass).attributes["release_summary"] == "marsrelay v1.5.0 → v1.6.0"

    builder.transcript = queue_install("c2", "u2")
    builder.jobs = {"c2": job_events(), "u2": job_events()}
    await press_install(hass)

    assert builder.mismatches == []
    assert builder.followed[-2:] == ["c2", "u2"]
    assert builder.writes == [CONFIGURATION, CONFIGURATION]
    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.6.0")
    assert _state(hass).state == STATE_OFF
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.6.0)"


async def test_a_version_tagged_while_the_install_runs_is_not_what_gets_written(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    await set_up(hass, builder)

    def release(_path: str) -> None:
        marsrelay.push()
        marsrelay.tag("v1.6.0")

    builder.before_write = release
    await install(hass, builder, "install_clean_success")

    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0")
    assert _state(hass).attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"
    await tick(hass, freezer, 30.1)
    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["release_summary"] == "marsrelay v1.5.0 → v1.6.0"


async def test_one_install_moves_a_tag_ref_and_records_a_branch_source_too(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    tmp_path: Path,
    freezer: FrozenDateTimeFactory,
) -> None:
    sensors = GitRepo(tmp_path / "sensors")
    branch_source = f"  - source:\n      type: git\n      url: {sensors.url}\n    refresh: always\n"
    builder.files[CONFIGURATION] = _config(marsrelay.url, "v1.4.0") + branch_source
    await set_up(hass, builder)
    pushed = sensors.push()
    await tick(hass, freezer, 30.1)
    assert _state(hass).attributes["release_summary"].startswith("marsrelay v1.4.0 → v1.5.0; ")

    await install(hass, builder, "install_clean_success")

    assert builder.files[CONFIGURATION] == (
        _moved(marsrelay.url, "v1.4.0", "v1.5.0") + branch_source
    )
    state = _state(hass)
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == (
        f"2026.10.1 (marsrelay v1.5.0, sensors {pushed[:7]})"
    )
    await tick(hass, freezer, 30.1)
    assert _state(hass).state == STATE_OFF


@pytest.mark.timeout(10)
async def test_resumed_install_preserves_the_built_commit_and_tag_when_both_sensors_drop_out(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo, tmp_path: Path
) -> None:
    sensors = GitRepo(tmp_path / "sensors")
    branch = f"  - source:\n      type: git\n      url: {sensors.url}\n    refresh: always\n"
    builder.files[CONFIGURATION] += branch
    device = linked_device(hass)
    tag = add_sensor(hass, device, "v1.3.0", name="git_tag")
    commit = add_sensor(hass, device, "deadbee")
    selections = SensorSelections({}).options_for(
        {
            GitSource("", marsrelay.url, "v1.4.0"): tag.id,
            GitSource("", sensors.url, None): commit.id,
        }
    )
    entry = await set_up(
        hass, builder, device_id=device.id, options={CONF_INSTALLED_GIT_SENSORS: selections}
    )
    built = sensors.push()[:7]
    builder.transcript = queue_install("c1", "u1")
    builder.jobs = {"c1": job_events("INFO Compiling", status=None)}
    await hass.services.async_call("update", "install", {"entity_id": ENTITY_ID})
    await builder.running.wait()

    # Both remotes move on while HA is stopped and the Device Builder finishes the jobs.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    latest = sensors.push()[:7]
    marsrelay.push()
    marsrelay.tag("v1.6.0")
    builder.transcript = [server_info()]
    builder.jobs = {"c1": job_events("INFO Compiling"), "u1": job_events("INFO OTA successful")}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = _state(hass)
    assert state.attributes["in_progress"] is False
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.3.0, sensors deadbee)"

    hass.states.async_set(commit.entity_id, STATE_UNAVAILABLE)
    hass.states.async_set(tag.entity_id, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    expected = f"2026.10.1 (marsrelay v1.5.0, sensors {built})"
    assert _state(hass).attributes["installed_version"] == expected

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = _state(hass)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == expected
    assert state.attributes["latest_version"] == f"2026.10.1 (marsrelay v1.6.0, sensors {latest})"
    assert builder.mismatches == []
    assert builder.followed == ["c1", "c1", "u1"]
    assert builder.writes == [CONFIGURATION]
    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0") + branch


async def test_an_install_re_attached_after_a_restart_records_the_version_it_wrote(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await set_up(hass, builder)
    builder.transcript = queue_install("c1", "u1", configuration=CONFIGURATION)
    builder.jobs = {"c1": job_events("INFO Compiling", status=None)}
    await hass.services.async_call("update", "install", {"entity_id": ENTITY_ID})
    await builder.running.wait()

    # Home Assistant stops while the compile runs on; both jobs finish meanwhile.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    builder.transcript = [server_info(esphome_version="2026.10.1")]
    builder.jobs = {"c1": job_events("INFO Compiling"), "u1": job_events("INFO OTA successful")}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert builder.mismatches == []
    assert builder.followed[-2:] == ["c1", "u1"]
    assert builder.writes == [CONFIGURATION]
    assert builder.files[CONFIGURATION] == _moved(marsrelay.url, "v1.4.0", "v1.5.0")
    state = _state(hass)
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.5.0)"
    await tick(hass, freezer, 30.1)
    assert _state(hass).state == STATE_OFF
