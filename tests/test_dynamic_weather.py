"""Unit tests for Dynamic Weather region polygon resolution and config flows."""

from __future__ import annotations

import sys
import types
from typing import Any
import unittest


def _install_stubs() -> None:
    if "homeassistant.const" in sys.modules:
        return

    def _mk(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        sys.modules[name] = mod
        return mod

    _mk("homeassistant")
    const = _mk("homeassistant.const")
    core = _mk("homeassistant.core")
    config_entries = _mk("homeassistant.config_entries")
    _mk("homeassistant.helpers")
    aiohttp_client = _mk("homeassistant.helpers.aiohttp_client")
    event_mod = _mk("homeassistant.helpers.event")
    selector = _mk("homeassistant.helpers.selector")
    uc = _mk("homeassistant.helpers.update_coordinator")
    util_mod = _mk("homeassistant.util")
    util_mod.slugify = lambda s: str(s).lower().replace(" ", "_")
    dt_mod = _mk("homeassistant.util.dt")
    _mk("homeassistant.components")
    weather_mod = _mk("homeassistant.components.weather")
    weather_mod.Forecast = dict

    if "aiohttp" not in sys.modules:
        aio = _mk("aiohttp")
        aio.ClientSession = object
        aio.ClientError = Exception
        aio.ClientTimeout = lambda **kw: kw

    if "voluptuous" not in sys.modules:
        vol = _mk("voluptuous")

        class _M:
            def __init__(self, key: Any, default: Any = None, description: Any = None) -> None:
                self.schema = key
                self.default = default

        vol.Schema = lambda s: (lambda d: d)
        vol.Optional = _M
        vol.Required = _M

    const.CONF_LATITUDE = "latitude"
    const.CONF_LOCATION = "location"
    const.CONF_LONGITUDE = "longitude"
    const.CONF_NAME = "name"
    const.Platform = types.SimpleNamespace(WEATHER="weather", SENSOR="sensor", BINARY_SENSOR="binary_sensor", BUTTON="button")
    core.HomeAssistant = object
    core.Event = object
    core.CALLBACK_TYPE = Any
    core.callback = lambda fn: fn

    class _DUC:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    uc.DataUpdateCoordinator = _DUC
    uc.UpdateFailed = Exception
    event_mod.async_track_state_change_event = lambda *a, **kw: (lambda: None)
    event_mod.async_call_later = lambda *a, **kw: (lambda: None)
    dt_mod.utcnow = lambda: None

    class _Flow:
        def __init__(self) -> None:
            self.hass: Any = None
            self.config_entry: Any = None
            self._reconfigure_entry: Any = None

        async def async_set_unique_id(self, uid: str) -> None:
            self._uid = uid

        def _abort_if_unique_id_configured(self) -> None:
            return None

        def _get_reconfigure_entry(self) -> Any:
            return self._reconfigure_entry

        def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "form", **kwargs}

        def async_show_menu(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "menu", **kwargs}

        def async_create_entry(self, **kwargs: Any) -> dict[str, Any]:
            return {"type": "create_entry", **kwargs}

        def async_update_reload_and_abort(self, entry: Any, **kwargs: Any) -> dict[str, Any]:
            return {"type": "abort", "reason": "reconfigure_successful"}

    class _ConfigFlow(_Flow):
        def __init_subclass__(cls, **kwargs: Any) -> None:
            super().__init_subclass__()

    config_entries.ConfigEntry = object
    config_entries.ConfigFlow = _ConfigFlow
    config_entries.ConfigFlowResult = dict
    config_entries.OptionsFlow = _Flow
    aiohttp_client.async_get_clientsession = lambda hass: object()

    class _Sel:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    for name in (
        "EntitySelector",
        "EntitySelectorConfig",
        "LocationSelector",
        "LocationSelectorConfig",
        "NumberSelector",
        "NumberSelectorConfig",
        "SelectSelector",
        "SelectSelectorConfig",
        "TextSelector",
        "TextSelectorConfig",
    ):
        setattr(selector, name, _Sel)
    selector.NumberSelectorMode = types.SimpleNamespace(BOX="box", SLIDER="slider")
    selector.SelectSelectorMode = types.SimpleNamespace(DROPDOWN="dropdown", LIST="list")


_install_stubs()

from custom_components.dynamic_weather.config_flow import (  # noqa: E402
    DynamicWeatherConfigFlow,
)
from custom_components.dynamic_weather.const import (  # noqa: E402
    REGION_OUTSIDE_DENMARK,
)
from custom_components.dynamic_weather.regions import (  # noqa: E402
    calculate_distance_km,
    resolve_danish_region_code,
    resolve_danish_region_enum,
)


class TestDynamicWeather(unittest.IsolatedAsyncioTestCase):
    """Verify Danish MeteoAlarm region mapping, distance calculation, and config flow menu."""

    def test_danish_region_resolution_and_haversine(self) -> None:
        # Copenhagen -> DK008
        self.assertEqual(resolve_danish_region_code(55.6761, 12.5683), "DK008")
        # Aarhus -> DK004
        self.assertEqual(resolve_danish_region_code(56.1629, 10.2039), "DK004")
        # Odense -> DK006
        self.assertEqual(resolve_danish_region_code(55.4038, 10.4024), "DK006")
        # Aalborg -> DK001
        self.assertEqual(resolve_danish_region_code(57.0488, 9.9217), "DK001")
        # Rønne (Bornholm) -> DK003
        self.assertEqual(resolve_danish_region_code(55.1037, 14.7066), "DK003")
        # Berlin -> outside Denmark
        self.assertEqual(resolve_danish_region_enum(52.52, 13.405), REGION_OUTSIDE_DENMARK)

        # Haversine distance sanity check (Copenhagen to Aarhus ~157 km)
        dist = calculate_distance_km(55.6761, 12.5683, 56.1629, 10.2039)
        self.assertGreater(dist, 140.0)
        self.assertLess(dist, 175.0)

    async def test_config_flow_initial_mode_menu(self) -> None:
        flow = DynamicWeatherConfigFlow()
        result = await flow.async_step_user()
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "user")


if __name__ == "__main__":
    unittest.main()
