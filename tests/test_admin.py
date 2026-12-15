"""Tests for the admin page's websocket commands."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .fakefan import FakeFan

RUN_MODE = "select.airscape_3400_whf_run_mode"
HOUSE = "input_select.house_mode"


async def _ws(hass_ws_client, hass, msg: dict) -> dict:
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(msg)
    return await client.receive_json()


async def test_state_has_everything_the_page_shows(hass, setup, hass_ws_client) -> None:
    res = await _ws(hass_ws_client, hass, {"type": "airscape/admin/state"})
    assert res["success"], res
    st = res["result"]
    assert st["entry_id"] == setup.entry_id
    assert st["fan"]["model"] == "3400 WHF"
    assert st["options"]["too_warm_delay"] == 5
    assert st["options"]["alarm_code"] == ""
    assert st["engine"]["run_mode"] == "Off"
    assert st["entities"]["run_mode"] == RUN_MODE
    assert "average" in st["choices"]["rules"]


async def test_save_applies_without_a_reload(hass, setup, hass_ws_client) -> None:
    coordinator = setup.runtime_data
    res = await _ws(hass_ws_client, hass, {
        "type": "airscape/admin/save", "entry_id": setup.entry_id,
        "options": {
            "too_warm_delay": "7",
            "open_shades": [{"entity": "cover.k", "position": 40}, {"entity": "", "position": 10}],
            "close_shades": [{"entity": "cover.k"}],
            "wake_time": "05:15",
            "actions_fan_started": "- action: light.turn_on\n  target:\n    entity_id: light.x\n",
            "text_safety": "",
            "alarm_code": "4321",
        },
    })
    assert res["result"] == {"saved": True, "errors": {}}, res
    await hass.async_block_till_done()
    assert setup.runtime_data is coordinator  # applied in place, not reloaded
    o = setup.options
    assert o["too_warm_delay"] == 7
    assert o["open_shades"] == [{"entity": "cover.k", "position": 40}]
    assert o["close_shades"] == [{"entity": "cover.k", "position": 0}]
    assert o["wake_time"] == "05:15:00"
    assert o["actions_fan_started"][0]["action"] == "light.turn_on"
    assert o["text_safety"] == "Reason: {reason}"  # emptied: back to the default
    assert o["alarm_code"] == "4321"
    # The page never gets the code back, and sending the placeholder keeps it.
    st = (await _ws(hass_ws_client, hass, {"type": "airscape/admin/state"}))["result"]
    assert st["options"]["alarm_code"] == "__keep__"
    assert "4321" not in str(st)
    await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id,
                                     "options": {"alarm_code": "__keep__", "too_warm_delay": 8}})
    assert setup.options["alarm_code"] == "4321"


async def test_save_refuses_bad_values_and_saves_nothing(hass, setup, hass_ws_client) -> None:
    res = await _ws(hass_ws_client, hass, {
        "type": "airscape/admin/save", "entry_id": setup.entry_id,
        "options": {"too_warm_delay": 999, "windows_delay": 4, "indoor_sensors": ["light.x"],
                    "actions_safety_stop": "- action: [", "multi_steps": [{"speed": "fast", "after": 1}]},
    })
    errors = res["result"]["errors"]
    assert res["result"]["saved"] is False
    assert set(errors) == {"too_warm_delay", "indoor_sensors", "actions_safety_stop", "multi_steps"}
    assert setup.options.get("windows_delay") is None


async def test_connection_settings_reload_the_fan(hass, setup, hass_ws_client) -> None:
    coordinator = setup.runtime_data
    await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id,
                                     "options": {"scan_interval": 30}})
    await hass.async_block_till_done()
    assert setup.runtime_data is not coordinator
    assert setup.runtime_data.update_interval == timedelta(seconds=30)


async def test_a_running_program_survives_a_settings_change(hass, entry, fan_http: FakeFan,
                                                           freezer, hass_ws_client) -> None:
    hass.states.async_set(HOUSE, "Home")
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="airscape", data=entry.data, unique_id=entry.unique_id,
                            options={"program_entity": HOUSE, "program_state": "Sleep",
                                     "program_delay": 0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("select", "select_option",
                                   {"entity_id": RUN_MODE, "option": "Multi Speed"}, blocking=True)
    hass.states.async_set(HOUSE, "Sleep")
    await hass.async_block_till_done()
    assert fan_http.fanspd == 2
    await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": entry.entry_id,
                                     "options": {"too_warm_delay": 9}})
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=16))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert fan_http.fanspd == 5  # the ramp went on


async def test_commands(hass, setup, fan_http: FakeFan, hass_ws_client) -> None:
    hass.states.async_set("binary_sensor.w", "on")
    async def cmd(**kw):
        return await _ws(hass_ws_client, hass, {"type": "airscape/admin/command",
                                                "entry_id": setup.entry_id, **kw})
    assert (await cmd(command="run_mode", value="Constant"))["success"]
    assert hass.states.get(RUN_MODE).state == "Constant"
    assert (await cmd(command="speed", value=3))["success"]
    assert fan_http.fanspd == 3
    assert (await cmd(command="preset", key="low_speed", value=4))["success"]
    assert hass.states.get("number.airscape_3400_whf_low_speed").state == "4.0"
    assert (await cmd(command="safety", key="safety_too_warm", value=False))["success"]
    assert hass.states.get("switch.airscape_3400_whf_temperature_stop").state == "off"
    assert (await cmd(command="add_time"))["success"]
    assert fan_http.timeremaining == 60
    assert (await cmd(command="speed", value=0))["success"]
    res = await cmd(command="add_time")
    assert not res["success"] and "fan is off" in res["error"]["message"]


async def test_not_for_non_admins(hass: HomeAssistant, setup, hass_ws_client, hass_read_only_access_token) -> None:
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "airscape/admin/state"})
    res = await client.receive_json()
    assert not res["success"] and res["error"]["code"] == "unauthorized"


async def test_export_then_import_round_trip(hass, setup, hass_ws_client) -> None:
    await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id,
                                     "options": {"too_warm_delay": 9, "alarm_code": "1111",
                                                 "open_shades": [{"entity": "cover.k", "position": 30}]}})
    res = await _ws(hass_ws_client, hass, {"type": "airscape/admin/export", "entry_id": setup.entry_id})
    text = res["result"]["text"]
    assert "1111" not in text and "alarm_code" not in text
    assert "too_warm_delay: 9" in text
    # Change things, then import the file back: it lists the changes, then restores them.
    await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id,
                                     "options": {"too_warm_delay": 2, "open_shades": []}})
    msg = {"type": "airscape/admin/import_settings", "entry_id": setup.entry_id, "text": text}
    preview = (await _ws(hass_ws_client, hass, msg))["result"]
    assert preview["applied"] is False
    assert {c["key"] for c in preview["changes"]} == {"too_warm_delay", "open_shades"}
    assert setup.options["too_warm_delay"] == 2
    done = (await _ws(hass_ws_client, hass, {**msg, "apply": True}))["result"]
    await hass.async_block_till_done()
    assert done["applied"] is True
    assert setup.options["too_warm_delay"] == 9
    assert setup.options["open_shades"] == [{"entity": "cover.k", "position": 30}]
    assert setup.options["alarm_code"] == "1111"  # not in the file: kept


async def test_import_refuses_a_bad_file_whole(hass, setup, hass_ws_client) -> None:
    text = "options:\n  too_warm_delay: 7\n  windows_delay: 9999\n  old_thing: 1\npresets:\n  low_speed: 3\n"
    res = (await _ws(hass_ws_client, hass, {"type": "airscape/admin/import_settings",
                                            "entry_id": setup.entry_id, "text": text, "apply": True}))["result"]
    assert res["applied"] is False
    assert set(res["errors"]) == {"windows_delay"}
    assert res["skipped"] == ["old_thing"]
    assert setup.options.get("too_warm_delay") is None
    bad = (await _ws(hass_ws_client, hass, {"type": "airscape/admin/import_settings",
                                            "entry_id": setup.entry_id, "text": "- just\n- a list"}))["result"]
    assert bad["error"]


async def test_the_users_migration_file_imports(hass, setup, hass_ws_client) -> None:
    """The file made for the user's house (kept next to the repo) is valid and complete."""
    import pathlib

    import pytest

    path = pathlib.Path("/shared/user/code/__config/airscape-migration/airscape-settings.yaml")
    if not path.exists():
        pytest.skip("migration file not here")
    for entity in ("input_select.house_mode", "input_boolean.bypass_alarm_zones"):
        hass.states.async_set(entity, "off")
    res = (await _ws(hass_ws_client, hass, {"type": "airscape/admin/import_settings",
                                            "entry_id": setup.entry_id, "text": path.read_text(),
                                            "apply": True}))["result"]
    assert res["errors"] == {} and res["skipped"] == [], res
    assert res["applied"]
    await hass.async_block_till_done()
    o = setup.options
    assert o["program_entity"] == "input_select.house_mode"
    assert o["actions_run_mode_on"][-1]["action"] == "notify.parent_phones"
    assert len(o["close_shades"]) == 5
    assert hass.states.get("number.airscape_3400_whf_low_speed").state == "2.0"


