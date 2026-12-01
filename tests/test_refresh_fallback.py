"""Drive the real coordinator and parsers with offline HA and HTTP stand-ins."""
import asyncio
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from importlib import import_module
from importlib.util import spec_from_file_location
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


class FakeUpdateFailed(Exception):
    pass


class FakeCoordinator:
    def __init__(self, hass, _logger, **kwargs):
        self.hass = hass


class FakeResponse:
    def __init__(self, status=200, body="", payload=None):
        self.status = status
        self.body = body
        self.payload = payload
        self.text_read = False

    async def json(self, **kwargs):
        return self.payload

    async def text(self):
        self.text_read = True
        return self.body


class FakeSession:
    def __init__(self, html_response, map_aqi=None):
        self.html_response = html_response
        self.map_aqi = map_aqi
        self.calls = []

    @asynccontextmanager
    async def post(self, url, **kwargs):
        self.calls.append(("POST", url))
        if self.map_aqi is not None and url.endswith("data/get_map_data"):
            row = {"place": {"place_id": "site"}, "latest": {"readings": [{"kind": "aqi", "value": self.map_aqi}]}}
            yield FakeResponse(payload={"success": True, "data": {"map": [row]}})
        elif url.endswith("data/get_history_data"):
            yield FakeResponse(payload={"success": True, "data": {"history": [{"data": [{"time": "2040-04-05 12:00", "value": None}]}]}})
        else:
            yield FakeResponse(status=502)

    @asynccontextmanager
    async def get(self, url, **kwargs):
        self.calls.append(("GET", url))
        if isinstance(self.html_response, Exception):
            raise self.html_response
        yield self.html_response


