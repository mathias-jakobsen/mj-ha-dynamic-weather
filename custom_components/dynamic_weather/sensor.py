"""Sensor platform for Dynamic Weather warning level, region, and UV index."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UV_INDEX, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicWeatherConfigEntry
from .const import (
    REGION_ENUM_OPTIONS,
    REGION_OUTSIDE_DENMARK,
    WARNING_LEVEL_ENUM_OPTIONS,
    WARNING_LEVEL_NONE,
    WARNING_LEVEL_ORANGE,
    WARNING_LEVEL_RED,
    WARNING_LEVEL_YELLOW,
)
from .coordinator import DynamicWeatherCoordinator, MeteoAlarmDenmarkCoordinator
from .entity import DynamicWeatherBaseEntity
from .regions import get_danish_region_name

PARALLEL_UPDATES = 0

WARNING_LEVEL_ICONS: dict[str, str] = {
    WARNING_LEVEL_NONE: "mdi:shield-check-outline",
    WARNING_LEVEL_YELLOW: "mdi:alert-outline",
    WARNING_LEVEL_ORANGE: "mdi:alert",
    WARNING_LEVEL_RED: "mdi:alert-octagon",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicWeatherConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Dynamic Weather sensors from a config entry."""
    runtime_data = entry.runtime_data
    async_add_entities(
        [
            DynamicWeatherWarningLevelSensor(
                entry,
                runtime_data.weather_coordinator,
                runtime_data.alerts_coordinator,
            ),
            DynamicWeatherRegionSensor(entry, runtime_data.weather_coordinator),
            DynamicWeatherUvIndexSensor(entry, runtime_data.weather_coordinator),
        ]
    )


class DynamicWeatherWarningLevelSensor(
    DynamicWeatherBaseEntity[MeteoAlarmDenmarkCoordinator], SensorEntity
):
    """Enum sensor exposing the highest active MeteoAlarm warning level."""

    _attr_translation_key = "weather_warning_level"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = WARNING_LEVEL_ENUM_OPTIONS
    _attr_attribution = "Warnings by DMI / MeteoAlarm (CC BY 4.0)"

    def __init__(
        self,
        entry: DynamicWeatherConfigEntry,
        weather_coordinator: DynamicWeatherCoordinator,
        alerts_coordinator: MeteoAlarmDenmarkCoordinator,
    ) -> None:
        """Initialize the weather warning level sensor."""
        super().__init__(entry, alerts_coordinator, "weather_warning_level")
        self._weather_coordinator = weather_coordinator

    async def async_added_to_hass(self) -> None:
        """Subscribe to both the shared alerts coordinator and location updates."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._weather_coordinator.async_add_listener(
                self._handle_coordinator_update
            )
        )

    @property
    def native_value(self) -> str:
        """Return the highest active warning level ('none', 'yellow', 'orange', 'red')."""
        region_code = (
            self._weather_coordinator.data.region_code
            if self._weather_coordinator.data is not None
            else None
        )
        active_warnings = self.coordinator.get_active_warnings(region_code)
        if not active_warnings:
            return WARNING_LEVEL_NONE
        return active_warnings[0].level

    @property
    def icon(self) -> str:
        """Return a Material Design Icon reflecting the active warning level."""
        return WARNING_LEVEL_ICONS.get(
            self.native_value, "mdi:shield-check-outline"
        )


class DynamicWeatherRegionSensor(
    DynamicWeatherBaseEntity[DynamicWeatherCoordinator], SensorEntity
):
    """Diagnostic enum sensor exposing the resolved Danish MeteoAlarm region."""

    _attr_translation_key = "weather_region"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = REGION_ENUM_OPTIONS
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:map-marker-radius"

    def __init__(
        self,
        entry: DynamicWeatherConfigEntry,
        coordinator: DynamicWeatherCoordinator,
    ) -> None:
        """Initialize the weather region sensor."""
        super().__init__(entry, coordinator, "weather_region")

    @property
    def native_value(self) -> str:
        """Return the lowercase region enum key ('dk001'-'dk008' or 'outside_denmark')."""
        if self.coordinator.data is None:
            return REGION_OUTSIDE_DENMARK
        return self.coordinator.data.region_enum

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return region code, official Danish name, and coordinates."""
        data = self.coordinator.data
        if data is None:
            return {}
        return {
            "region_code": data.region_code,
            "region_name": get_danish_region_name(data.region_code),
            "latitude": (
                round(data.latitude, 4) if data.latitude is not None else None
            ),
            "longitude": (
                round(data.longitude, 4) if data.longitude is not None else None
            ),
        }


class DynamicWeatherUvIndexSensor(
    DynamicWeatherBaseEntity[DynamicWeatherCoordinator], SensorEntity
):
    """Numeric sensor exposing the current UV index."""

    _attr_translation_key = "uv_index"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UV_INDEX
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:weather-sunny-alert"
    _attr_attribution = "Weather data by Open-Meteo (CC BY 4.0)"

    def __init__(
        self,
        entry: DynamicWeatherConfigEntry,
        coordinator: DynamicWeatherCoordinator,
    ) -> None:
        """Initialize the UV index sensor."""
        super().__init__(entry, coordinator, "uv_index")

    @property
    def native_value(self) -> float | None:
        """Return the current UV index."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.uv_index