async def test_notification_settings_validate(hass, setup, hass_ws_client) -> None:
    res = await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id, "options": {
        "notify_bypass": "repeat", "notify_bypass_targets": ["notify.x"], "notify_bypass_every": "",
        "notify_bypass_max": 4, "notify_bypass_stop": "ack", "notify_default_stop": "max",
        "notify_default_every": 15}})
    assert res["result"]["saved"], res
    o = setup.options
    assert o["notify_bypass_every"] is None and o["notify_bypass_max"] == 4
    bad = await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id,
                                           "options": {"notify_bypass_stop": "never", "notify_safety_max": 0}})
    assert set(bad["result"]["errors"]) == {"notify_bypass_stop", "notify_safety_max"}


async def test_state_lists_each_labels_windows(hass, setup, hass_ws_client) -> None:
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers import label_registry as lr

    label = lr.async_get(hass).async_create("Window Sensor")
    reg = er.async_get(hass)
    for n, domain in (("w1", "binary_sensor"), ("w2", "cover"), ("lamp", "light")):
        e = reg.async_get_or_create(domain, "test", n)
        reg.async_update_entity(e.entity_id, labels={label.label_id})
    st = (await _ws(hass_ws_client, hass, {"type": "airscape/admin/state"}))["result"]
    assert st["choices"]["label_windows"][label.label_id] == ["binary_sensor.test_w1", "cover.test_w2"]


async def test_season_settings_and_hibernate_command(hass, setup, hass_ws_client) -> None:
    res = await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id, "options": {
        "seasons": [{"start": "6-1", "end": "06-30"}, {"start": "08-15", "end": "09-20"}],
        "season_time": "08:30", "hint_from": "18:00", "watchdog_delay": 10}})
    assert res["result"]["saved"], res
    assert setup.options["seasons"][0] == {"start": "06-01", "end": "06-30"}
    assert setup.options["season_time"] == "08:30:00"
    bad = await _ws(hass_ws_client, hass, {"type": "airscape/admin/save", "entry_id": setup.entry_id,
                                           "options": {"seasons": [{"start": "13-01", "end": "06-30"}]}})
    assert "seasons" in bad["result"]["errors"]
    ok = await _ws(hass_ws_client, hass, {"type": "airscape/admin/command", "entry_id": setup.entry_id,
                                          "command": "hibernate", "value": True})
    assert ok["success"]
    st = (await _ws(hass_ws_client, hass, {"type": "airscape/admin/state"}))["result"]
    assert st["engine"]["hibernating"] is True
    assert st["engine"]["next_change"]["kind"] == "start"
