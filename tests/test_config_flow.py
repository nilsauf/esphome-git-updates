"""Config flow: the ESPHome add-on or a manual URL, then one Tracked Config from its list."""

from __future__ import annotations

from collections.abc import Generator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.esphome_git_updates.const import DOMAIN
from custom_components.esphome_git_updates.sensor_flow import GIT_TRACKER_SETUP_URL
from fake_device_builder import Transcript, load_fixture, port_of, serve, server_info


@pytest.fixture(autouse=True)
def _no_setup() -> Generator[AsyncMock]:
    """These tests stop at the created entry; setting it up is tested elsewhere."""
    with patch(
        "custom_components.esphome_git_updates.async_setup_entry", return_value=True
    ) as setup:
        yield setup


async def _pick(
    hass: HomeAssistant, result: ConfigFlowResult, configuration: str, **device: str
) -> ConfigFlowResult:
    """Pick *configuration*, then the Linked Device (none unless *device* gives `device_id`)."""
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"configuration": configuration}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "device"
    return await hass.config_entries.flow.async_configure(result["flow_id"], dict(device))


async def _start_addon(hass: HomeAssistant, **user_input: str) -> ConfigFlowResult:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["addon", "manual"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "addon"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "addon"
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def test_the_esphome_add_on_is_found_through_the_supervisor(
    hass: HomeAssistant, supervisor: MagicMock
) -> None:
    async with serve(load_fixture("list")) as (url, fake):
        supervisor.addons_installed = {"5c53de3b_esphome": port_of(url)}
        result = await _start_addon(hass)

    assert fake.mismatches == []
    assert result["step_id"] == "configuration"
    result = await _pick(hass, result, "host-node.yaml")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"addon_slug": "5c53de3b_esphome", "configuration": "host-node.yaml"}


async def test_a_non_standard_add_on_slug_can_be_given(
    hass: HomeAssistant, supervisor: MagicMock
) -> None:
    async with serve(load_fixture("list")) as (url, _):
        supervisor.addons_installed = {"local_esphome": port_of(url)}
        result = await _start_addon(hass, addon_slug="local_esphome")

    assert result["step_id"] == "configuration"
    result = await _pick(hass, result, "host-node.yaml")
    assert result["data"] == {"addon_slug": "local_esphome", "configuration": "host-node.yaml"}


