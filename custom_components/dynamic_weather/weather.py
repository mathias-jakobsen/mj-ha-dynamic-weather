"""Weather platform for the Dynamic Weather integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    SingleCoordinatorWeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicWeatherConfigEntry
from .const import map_wmo_code_to_condition
from .coordinator import DynamicWeatherCoordinator
from .entity import build_device_info
from .regions import get_danish_region_name

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicWeatherConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Dynamic Weather entity from a config entry."""
    async_add_entities(
        [DynamicWeatherEntity(entry, entry.runtime_data.weather_coordinator)]
    )


class DynamicWeatherEntity(SingleCoordinatorWeatherEntity[DynamicWeatherCoordinator]):
    """Weather entity driven by Open-Meteo for a dynamic or static location."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_attribution = "Weather data by Open-Meteo (CC BY 4.0)"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(
        self,
        entry: DynamicWeatherConfigEntry,
        coordinator: DynamicWeatherCoordinator,
    ) -> None:
        """Initialize the weather entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_weather"
        self._attr_device_info = build_device_info(entry)

    @property
    def _current(self) -> dict[str, Any]:
        """Return the current weather data dictionary."""
        if self.coordinator.data is None:
            return {}
        return self.coordinator.data.current

    @property
    def available(self) -> bool:
        """Return True if weather data is available."""
        return super().available and bool(self._current)

    @property
    def condition(self) -> str | None:
        """Return the current weather condition."""
        weather_code = self._current.get("weather_code")
        is_day_raw = self._current.get("is_day")
        is_day = bool(is_day_raw) if is_day_raw is not None else True
        return map_wmo_code_to_condition(weather_code, is_day=is_day)

    @property
    def native_temperature(self) -> float | None:
        """Return the current temperature in Celsius."""
        return self._current.get("temperature_2m")

    @property
    def native_apparent_temperature(self) -> float | None:
        """Return the apparent ('feels like') temperature in Celsius."""
        return self._current.get("apparent_temperature")

    @property
    def humidity(self) -> float | None:
        """Return the relative humidity percentage."""
        return self._current.get("relative_humidity_2m")

    @property
    def native_pressure(self) -> float | None:
        """Return the sea-level air pressure in hPa."""
        return self._current.get("pressure_msl")

    @property
    def native_wind_speed(self) -> float | None:
        """Return the current wind speed in m/s."""
        return self._current.get("wind_speed_10m")

    @property
    def native_wind_gust_speed(self) -> float | None:
        """Return the current wind gust speed in m/s."""
        return self._current.get("wind_gusts_10m")

    @property
    def wind_bearing(self) -> float | str | None:
        """Return the wind bearing in degrees."""
        return self._current.get("wind_direction_10m")

    @property
    def cloud_coverage(self) -> float | None:
        """Return the cloud coverage percentage."""
        return self._current.get("cloud_cover")

    @property
    def uv_index(self) -> float | None:
        """Return the current UV index."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.uv_index

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return geographic metadata attributes."""
        data = self.coordinator.data
        attributes: dict[str, Any] = {
            "tracking_mode": self.coordinator.mode,
        }
        if self.coordinator.tracked_entity_id:
            attributes["tracked_entity"] = self.coordinator.tracked_entity_id
        if data is not None:
            attributes["latitude"] = (
                round(data.latitude, 4) if data.latitude is not None else None
            )
            attributes["longitude"] = (
                round(data.longitude, 4) if data.longitude is not None else None
            )
            attributes["region_code"] = data.region_code
            attributes["region_name"] = get_danish_region_name(data.region_code)
        return attributes

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the hourly weather forecast."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.hourly_forecast

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        """Return the daily weather forecast."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.daily_forecast
