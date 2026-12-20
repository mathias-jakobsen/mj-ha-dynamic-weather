"""Base entity definitions for the Dynamic Weather integration."""

from __future__ import annotations

from typing import TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import CONF_MODE, DOMAIN, MODE_DYNAMIC

CoordinatorT = TypeVar("CoordinatorT", bound=DataUpdateCoordinator)


def build_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Build consistent DeviceInfo grouping all entities for a config entry."""
    mode = entry.data.get(CONF_MODE, MODE_DYNAMIC)
    model_name = (
        "Dynamic location weather"
        if mode == MODE_DYNAMIC
        else "Static location weather"
    )
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Open-Meteo & DMI / MeteoAlarm",
        model=model_name,
        entry_type=DeviceEntryType.SERVICE,
    )


class DynamicWeatherBaseEntity(CoordinatorEntity[CoordinatorT]):
    """Common base class for Dynamic Weather coordinator entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        entry: ConfigEntry,
        coordinator: CoordinatorT,
        unique_id_suffix: str,
    ) -> None:
        """Initialize shared entity attributes and device binding."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{unique_id_suffix}"
        self._attr_device_info = build_device_info(entry)