async def test_a_missing_add_on_is_reported(hass: HomeAssistant, supervisor: MagicMock) -> None:
    result = await _start_addon(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "addon"
    assert result["errors"] == {"base": "addon_not_found"}


async def test_a_missing_add_on_is_reported_even_if_core_esphome_knows_a_device_builder(
    hass: HomeAssistant, supervisor: MagicMock
) -> None:
    """Core esphome's hass.data is its internal state, not an API (HACS review)."""
    async with serve(load_fixture("list")) as (url, _):
        device_builder = SimpleNamespace(addon_slug="5c53de3b_esphome", url=url)
        hass.data["esphome_dashboard_manager"] = SimpleNamespace(async_get=lambda: device_builder)
        result = await _start_addon(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "addon"
    assert result["errors"] == {"base": "addon_not_found"}


async def _start(hass: HomeAssistant, url: str, **credentials: str) -> ConfigFlowResult:
    """Without a Supervisor the flow goes straight to the manual URL form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": url, **credentials}
    )


async def test_the_chosen_configuration_becomes_the_tracked_config(hass: HomeAssistant) -> None:
    async with serve(load_fixture("auth_login_list")) as (url, fake):
        result = await _start(hass, url, username="admin", password="secret")

    assert fake.mismatches == []
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "configuration"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"configuration": "host-node.yaml"}
    )
    assert result["step_id"] == "device"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "host-node"
    assert result["description"] == "standalone"
    assert result["data"] == {
        "url": url,
        "username": "admin",
        "password": "secret",
        "configuration": "host-node.yaml",
    }


async def test_a_refused_login_is_reported_and_the_form_is_shown_again(hass: HomeAssistant) -> None:
    async with serve(load_fixture("auth_login_rejected")) as (url, _):
        result = await _start(hass, url, username="admin", password="wrong")

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "invalid_auth"}


async def test_missing_credentials_for_a_protected_builder_are_reported(
    hass: HomeAssistant,
) -> None:
    async with serve([server_info(requires_auth=True)]) as (url, _):
        result = await _start(hass, url)

    assert result["errors"] == {"base": "invalid_auth"}


async def test_a_url_nothing_listens_on_is_reported(hass: HomeAssistant) -> None:
    async with serve([]) as (url, _):
        pass  # the server is gone once this block ends

    result = await _start(hass, url)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_an_unsupported_device_builder_is_reported(hass: HomeAssistant) -> None:
    async with serve([server_info("2.0.0")]) as (url, _):
        result = await _start(hass, url)

    assert result["errors"] == {"base": "unsupported_version"}


async def test_after_an_error_the_corrected_location_goes_on_to_the_configurations(
    hass: HomeAssistant,
) -> None:
    async with serve(load_fixture("auth_login_rejected")) as (url, _):
        result = await _start(hass, url, username="admin", password="wrong")
    assert result["errors"] == {"base": "invalid_auth"}

    async with serve(load_fixture("auth_login_list")) as (url, _):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"url": url, "username": "admin", "password": "secret"}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "configuration"
    result = await _pick(hass, result, "host-node.yaml")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["password"] == "secret"


def _empty_list() -> Transcript:
    """The `list` capture, with the Device Builder holding no configurations."""
    frames = load_fixture("list")
    listing = frames[-1]["frame"]["result"]
    return [
        *frames[:-1],
        {
            **frames[-1],
            "frame": {**frames[-1]["frame"], "result": {**listing, "configured": []}},
        },
    ]


async def test_a_device_builder_without_configurations_aborts_the_setup(
    hass: HomeAssistant,
) -> None:
    async with serve(_empty_list()) as (url, fake):
        result = await _start(hass, url)

    assert fake.mismatches == []
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_configurations"
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_the_picker_distinguishes_namesakes_and_omits_tracked_configurations(
    hass: HomeAssistant,
) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="host-node.yaml").add_to_hass(hass)
    frames = load_fixture("list")
    for configuration in frames[-1]["frame"]["result"]["configured"]:
        configuration["friendly_name"] = "Hall"
    async with serve(frames) as (url, _):
        result = await _start(hass, url)

    schema = result["data_schema"]
    assert schema is not None
    assert schema.schema["configuration"].config["options"] == [
        {"value": "broken-node.yaml", "label": "Hall (broken-node.yaml)"},
        {"value": "offline-node.yaml", "label": "Hall (offline-node.yaml)"},
    ]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"configuration": "offline-node.yaml"}
    )
    assert result["description_placeholders"] == {
        "name": "Hall (offline-node.yaml)",
        "tracker_setup_url": GIT_TRACKER_SETUP_URL,
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["title"] == "Hall"
    assert result["result"].unique_id == "offline-node.yaml"


async def test_all_configurations_already_tracked_ends_setup_before_the_picker(
    hass: HomeAssistant,
) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="host-node.yaml").add_to_hass(hass)
    async with serve(load_fixture("auth_login_list")) as (url, _):
        result = await _start(hass, url, username="admin", password="secret")

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "all_configurations_tracked"


async def test_a_configuration_tracked_while_the_picker_is_open_is_refused(
    hass: HomeAssistant,
) -> None:
    async with serve(load_fixture("list")) as (url, _):
        result = await _start(hass, url)
    MockConfigEntry(domain=DOMAIN, unique_id="host-node.yaml").add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"configuration": "host-node.yaml"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


def _device(
    hass: HomeAssistant, domain: str, name: str, mac: str = "aa:bb:cc:dd:ee:ff"
) -> dr.DeviceEntry:
    """A device of another integration's config entry."""
    entry = MockConfigEntry(domain=domain)
    entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, mac)},
        name=name,
    )