@pytest.fixture
def load_coordinator(monkeypatch):
    def bind(name, **attrs):
        mod = ModuleType(name)
        monkeypatch.setitem(sys.modules, name, mod)
        for key, value in attrs.items():
            setattr(mod, key, value)
        return mod

    bind("homeassistant", __path__=[], const=SimpleNamespace())
    bind("homeassistant.components", __path__=[])
    bind("homeassistant.components.sensor", SensorDeviceClass=object, SensorEntity=type("SensorEntity", (), {}),
         SensorStateClass=object)
    bind("homeassistant.config_entries", ConfigEntry=object)
    bind("homeassistant.core", HomeAssistant=object)
    bind("homeassistant.helpers", __path__=[])
    bind("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: hass.session)
    bind("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
    bind("homeassistant.helpers.update_coordinator", CoordinatorEntity=type("CoordinatorEntity", (), {}),
         DataUpdateCoordinator=FakeCoordinator, UpdateFailed=FakeUpdateFailed)
    package = "_aq_refresh_under_test"
    root = Path(__file__).resolve().parents[1] / "custom_components" / "air_quality_cn"
    bind(package, __path__=[str(root)])  # do not execute integration-level service registration
    sensor = import_module(f"{package}.sensor")

    def make(html_response, nearby=None, *, map_aqi=None, cached=False):
        session = FakeSession(html_response, map_aqi=map_aqi)
        hass = SimpleNamespace(data={}, session=session)
        entry = SimpleNamespace(entry_id="test-entry", data={"lat": 30.0, "lon": 100.0})
        coordinator = sensor.AirQualityCoordinator(hass, entry, "test/region/site", "site", "Test", "aqi_cn", 30)
        if cached:
            coordinator._nearby_cache = (sensor.time.monotonic(), nearby)
        else:
            coordinator._nearby_data = AsyncMock(return_value=(nearby, False))
        return coordinator, session

    try:
        yield make
    finally:
        for key in ("api", "const", "sensor"):
            sys.modules.pop(f"{package}.{key}", None)


@pytest.fixture
def load_entry_setup(load_coordinator, monkeypatch):
    """Load integration setup with a controllable HA timer and entry lifecycle."""
    package = sys.modules["_aq_refresh_under_test"]
    monkeypatch.setitem(sys.modules, f"{package.__name__}.weather", ModuleType("weather"))
    monkeypatch.setitem(sys.modules, "voluptuous", SimpleNamespace(Schema=lambda value: value))
    monkeypatch.setattr(sys.modules["homeassistant.core"], "ServiceCall", object, raising=False)

    class ConfigEntryNotReady(Exception):
        """HA's expected first-refresh failure."""

    monkeypatch.setitem(sys.modules, "homeassistant.exceptions",
                        SimpleNamespace(ConfigEntryNotReady=ConfigEntryNotReady))
    pending: list = []

    def call_later(_hass, delay: int, callback):
        timer = (delay, callback)
        pending.append(timer)

        def cancel() -> None:
            if timer in pending:
                pending.remove(timer)

        return cancel

    monkeypatch.setitem(sys.modules, "homeassistant.helpers.event", SimpleNamespace(async_call_later=call_later))
    spec = spec_from_file_location(package.__name__, Path(package.__path__[0]) / "__init__.py")
    spec.loader.exec_module(package)
    return package, pending, ConfigEntryNotReady


@pytest.mark.parametrize("action", [
    "retry", "still_down", "recovered", "unload", "short_interval", "success", "unexpected_error",
])
def test_first_refresh_retry_is_one_shot_and_entry_scoped(load_entry_setup, monkeypatch, action: str) -> None:
    integration, pending, not_ready = load_entry_setup
    unload_callbacks: list = []
    first_error = (
        RuntimeError("unexpected setup error") if action == "unexpected_error"
        else not_ready("页面请求失败: 超时（30 秒）")
    )
    coordinator = SimpleNamespace(last_update_success=action == "success")
    coordinator.async_config_entry_first_refresh = AsyncMock(
        side_effect=None if coordinator.last_update_success else first_error,
    )

    async def refresh() -> None:
        coordinator.last_update_success = action == "retry"

    coordinator.async_request_refresh = AsyncMock(side_effect=refresh)
    monkeypatch.setattr(integration, "AirQualityCoordinator", Mock(return_value=coordinator))
    forward = AsyncMock()
    hass = SimpleNamespace(
        data={}, services=SimpleNamespace(has_service=Mock(return_value=True)),
        config_entries=SimpleNamespace(async_forward_entry_setups=forward),
    )
    entry = SimpleNamespace(
        entry_id="test-entry", data={"place": "test/region/site"},
        options={"scan_interval": 1} if action == "short_interval" else {},
        async_on_unload=unload_callbacks.append, add_update_listener=Mock(return_value=lambda: None),
    )

    async def run() -> None:
        if action == "unexpected_error":
            with pytest.raises(RuntimeError, match="unexpected setup error"):
                await integration.async_setup_entry(hass, entry)
            forward.assert_not_awaited()
            assert not pending
            return

        assert await integration.async_setup_entry(hass, entry)
        forward.assert_awaited_once_with(entry, ["sensor", "weather"])
        coordinator.async_config_entry_first_refresh.assert_awaited_once()
        coordinator.async_request_refresh.assert_not_awaited()
        if action in {"short_interval", "success"}:
            assert not pending
            return
        assert len(pending) == 1
        assert pending[0][0] == 60
        if action == "unload":
            for callback in unload_callbacks:
                callback()
        else:
            if action == "recovered":
                coordinator.last_update_success = True
            _, callback = pending.pop()
            await callback(datetime.now(timezone.utc))
        assert not pending
        if action in {"retry", "still_down"}:
            coordinator.async_request_refresh.assert_awaited_once()
            assert coordinator.last_update_success is (action == "retry")
        else:
            coordinator.async_request_refresh.assert_not_awaited()

    asyncio.run(run())


def test_map_502_falls_back_to_html_and_preserves_nearby_values(load_coordinator):
    coordinator, session = load_coordinator(FakeResponse(body=(
        "<p>AQI (中国标准) 0</p><div class='name'>PM2.5</div><div class='value'>9</div>"
        "<div class='temperature'>12</div>"
    )), nearby={"temperature": 21})
    data = asyncio.run(coordinator._async_update_data())
    assert [method for method, _url in session.calls] == ["POST", "GET"]
    assert data["aqi"] == 0 and data["pm25"] == 9
    assert data["temperature"] == 21
    assert data.get("co") is None  # A missing optional pollutant is not a failed update.


def test_map_502_and_html_timeout_fail_the_refresh(load_coordinator):
    coordinator, session = load_coordinator(TimeoutError())
    with pytest.raises(FakeUpdateFailed, match="页面请求失败.*超时.*30 秒"):
        asyncio.run(coordinator._async_update_data())
    assert [method for method, _url in session.calls] == ["POST", "GET"]
    assert coordinator._update_count == 0


def test_html_failure_keeps_fresh_nearby_weather(load_coordinator):
    coordinator, session = load_coordinator(TimeoutError(), nearby={"temperature": 0})
    data = asyncio.run(coordinator._async_update_data())
    assert [method for method, _url in session.calls] == ["POST", "GET"]
    assert data["temperature"] == 0 and data.get("aqi") is None
    assert coordinator._update_count == 1


def test_html_failure_does_not_count_cached_weather_as_fresh(load_coordinator):
    coordinator, _session = load_coordinator(TimeoutError(), nearby={"temperature": 0}, cached=True)
    with pytest.raises(FakeUpdateFailed, match="页面请求失败.*超时"):
        asyncio.run(coordinator._async_update_data())
    assert coordinator._update_count == 0


def test_html_http_error_is_not_read_or_counted_as_data(load_coordinator):
    response = FakeResponse(status=503, body="<p>AQI (中国标准) 91</p>")
    coordinator, _session = load_coordinator(response)
    with pytest.raises(FakeUpdateFailed, match="页面请求失败.*503"):
        asyncio.run(coordinator._async_update_data())
    assert not response.text_read and coordinator._update_count == 0


@pytest.mark.parametrize("nearby", [None, {"wf_hourly": [], "readings_kinds": [], "temperature": None}])
def test_timestamp_only_html_is_not_a_successful_update(load_coordinator, nearby):
    response = FakeResponse(body="<div class='update-time'>2026-11-24T00:00:00</div>")
    coordinator, _session = load_coordinator(response, nearby=nearby)
    with pytest.raises(FakeUpdateFailed, match="所有解析字段均为空"):
        asyncio.run(coordinator._async_update_data())
    assert coordinator._update_count == 0


@pytest.mark.parametrize("nearby", [None, {"temperature": None}])
def test_html_with_valid_weather_only_remains_usable(load_coordinator, nearby):
    response = FakeResponse(body=("<div class='temperature'>0</div>"
                                  "<div class='update-time'>2026-11-24T00:00:00</div>"))
    coordinator, _session = load_coordinator(response, nearby=nearby)
    data = asyncio.run(coordinator._async_update_data())
    assert data["temperature"] == 0 and data["aqi"] is None
    assert data["update_time"] == datetime(2026, 11, 24, tzinfo=timezone.utc)


def test_fallback_aqi_prefers_the_html_timestamp_to_cached_nearby_time(load_coordinator):
    response = FakeResponse(body=("<p>AQI (中国标准) 37</p>"
                                  "<div class='update-time'>2040-04-05T13:00:00</div>"))
    cached = datetime(2040, 4, 5, 10, tzinfo=timezone.utc)
    coordinator, _ = load_coordinator(response, nearby={"nearby_update_time": cached, "temperature": 21})
    data = asyncio.run(coordinator._async_update_data())
    assert data["update_time"] == datetime(2040, 4, 5, 13, tzinfo=timezone.utc)
    assert data["aqi"] == 37 and data["temperature"] == 21


def test_fallback_without_its_timestamp_can_use_the_same_station_time(load_coordinator):
    response = FakeResponse(body="<p>AQI (中国标准) 37</p>")
    cached = datetime(2040, 4, 5, 10, tzinfo=timezone.utc)
    coordinator, _ = load_coordinator(response, nearby={"nearby_update_time": cached})
    data = asyncio.run(coordinator._async_update_data())
    assert data["update_time"] == cached
    assert "nearby_update_time" not in data


@pytest.mark.parametrize("html_aqi, expect_time", [(0, True), (31, False)])
def test_json_aqi_without_history_can_use_a_matching_html_timestamp(load_coordinator, html_aqi, expect_time):
    response = FakeResponse(body=(f"<p>AQI (中国标准) {html_aqi}</p>"
                                  "<div class='update-time'>2040-04-05T13:00:00</div>"))
    coordinator, session = load_coordinator(response, map_aqi=0)
    result = asyncio.run(coordinator._async_update_data())
    assert [verb for verb, _ in session.calls] == ["POST", "POST", "GET"]
    assert result["aqi"] == 0
    expected = datetime(2040, 4, 5, 13, tzinfo=timezone.utc) if expect_time else None
    assert result.get("update_time") == expected


def test_optional_html_timeout_keeps_json_aqi(load_coordinator):
    coordinator, session = load_coordinator(TimeoutError("offline"), map_aqi=35)
    data = asyncio.run(coordinator._async_update_data())
    assert [verb for verb, _ in session.calls] == ["POST", "POST", "GET"]
    assert data["aqi"] == 35 and data.get("update_time") is None


def test_cached_weather_alone_does_not_make_the_current_poll_successful(load_coordinator):
    response = FakeResponse(body="<div class='update-time'>2040-04-05T13:00:00</div>")
    coordinator, session = load_coordinator(response, nearby={"temperature": 22}, cached=True)
    with pytest.raises(FakeUpdateFailed, match="所有解析字段均为空"):
        asyncio.run(coordinator._async_update_data())
    assert [verb for verb, _ in session.calls] == ["POST", "GET"]
    assert coordinator._update_count == 0


def test_cached_station_timestamp_does_not_skip_newer_matching_html(load_coordinator):
    old_stamp = datetime(2040, 4, 5, 10, tzinfo=timezone.utc)
    response = FakeResponse(body=("<p>AQI (中国标准) 35</p>"
                                  "<div class='update-time'>2040-04-05T13:00:00</div>"))
    coordinator, session = load_coordinator(
        response, nearby={"nearby_update_time": old_stamp, "temperature": 20}, map_aqi=35, cached=True
    )
    data = asyncio.run(coordinator._async_update_data())
    assert [verb for verb, _ in session.calls] == ["POST", "POST", "GET"]
    assert data["update_time"] == datetime(2040, 4, 5, 13, tzinfo=timezone.utc)
    assert data["temperature"] == 20


def test_empty_nearby_response_is_retried(load_coordinator, monkeypatch):
    coordinator, session = load_coordinator(FakeResponse(), nearby={}, cached=True)
    fetch = AsyncMock(side_effect=[
        {"data": {"nearby": []}},
        {"data": {"nearby": [{"latest": {"weather": {"temp_c": 0}}}]}},
    ])
    monkeypatch.setattr(sys.modules["_aq_refresh_under_test.api"], "fetch_nearby", fetch)
    assert asyncio.run(coordinator._nearby_data(session))[1] is False
    readings, cached = asyncio.run(coordinator._nearby_data(session))
    assert not cached and readings["temperature"] == 0
    assert fetch.await_count == 2
    assert asyncio.run(coordinator._nearby_data(session))[1] is True


def test_no_extra_html_fetch_if_same_station_timestamp_is_present(load_coordinator):
    stamp = datetime(2040, 4, 5, 10, tzinfo=timezone.utc)
    coordinator, session = load_coordinator(FakeResponse(), nearby={"nearby_update_time": stamp}, map_aqi=35)
    data = asyncio.run(coordinator._async_update_data())
    assert [verb for verb, _ in session.calls] == ["POST", "POST"]
    assert data["update_time"] == stamp
