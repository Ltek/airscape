"""Tests for the fan client (no Home Assistant entities)."""

from __future__ import annotations

import pytest

from custom_components.airscape.api import (
    AirscapeClient,
    AirscapeConnectionError,
    AirscapeError,
    AirscapeResponseError,
    parse_status,
)

from .fakefan import HOST, FakeFan


def test_parse_status_reads_every_field(fan: FakeFan) -> None:
    fan.fanspd = 3
    data = parse_status(fan.status())
    assert data["fanspd"] == 3
    assert data["model"] == "3400 WHF"
    assert data["macaddr"] == "60:CB:FB:00:60:0E"
    assert data["attic"] == 95
    assert data["inside"] == 72
    assert data["oa"] is None  # -99 = no probe fitted
    assert data["interlock1"] == 0
    assert data["setpoint"] == 0
    assert data["dip_switches"] == "11100"


def test_parse_status_tolerates_missing_optional_tags(fan: FakeFan) -> None:
    text = fan.status().replace("<attic_temp>95</attic_temp>\n", "")
    assert parse_status(text)["attic"] is None


def test_parse_status_rejects_a_reply_without_the_basics() -> None:
    with pytest.raises(AirscapeResponseError):
        parse_status("<html>busy</html>")


async def _client(hass) -> AirscapeClient:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    client = AirscapeClient(session=async_get_clientsession(hass), host=HOST)
    await client.async_get_status()
    return client


async def test_set_speed_from_off_waits_for_the_doors(hass, fan_http: FakeFan) -> None:
    client = await _client(hass)
    data = await client.async_set_speed(5)
    assert data["fanspd"] == 5
    assert fan_http.fanspd == 5
    # One start press, then four presses up from speed 1.
    assert fan_http.commands == [1, 1, 1, 1, 1]


async def test_set_speed_down_and_off(hass, fan_http: FakeFan) -> None:
    fan_http.fanspd = 8
    client = await _client(hass)
    assert (await client.async_set_speed(6))["fanspd"] == 6
    assert fan_http.commands == [3, 3]
    assert (await client.async_set_speed(0))["fanspd"] == 0
    assert fan_http.commands[-1] == 4


async def test_set_speed_is_clamped_to_the_model(hass, fan_http: FakeFan) -> None:
    fan_http.fanspd = 9
    client = await _client(hass)
    assert (await client.async_set_speed(15))["fanspd"] == 10


async def test_set_speed_reports_a_stuck_fan(hass, fan_http: FakeFan) -> None:
    fan_http.fanspd = 2
    fan_http.stuck_at = 4
    client = await _client(hass)
    with pytest.raises(AirscapeError, match="stopped at speed 4"):
        await client.async_set_speed(8)


async def test_connection_error(hass, fan_http: FakeFan) -> None:
    client = await _client(hass)
    fan_http.fail_next = 1
    with pytest.raises(AirscapeConnectionError):
        await client.async_get_status()


async def test_add_hour(hass, fan_http: FakeFan) -> None:
    fan_http.fanspd = 2
    client = await _client(hass)
    assert (await client.async_add_hour())["timeremaining"] == 60