def _device_selector(result: ConfigFlowResult) -> tuple[dict[str, Any], str | None]:
    """The device step's selector config, and the device it pre-selects."""
    schema = result["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert key == "device_id"
    suggested = (key.description or {}).get("suggested_value")
    return schema.schema[key].config, suggested


async def _to_device_step(hass: HomeAssistant) -> ConfigFlowResult:
    async with serve(load_fixture("auth_login_list")) as (url, _):
        result = await _start(hass, url, username="admin", password="secret")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"configuration": "host-node.yaml"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "device"
    return result


async def test_the_device_picker_offers_esphome_and_mqtt_devices_and_pre_selects_the_yamls_name(
    hass: HomeAssistant,
) -> None:
    _device(hass, "esphome", "kitchen", mac="11:22:33:44:55:66")
    # Another integration's device of the same name is not the one.
    _device(hass, "zha", "host-node", mac="22:33:44:55:66:77")
    # The registry's name is the friendly one: `Host Node` for `name: host-node`.
    linked = _device(hass, "esphome", "Host Node")

    result = await _to_device_step(hass)

    config, suggested = _device_selector(result)
    assert config["filter"] == [{"integration": "esphome"}, {"integration": "mqtt"}]
    assert suggested == linked.id


async def test_without_a_matching_device_nothing_is_pre_selected(hass: HomeAssistant) -> None:
    _device(hass, "mqtt", "kitchen")

    result = await _to_device_step(hass)

    assert _device_selector(result)[1] is None


async def test_the_picked_device_becomes_the_linked_device(hass: HomeAssistant) -> None:
    linked = _device(hass, "mqtt", "host-node")
    result = await _to_device_step(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": linked.id}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["device_id"] == linked.id
    assert result["description"] == "linked"


async def test_a_device_of_another_integration_is_refused(hass: HomeAssistant) -> None:
    other = _device(hass, "zha", "host-node")
    result = await _to_device_step(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": other.id}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"device_id": "not_linkable_device"}


def _entity(
    hass: HomeAssistant, device: dr.DeviceEntry, name: str, domain: str = "sensor"
) -> er.RegistryEntry:
    entry = hass.config_entries.async_get_known_entry(device.config_entry_id)
    return er.async_get(hass).async_get_or_create(
        domain, entry.domain, name, config_entry=entry, device_id=device.id
    )


@pytest.mark.parametrize("domain", ["esphome", "mqtt"])
async def test_the_optional_pickers_offer_only_the_linked_devices_enabled_sensors(
    hass: HomeAssistant, domain: str
) -> None:
    device = _device(hass, domain, "host-node")
    sensor = _entity(hass, device, "reported")
    _entity(hass, device, "switch", "switch")
    disabled = _entity(hass, device, "disabled")
    er.async_get(hass).async_update_entity(
        disabled.entity_id, disabled_by=er.RegistryEntryDisabler.USER
    )
    other = _device(hass, domain, "other", mac="11:22:33:44:55:66")
    _entity(hass, other, "another")
    files = {
        "host-node.yaml": """
substitutions:
  branch: main
packages:
  shared: !include shared.yaml
  private:
    url: https://deploy:password@git.example/team/private.git
    ref: v1.2
""",
        "shared.yaml": """
external_components:
  - source: github://alice/blink@$branch
  - source: github://alice/blink@main
  - source: github://alice/library@abc1234
  - source: {type: git, url: !secret private_repo}
  - source: {type: git, url: https://git.example/team/driver.git}
""",
    }
    async with serve(load_fixture("list"), files) as (url, fake):
        result = await _pick(hass, await _start(hass, url), "host-node.yaml", device_id=device.id)

    assert fake.mismatches == []
    assert result["step_id"] == "sensors"
    assert result["description_placeholders"] == {
        "tracker_url": "https://github.com/nilsauf/esphome_git_tracker",
        "tracker_setup_url": GIT_TRACKER_SETUP_URL,
    }
    schema = result["data_schema"]
    assert schema is not None
    labels = [str(key) for key in schema.schema]
    assert len(labels) == 3
    assert any("team/private" in label and "v1.2" in label for label in labels)
    assert any("alice/blink" in label and "main" in label for label in labels)
    assert any("team/driver" in label and "Unset Ref" in label for label in labels)
    assert "password" not in str(labels) and "deploy" not in str(labels)
    for key, picker in schema.schema.items():
        assert not (key.description or {}).get("suggested_value")
        assert picker.config["include_entities"] == [sensor.entity_id]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["device_id"] == device.id
    assert not result["options"]


async def test_setup_skips_malformed_git_urls_and_keeps_trackable_siblings(
    hass: HomeAssistant,
) -> None:
    device = _device(hass, "mqtt", "host-node")
    _entity(hass, device, "reported")
    result = await _to_sensor_step(
        hass,
        device,
        """
external_components:
  - source: {type: git}
  - source: {type: git, url: ~}
  - source: {type: git, url: {token: private}}
  - source: {type: git, url: '  '}
  - source: github://alice/blink@main
""",
    )

    assert result["step_id"] == "sensors"
    schema = result["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert "alice/blink" in str(key)


async def test_setup_skips_pickers_when_no_source_can_be_tracked(hass: HomeAssistant) -> None:
    device = _device(hass, "mqtt", "host-node")
    _entity(hass, device, "reported")
    files = {
        "host-node.yaml": """
packages:
  pinned: github://alice/blink@abc1234
  short: github://alice/library@ABCD123
  full:
    url: https://git.example/team/driver.git
    ref: ABCDEF0123456789ABCDEF0123456789ABCDEF01
"""
    }
    async with serve(load_fixture("list"), files) as (url, _):
        result = await _pick(hass, await _start(hass, url), "host-node.yaml", device_id=device.id)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["device_id"] == device.id


@pytest.mark.parametrize("retry", [True, False])
async def test_an_unreadable_configuration_can_be_retried_or_skipped(
    hass: HomeAssistant, retry: bool
) -> None:
    device = _device(hass, "esphome", "host-node")
    _entity(hass, device, "reported")
    files = {"host-node.yaml": "packages:\n  local: !include missing.yaml\n"}
    async with serve(load_fixture("list"), files) as (url, fake):
        result = await _pick(hass, await _start(hass, url), "host-node.yaml", device_id=device.id)
        assert result["type"] is FlowResultType.MENU
        assert result["menu_options"] == ["retry", "without_sensors"]
        if retry:
            fake.files["missing.yaml"] = "packages:\n  remote: github://alice/blink@main\n"
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {"next_step_id": "retry"}
            )
            assert result["step_id"] == "sensors"
        else:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {"next_step_id": "without_sensors"}
            )
            assert result["type"] is FlowResultType.CREATE_ENTRY
            assert result["data"]["device_id"] == device.id
            assert not result["options"]


async def _to_sensor_step(
    hass: HomeAssistant,
    device: dr.DeviceEntry,
    yaml: str = """
external_components:
  - source: github://alice/blink@main
  - source: github://alice/driver@v2.0
""",
) -> ConfigFlowResult:
    async with serve(load_fixture("list"), {"host-node.yaml": yaml}) as (url, _):
        return await _pick(hass, await _start(hass, url), "host-node.yaml", device_id=device.id)


async def test_setup_previews_and_saves_a_subset_by_registry_identity(hass: HomeAssistant) -> None:
    device = _device(hass, "mqtt", "host-node")
    sensor = _entity(hass, device, "reported")
    hass.states.async_set(sensor.entity_id, "abc1234")
    result = await _to_sensor_step(hass, device)
    schema = result["data_schema"]
    assert schema is not None
    blink = next(str(key) for key in schema.schema if "blink" in str(key))

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {blink: sensor.entity_id}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == {
        "save_sensors": "Save and finish setup",
        "sensors": "Change selections",
    }
    preview = str(result["description_placeholders"])
    assert "blink" in preview and "driver" not in preview
    assert sensor.entity_id in preview and "abc1234" in preview
    assert "7–40" in preview and "hexadecimal" in preview
    assert "Format matches" in preview

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "save_sensors"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert list(result["result"].options["installed_git_sensors"].values()) == [sensor.id]


async def test_the_preview_groups_each_sensor_with_its_source_and_format(
    hass: HomeAssistant,
) -> None:
    device = _device(hass, "esphome", "host-node")
    commit = _entity(hass, device, "commit")
    version = _entity(hass, device, "version")
    hass.states.async_set(commit.entity_id, "abc1234")
    hass.states.async_set(version.entity_id, "release `v1.4`")
    form = await _to_sensor_step(hass, device)
    schema = form["data_schema"]
    assert schema is not None
    blink, driver = map(str, schema.schema)
    preview = await hass.config_entries.flow.async_configure(
        form["flow_id"], {blink: commit.entity_id, driver: version.entity_id}
    )
    placeholders = preview["description_placeholders"]
    assert placeholders is not None
    first, second = placeholders["readings"].split("\n\n")
    assert blink in first and commit.entity_id in first and "abc1234" in first
    assert "Commit hash" in first and "Format matches" in first
    assert driver in second and version.entity_id in second and "`` release `v1.4` ``" in second
    assert "Commit or version" in second and "Unusable reading" in second


async def test_two_sources_cannot_share_the_same_sensor(hass: HomeAssistant) -> None:
    device = _device(hass, "esphome", "host-node")
    sensor = _entity(hass, device, "reported")
    result = await _to_sensor_step(hass, device)
    schema = result["data_schema"]
    assert schema is not None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {str(key): sensor.entity_id for key in schema.schema}
    )
    assert result["step_id"] == "sensors"
    assert result["errors"] == {"base": "duplicate_sensor"}


async def test_setup_refuses_ineligible_entities_and_rechecks_when_submitted(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    device = _device(hass, "mqtt", "host-node")
    other = _device(hass, "mqtt", "other", mac="11:22:33:44:55:66")
    elsewhere = _entity(hass, other, "remote")
    switch = _entity(hass, device, "switch", "switch")
    disabled = _entity(hass, device, "disabled")
    entity_registry.async_update_entity(
        disabled.entity_id, disabled_by=er.RegistryEntryDisabler.USER
    )
    available = _entity(hass, device, "available")
    moving = _entity(hass, device, "moving")
    result = await _to_sensor_step(hass, device)
    schema = result["data_schema"]
    assert schema is not None
    label = str(next(iter(schema.schema)))
    for ineligible in (elsewhere, disabled, switch):
        with pytest.raises(InvalidData):
            await hass.config_entries.flow.async_configure(
                result["flow_id"], {label: ineligible.entity_id}
            )

    entity_registry.async_update_entity(moving.entity_id, device_id=other.id)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {label: moving.entity_id}
    )
    assert result["step_id"] == "sensors"
    assert result["errors"] == {"base": "ineligible_sensor"}
    schema = result["data_schema"]
    assert schema is not None
    assert schema.schema[label].config["include_entities"] == [available.entity_id]


async def test_a_replacement_cannot_take_over_between_preview_and_save(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    device = _device(hass, "mqtt", "host-node")
    sensor = _entity(hass, device, "reported")
    result = await _to_sensor_step(hass, device)
    schema = result["data_schema"]
    assert schema is not None
    label = str(next(iter(schema.schema)))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {label: sensor.entity_id}
    )
    entity_registry.async_remove(sensor.entity_id)
    replacement = _entity(hass, device, "replacement")
    assert replacement.entity_id == sensor.entity_id and replacement.id != sensor.id

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "save_sensors"}
    )
    assert result["step_id"] == "sensors"
    assert result["errors"] == {"base": "ineligible_sensor"}


