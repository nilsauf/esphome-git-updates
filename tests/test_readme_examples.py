"""Check the README's ESPHome and Home Assistant examples."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import yaml
from homeassistant.components.automation.config import async_validate_config_item
from homeassistant.components.update import UpdateEntityStateAttribute
from homeassistant.core import HomeAssistant

from custom_components.esphome_git_updates.git_sources import discover_git_sources
from custom_components.esphome_git_updates.sensor_flow import GIT_TRACKER_SETUP_URL

README = Path(__file__).resolve().parent.parent / "README.md"


async def test_git_tracker_setup_link_leads_to_a_trackable_example() -> None:
    heading = "Add commit sensors with ESPHome Git Tracker"
    assert GIT_TRACKER_SETUP_URL.endswith("#" + heading.lower().replace(" ", "-"))
    section = README.read_text().split(f"#### {heading}\n", 1)[1].split("\n## ", 1)[0]
    example = section.split("```yaml\n", 1)[1].split("```", 1)[0]
    config = yaml.safe_load(example)
    assert "git_tracker" in config
    assert config["external_components"][0]["components"] == ["git_tracker"]

    discovery = await discover_git_sources("device.yaml", AsyncMock(return_value=example))
    (source,) = discovery.sources
    assert source.key == "https://github.com/nilsauf/esphome_git_tracker.git@main"
    assert discovery.wrong_refresh_policy == ()


def _examples() -> list[dict[str, Any]]:
    """Every automation in a YAML block of the README's Examples section."""
    section = README.read_text().split("\n## Examples\n", 1)[1].split("\n## ", 1)[0]
    blocks = re.findall(r"```yaml\n(.*?)```", section, re.DOTALL)
    return [yaml.safe_load(block) for block in blocks]


async def test_each_example_is_a_valid_automation(hass: HomeAssistant) -> None:
    examples = _examples()
    assert len(examples) >= 2
    for example in examples:
        assert await async_validate_config_item(hass, example["alias"], example) is not None


def test_examples_read_only_attributes_an_update_entity_has() -> None:
    attributes = {attribute.value for attribute in UpdateEntityStateAttribute}
    text = "\n".join(yaml.safe_dump(example) for example in _examples())
    read = set(re.findall(r"state_attr\([^,]+,\s*'([a-z_]+)'\)", text))
    assert read, "the examples read no attribute"
    assert read <= attributes


def test_an_example_installs_with_the_update_install_action() -> None:
    text = "\n".join(yaml.safe_dump(example) for example in _examples())
    assert "action: update.install" in text
