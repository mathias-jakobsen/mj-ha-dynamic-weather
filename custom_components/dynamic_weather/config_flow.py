"""Config flow, reconfiguration flow, and options flow for Dynamic Weather."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    LocationSelector,
    LocationSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)
from homeassistant.util import slugify

from .const import (
    CONF_DISTANCE_THRESHOLD_KM,
    CONF_MODE,
    CONF_TRACKED_ENTITY,
    CONF_UPDATE_INTERVAL_MINUTES,
    CONF_WARNING_LANGUAGE,
    CONF_ZONE_ENTITY,
    DEFAULT_DISTANCE_THRESHOLD_KM,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
    DEFAULT_WARNING_LANGUAGE,
    DOMAIN,
    MODE_DYNAMIC,
    MODE_STATIC,
    WARNING_LANGUAGE_AUTO,
    WARNING_LANGUAGE_DA,
    WARNING_LANGUAGE_EN,
)
from .coordinator import async_validate_open_meteo_connection

WARNING_LANGUAGE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[WARNING_LANGUAGE_AUTO, WARNING_LANGUAGE_DA, WARNING_LANGUAGE_EN],
        mode=SelectSelectorMode.DROPDOWN,
        translation_key="warning_language",
    )
)

UPDATE_INTERVAL_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=5,
        max=180,
        step=5,
        unit_of_measurement="min",
        mode=NumberSelectorMode.BOX,
    )
)

DISTANCE_THRESHOLD_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=0.5,
        max=50.0,
        step=0.5,
        unit_of_measurement="km",
        mode=NumberSelectorMode.BOX,
    )
)


class DynamicWeatherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow and reconfiguration flow for Dynamic Weather."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select between dynamic person tracking and a static location."""
        if user_input is not None:
            selected_mode = user_input[CONF_MODE]
            if selected_mode == MODE_STATIC:
                return await self.async_step_static()
            return await self.async_step_dynamic()

        schema = vol.Schema(
            {
                vol.Required(CONF_MODE, default=MODE_DYNAMIC): SelectSelector(
                    SelectSelectorConfig(
                        options=[MODE_DYNAMIC, MODE_STATIC],
                        mode=SelectSelectorMode.LIST,
                        translation_key="mode",
                    )
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_dynamic(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure a dynamic weather tracker following a person or device tracker."""
        errors: dict[str, str] = {}

        if user_input is not None:
            tracked_entity = user_input[CONF_TRACKED_ENTITY]
            entity_state = self.hass.states.get(tracked_entity)
            if entity_state is None:
                errors[CONF_TRACKED_ENTITY] = "entity_not_found"
            else:
                test_lat = entity_state.attributes.get(
                    "latitude", self.hass.config.latitude
                )
                test_lon = entity_state.attributes.get(
                    "longitude", self.hass.config.longitude
                )
                is_connected = await async_validate_open_meteo_connection(
                    self.hass, float(test_lat), float(test_lon)
                )
                if not is_connected:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(f"{MODE_DYNAMIC}_{tracked_entity}")
                    self._abort_if_unique_id_configured()

                    custom_name = (user_input.get(CONF_NAME) or "").strip()
                    title = custom_name or entity_state.name or tracked_entity

                    entry_data: dict[str, Any] = {
                        CONF_MODE: MODE_DYNAMIC,
                        CONF_TRACKED_ENTITY: tracked_entity,
                        CONF_DISTANCE_THRESHOLD_KM: float(
                            user_input[CONF_DISTANCE_THRESHOLD_KM]
                        ),
                        CONF_UPDATE_INTERVAL_MINUTES: int(
                            user_input[CONF_UPDATE_INTERVAL_MINUTES]
                        ),
                        CONF_WARNING_LANGUAGE: user_input[CONF_WARNING_LANGUAGE],
                    }
                    return self.async_create_entry(title=title, data=entry_data)

        schema = vol.Schema(
            {
                vol.Required(CONF_TRACKED_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=["person", "device_tracker"])
                ),
                vol.Optional(CONF_NAME, default=""): TextSelector(
                    TextSelectorConfig()
                ),
                vol.Required(
                    CONF_DISTANCE_THRESHOLD_KM,
                    default=DEFAULT_DISTANCE_THRESHOLD_KM,
                ): DISTANCE_THRESHOLD_SELECTOR,
                vol.Required(
                    CONF_UPDATE_INTERVAL_MINUTES,
                    default=DEFAULT_UPDATE_INTERVAL_MINUTES,
                ): UPDATE_INTERVAL_SELECTOR,
                vol.Required(
                    CONF_WARNING_LANGUAGE,
                    default=DEFAULT_WARNING_LANGUAGE,
                ): WARNING_LANGUAGE_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="dynamic", data_schema=schema, errors=errors
        )

    async def async_step_static(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure a static weather location from a zone or map coordinates."""
        errors: dict[str, str] = {}

        if user_input is not None:
            raw_name = (user_input.get(CONF_NAME) or "").strip()
            zone_entity = user_input.get(CONF_ZONE_ENTITY)
            location = user_input.get(CONF_LOCATION)

            latitude: float | None = None
            longitude: float | None = None

            if zone_entity:
                zone_state = self.hass.states.get(zone_entity)
                if zone_state is None:
                    errors[CONF_ZONE_ENTITY] = "entity_not_found"
                else:
                    raw_lat = zone_state.attributes.get("latitude")
                    raw_lon = zone_state.attributes.get("longitude")
                    if raw_lat is not None and raw_lon is not None:
                        latitude = float(raw_lat)
                        longitude = float(raw_lon)
                    if not raw_name:
                        raw_name = zone_state.name

            if latitude is None and isinstance(location, dict):
                raw_lat = location.get("latitude")
                raw_lon = location.get("longitude")
                if raw_lat is not None and raw_lon is not None:
                    latitude = float(raw_lat)
                    longitude = float(raw_lon)

            if not raw_name:
                errors[CONF_NAME] = "name_required"

            if not errors and (latitude is None or longitude is None):
                errors[CONF_LOCATION] = "location_required"

            if not errors and latitude is not None and longitude is not None:
                is_connected = await async_validate_open_meteo_connection(
                    self.hass, latitude, longitude
                )
                if not is_connected:
                    errors["base"] = "cannot_connect"

            if not errors and latitude is not None and longitude is not None:
                unique_key = (
                    f"{MODE_STATIC}_{zone_entity}"
                    if zone_entity
                    else f"{MODE_STATIC}_{slugify(raw_name)}_{latitude:.3f}_{longitude:.3f}"
                )
                await self.async_set_unique_id(unique_key)
                self._abort_if_unique_id_configured()

                entry_data: dict[str, Any] = {
                    CONF_MODE: MODE_STATIC,
                    CONF_LATITUDE: latitude,
                    CONF_LONGITUDE: longitude,
                    CONF_UPDATE_INTERVAL_MINUTES: int(
                        user_input[CONF_UPDATE_INTERVAL_MINUTES]
                    ),
                    CONF_WARNING_LANGUAGE: user_input[CONF_WARNING_LANGUAGE],
                }
                if zone_entity:
                    entry_data[CONF_ZONE_ENTITY] = zone_entity

                return self.async_create_entry(title=raw_name, data=entry_data)

        default_location = {
            "latitude": self.hass.config.latitude,
            "longitude": self.hass.config.longitude,
        }

        schema = vol.Schema(
            {
                vol.Optional(CONF_NAME, default=""): TextSelector(
                    TextSelectorConfig()
                ),
                vol.Optional(CONF_ZONE_ENTITY): EntitySelector(
                    EntitySelectorConfig(domain=["zone"])
                ),
                vol.Optional(
                    CONF_LOCATION, default=default_location
                ): LocationSelector(LocationSelectorConfig(radius=False)),
                vol.Required(
                    CONF_UPDATE_INTERVAL_MINUTES,
                    default=DEFAULT_UPDATE_INTERVAL_MINUTES,
                ): UPDATE_INTERVAL_SELECTOR,
                vol.Required(
                    CONF_WARNING_LANGUAGE,
                    default=DEFAULT_WARNING_LANGUAGE,
                ): WARNING_LANGUAGE_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="static", data_schema=schema, errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure an existing Dynamic Weather entry without recreating entities."""
        reconfigure_entry = self._get_reconfigure_entry()
        mode = reconfigure_entry.data.get(CONF_MODE, MODE_DYNAMIC)
        errors: dict[str, str] = {}

        if user_input is not None:
            if mode == MODE_DYNAMIC:
                tracked_entity = user_input[CONF_TRACKED_ENTITY]
                entity_state = self.hass.states.get(tracked_entity)
                if entity_state is None:
                    errors[CONF_TRACKED_ENTITY] = "entity_not_found"
                else:
                    test_lat = entity_state.attributes.get(
                        "latitude", self.hass.config.latitude
                    )
                    test_lon = entity_state.attributes.get(
                        "longitude", self.hass.config.longitude
                    )
                    if not await async_validate_open_meteo_connection(
                        self.hass, float(test_lat), float(test_lon)
                    ):
                        errors["base"] = "cannot_connect"
                    else:
                        new_title = (
                            (user_input.get(CONF_NAME) or "").strip()
                            or reconfigure_entry.title
                        )
                        return self.async_update_reload_and_abort(
                            reconfigure_entry,
                            title=new_title,
                            data_updates={CONF_TRACKED_ENTITY: tracked_entity},
                        )
            else:
                zone_entity = user_input.get(CONF_ZONE_ENTITY)
                location = user_input.get(CONF_LOCATION)
                latitude: float | None = None
                longitude: float | None = None

                if zone_entity:
                    zone_state = self.hass.states.get(zone_entity)
                    if zone_state is None:
                        errors[CONF_ZONE_ENTITY] = "entity_not_found"
                    else:
                        raw_lat = zone_state.attributes.get("latitude")
                        raw_lon = zone_state.attributes.get("longitude")
                        if raw_lat is not None and raw_lon is not None:
                            latitude = float(raw_lat)
                            longitude = float(raw_lon)

                if latitude is None and isinstance(location, dict):
                    raw_lat = location.get("latitude")
                    raw_lon = location.get("longitude")
                    if raw_lat is not None and raw_lon is not None:
                        latitude = float(raw_lat)
                        longitude = float(raw_lon)

                if not errors and (latitude is None or longitude is None):
                    errors[CONF_LOCATION] = "location_required"
                elif not errors and latitude is not None and longitude is not None:
                    if not await async_validate_open_meteo_connection(
                        self.hass, latitude, longitude
                    ):
                        errors["base"] = "cannot_connect"
                    else:
                        new_title = (
                            (user_input.get(CONF_NAME) or "").strip()
                            or reconfigure_entry.title
                        )
                        updated_data: dict[str, Any] = {
                            **reconfigure_entry.data,
                            CONF_LATITUDE: latitude,
                            CONF_LONGITUDE: longitude,
                        }
                        if zone_entity:
                            updated_data[CONF_ZONE_ENTITY] = zone_entity
                        else:
                            updated_data.pop(CONF_ZONE_ENTITY, None)

                        return self.async_update_reload_and_abort(
                            reconfigure_entry,
                            title=new_title,
                            data=updated_data,
                        )

        if mode == MODE_DYNAMIC:
            schema = vol.Schema(
                {
                    vol.Required(
                        CONF_TRACKED_ENTITY,
                        default=reconfigure_entry.data.get(CONF_TRACKED_ENTITY, ""),
                    ): EntitySelector(
                        EntitySelectorConfig(domain=["person", "device_tracker"])
                    ),
                    vol.Optional(
                        CONF_NAME, default=reconfigure_entry.title
                    ): TextSelector(TextSelectorConfig()),
                }
            )
        else:
            current_lat = float(
                reconfigure_entry.options.get(
                    CONF_LATITUDE,
                    reconfigure_entry.data.get(
                        CONF_LATITUDE, self.hass.config.latitude
                    ),
                )
            )
            current_lon = float(
                reconfigure_entry.options.get(
                    CONF_LONGITUDE,
                    reconfigure_entry.data.get(
                        CONF_LONGITUDE, self.hass.config.longitude
                    ),
                )
            )
            fields: dict[Any, Any] = {
                vol.Optional(
                    CONF_NAME, default=reconfigure_entry.title
                ): TextSelector(TextSelectorConfig()),
            }
            existing_zone = reconfigure_entry.data.get(CONF_ZONE_ENTITY)
            if existing_zone:
                fields[vol.Optional(CONF_ZONE_ENTITY, default=existing_zone)] = (
                    EntitySelector(EntitySelectorConfig(domain=["zone"]))
                )
            else:
                fields[vol.Optional(CONF_ZONE_ENTITY)] = EntitySelector(
                    EntitySelectorConfig(domain=["zone"])
                )
            fields[
                vol.Optional(
                    CONF_LOCATION,
                    default={"latitude": current_lat, "longitude": current_lon},
                )
            ] = LocationSelector(LocationSelectorConfig(radius=False))
            schema = vol.Schema(fields)

        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler for this integration."""
        return DynamicWeatherOptionsFlow()


class DynamicWeatherOptionsFlow(OptionsFlow):
    """Handle options updates for an existing Dynamic Weather entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage options for the selected Dynamic Weather entry."""
        mode = self.config_entry.data.get(CONF_MODE, MODE_DYNAMIC)

        if user_input is not None:
            new_options: dict[str, Any] = {
                CONF_UPDATE_INTERVAL_MINUTES: int(
                    user_input[CONF_UPDATE_INTERVAL_MINUTES]
                ),
                CONF_WARNING_LANGUAGE: user_input[CONF_WARNING_LANGUAGE],
            }
            if mode == MODE_DYNAMIC:
                new_options[CONF_DISTANCE_THRESHOLD_KM] = float(
                    user_input[CONF_DISTANCE_THRESHOLD_KM]
                )
            else:
                location = user_input.get(CONF_LOCATION)
                if isinstance(location, dict):
                    if location.get("latitude") is not None:
                        new_options[CONF_LATITUDE] = float(location["latitude"])
                    if location.get("longitude") is not None:
                        new_options[CONF_LONGITUDE] = float(location["longitude"])

            return self.async_create_entry(title="", data=new_options)

        def _current(key: str, default: Any) -> Any:
            if key in self.config_entry.options:
                return self.config_entry.options[key]
            return self.config_entry.data.get(key, default)

        fields: dict[Any, Any] = {}

        if mode == MODE_DYNAMIC:
            fields[
                vol.Required(
                    CONF_DISTANCE_THRESHOLD_KM,
                    default=float(
                        _current(
                            CONF_DISTANCE_THRESHOLD_KM, DEFAULT_DISTANCE_THRESHOLD_KM
                        )
                    ),
                )
            ] = DISTANCE_THRESHOLD_SELECTOR
        elif not _current(CONF_ZONE_ENTITY, None):
            current_lat = float(_current(CONF_LATITUDE, self.hass.config.latitude))
            current_lon = float(_current(CONF_LONGITUDE, self.hass.config.longitude))
            fields[
                vol.Required(
                    CONF_LOCATION,
                    default={"latitude": current_lat, "longitude": current_lon},
                )
            ] = LocationSelector(LocationSelectorConfig(radius=False))

        fields[
            vol.Required(
                CONF_UPDATE_INTERVAL_MINUTES,
                default=int(
                    _current(
                        CONF_UPDATE_INTERVAL_MINUTES, DEFAULT_UPDATE_INTERVAL_MINUTES
                    )
                ),
            )
        ] = UPDATE_INTERVAL_SELECTOR

        fields[
            vol.Required(
                CONF_WARNING_LANGUAGE,
                default=str(_current(CONF_WARNING_LANGUAGE, DEFAULT_WARNING_LANGUAGE)),
            )
        ] = WARNING_LANGUAGE_SELECTOR

        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
