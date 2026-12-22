"""Edit Installed Git Sensors for a running Tracked Config under Configure."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlowResult
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.esphome_git_updates.const import DOMAIN
from fake_device_builder import (
    FakeDeviceBuilder,
    job_events,
    load_fixture,
    queue_install,
    serve,
    server_info,
)
from git_repo import GitRepo
from tracked_config import (
    CONFIGURATION,
    ENTITY_ID,
    OTA,
    add_sensor,
    linked_device,
    sensor_options,
    set_up,
    tick,
)


@pytest.fixture
async def builder(marsrelay: GitRepo) -> AsyncIterator[FakeDeviceBuilder]:
    yaml = (
        f"{OTA}external_components:\n"
        f"  - source:\n      type: git\n      url: {marsrelay.url}\n"
        "    refresh: always\n"
    )
    async with serve([server_info(esphome_version="2026.10.1")], {CONFIGURATION: yaml}) as (
        _,
        fake,
    ):
        yield fake


async def _pickers(hass: HomeAssistant, entry: MockConfigEntry) -> ConfigFlowResult:
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["settings", "sensors"]
    result = await options.async_configure(menu["flow_id"], {"next_step_id": "sensors"})
    assert result["step_id"] == "sensors"
    return result


@pytest.mark.parametrize("change_repository", [False, True])
async def test_switching_repositories_or_version_named_branches_requires_a_fresh_choice(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    change_repository: bool,
) -> None:
    marsrelay.push("v1.2")
    builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace(
        "    refresh:", "      ref: v1.2\n    refresh:"
    )
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.2")
    )
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay deadbee)"

    if change_repository:
        other = GitRepo(marsrelay.path.parent / "other" / "marsrelay")
        latest = other.push("v1.2")
        builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace(
            marsrelay.url, other.url
        )
    else:
        latest = marsrelay.push("v1.3")
        builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace("v1.2", "v1.3")
    await tick(hass, freezer, 30.1)
    hass.states.async_set(sensor.entity_id, "abc1234")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None and state.state == STATE_OFF
    assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {latest[:7]})"

    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert "marsrelay" in str(key)
    assert not (key.description or {}).get("suggested_value")


@pytest.mark.parametrize("offline", [False, True])
async def test_configure_keeps_the_selection_as_a_tag_ref_advances(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
    offline: bool,
) -> None:
    marsrelay.tag("v1.2")
    marsrelay.tag("v1.3")
    builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace(
        "    refresh:", "      ref: v1.2\n    refresh:"
    )
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "v1.1")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.2")
    )
    if offline:
        moved = marsrelay.path.rename(marsrelay.path.with_name("offline"))
        assert await hass.config_entries.async_reload(entry.entry_id)
        moved.rename(marsrelay.path)
    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert key.description["suggested_value"] == sensor.entity_id
    options = hass.config_entries.options
    preview = await options.async_configure(form["flow_id"], {str(key): sensor.entity_id})
    await options.async_configure(preview["flow_id"], {"next_step_id": "save_sensors"})

    builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace("v1.2", "v1.3")
    await tick(hass, freezer, 30.1)
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay v1.1)"


async def test_removing_a_tag_ref_cannot_supply_a_commit_for_the_default_branch(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    marsrelay.tag("v1.4")
    builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace(
        "    refresh:", "      ref: v1.4\n    refresh:"
    )
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "v1.3")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url, "v1.4")
    )

    # This Unset Ref cannot gain a tag, even though the remote has one.
    builder.files[CONFIGURATION] = (
        f"{OTA}external_components:\n  - source: {{type: git, url: {marsrelay.url}}}\n"
        "    refresh: always\n"
    )
    await tick(hass, freezer, 30.1)
    hass.states.async_set(sensor.entity_id, "abc1234")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None and state.state == STATE_OFF
    latest = marsrelay.latest_commit()[:7]
    assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {latest})"

    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert not (key.description or {}).get("suggested_value")


async def test_adding_a_sensor_to_an_existing_entry_updates_firmware_without_a_poll(
    hass: HomeAssistant, builder: FakeDeviceBuilder
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(hass, builder, device_id=device.id, options={"clean_build": True})
    connections = builder.connections

    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert "marsrelay" in str(key) and "Unset Ref" in str(key)
    assert not (key.description or {}).get("suggested_value")
    options = hass.config_entries.options
    preview = await options.async_configure(form["flow_id"], {str(key): sensor.entity_id})
    readings = str(preview["description_placeholders"])
    assert "deadbee" in readings and "Commit hash" in readings

    result = await options.async_configure(preview["flow_id"], {"next_step_id": "save_sensors"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None and state.state == STATE_ON
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay deadbee)"
    assert entry.options["clean_build"] is True
    assert builder.connections == connections


async def test_switching_and_clearing_stop_using_the_old_sensor_and_restore_the_record(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    device = linked_device(hass, domain="mqtt")
    original = add_sensor(hass, device, "deadbee")
    replacement = add_sensor(hass, device, "c0ffee0", name="other_commit")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(original, marsrelay.url)
    )
    seed = marsrelay.latest_commit()[:7]
    marsrelay.push()

    options = hass.config_entries.options
    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert key.description["suggested_value"] == original.entity_id
    preview = await options.async_configure(form["flow_id"], {str(key): replacement.entity_id})
    await options.async_configure(preview["flow_id"], {"next_step_id": "save_sensors"})
    hass.states.async_set(original.entity_id, "1234567")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay c0ffee0)"

    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert key.description["suggested_value"] == replacement.entity_id
    result = await options.async_configure(form["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    hass.states.async_set(replacement.entity_id, "7654321")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None and state.state == STATE_OFF
    assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {seed})"


async def test_editing_install_options_keeps_the_selection_across_reload(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url)
    )
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    settings = await options.async_configure(menu["flow_id"], {"next_step_id": "settings"})
    result = await options.async_configure(settings["flow_id"], {"clean_build": True})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["clean_build"] is True

    assert await hass.config_entries.async_reload(entry.entry_id)
    hass.states.async_set(sensor.entity_id, "abc1234")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"


async def test_a_missing_sensor_can_be_cleared_even_if_no_other_sensor_is_eligible(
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
    entity_registry.async_remove(sensor.entity_id)
    await hass.async_block_till_done()

    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    assert menu["menu_options"] == ["settings", "clear_sensors"]
    confirmation = await options.async_configure(menu["flow_id"], {"next_step_id": "clear_sensors"})
    assert confirmation["type"] is FlowResultType.FORM
    result = await options.async_configure(confirmation["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not entry.options.get("installed_git_sensors")
    assert (await options.async_init(entry.entry_id))["step_id"] == "settings"


@pytest.mark.timeout(10)
async def test_switching_sensors_mid_install_keeps_the_running_jobs_and_records_their_build(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    device = linked_device(hass)
    original = add_sensor(hass, device, "deadbee")
    replacement = add_sensor(hass, device, "abc1234", name="other_commit")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(original, marsrelay.url)
    )
    target = marsrelay.push()[:7]
    builder.transcript = queue_install("compile", "upload")
    compiled = asyncio.Event()
    builder.waits = {"compile": compiled}
    builder.jobs = {
        "compile": job_events("Compiling", status=None),
        "upload": job_events("OTA successful"),
    }
    install = asyncio.create_task(
        hass.services.async_call("update", "install", {"entity_id": ENTITY_ID}, blocking=True)
    )
    await asyncio.wait_for(builder.waiting.wait(), 2)

    try:
        marsrelay.push()
        options = hass.config_entries.options
        form = await _pickers(hass, entry)
        schema = form["data_schema"]
        assert schema is not None
        (key,) = schema.schema
        preview = await options.async_configure(form["flow_id"], {str(key): replacement.entity_id})
        await options.async_configure(preview["flow_id"], {"next_step_id": "save_sensors"})
        state = hass.states.get(ENTITY_ID)
        assert state is not None and state.attributes["in_progress"] is True
        assert state.attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"
    finally:
        builder.jobs["compile"] = job_events("Compiling", "Linking")
        compiled.set()
        await install

    assert builder.mismatches == []
    assert builder.followed == ["compile", "upload"]
    form = await _pickers(hass, entry)
    await options.async_configure(form["flow_id"], {})
    state = hass.states.get(ENTITY_ID)
    assert state is not None and state.attributes["in_progress"] is False
    assert state.attributes["installed_version"] == f"2026.10.1 (marsrelay {target})"


async def test_reauthentication_keeps_the_chosen_sensor(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    freezer: FrozenDateTimeFactory,
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    await set_up(
        hass,
        builder,
        device_id=device.id,
        options=sensor_options(sensor, marsrelay.url),
        username="admin",
        password="old",
    )
    builder.transcript = load_fixture("auth_login_rejected")
    await tick(hass, freezer, 5.1)
    flow = hass.config_entries.flow
    (reauth,) = flow.async_progress_by_handler(DOMAIN)
    builder.transcript = load_fixture("auth_login_list")
    result = await flow.async_configure(reauth["flow_id"], {"username": "admin", "password": "new"})
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done(wait_background_tasks=True)

    hass.states.async_set(sensor.entity_id, "abc1234")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"


async def test_moving_the_device_builder_keeps_the_chosen_sensor(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(sensor, marsrelay.url)
    )
    flow = hass.config_entries.flow
    manual = await flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    async with serve(load_fixture("list"), builder.files) as (url, new):
        new.transcripts = [load_fixture("list"), [server_info(esphome_version="2026.10.1")]]
        result = await flow.async_configure(manual["flow_id"], {"url": url})
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done(wait_background_tasks=True)
        assert CONFIGURATION in new.reads

        hass.states.async_set(sensor.entity_id, "abc1234")
        await hass.async_block_till_done()
        state = hass.states.get(ENTITY_ID)
        assert state is not None
        assert state.attributes["installed_version"] == "2026.10.1 (marsrelay abc1234)"


@pytest.mark.parametrize(
    ("version_branch", "offline", "reading", "expected"),
    [
        (False, False, "deadbee", "Version Tag"),
        (True, False, "v1.2", "Commit hash"),
        (True, True, "v1.2", "Commit hash"),
    ],
)
async def test_preview_uses_what_the_remote_says_an_unset_ref_or_version_named_branch_follows(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    version_branch: bool,
    offline: bool,
    reading: str,
    expected: str,
) -> None:
    marsrelay.tag("v1.4")
    if version_branch:
        marsrelay.push("v1.2")
        builder.files[CONFIGURATION] = builder.files[CONFIGURATION].replace(
            "    refresh:", "      ref: v1.2\n    refresh:"
        )
    device = linked_device(hass)
    sensor = add_sensor(hass, device, reading)
    entry = await set_up(hass, builder, device_id=device.id)
    if offline:
        marsrelay.path.rename(marsrelay.path.with_name("offline"))
        assert await hass.config_entries.async_reload(entry.entry_id)
    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema

    options = hass.config_entries.options
    preview = await options.async_configure(form["flow_id"], {str(key): sensor.entity_id})
    readings = str(preview["description_placeholders"])
    assert expected in readings and "Unusable reading" in readings
    result = await options.async_configure(preview["flow_id"], {"next_step_id": "save_sensors"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_a_prefilled_picker_cannot_silently_adopt_a_replacement_with_the_same_name(
    hass: HomeAssistant,
    builder: FakeDeviceBuilder,
    marsrelay: GitRepo,
    entity_registry: er.EntityRegistry,
) -> None:
    device = linked_device(hass)
    original = add_sensor(hass, device, "deadbee")
    entry = await set_up(
        hass, builder, device_id=device.id, options=sensor_options(original, marsrelay.url)
    )
    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    prefilled = key.description["suggested_value"]

    entity_registry.async_remove(original.entity_id)
    hass.states.async_remove(original.entity_id)
    replacement = add_sensor(hass, device, "abc1234", name="replacement")
    assert replacement.entity_id == prefilled and replacement.id != original.id
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {str(key): prefilled}
    )
    assert result["step_id"] == "sensors"
    assert result["errors"] == {"base": "ineligible_sensor"}
    schema = result["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert not (key.description or {}).get("suggested_value")


async def test_configure_keeps_unreachable_sources_and_rejects_duplicate_and_foreign_sensors(
    hass: HomeAssistant, builder: FakeDeviceBuilder, marsrelay: GitRepo
) -> None:
    builder.files[CONFIGURATION] += (
        f"  - source:\n      type: git\n      url: {marsrelay.url}/missing\n    refresh: always\n"
    )
    device = linked_device(hass)
    sensor = add_sensor(hass, device, "deadbee")
    other = add_sensor(hass, linked_device(hass), "abc1234", name="other_commit")
    entry = await set_up(hass, builder, device_id=device.id)
    form = await _pickers(hass, entry)
    schema = form["data_schema"]
    assert schema is not None
    first, second = map(str, schema.schema)
    assert "missing" in second

    options = hass.config_entries.options
    result = await options.async_configure(
        form["flow_id"], {first: sensor.entity_id, second: sensor.entity_id}
    )
    assert result["errors"] == {"base": "duplicate_sensor"}
    with pytest.raises(InvalidData):
        await options.async_configure(
            form["flow_id"], {first: sensor.entity_id, second: other.entity_id}
        )