@pytest.mark.parametrize(
    ("source", "state", "expected", "warn"),
    [
        ("github://alice/blink@main", "unavailable", "7–40", True),
        ("github://alice/blink@main", None, "7–40", True),
        ("github://alice/blink@stable", "v1.0", "7–40", True),
        ("github://alice/blink@stable", " ABCD123 ", "7–40", False),
        ("github://alice/blink@v1.4", "v1.0-3-gabc1234", "Commit or version", True),
        ("github://alice/blink@v1.4", " V1.0 ", "Commit or version", False),
        ("github://alice/blink@v1.4", "abc1234", "Commit or version", False),
        ("github://alice/blink", "v1.0", "Commit or version", False),
        ("github://alice/blink", "abc1234", "Commit or version", False),
        ("github://alice/blink", "unknown", "Commit or version", True),
        ("{type: git, url: https://git.example/team/driver.git}", "v1.0", "7–40", True),
    ],
)
async def test_the_preview_warns_about_an_unusable_value_and_allows_saving(
    hass: HomeAssistant, source: str, state: str | None, expected: str, warn: bool
) -> None:
    device = _device(hass, "esphome", "host-node")
    sensor = _entity(hass, device, "reported")
    if state is not None:
        hass.states.async_set(sensor.entity_id, state)
    result = await _to_sensor_step(hass, device, f"external_components:\n  - source: {source}\n")
    schema = result["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {str(key): sensor.entity_id}
    )
    preview = str(result["description_placeholders"])
    assert expected in preview
    assert (state.strip() if state is not None else "No reading") in preview
    assert ("You can still save" in preview) == warn
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "save_sensors"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert list(result["result"].options["installed_git_sensors"].values()) == [sensor.id]


