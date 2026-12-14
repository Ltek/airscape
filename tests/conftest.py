"""Fixtures for the Airscape tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL

from custom_components.airscape.const import CONF_MINIMUM_SPEED, DOMAIN

from .fakefan import HOST, MAC, FakeFan


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let HA load custom_components/airscape."""
    return


@pytest.fixture(autouse=True)
def no_delays() -> Generator[None]:
    """The client's pauses between presses: none in tests."""
    with (
        patch("custom_components.airscape.api.STEP_DELAY", 0),
        patch("custom_components.airscape.api.DOOR_POLL_INTERVAL", 0),
    ):
        yield


@pytest.fixture
def fan() -> FakeFan:
    return FakeFan()


@pytest.fixture
def fan_http(aioclient_mock: AiohttpClientMocker, fan: FakeFan) -> FakeFan:
    """Answer http://HOST/fanspd.cgi from the fake fan."""

    async def handler(method: str, url: URL, data) -> AiohttpClientMockResponse:
        if fan.fail_next:
            fan.fail_next -= 1
            raise aiohttp.ClientConnectionError("dropped")
        if "dir" in url.query and url.query["dir"]:
            fan.command(int(url.query["dir"]))
        return AiohttpClientMockResponse(method, url, text=fan.status())

    aioclient_mock.get(f"http://{HOST}/fanspd.cgi", side_effect=handler)
    return fan


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="AirScape 3400 WHF",
        data={"host": HOST},
        options={CONF_MINIMUM_SPEED: 1},
        unique_id="60:cb:fb:00:60:0e",
    )


@pytest.fixture(autouse=True)
def us_units(hass) -> None:
    """The fan reports Fahrenheit; show it unchanged."""
    from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

    hass.config.units = US_CUSTOMARY_SYSTEM


@pytest.fixture
async def setup(hass, entry, fan_http) -> MockConfigEntry:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


MAC_LOWER = MAC.lower()
