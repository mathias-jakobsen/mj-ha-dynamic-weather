"""Button platform for manually refreshing Dynamic Weather data."""

from __future__ import annotations

import asyncio

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DynamicWeatherConfigEntry
from .coordinator import DynamicWeatherCoordinator, MeteoAlarmDenmarkCoordinator
from .entity import DynamicWeatherBaseEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DynamicWeatherConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Dynamic Weather button entities from a config entry."""
    runtime_data = entry.runtime_data
    async_add_entities(
        [
            DynamicWeatherRefreshButton(
                entry,
                runtime_data.weather_coordinator,
                runtime_data.alerts_coordinator,
            )
        ]
    )


class DynamicWeatherRefreshButton(
    DynamicWeatherBaseEntity[DynamicWeatherCoordinator], ButtonEntity
):
    """Diagnostic button to force an immediate refresh of weather and warnings."""

    _attr_translation_key = "refresh_weather"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:refresh"

    def __init__(
        self,
        entry: DynamicWeatherConfigEntry,
        weather_coordinator: DynamicWeatherCoordinator,
        alerts_coordinator: MeteoAlarmDenmarkCoordinator,
    ) -> None:
        """Initialize the manual weather refresh button."""
        super().__init__(entry, weather_coordinator, "refresh_weather")
        self._alerts_coordinator = alerts_coordinator

    @property
    def available(self) -> bool:
        """Keep the manual refresh button available even after a failed poll."""
        return True

    async def async_press(self) -> None:
        """Immediately refresh location weather forecasts and MeteoAlarm warnings."""
        await asyncio.gather(
            self.coordinator.async_force_refresh(),
            self._alerts_coordinator.async_refresh(),
        )