async def test_setup_can_change_a_selection_after_a_warning_in_german(
    hass: HomeAssistant,
) -> None:
    hass.config.language = "de"
    device = _device(hass, "mqtt", "host-node")
    sensor = _entity(hass, device, "reported")
    result = await _to_sensor_step(hass, device, "packages:\n  lib: github://alice/blink\n")
    schema = result["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert "Ref nicht gesetzt" in str(key)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {str(key): sensor.entity_id}
    )
    assert "Unbrauchbarer Sensorwert" in str(result["description_placeholders"])
    assert result["menu_options"] == {
        "save_sensors": "Speichern und abschließen",
        "sensors": "Auswahl ändern",
    }

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "sensors"}
    )
    schema = result["data_schema"]
    assert schema is not None
    (key,) = schema.schema
    assert key.description["suggested_value"] == sensor.entity_id
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not result["options"]


async def test_picker_preview_and_entry_keep_the_repository_credentials_private(
    hass: HomeAssistant,
) -> None:
    device = _device(hass, "esphome", "host-node")
    sensor = _entity(hass, device, "reported")
    result = await _to_sensor_step(
        hass,
        device,
        """
packages:
  private:
    url: https://deploy:password@git.example/team/private.git?token=secret
    ref: v1.2
  local:
    url: file:///home/user/local.git
    ref: main
""",
    )
    schema = result["data_schema"]
    assert schema is not None
    private, local = map(str, schema.schema)
    assert "team/private" in private and "local.git" in local
    preview = await hass.config_entries.flow.async_configure(
        result["flow_id"], {private: sensor.entity_id}
    )
    saved = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "save_sensors"}
    )
    visible = str([private, preview["description_placeholders"], saved["options"]])
    assert all(secret not in visible for secret in ("deploy", "password", "token=secret"))


