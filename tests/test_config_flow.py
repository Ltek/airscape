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


async def _page(hass, entry, step: str, data: dict):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": step}
    )
    assert result["type"] is FlowResultType.FORM, result
    return await hass.config_entries.options.async_configure(result["flow_id"], data)


async def test_every_options_page_saves(hass, setup) -> None:
    hass.states.async_set("sensor.t1", "70", {"unit_of_measurement": "°F",
                                               "device_class": "temperature"})
    pages = {
        "temperatures": {"indoor_sensors": ["sensor.t1"], "indoor_rule": "highest",
                         "outdoor_rule": "average", "cooling_margin": 2},
        "program": {"program_entity": "input_select.house_mode", "program_state": "Sleep",
                    "program_delay": 30, "program_if_already": False,
                    "multi_steps": [{"speed": "low", "after": 0}, {"speed": "high", "after": 20}],
                    "constant_only_if_off": True, "wake_time": "05:00:00",
                    "wake_constant": "low", "manual_start": "constant"},
        "safety": {"windows_entities": ["binary_sensor.w"], "windows_delay": 3,
                   "too_warm_margin": 0, "too_warm_delay": 5, "too_warm_run_mode_off": True,
                   "fan_stop_delay": 30, "fan_stop_run_mode_off": True, "guard_windows": True,
                   "guard_alarm_states": ["disarmed"]},
        "shades": {"open_shades": [{"entity": "cover.k", "position": 50}],
                   "open_when": "always", "close_shades": [{"entity": "cover.k", "position": 0},
                                    {"entity": "cover.d", "position": 20}],
                   "close_when": "ask",
                   "ask_timeout": 5},
        "alarm": {"disarm_method": "house_modes", "disarm_mode": "Disarmed",
                  "bypass_run_mode": ["input_boolean.b"]},
        "notifications": {"notify_targets": ["notify.phones"], "notify_safety": True,
                          "notify_bypass": True, "notify_blocked": True},
        "actions": {"actions_fan_started": [{"action": "light.turn_on"}]},
    }
    for step, data in pages.items():
        result = await _page(hass, setup, step, data)
        assert result["type"] is FlowResultType.CREATE_ENTRY, (step, result)
        await hass.async_block_till_done()
    options = setup.options
    assert options["indoor_rule"] == "highest"
    assert options["multi_steps"][1] == {"speed": "high", "after": 20}
    assert options["open_shades"] == [{"entity": "cover.k", "position": 50}]
    assert options["notify_targets"] == ["notify.phones"]
    # A field left empty on a page is cleared.
    result = await _page(hass, setup, "alarm", {"disarm_method": "none"})
    assert setup.options["bypass_run_mode"] == []
    assert setup.options["disarm_mode"] == ""


async def test_every_page_has_a_label_for_every_field_and_serializes(hass, setup) -> None:
    """Each page's form can be sent to the frontend, and every field has a label."""
    import json

    import probatio
    from homeassistant.helpers import config_validation as cv

    strings = json.load(open("custom_components/airscape/strings.json"))["options"]["step"]
    menu = await hass.config_entries.options.async_init(setup.entry_id)
    for step in menu["menu_options"]:
        result = await hass.config_entries.options.async_configure(
            menu["flow_id"], {"next_step_id": step}
        )
        assert result["type"] is FlowResultType.FORM, step
        # What Home Assistant sends to the frontend for this form.
        fields = probatio.to_field_list(
            result["data_schema"], custom_serializer=cv.custom_serializer
        )
        labels = strings[step]["data"]
        assert [f["name"] for f in fields if f["name"] not in labels] == [], step
        menu = await hass.config_entries.options.async_init(setup.entry_id)


async def test_old_close_list_is_shown_with_positions(hass, fan_http) -> None:
    from custom_components.airscape.const import CONF_CLOSE_SHADES

    entry = MockConfigEntry(domain=DOMAIN, data={"host": HOST}, unique_id=MAC,
                            options={CONF_CLOSE_SHADES: ["cover.k"]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "shades"}
    )
    for key in result["data_schema"].schema:
        if str(key) == CONF_CLOSE_SHADES:
            assert key.description["suggested_value"] == [{"entity": "cover.k", "position": 0}]
