"""Tests for the engine: programs, safety stops, start checks, shades, alarm, bypass, actions."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.airscape.const import DOMAIN, EVENT

from .fakefan import HOST, FakeFan

MAC = "60:cb:fb:00:60:0e"
FAN = "fan.airscape_3400_whf_fan"
SPEED = "number.airscape_3400_whf_fan_speed"
RUN_MODE = "select.airscape_3400_whf_run_mode"
HOUSE = "input_select.house_mode"
WINDOW = "binary_sensor.window_1"
WINDOW2 = "binary_sensor.window_2"
INDOOR = "sensor.indoor_t"
OUTDOOR = "sensor.outdoor_t"


async def _setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": HOST},
        options={"minimum_speed": 1, "fan_stop_delay": 30, **options},
        unique_id=MAC,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _tick(hass, freezer: FrozenDateTimeFactory, **delta) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _poll(hass, entry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def _run_mode(hass, option: str) -> None:
    await hass.services.async_call(
        "select", "select_option", {"entity_id": RUN_MODE, "option": option}, blocking=True
    )
    await hass.async_block_till_done()


@pytest.fixture
def windows_open(hass) -> None:
    hass.states.async_set(WINDOW, "on")
    hass.states.async_set(WINDOW2, "off")


# ----------------------------------------------------------------------------- programs
async def test_sleep_multi_speed_ramp(hass, fan_http: FakeFan, freezer, windows_open) -> None:
    hass.states.async_set(HOUSE, "Home")
    await _setup(hass, program_entity=HOUSE, program_state="Sleep", program_delay=30,
                 windows_entities=[WINDOW, WINDOW2])
    await _run_mode(hass, "Multi Speed")
    hass.states.async_set(HOUSE, "Sleep")
    await hass.async_block_till_done()
    await _tick(hass, freezer, minutes=29)
    assert fan_http.fanspd == 0
    await _tick(hass, freezer, minutes=1, seconds=1)
    assert fan_http.fanspd == 2  # low
    assert hass.states.get("sensor.airscape_3400_whf_program").state.startswith("Sleep: medium")
    await _tick(hass, freezer, minutes=15)
    assert fan_http.fanspd == 5  # medium
    await _tick(hass, freezer, minutes=30)
    assert fan_http.fanspd == 8  # high
    assert hass.states.get("sensor.airscape_3400_whf_program").state == "Idle"


async def test_ramp_is_cancelled_by_a_run_mode_change(hass, fan_http, freezer, windows_open) -> None:
    hass.states.async_set(HOUSE, "Home")
    await _setup(hass, program_entity=HOUSE, program_state="Sleep", program_delay=0)
    await _run_mode(hass, "Multi Speed")
    hass.states.async_set(HOUSE, "Sleep")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 2
    await _run_mode(hass, "Constant")
    await _tick(hass, freezer, minutes=50)
    assert fan_http.fanspd == 2  # no medium / high after the change


async def test_ramp_does_not_restart_a_fan_that_was_turned_off(hass, fan_http, freezer,
                                                                windows_open) -> None:
    hass.states.async_set(HOUSE, "Home")
    entry = await _setup(hass, program_entity=HOUSE, program_state="Sleep", program_delay=0,
                         fan_stop_run_mode_off=False)
    await _run_mode(hass, "Multi Speed")
    hass.states.async_set(HOUSE, "Sleep")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 2
    fan_http.command(4)  # off at the wall
    await _poll(hass, entry)
    await _tick(hass, freezer, minutes=50)
    assert fan_http.fanspd == 0
    assert hass.states.get("sensor.airscape_3400_whf_last_stop").state == "Turned off at the fan"


async def test_constant_only_when_the_fan_is_off(hass, fan_http, windows_open) -> None:
    hass.states.async_set(HOUSE, "Home")
    fan_http.fanspd = 3
    await _setup(hass, program_entity=HOUSE, program_state="Sleep", program_delay=0)
    await _run_mode(hass, "Constant")
    hass.states.async_set(HOUSE, "Sleep")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 3  # left alone


async def test_startup_in_the_program_state_does_not_start_a_program(hass, fan_http,
                                                                      windows_open) -> None:
    hass.states.async_set(HOUSE, "Sleep")
    await _setup(hass, program_entity=HOUSE, program_state="Sleep", program_delay=0)
    await _run_mode(hass, "Multi Speed")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 0


async def test_wake_winds_down_a_running_fan_only(hass, fan_http, freezer, windows_open) -> None:
    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to("2026-07-01 04:59:00-07:00")
    fan_http.fanspd = 8
    entry = await _setup(hass, wake_time="05:00:00")
    await _run_mode(hass, "Multi Speed")
    await _tick(hass, freezer, minutes=1)
    assert fan_http.fanspd == 5  # medium
    await _tick(hass, freezer, minutes=30)
    assert fan_http.fanspd == 2  # low

    # A fan that is off is never started by Wake.
    fan_http.command(4)
    await _poll(hass, entry)
    await _run_mode(hass, "Multi Speed")
    await _tick(hass, freezer, hours=24)
    assert fan_http.fanspd == 0


# ----------------------------------------------------------------------------- safety
async def test_windows_closed_stops_the_fan_and_blocks_the_ramp(hass, fan_http, freezer,
                                                               windows_open) -> None:
    hass.states.async_set(HOUSE, "Home")
    notify = async_mock_service(hass, "notify", "phones")
    await _setup(hass, program_entity=HOUSE, program_state="Sleep", program_delay=0,
                 windows_entities=[WINDOW, WINDOW2], windows_delay=3,
                 notify_targets=["notify.phones"])
    await _run_mode(hass, "Multi Speed")
    hass.states.async_set(HOUSE, "Sleep")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 2
    hass.states.async_set(WINDOW, "off")
    await _tick(hass, freezer, seconds=2)
    assert fan_http.fanspd == 2
    await _tick(hass, freezer, seconds=2)
    assert fan_http.fanspd == 0
    assert hass.states.get("sensor.airscape_3400_whf_last_stop").state == "All windows closed"
    assert any("All windows closed" in c.data["message"] for c in notify)
    # After the fan-stop delay the run mode goes Off; the ramp never comes back.
    await _tick(hass, freezer, seconds=31)
    assert hass.states.get(RUN_MODE).state == "Off"
    await _tick(hass, freezer, minutes=60)
    assert fan_http.fanspd == 0


async def test_windows_stop_is_skipped_when_its_switch_is_off(hass, fan_http, freezer,
                                                               windows_open) -> None:
    fan_http.fanspd = 3
    await _setup(hass, windows_entities=[WINDOW], windows_delay=3)
    await hass.services.async_call(
        "switch", "turn_off",
        {"entity_id": "switch.airscape_3400_whf_window_stop"}, blocking=True,
    )
    hass.states.async_set(WINDOW, "off")
    await _tick(hass, freezer, seconds=5)
    assert fan_http.fanspd == 3


async def test_unavailable_windows_are_skipped(hass, fan_http, freezer) -> None:
    hass.states.async_set(WINDOW, "unavailable")
    hass.states.async_set(WINDOW2, "on")
    fan_http.fanspd = 3
    await _setup(hass, windows_entities=[WINDOW, WINDOW2], windows_delay=3)
    assert hass.states.get("binary_sensor.airscape_3400_whf_windows_open").state == "on"
    hass.states.async_set(WINDOW2, "off")
    await _tick(hass, freezer, seconds=5)
    assert fan_http.fanspd == 0  # the only known window closed


async def test_start_refused_when_every_window_is_closed(hass, fan_http) -> None:
    hass.states.async_set(WINDOW, "off")
    events = []
    hass.bus.async_listen(EVENT, events.append)
    await _setup(hass, windows_entities=[WINDOW])
    with pytest.raises(HomeAssistantError, match="All windows are closed"):
        await hass.services.async_call("fan", "turn_on", {"entity_id": FAN}, blocking=True)
    assert fan_http.fanspd == 0
    await hass.async_block_till_done()
    assert [e.data["type"] for e in events] == ["start_blocked"]


async def test_start_refused_by_the_alarm_state(hass, fan_http, windows_open) -> None:
    hass.states.async_set("alarm_control_panel.house", "armed_away")
    await _setup(hass, guard_alarm_entity="alarm_control_panel.house",
                 guard_alarm_states=["disarmed"])
    with pytest.raises(HomeAssistantError, match="Alarm is armed_away"):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": SPEED, "value": 3}, blocking=True
        )
    hass.states.async_set("alarm_control_panel.house", "disarmed")
    await hass.services.async_call(
        "number", "set_value", {"entity_id": SPEED, "value": 3}, blocking=True
    )
    assert fan_http.fanspd == 3


async def test_start_at_the_wall_with_windows_closed_is_stopped(hass, fan_http, freezer) -> None:
    hass.states.async_set(WINDOW, "off")
    entry = await _setup(hass, windows_entities=[WINDOW], windows_delay=3)
    await _tick(hass, freezer, seconds=4)
    fan_http.fanspd = 2  # someone starts it at the wall
    await _poll(hass, entry)
    assert fan_http.fanspd == 0


async def test_too_warm_stops_the_fan_and_sets_the_run_mode_off(hass, fan_http, freezer,
                                                                windows_open) -> None:
    hass.states.async_set(INDOOR, "70", {"unit_of_measurement": "°F"})
    hass.states.async_set(OUTDOOR, "65", {"unit_of_measurement": "°F"})
    fan_http.fanspd = 4
    await _setup(hass, indoor_sensors=[INDOOR], outdoor_sensors=[OUTDOOR],
                 too_warm_margin=0, too_warm_delay=5)
    await _run_mode(hass, "Constant")
    hass.states.async_set(OUTDOOR, "71", {"unit_of_measurement": "°F"})
    await _tick(hass, freezer, minutes=4)
    assert fan_http.fanspd == 4
    hass.states.async_set(OUTDOOR, "69", {"unit_of_measurement": "°F"})  # a blip, not held
    await _tick(hass, freezer, minutes=2)
    assert fan_http.fanspd == 4
    hass.states.async_set(OUTDOOR, "72", {"unit_of_measurement": "°F"})
    await _tick(hass, freezer, minutes=5, seconds=1)
    assert fan_http.fanspd == 0
    assert hass.states.get(RUN_MODE).state == "Off"
    assert hass.states.get("sensor.airscape_3400_whf_last_stop").state == (
        "Outdoor temp above indoor"
    )


# ----------------------------------------------------------------------------- temperatures
@pytest.mark.parametrize(
    ("rule", "expected"),
    [("average", 71.0), ("highest", 74.0), ("lowest", 68.0), ("median", 71.0), ("first", 74.0)],
)
async def test_temperature_rules(hass, fan_http, rule, expected) -> None:
    hass.states.async_set("sensor.a", "74", {"unit_of_measurement": "°F"})
    hass.states.async_set("sensor.b", "unavailable")
    hass.states.async_set("sensor.c", "20", {"unit_of_measurement": "°C"})  # 68 °F
    await _setup(hass, indoor_sensors=["sensor.b", "sensor.a", "sensor.c"], indoor_rule=rule)
    state = hass.states.get("sensor.airscape_3400_whf_indoor_temperature")
    assert float(state.state) == expected
    assert "sensor.b" not in state.attributes["sensors"]


async def test_cooling_available(hass, fan_http) -> None:
    events = []
    hass.bus.async_listen(EVENT, events.append)
    hass.states.async_set(INDOOR, "75", {"unit_of_measurement": "°F"})
    hass.states.async_set(OUTDOOR, "74", {"unit_of_measurement": "°F"})
    await _setup(hass, indoor_sensors=[INDOOR], outdoor_sensors=[OUTDOOR],
                 cooling_margin=2, cooling_max_outdoor=71)
    entity = "binary_sensor.airscape_3400_whf_cooling_available"
    assert hass.states.get(entity).state == "off"
    hass.states.async_set(OUTDOOR, "72", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert hass.states.get(entity).state == "off"  # cooler by 3 but above 71
    hass.states.async_set(OUTDOOR, "70", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert hass.states.get(entity).state == "on"
    assert [e.data["type"] for e in events] == ["cooling_available"]


# ----------------------------------------------------------------------------- run mode on / off
async def test_manual_start_sets_constant_and_runs_the_run_mode_on_steps(hass, fan_http,
                                                                         windows_open) -> None:
    covers = async_mock_service(hass, "cover", "set_cover_position")
    house = async_mock_service(hass, "house_modes", "set_house_mode")
    hass.states.async_set("input_select.house_mode_selector", "Sleep")
    entry = await _setup(
        hass,
        open_shades=[{"entity": "cover.kitchen", "position": 50},
                     {"entity": "cover.bath", "position": 100}],
        disarm_method="house_modes", disarm_mode="Disarmed",
        disarm_skip_entity="input_select.house_mode_selector",
    )
    fan_http.fanspd = 2  # started at the wall
    await _poll(hass, entry)
    assert hass.states.get(RUN_MODE).state == "Constant"
    assert sorted((c.data["entity_id"], c.data["position"]) for c in covers) == [
        ("cover.bath", 100), ("cover.kitchen", 50)
    ]
    assert house[0].data == {"mode": "Disarmed", "source": "automation"}


async def test_disarm_skipped_when_already_disarmed(hass, fan_http, windows_open) -> None:
    house = async_mock_service(hass, "house_modes", "set_house_mode")
    hass.states.async_set("input_select.house_mode_selector", "Disarmed")
    await _setup(hass, disarm_method="house_modes", disarm_mode="Disarmed",
                 disarm_skip_entity="input_select.house_mode_selector")
    await _run_mode(hass, "Multi Speed")
    assert house == []


async def test_alarm_panel_disarm_with_code(hass, fan_http, windows_open) -> None:
    disarm = async_mock_service(hass, "alarm_control_panel", "alarm_disarm")
    hass.states.async_set("alarm_control_panel.house", "armed_home")
    await _setup(hass, disarm_method="alarm_panel", alarm_panel="alarm_control_panel.house",
                 alarm_code="1234")
    await _run_mode(hass, "No Fan")
    assert disarm[0].data == {"entity_id": "alarm_control_panel.house", "code": "1234"}


async def test_open_shades_only_after_sunset(hass, fan_http, windows_open) -> None:
    covers = async_mock_service(hass, "cover", "set_cover_position")
    hass.states.async_set("sun.sun", "above_horizon")
    await _setup(hass, open_shades=[{"entity": "cover.kitchen", "position": 50}],
                 open_when="after_sunset")
    await _run_mode(hass, "Multi Speed")
    assert covers == []
    await _run_mode(hass, "Off")
    hass.states.async_set("sun.sun", "below_horizon")
    await _run_mode(hass, "Multi Speed")
    assert len(covers) == 1


async def test_shade_buttons(hass, fan_http) -> None:
    opened = async_mock_service(hass, "cover", "set_cover_position")
    closed = async_mock_service(hass, "cover", "close_cover")
    await _setup(hass, open_shades=[{"entity": "cover.kitchen", "position": 40}],
                 close_shades=[{"entity": "cover.kitchen", "position": 0},
                               {"entity": "cover.den", "position": 0},
                               {"entity": "cover.bath", "position": 25}],
                 open_when="never")
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.airscape_3400_whf_open_shades"}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.airscape_3400_whf_close_shades"}, blocking=True
    )
    assert opened[0].data == {"entity_id": "cover.kitchen", "position": 40}
    assert closed[0].data == {"entity_id": ["cover.kitchen", "cover.den"]}
    assert opened[1].data == {"entity_id": "cover.bath", "position": 25}


async def test_fan_stop_asks_to_close_the_shades(hass, fan_http, freezer, windows_open) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    closed = async_mock_service(hass, "cover", "close_cover")
    fan_http.fanspd = 3
    entry = await _setup(hass, close_shades=["cover.kitchen"], close_when="ask",
                         notify_targets=["notify.phones"])
    await _run_mode(hass, "Constant")
    fan_http.command(4)
    await _poll(hass, entry)
    await _tick(hass, freezer, seconds=31)
    assert hass.states.get(RUN_MODE).state == "Off"
    ask = [c for c in notify if c.data.get("data", {}).get("actions")]
    assert ask and ask[0].data["data"]["tag"] == "airscape_close_shades"
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AIRSCAPE_CLOSE_SHADES"})
    await hass.async_block_till_done()
    assert closed[0].data == {"entity_id": ["cover.kitchen"]}
    assert notify[-1].data["message"] == "clear_notification"


async def test_fan_stop_timer_reason(hass, fan_http, windows_open) -> None:
    fan_http.fanspd = 2
    fan_http.timeremaining = 1
    entry = await _setup(hass)
    fan_http.command(4)
    await _poll(hass, entry)
    assert hass.states.get("sensor.airscape_3400_whf_last_stop").state == "Timer ended"


# ----------------------------------------------------------------------------- bypass
async def test_bypass_is_kept_on_while_the_run_mode_is_on(hass, fan_http, windows_open) -> None:
    assert await async_setup_component(
        hass, "input_boolean", {"input_boolean": {"bypass_zones": None, "bypass_windows": None}}
    )
    await _setup(hass, bypass_run_mode=["input_boolean.bypass_zones"],
                 bypass_fan=["input_boolean.bypass_windows"])
    await _run_mode(hass, "No Fan")
    assert hass.states.get("input_boolean.bypass_zones").state == "on"
    assert hass.states.get("input_boolean.bypass_windows").state == "on"
    await hass.services.async_call(
        "input_boolean", "turn_off", {"entity_id": "input_boolean.bypass_zones"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("input_boolean.bypass_zones").state == "on"
    # Run mode Off: left alone.
    await _run_mode(hass, "Off")
    await hass.services.async_call(
        "input_boolean", "turn_off", {"entity_id": "input_boolean.bypass_zones"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("input_boolean.bypass_zones").state == "off"


async def test_bypass_fan_list_follows_the_fan(hass, fan_http, windows_open) -> None:
    assert await async_setup_component(
        hass, "input_boolean", {"input_boolean": {"bypass_windows": None}}
    )
    entry = await _setup(hass, bypass_fan=["input_boolean.bypass_windows"], manual_start="nothing")
    fan_http.fanspd = 2
    await _poll(hass, entry)
    assert hass.states.get(RUN_MODE).state == "Off"
    assert hass.states.get("input_boolean.bypass_windows").state == "on"


# ----------------------------------------------------------------------------- action lists
async def test_action_lists_and_events(hass, fan_http, windows_open) -> None:
    calls = async_mock_service(hass, "test", "automation")
    events = []
    hass.bus.async_listen(EVENT, events.append)
    await _setup(
        hass,
        actions_run_mode_on=[
            {"action": "test.automation", "data": {"mode": "{{ run_mode }}", "was": "{{ previous }}"}}
        ],
    )
    await _run_mode(hass, "Multi Speed")
    await hass.async_block_till_done()
    assert calls[0].data == {"mode": "Multi Speed", "was": "Off"}
    assert events[0].data["type"] == "run_mode_on"
    log = hass.states.get("sensor.airscape_3400_whf_activity").attributes["log"]
    assert any("run mode on actions" in line["text"] for line in log)


async def test_windows_stop_can_set_the_run_mode_off_at_once(hass, fan_http, freezer,
                                                            windows_open) -> None:
    fan_http.fanspd = 3
    await _setup(hass, windows_entities=[WINDOW], windows_delay=3, windows_run_mode_off=True,
                 fan_stop_run_mode_off=False)
    await _run_mode(hass, "Constant")
    hass.states.async_set(WINDOW, "off")
    await _tick(hass, freezer, seconds=4)
    assert fan_http.fanspd == 0
    assert hass.states.get(RUN_MODE).state == "Off"


async def test_manual_start_can_choose_multi_speed(hass, fan_http, windows_open) -> None:
    entry = await _setup(hass, manual_start="multi")
    fan_http.fanspd = 2
    await _poll(hass, entry)
    assert hass.states.get(RUN_MODE).state == "Multi Speed"


async def test_wake_can_start_a_fan_that_is_off(hass, fan_http, freezer, windows_open) -> None:
    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to("2026-07-01 04:59:00-07:00")
    await _setup(hass, wake_time="05:00:00", wake_only_if_running=False,
                 wake_constant="medium")
    await _run_mode(hass, "Constant")
    await _tick(hass, freezer, minutes=1)
    assert fan_http.fanspd == 5


async def test_notification_texts_come_from_the_options(hass, fan_http, freezer,
                                                        windows_open) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    fan_http.fanspd = 3
    await _setup(hass, windows_entities=[WINDOW], windows_delay=0,
                 notify_targets=["notify.phones"],
                 text_safety_title="WHF stopped", text_safety="{reason} ({run_mode})")
    hass.states.async_set(WINDOW, "off")
    await hass.async_block_till_done()
    assert notify[0].data == {"title": "WHF stopped", "message": "All windows closed (Off)"}


async def test_failed_polls_before_unavailable_is_an_option(hass, fan_http, freezer) -> None:
    await _setup(hass, failures_before_unavailable=1)
    fan_http.fail_next = 1
    await _tick(hass, freezer, seconds=10)
    assert hass.states.get(FAN).state == "unavailable"


@pytest.mark.parametrize(("event", "offset"), [("sunrise", -30), ("dawn", 0), ("sunrise", 15)])
async def test_wake_at_dawn_or_sunrise(hass, fan_http, freezer, windows_open, event, offset) -> None:
    from homeassistant.helpers.sun import get_astral_event_next
    from homeassistant.util import dt as dt_util

    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to("2026-07-01 00:30:00-07:00")
    fan_http.fanspd = 8
    entry = await _setup(hass, wake_when=event, wake_offset=offset)
    await _run_mode(hass, "Constant")
    when = get_astral_event_next(hass, event, dt_util.utcnow(), timedelta(minutes=offset))
    assert entry.runtime_data.engine.next_wake == when
    freezer.move_to(when - timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert fan_http.fanspd == 8
    await _tick(hass, freezer, seconds=10)
    assert fan_http.fanspd == 2  # the wake speed (low)
    # And it's set for the next day.
    assert entry.runtime_data.engine.next_wake > when + timedelta(hours=20)


# ----------------------------------------------------------------------------- alerts
async def test_repeating_safety_alert_until_the_fan_runs_again(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set(WINDOW, "on")
    fan_http.fanspd = 3
    entry = await _setup(hass, windows_entities=[WINDOW], windows_delay=0, notify_targets=["notify.phones"],
                         notify_safety="repeat", notify_safety_every=10, notify_safety_max=3,
                         notify_safety_cleared=True, fan_stop_run_mode_off=False)
    hass.states.async_set(WINDOW, "off")
    await hass.async_block_till_done()
    sent = [c for c in notify if c.data["message"] != "clear_notification"]
    assert len(sent) == 1 and sent[0].data["data"]["tag"] == "airscape_safety"
    assert sent[0].data["data"]["actions"][0]["action"] == "AIRSCAPE_ACK_SAFETY"
    await _tick(hass, freezer, minutes=10, seconds=1)
    await _tick(hass, freezer, minutes=10, seconds=1)
    await _tick(hass, freezer, minutes=10, seconds=1)
    sent = [c for c in notify if c.data["message"] != "clear_notification"]
    assert len(sent) == 3  # at most 3
    # A new stop, then the fan runs again: it clears, with the cleared message.
    hass.states.async_set(WINDOW, "on")
    await hass.async_block_till_done()
    fan_http.fanspd = 2
    await _poll(hass, entry)
    hass.states.async_set(WINDOW, "off")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 0
    assert "safety" in entry.runtime_data.engine._repeats
    hass.states.async_set(WINDOW, "on")
    await hass.async_block_till_done()
    fan_http.fanspd = 2
    await _poll(hass, entry)
    assert "safety" not in entry.runtime_data.engine._repeats
    assert {"message": "clear_notification", "data": {"tag": "airscape_safety"}} in [c.data for c in notify]
    assert notify[-1].data["message"] == "Airscape is running again."


async def test_acknowledge_stops_a_repeating_alert(hass, fan_http, freezer) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set(WINDOW, "off")
    entry = await _setup(hass, windows_entities=[WINDOW], notify_targets=["notify.phones"],
                         notify_blocked="repeat", notify_blocked_every=5, notify_blocked_max=10)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("fan", "turn_on", {"entity_id": FAN}, blocking=True)
    hass.bus.async_fire("mobile_app_notification_action", {"action": "AIRSCAPE_ACK_BLOCKED"})
    await hass.async_block_till_done()
    count = len(notify)
    await _tick(hass, freezer, minutes=20)
    assert len(notify) == count
    assert "blocked" not in entry.runtime_data.engine._repeats


async def test_refused_start_alert_clears_when_a_window_opens(hass, fan_http) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set(WINDOW, "off")
    entry = await _setup(hass, windows_entities=[WINDOW], notify_targets=["notify.phones"],
                         notify_blocked="repeat", notify_blocked_cleared=True)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("fan", "turn_on", {"entity_id": FAN}, blocking=True)
    hass.states.async_set(WINDOW, "on")
    await hass.async_block_till_done()
    assert "blocked" not in entry.runtime_data.engine._repeats
    assert notify[-1].data["message"] == "Airscape can start now."


async def test_cooling_alert_and_old_true_false_settings(hass, fan_http) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set(INDOOR, "75", {"unit_of_measurement": "°F"})
    hass.states.async_set(OUTDOOR, "76", {"unit_of_measurement": "°F"})
    entry = await _setup(hass, indoor_sensors=[INDOOR], outdoor_sensors=[OUTDOOR],
                         notify_targets=["notify.phones"], notify_cooling="once",
                         notify_safety=False, notify_bypass=True)
    engine = entry.runtime_data.engine
    assert engine.alert_mode("safety") == "off" and engine.alert_mode("bypass") == "once"
    assert engine.alert_mode("cooling") == "once"
    hass.states.async_set(OUTDOOR, "70", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert notify[-1].data == {"title": "Airscape - cool outside",
                               "message": "Outside 70.0°, inside 75.0°. Turn on the fan?"}


async def test_event_actions_can_run_a_script_or_an_automation(hass, fan_http, windows_open) -> None:
    scripts = async_mock_service(hass, "script", "turn_on")
    autos = async_mock_service(hass, "automation", "trigger")
    entry = await _setup(hass, actions_run_mode_on_how="script", actions_run_mode_on_script="script.open_up",
                         actions_run_mode_off_how="automation",
                         actions_run_mode_off_automation="automation.closed_up",
                         actions_run_mode_off_skip_conditions=True,
                         actions_run_mode_on=[{"action": "test.never"}])
    await _run_mode(hass, "Multi Speed")
    await _run_mode(hass, "Off")
    await hass.async_block_till_done()
    assert scripts[0].data["entity_id"] == "script.open_up"
    assert scripts[0].data["variables"]["run_mode"] == "Multi Speed"
    assert autos[0].data["entity_id"] == "automation.closed_up"
    assert autos[0].data["skip_condition"] is True
    assert autos[0].data["variables"]["type"] == "run_mode_off"
    assert "run_mode_on" not in entry.runtime_data.engine._scripts  # the YAML isn't used


async def test_alert_targets_and_global_defaults(hass, fan_http, freezer, windows_open) -> None:
    phones = async_mock_service(hass, "notify", "phones")
    tablet = async_mock_service(hass, "notify", "tablet")
    entry = await _setup(hass, notify_targets=["notify.phones"], notify_default_every=3,
                         notify_default_max=2, notify_run_mode_on="repeat",
                         notify_run_mode_on_targets=["notify.tablet"], notify_run_mode_off="once")
    await _run_mode(hass, "Constant")
    assert len(tablet) == 1 and phones == []            # its own target
    await _tick(hass, freezer, minutes=3, seconds=1)
    await _tick(hass, freezer, minutes=3, seconds=1)
    assert len(tablet) == 2                              # the default max: 2
    await _run_mode(hass, "Off")
    assert phones[-1].data["title"] == "Airscape run mode Off"   # default targets
    assert entry.runtime_data.engine.alert_repeat("run_mode_on") == (180.0, 2)


async def test_until_acknowledged_keeps_going_and_clears_on_its_event(hass, fan_http, freezer,
                                                                    windows_open) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    entry = await _setup(hass, notify_targets=["notify.phones"], notify_default_stop="ack",
                         notify_run_mode_on="repeat", notify_run_mode_on_every=1)
    await _run_mode(hass, "No Fan")
    for _ in range(12):
        await _tick(hass, freezer, minutes=1, seconds=1)
    assert len([c for c in notify if c.data["message"] != "clear_notification"]) == 13
    await _run_mode(hass, "Off")                         # its condition ended
    assert "run_mode_on" not in entry.runtime_data.engine._repeats
    count = len(notify)
    await _tick(hass, freezer, minutes=5)
    assert len(notify) == count


async def test_fan_started_alert_clears_when_the_fan_stops(hass, fan_http, windows_open) -> None:
    async_mock_service(hass, "notify", "phones")
    entry = await _setup(hass, notify_targets=["notify.phones"], notify_fan_started="repeat",
                         notify_fan_started_stop="ack", manual_start="nothing")
    fan_http.fanspd = 2
    await _poll(hass, entry)
    assert "fan_started" in entry.runtime_data.engine._repeats
    fan_http.command(4)
    await _poll(hass, entry)
    assert "fan_started" not in entry.runtime_data.engine._repeats


async def test_close_question_uses_its_own_targets(hass, fan_http, freezer, windows_open) -> None:
    phones = async_mock_service(hass, "notify", "phones")
    tablet = async_mock_service(hass, "notify", "tablet")
    fan_http.fanspd = 3
    entry = await _setup(hass, close_shades=[{"entity": "cover.k", "position": 0}], close_when="ask",
                         notify_targets=["notify.phones"], notify_ask_targets=["notify.tablet"])
    fan_http.command(4)
    await _poll(hass, entry)
    await _tick(hass, freezer, seconds=31)
    assert tablet and tablet[0].data["data"]["tag"] == "airscape_close_shades"
    assert phones == []


async def test_temperature_stop_has_its_own_alert_and_falls_back(hass, fan_http, freezer, windows_open) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set(INDOOR, "70", {"unit_of_measurement": "°F"})
    hass.states.async_set(OUTDOOR, "65", {"unit_of_measurement": "°F"})
    fan_http.fanspd = 4
    # Older settings: only the safety alert is set (texts too); the temperature stop uses them.
    entry = await _setup(hass, indoor_sensors=[INDOOR], outdoor_sensors=[OUTDOOR], too_warm_delay=0,
                         notify_targets=["notify.phones"], notify_safety=True, text_safety_title="WHF off")
    engine = entry.runtime_data.engine
    assert engine.alert_mode("too_warm") == "once"
    hass.states.async_set(OUTDOOR, "72", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert notify[-1].data["title"] == "WHF off"


async def test_temperature_stop_alert_set_on_its_own(hass, fan_http, windows_open) -> None:
    notify = async_mock_service(hass, "notify", "phones")
    hass.states.async_set(INDOOR, "70", {"unit_of_measurement": "°F"})
    hass.states.async_set(OUTDOOR, "65", {"unit_of_measurement": "°F"})
    fan_http.fanspd = 4
    await _setup(hass, indoor_sensors=[INDOOR], outdoor_sensors=[OUTDOOR], too_warm_delay=0,
                 notify_targets=["notify.phones"], notify_safety="once", notify_too_warm="off")
    hass.states.async_set(OUTDOOR, "72", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert fan_http.fanspd == 0 and notify == []
