"""Diagnostics support for the Dynamic Weather integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from . import DynamicWeatherConfigEntry

TO_REDACT: set[str] = {CONF_LATITUDE, CONF_LONGITUDE}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DynamicWeatherConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a Dynamic Weather config entry with coordinates redacted."""
    runtime_data = entry.runtime_data
    weather_coordinator = runtime_data.weather_coordinator
    alerts_coordinator = runtime_data.alerts_coordinator
    weather_data = weather_coordinator.data

    active_region_warnings: list[dict[str, Any]] = []
    if weather_data is not None and weather_data.region_code:
        language_code = weather_coordinator.warning_language
        active_region_warnings = [
            warning.to_localized_dict(language_code)
            for warning in alerts_coordinator.get_active_warnings(
                weather_data.region_code
            )
        ]

    alerts_summary = {
        region_code: len(warning_list)
        for region_code, warning_list in (alerts_coordinator.data or {}).items()
    }

    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "weather_coordinator": {
            "mode": weather_coordinator.mode,
            "tracked_entity": weather_coordinator.tracked_entity_id,
            "warning_language": weather_coordinator.warning_language,
            "last_update_success": weather_coordinator.last_update_success,
            "has_coordinates": bool(
                weather_data
                and weather_data.latitude is not None
                and weather_data.longitude is not None
            ),
            "region_code": weather_data.region_code if weather_data else None,
            "region_enum": weather_data.region_enum if weather_data else None,
            "uv_index": weather_data.uv_index if weather_data else None,
            "hourly_forecast_count": (
                len(weather_data.hourly_forecast) if weather_data else 0
            ),
            "daily_forecast_count": (
                len(weather_data.daily_forecast) if weather_data else 0
            ),
            "last_weather_fetch_utc": (
                weather_data.last_weather_fetch_utc.isoformat()
                if weather_data and weather_data.last_weather_fetch_utc
                else None
            ),
        },
        "alerts_coordinator": {
            "last_update_success": alerts_coordinator.last_update_success,
            "active_warnings_by_region": alerts_summary,
            "active_region_warnings": active_region_warnings,
        },
    }
