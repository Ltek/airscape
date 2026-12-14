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


async def test_options_settings(hass, setup) -> None:
    result = await hass.config_entries.options.async_init(setup.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"minimum_speed": 2, "scan_interval": 30, "max_speed": 0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup.options["minimum_speed"] == 2
    assert setup.options["scan_interval"] == 30


async def test_import_copies_helper_values(hass, setup) -> None:
    hass.states.async_set("input_select.old_mode", "Multi Speed")
    hass.states.async_set("input_number.old_low", "3.0")
    hass.states.async_set("input_number.old_constant", "6.0")
    result = await hass.config_entries.options.async_init(setup.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "import"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "run_mode": "input_select.old_mode",
            "low_speed": "input_number.old_low",
            "constant_speed": "input_number.old_constant",
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get("select.airscape_3400_whf_run_mode").state == "Multi Speed"
    assert hass.states.get("number.airscape_3400_whf_low_speed").state == "3.0"
    assert hass.states.get("number.airscape_3400_whf_constant_speed").state == "6.0"
    # Untouched presets keep their defaults.
    assert hass.states.get("number.airscape_3400_whf_high_speed").state == "8.0"


async def test_import_refuses_a_state_that_is_not_a_run_mode(hass, setup) -> None:
    hass.states.async_set("input_select.other", "Party")
    result = await hass.config_entries.options.async_init(setup.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "import"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"run_mode": "input_select.other"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"run_mode": "not_a_run_mode"}
