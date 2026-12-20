"""Binary sensor platform for Dynamic Weather active warning status."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicWeatherConfigEntry
from .const import WARNING_LEVEL_NONE
from .coordinator import DynamicWeatherCoordinator, MeteoAlarmDenmarkCoordinator
from .entity import DynamicWeatherBaseEntity
from .regions import get_danish_region_name

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicWeatherConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Dynamic Weather warning binary sensor from a config entry."""
    runtime_data = entry.runtime_data
    async_add_entities(
        [
            DynamicWeatherWarningBinarySensor(
                entry,
                runtime_data.weather_coordinator,
                runtime_data.alerts_coordinator,
            )
        ]
    )


class DynamicWeatherWarningBinarySensor(
    DynamicWeatherBaseEntity[MeteoAlarmDenmarkCoordinator], BinarySensorEntity
):
    """Binary sensor indicating whether any Danish MeteoAlarm warning is active."""

    _attr_translation_key = "weather_warning"
    _attr_device_class = BinarySensorDeviceClass.SAFETY
    _attr_attribution = "Warnings by DMI / MeteoAlarm (CC BY 4.0)"

    def __init__(
        self,
        entry: DynamicWeatherConfigEntry,
        weather_coordinator: DynamicWeatherCoordinator,
        alerts_coordinator: MeteoAlarmDenmarkCoordinator,
    ) -> None:
        """Initialize the weather warning binary sensor."""
        super().__init__(entry, alerts_coordinator, "weather_warning")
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
    def _current_region_code(self) -> str | None:
        """Return the entry's currently resolved Danish region code."""
        if self._weather_coordinator.data is None:
            return None
        return self._weather_coordinator.data.region_code

    @property
    def is_on(self) -> bool:
        """Return True if at least one active warning applies to the current region."""
        active_warnings = self.coordinator.get_active_warnings(
            self._current_region_code
        )
        return len(active_warnings) > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return full details for all concurrent active warnings in the region."""
        region_code = self._current_region_code
        active_warnings = self.coordinator.get_active_warnings(region_code)
        language_code = self._weather_coordinator.warning_language

        localized_warnings = [
            warning.to_localized_dict(language_code) for warning in active_warnings
        ]

        highest_warning = localized_warnings[0] if localized_warnings else None

        return {
            "active_warnings_count": len(localized_warnings),
            "highest_level": (
                highest_warning["level"] if highest_warning else WARNING_LEVEL_NONE
            ),
            "highest_severity": (
                highest_warning["severity"] if highest_warning else "None"
            ),
            "region_code": region_code,
            "region_name": get_danish_region_name(region_code),
            "warning_language": language_code,
            "headline": highest_warning["headline"] if highest_warning else None,
            "warnings": localized_warnings,
        }
