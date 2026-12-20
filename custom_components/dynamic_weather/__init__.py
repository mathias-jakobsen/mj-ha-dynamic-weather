"""The Dynamic Weather integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PLATFORMS
from .coordinator import DynamicWeatherCoordinator, MeteoAlarmDenmarkCoordinator


@dataclass
class DynamicWeatherRuntimeData:
    """Runtime coordinators attached to each Dynamic Weather config entry."""

    weather_coordinator: DynamicWeatherCoordinator
    alerts_coordinator: MeteoAlarmDenmarkCoordinator


type DynamicWeatherConfigEntry = ConfigEntry[DynamicWeatherRuntimeData]


async def _async_get_shared_alerts_coordinator(
    hass: HomeAssistant,
) -> MeteoAlarmDenmarkCoordinator:
    """Return or initialize the shared Denmark MeteoAlarm coordinator."""
    domain_store: dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    alerts_coordinator: MeteoAlarmDenmarkCoordinator | None = domain_store.get(
        "alerts_coordinator"
    )

    if alerts_coordinator is None:
        alerts_coordinator = MeteoAlarmDenmarkCoordinator(hass)
        await alerts_coordinator.async_config_entry_first_refresh()
        domain_store["alerts_coordinator"] = alerts_coordinator
        domain_store["entry_count"] = 0

    domain_store["entry_count"] = int(domain_store.get("entry_count", 0)) + 1
    return alerts_coordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: DynamicWeatherConfigEntry
) -> bool:
    """Set up Dynamic Weather from a config entry."""
    alerts_coordinator = await _async_get_shared_alerts_coordinator(hass)
    weather_coordinator = DynamicWeatherCoordinator(hass, entry)

    await weather_coordinator.async_config_entry_first_refresh()
    weather_coordinator.async_start_tracking()

    entry.runtime_data = DynamicWeatherRuntimeData(
        weather_coordinator=weather_coordinator,
        alerts_coordinator=alerts_coordinator,
    )

    entry.async_on_unload(entry.add_update_listener(_async_options_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: DynamicWeatherConfigEntry
) -> bool:
    """Unload a Dynamic Weather config entry."""
    entry.runtime_data.weather_coordinator.async_stop_tracking()
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok and DOMAIN in hass.data:
        domain_store = hass.data[DOMAIN]
        remaining = max(0, int(domain_store.get("entry_count", 1)) - 1)
        domain_store["entry_count"] = remaining
        if remaining == 0:
            alerts_coordinator: MeteoAlarmDenmarkCoordinator | None = domain_store.get(
                "alerts_coordinator"
            )
            if alerts_coordinator is not None:
                await alerts_coordinator.async_shutdown()
            hass.data.pop(DOMAIN, None)

    return unload_ok


async def _async_options_update_listener(
    hass: HomeAssistant, entry: DynamicWeatherConfigEntry
) -> None:
    """Reload the config entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)
