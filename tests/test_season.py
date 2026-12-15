"""Tests for hibernate, seasons, hints and the watchdog."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.airscape.const import DOMAIN
from custom_components.airscape.season import in_season, next_change

from .fakefan import HOST, FakeFan

MAC = "60:cb:fb:00:60:0e"
FAN = "fan.airscape_3400_whf_fan"
RUN_MODE = "select.airscape_3400_whf_run_mode"
HIBERNATE = "switch.airscape_3400_whf_hibernate"
ONLINE = "binary_sensor.airscape_3400_whf_fan_online"
SEASONS = [{"start": "06-01", "end": "06-30"}, {"start": "08-15", "end": "09-20"}]


async def _setup(hass, **options) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": HOST}, unique_id=MAC,
                            options={"notify_targets": ["notify.phones"], **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _tick(hass, freezer, **delta) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _poll(hass, entry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def _hibernate(hass, on: bool = True) -> None:
    await hass.services.async_call("switch", "turn_on" if on else "turn_off", {"entity_id": HIBERNATE},
                                   blocking=True)
    await hass.async_block_till_done()


def test_season_dates() -> None:
    assert in_season(SEASONS, date(2027, 6, 15)) and in_season(SEASONS, date(2027, 9, 20))
    assert not in_season(SEASONS, date(2027, 7, 4)) and not in_season(SEASONS, date(2027, 9, 21))
    assert next_change(SEASONS, date(2027, 7, 1)) == ("start", date(2027, 8, 15))
    assert next_change(SEASONS, date(2027, 9, 1)) == ("end", date(2027, 9, 21))
    assert next_change(SEASONS, date(2027, 12, 1)) == ("start", date(2028, 6, 1))
    winter = [{"start": "11-15", "end": "02-15"}]  # across New Year
    assert in_season(winter, date(2028, 1, 10)) and not in_season(winter, date(2028, 3, 1))


# ----------------------------------------------------------------------------- hibernate
async def test_hibernate_locks_the_run_mode_and_stops_the_fan(hass, fan_http: FakeFan) -> None:
    hass.states.async_set("binary_sensor.w", "on")
    fan_http.fanspd = 3
    entry = await _setup(hass, windows_entities=["binary_sensor.w"])
    await hass.services.async_call("select", "select_option", {"entity_id": RUN_MODE, "option": "Constant"},
                                   blocking=True)
    await _hibernate(hass)
    assert hass.states.get(RUN_MODE).state == "Off"
    assert fan_http.fanspd == 0
    with pytest.raises(HomeAssistantError, match="hibernating"):
        await hass.services.async_call("select", "select_option", {"entity_id": RUN_MODE, "option": "Constant"},
                                       blocking=True)
    with pytest.raises(HomeAssistantError, match="hibernating"):
        await hass.services.async_call("fan", "turn_on", {"entity_id": FAN}, blocking=True)
    assert entry.runtime_data.update_interval == timedelta(seconds=60)
    await _hibernate(hass, False)
    assert entry.runtime_data.update_interval == timedelta(seconds=5)
    await hass.services.async_call("fan", "turn_on", {"entity_id": FAN}, blocking=True)
    assert fan_http.fanspd == 1


async def test_a_fan_started_at_the_wall_is_turned_off_at_once(hass, fan_http: FakeFan) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set("binary_sensor.w", "on")  # windows open: it's stopped anyway
    entry = await _setup(hass, windows_entities=["binary_sensor.w"])
    await _hibernate(hass)
    fan_http.fanspd = 2
    await _poll(hass, entry)
    assert fan_http.fanspd == 0
    assert hass.states.get(RUN_MODE).state == "Off"  # Manual Start didn't run
    assert notify[-1].data["message"] == "The fan started while hibernating, so it was turned off."


async def test_hibernate_can_let_the_fan_run(hass, fan_http: FakeFan) -> None:
    entry = await _setup(hass, hibernate_stop_fan=False)
    await _hibernate(hass)
    fan_http.fanspd = 2
    await _poll(hass, entry)
    assert fan_http.fanspd == 2
    assert hass.states.get(RUN_MODE).state == "Off"


async def test_hibernate_is_restored_after_a_restart(hass, fan_http: FakeFan) -> None:
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache

    mock_restore_cache(hass, [State(HIBERNATE, "on"), State(RUN_MODE, "Multi Speed")])
    entry = await _setup(hass)
    assert hass.states.get(HIBERNATE).state == "on"
    assert hass.states.get(RUN_MODE).state == "Off"
    assert entry.runtime_data.update_interval == timedelta(seconds=60)


async def test_no_cooling_alert_while_hibernating(hass, fan_http: FakeFan) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set("sensor.in", "70", {"unit_of_measurement": "°F"})
    hass.states.async_set("sensor.out", "75", {"unit_of_measurement": "°F"})
    await _setup(hass, indoor_sensors=["sensor.in"], outdoor_sensors=["sensor.out"], notify_cooling="once")
    await _hibernate(hass)
    hass.states.async_set("sensor.out", "40", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert not [c for c in notify if "cool outside" in str(c.data.get("title"))]


# ----------------------------------------------------------------------------- watchdog
async def test_watchdog_alerts_after_the_delay_and_clears(hass, fan_http: FakeFan, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    entry = await _setup(hass, watchdog_delay=5, notify_offline="once")
    fan_http.fail_next = 1000
    for _ in range(3):
        await _tick(hass, freezer, seconds=6)
    assert hass.states.get(ONLINE).state == "off"
    assert not [c for c in notify if c.data.get("title") == "Airscape is offline"]
    await _tick(hass, freezer, minutes=5, seconds=1)
    sent = [c for c in notify if c.data.get("title") == "Airscape is offline"]
    assert sent and sent[0].data["message"] == "The fan hasn't answered for 5 minutes."
    fan_http.fail_next = 0
    await _poll(hass, entry)
    assert hass.states.get(ONLINE).state == "on"
    assert notify[-1].data["message"] == "Airscape is back online."


async def test_watchdog_can_be_off_while_hibernating(hass, fan_http: FakeFan, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    await _setup(hass, watchdog_delay=1, hibernate_watchdog=False, hibernate_scan_interval=5)
    await _hibernate(hass)
    fan_http.fail_next = 1000
    for _ in range(4):
        await _tick(hass, freezer, seconds=6)
    await _tick(hass, freezer, minutes=2)
    assert not [c for c in notify if c.data.get("title") == "Airscape is offline"]


async def test_a_short_blip_sends_nothing(hass, fan_http: FakeFan, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    entry = await _setup(hass, watchdog_delay=5)
    fan_http.fail_next = 3
    for _ in range(3):
        await _tick(hass, freezer, seconds=6)
    await _poll(hass, entry)
    await _tick(hass, freezer, minutes=6)
    assert notify == []


# ----------------------------------------------------------------------------- seasons
async def _at(hass, freezer, when: str) -> None:
    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to(when)


async def test_season_start_reminds_and_wake_button(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    await _at(hass, freezer, "2027-06-01 08:59:50-07:00")
    entry = await _setup(hass, seasons=SEASONS)
    await _hibernate(hass)
    await _tick(hass, freezer, seconds=15)
    msg = notify[-1].data
    assert msg["message"] == "The fan season starts today. Wake Airscape up?"
    assert [a["action"] for a in msg["data"]["actions"]] == ["AIRSCAPE_WAKE_START", "AIRSCAPE_LATER_START"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AIRSCAPE_WAKE_START"})
    await hass.async_block_till_done()
    assert hass.states.get(HIBERNATE).state == "off"
    assert entry.runtime_data.engine.hibernating is False


async def test_remind_me_in_a_week(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    await _at(hass, freezer, "2027-06-01 08:59:50-07:00")
    await _setup(hass, seasons=SEASONS)
    await _hibernate(hass)
    await _tick(hass, freezer, seconds=15)
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AIRSCAPE_LATER_START"})
    await hass.async_block_till_done()
    count = len([c for c in notify if c.data["message"] != "clear_notification"])
    await _tick(hass, freezer, days=6)
    assert len([c for c in notify if c.data["message"] != "clear_notification"]) == count
    await _tick(hass, freezer, days=1)
    assert notify[-1].data["message"] == "The fan season starts today. Wake Airscape up?"


async def test_season_end_hibernates_on_its_own(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    await _at(hass, freezer, "2027-09-21 08:59:50-07:00")
    await _setup(hass, seasons=SEASONS)
    await _tick(hass, freezer, seconds=15)
    assert hass.states.get(HIBERNATE).state == "on"
    assert notify[-1].data["message"] == "The fan season ended: Airscape is hibernating."


async def test_weather_hint(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set("sensor.in", "76", {"unit_of_measurement": "°F"})
    hass.states.async_set("sensor.out", "80", {"unit_of_measurement": "°F"})
    await _at(hass, freezer, "2027-05-20 18:00:00-07:00")
    await _setup(hass, indoor_sensors=["sensor.in"], outdoor_sensors=["sensor.out"], hint_days=3, hint_of=5)
    await _hibernate(hass)
    for _day in range(3):  # three evenings: warm house, cooler outside
        hass.states.async_set("sensor.out", "65", {"unit_of_measurement": "°F"})
        await hass.async_block_till_done()
        hass.states.async_set("sensor.out", "80", {"unit_of_measurement": "°F"})
        await hass.async_block_till_done()
        await _tick(hass, freezer, days=1)
    await _at(hass, freezer, "2027-05-23 08:59:55-07:00")
    await _tick(hass, freezer, seconds=10)
    assert notify[-1].data["message"] == "Cool evenings and a warm house on 3 of the last 5 days. Wake Airscape up?"


async def test_idle_hint(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    await _at(hass, freezer, "2027-07-01 09:30:00-07:00")
    await _setup(hass, idle_days=21)
    await _tick(hass, freezer, days=21)
    await _at(hass, freezer, "2027-07-22 08:59:55-07:00")
    await _tick(hass, freezer, seconds=10)
    msg = notify[-1].data
    assert msg["message"] == "The fan hasn't run for 21 days. Hibernate Airscape?"
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AIRSCAPE_HIBERNATE_IDLE"})
    await hass.async_block_till_done()
    assert hass.states.get(HIBERNATE).state == "on"
