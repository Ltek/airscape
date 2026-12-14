"""Tests for the entities, keeping the original unique IDs, and the services."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from custom_components.airscape.const import DOMAIN

from .fakefan import FakeFan

MAC = "60:cb:fb:00:60:0e"

FAN = "fan.airscape_3400_whf_fan"
SPEED = "number.airscape_3400_whf_fan_speed"
RUN_MODE = "select.airscape_3400_whf_run_mode"
LOW = "number.airscape_3400_whf_low_speed"
CONSTANT = "number.airscape_3400_whf_constant_speed"
ATTIC = "sensor.airscape_3400_whf_attic_temperature"
TIMER = "sensor.airscape_3400_whf_timer"
ADD_TIME = "button.airscape_3400_whf_add_time"


async def test_unique_ids_match_the_original_integration(hass, setup) -> None:
    registry = er.async_get(hass)
    ids = {
        e.unique_id
        for e in er.async_entries_for_config_entry(registry, setup.entry_id)
    }
    # These existed before (the number one only in the user's registry); they must not change.
    for key in ("fan", "fanspd", "attic", "cfm", "power", "timeremaining", "inside", "oa",
                "doorinprocess", "add_time"):
        assert f"{MAC}_{key}" in ids
    for key in ("run_mode", "low_speed", "medium_speed", "high_speed", "constant_speed",
                "energy", "timer_ends"):
        assert f"{MAC}_{key}" in ids


async def test_existing_registry_entry_keeps_its_entity_id(hass, entry, fan_http) -> None:
    """The user's number entity was created long ago; it must attach to the new code."""
    registry = er.async_get(hass)
    entry.add_to_hass(hass)
    registry.async_get_or_create(
        "number", DOMAIN, f"{MAC}_fanspd", suggested_object_id="airscape_3400_whf_fan_speed",
        config_entry=entry,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SPEED) is not None
    assert hass.states.get(SPEED).state == "0"


async def test_entities_show_the_fan(hass, setup, fan_http: FakeFan) -> None:
    assert hass.states.get(FAN).state == "off"
    assert hass.states.get(ATTIC).state == "95"
    assert hass.states.get(RUN_MODE).state == "Off"
    assert hass.states.get(LOW).state == "2.0"


async def test_number_sets_the_speed(hass, setup, fan_http: FakeFan) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": SPEED, "value": 4}, blocking=True
    )
    assert fan_http.fanspd == 4
    assert hass.states.get(SPEED).state == "4"
    assert hass.states.get(FAN).state == "on"


async def test_fan_turn_on_uses_the_minimum_speed(hass, entry, fan_http: FakeFan) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data=entry.data, options={"minimum_speed": 3}, unique_id=MAC
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("fan", "turn_on", {"entity_id": FAN}, blocking=True)
    assert fan_http.fanspd == 3
    await hass.services.async_call(DOMAIN, "slow_down", {"entity_id": FAN}, blocking=True)
    assert fan_http.fanspd == 3  # not below the minimum
    await hass.services.async_call(DOMAIN, "speed_up", {"entity_id": FAN}, blocking=True)
    assert fan_http.fanspd == 4
    await hass.services.async_call("fan", "turn_off", {"entity_id": FAN}, blocking=True)
    assert fan_http.fanspd == 0


async def test_fan_percentage(hass, setup, fan_http: FakeFan) -> None:
    await hass.services.async_call(
        "fan", "set_percentage", {"entity_id": FAN, "percentage": 50}, blocking=True
    )
    assert fan_http.fanspd == 5
    assert hass.states.get(FAN).attributes["percentage"] == 50


async def test_add_time_needs_the_fan_running(hass, setup, fan_http: FakeFan) -> None:
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": ADD_TIME}, blocking=True
        )
    fan_http.fanspd = 2
    await setup.runtime_data.async_refresh()
    await hass.services.async_call("button", "press", {"entity_id": ADD_TIME}, blocking=True)
    assert hass.states.get(TIMER).state == "60"


async def test_run_mode_and_presets_are_settable_and_restored(hass, entry, fan_http) -> None:
    mock_restore_cache_with_extra_data(
        hass,
        [
            (State(RUN_MODE, "Multi Speed"), {}),
            (
                State(CONSTANT, "7"),
                {"native_value": 7.0, "native_min_value": 1, "native_max_value": 10,
                 "native_step": 1, "native_unit_of_measurement": None},
            )
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(RUN_MODE).state == "Multi Speed"
    assert hass.states.get(CONSTANT).state == "7.0"

    await hass.services.async_call(
        "select", "select_option", {"entity_id": RUN_MODE, "option": "Constant"}, blocking=True
    )
    assert hass.states.get(RUN_MODE).state == "Constant"
    await hass.services.async_call(
        "number", "set_value", {"entity_id": LOW, "value": 3}, blocking=True
    )
    assert hass.states.get(LOW).state == "3.0"


async def test_settings_stay_usable_while_the_fan_is_offline(hass, setup, fan_http) -> None:
    fan_http.fail_next = 100
    for _ in range(4):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
    assert hass.states.get(FAN).state == "unavailable"
    assert hass.states.get(RUN_MODE).state == "Off"
    assert hass.states.get(LOW).state == "2.0"


async def test_one_failed_poll_does_not_make_it_unavailable(hass, setup, fan_http) -> None:
    fan_http.fail_next = 1
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
    await hass.async_block_till_done()
    assert hass.states.get(FAN).state == "off"


async def test_old_entries_get_a_unique_id_and_lose_the_bad_connection(hass, fan_http) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.10"}, unique_id=None)
    entry.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, MAC)},
        connections={(DOMAIN, entry.entry_id)},
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.unique_id == MAC
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    assert devices[0].identifiers == {(DOMAIN, MAC)}
    assert devices[0].connections == set()


async def test_safety_switch_is_restored(hass, entry, fan_http) -> None:
    mock_restore_cache_with_extra_data(
        hass, [(State("switch.airscape_3400_whf_stop_when_too_warm", "off"), {})]
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("switch.airscape_3400_whf_stop_when_too_warm").state == "off"
    assert hass.states.get("switch.airscape_3400_whf_stop_when_windows_close").state == "on"


async def test_diagnostics_hide_the_alarm_code(hass, fan_http) -> None:
    from custom_components.airscape.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.10"},
                            options={"alarm_code": "1234"}, unique_id=MAC)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "1234" not in str(diag)
    assert diag["engine"]["run_mode"] == "Off"
