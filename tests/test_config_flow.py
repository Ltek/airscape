"""Tests for the config and options flows."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airscape.const import DOMAIN

from .fakefan import HOST, FakeFan

MAC = "60:cb:fb:00:60:0e"


async def test_user_flow(hass, fan_http: FakeFan) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "AirScape 3400 WHF"
    assert result["result"].unique_id == MAC


async def test_user_flow_cannot_connect(hass, fan_http: FakeFan) -> None:
    fan_http.fail_next = 1
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_same_fan_twice_is_refused(hass, fan_http: FakeFan) -> None:
    MockConfigEntry(domain=DOMAIN, data={"host": HOST}, unique_id=MAC).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_changes_the_address(hass, setup, fan_http: FakeFan) -> None:
    result = await setup.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


async def test_there_is_no_options_flow(hass, setup) -> None:
    """Configure opens the Airscape page; the old option pages are gone."""
    from custom_components.airscape.config_flow import AirscapeConfigFlow

    assert AirscapeConfigFlow.async_supports_options_flow(setup) is False

