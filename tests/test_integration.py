"""Tests for Cherubini Cloud with a mocked cloud."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cherubini_cloud.api import CherubiniAuthError, MotorStatus
from custom_components.cherubini_cloud.const import DOMAIN

UID = "CHD-A1B2-C3D4-E5F6"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def _status(level: int) -> dict[str, MotorStatus]:
    return {UID: MotorStatus(uid=UID, level=level, target=level, updated=1)}


@pytest.fixture
def cloud():
    with patch("custom_components.cherubini_cloud.config_flow.CherubiniCloud") as flow_cls, patch(
        "custom_components.cherubini_cloud.CherubiniCloud"
    ) as init_cls:
        api = AsyncMock()
        api.home_id = "CHV-test"
        api.get_status.return_value = _status(99)
        flow_cls.return_value = api
        init_cls.return_value = api
        yield api


async def test_config_flow(hass: HomeAssistant, cloud) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "me", CONF_PASSWORD: "pw"}
    )
    assert result["step_id"] == "motors"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"motors": [UID], "kind": "awning", "pid": "1", "name": "Awning"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["devices"][0]["uid"] == UID
    await hass.async_block_till_done()
    state = hass.states.get("cover.awning")
    assert state is not None
    assert state.state == "closed"
    assert state.attributes["current_position"] == 0


async def test_bad_login(hass: HomeAssistant, cloud) -> None:
    cloud.login.side_effect = CherubiniAuthError("no")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "me", CONF_PASSWORD: "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}


async def _setup(hass, kind="awning"):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="CHV-test",
        data={CONF_USERNAME: "me", CONF_PASSWORD: "pw"},
        options={"devices": [{"uid": UID, "name": "Awning", "kind": kind, "pid": "1", "vid": "1"}]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_awning_commands(hass: HomeAssistant, cloud) -> None:
    entry = await _setup(hass)
    await hass.services.async_call("cover", "open_cover", {"entity_id": "cover.awning"}, blocking=True)
    cloud.set_level.assert_awaited_with(UID, "1", "1", 0)  # awning open = level 0
    assert hass.states.get("cover.awning").state == "opening"

    cloud.get_status.return_value = _status(0)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get("cover.awning")
    assert state.state == "open"
    assert state.attributes["current_position"] == 100

    await hass.services.async_call(
        "cover", "set_cover_position", {"entity_id": "cover.awning", "position": 15}, blocking=True
    )
    cloud.set_level.assert_awaited_with(UID, "1", "1", 84)
    assert hass.states.get("cover.awning").state == "closing"

    await hass.services.async_call("cover", "stop_cover", {"entity_id": "cover.awning"}, blocking=True)
    cloud.stop.assert_awaited_with(UID, "1", "1")
    assert hass.states.get("cover.awning").state == "open"
    entry.runtime_data.stop_fast_polling()


async def test_shutter_scale(hass: HomeAssistant, cloud) -> None:
    entry = await _setup(hass, kind="shutter")
    state = hass.states.get("cover.awning")
    assert state.attributes["current_position"] == 100  # level 99 = rolled up = open
    await hass.services.async_call("cover", "close_cover", {"entity_id": "cover.awning"}, blocking=True)
    cloud.set_level.assert_awaited_with(UID, "1", "1", 0)
    entry.runtime_data.stop_fast_polling()


async def test_api_parses_status() -> None:
    from custom_components.cherubini_cloud.api import CherubiniCloud

    api = CherubiniCloud(None, "u", "p")
    sample = [
        {"if_desc": {"if_desc": f"{UID}_0_1", "statusData": {"utime": 10, "param_id": 13, "curr_value": 90, "target_value": 90}}},
        {"ep_desc": {"ep_desc": "EPD_WIFI_402-x_0", "statusData": {}}},
        {"if_desc": {"if_desc": f"{UID}_0_2", "statusData": {"num": 35, "val": 3}}},
        {"if_desc": {"if_desc": f"{UID}_0_1", "statusData": {"utime": 5, "param_id": 13, "curr_value": 50}}},
        {"if_desc": {"if_desc": "GATEWAY_ACTION", "statusData": {}}},
    ]
    with patch.object(CherubiniCloud, "get_changes", AsyncMock(return_value=sample)):
        status = await api.get_status()
    assert list(status) == [UID]
    assert status[UID].level == 90