async def _options_form(hass: HomeAssistant) -> tuple[MockConfigEntry, ConfigFlowResult]:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="host-node",
        unique_id="host-node.yaml",
        data={"url": "http://esphome.lan:6052", "configuration": "host-node.yaml"},
    )
    entry.add_to_hass(hass)
    return await _options_form_of(hass, entry)


async def test_the_options_default_to_no_clean_build_a_30_minute_git_poll_and_ota(
    hass: HomeAssistant,
) -> None:
    entry, result = await _options_form(hass)

    result = await hass.config_entries.options.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"clean_build": False, "git_poll_interval": 30, "upload_address": "OTA"}


async def test_the_options_can_be_changed_and_are_shown_again_as_set(
    hass: HomeAssistant,
) -> None:
    entry, result = await _options_form(hass)
    chosen = {
        "clean_build": True,
        "git_poll_interval": 5,
        "upload_address": "192.168.1.42",
        "github_token": "ghp_secret",
    }

    result = await hass.config_entries.options.async_configure(result["flow_id"], chosen)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == chosen

    _, result = await _options_form_of(hass, entry)
    schema = result["data_schema"]
    assert schema is not None
    assert {str(key): key.description["suggested_value"] for key in schema.schema} == chosen


async def test_a_blank_upload_address_is_saved_as_ota(hass: HomeAssistant) -> None:
    entry, result = await _options_form(hass)

    await hass.config_entries.options.async_configure(
        result["flow_id"], {"clean_build": False, "git_poll_interval": 30, "upload_address": "  "}
    )

    assert entry.options["upload_address"] == "OTA"


async def test_a_blank_github_token_is_not_saved(hass: HomeAssistant) -> None:
    entry, result = await _options_form(hass)

    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "clean_build": False,
            "git_poll_interval": 30,
            "upload_address": "OTA",
            "github_token": " ",
        },
    )

    assert "github_token" not in entry.options


async def test_a_cleared_github_token_is_removed(hass: HomeAssistant) -> None:
    entry, result = await _options_form(hass)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "clean_build": False,
            "git_poll_interval": 30,
            "upload_address": "OTA",
            "github_token": "t",
        },
    )
    _, result = await _options_form_of(hass, entry)

    # An emptied field is left out of the input.
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"clean_build": False, "git_poll_interval": 30, "upload_address": "OTA"}
    )

    assert "github_token" not in entry.options


async def _options_form_of(
    hass: HomeAssistant, entry: MockConfigEntry
) -> tuple[MockConfigEntry, ConfigFlowResult]:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "settings"
    return entry, result
