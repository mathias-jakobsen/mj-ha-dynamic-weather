"""Data update coordinators for Dynamic Weather and Danish MeteoAlarm warnings."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Any
import xml.etree.ElementTree as ET

import aiohttp

from homeassistant.components.weather import Forecast
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    AWARENESS_RANK_TO_LEVEL,
    CONF_DISTANCE_THRESHOLD_KM,
    CONF_MODE,
    CONF_TRACKED_ENTITY,
    CONF_UPDATE_INTERVAL_MINUTES,
    CONF_WARNING_LANGUAGE,
    CONF_ZONE_ENTITY,
    DANISH_REGIONS,
    DEFAULT_ALERTS_INTERVAL_MINUTES,
    DEFAULT_DISTANCE_THRESHOLD_KM,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_FORECAST_HOURS,
    DEFAULT_MOVEMENT_DEBOUNCE_SECONDS,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
    DEFAULT_WARNING_LANGUAGE,
    DOMAIN,
    HTTP_TIMEOUT_SECONDS,
    HTTP_USER_AGENT,
    MAX_STALE_ALERTS_HOURS,
    MAX_STALE_WEATHER_HOURS,
    METEOALARM_DENMARK_ATOM_URL,
    MODE_DYNAMIC,
    OPEN_METEO_FORECAST_URL,
    REGION_OUTSIDE_DENMARK,
    WARNING_LANGUAGE_DA,
    WARNING_LANGUAGE_EN,
    WARNING_LEVEL_NONE,
    map_wmo_code_to_condition,
)
from .regions import (
    calculate_distance_km,
    resolve_danish_region_code,
    resolve_danish_region_enum,
)

_LOGGER = logging.getLogger(__name__)

ATOM_NAMESPACES: dict[str, str] = {
    "atom": "http://www.w3.org/2005/Atom",
    "cap": "urn:oasis:names:tc:emergency:cap:1.2",
}
CAP_NAMESPACE = "{urn:oasis:names:tc:emergency:cap:1.2}"


async def async_validate_open_meteo_connection(
    hass: HomeAssistant, latitude: float, longitude: float
) -> bool:
    """Verify connectivity to Open-Meteo for the supplied coordinates."""
    session = async_get_clientsession(hass)
    headers = {"User-Agent": HTTP_USER_AGENT}
    timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
    params = {
        "latitude": f"{latitude:.4f}",
        "longitude": f"{longitude:.4f}",
        "current": "temperature_2m",
        "forecast_days": "1",
    }
    try:
        async with session.get(
            OPEN_METEO_FORECAST_URL,
            params=params,
            headers=headers,
            timeout=timeout,
        ) as response:
            if response.status != 200:
                return False
            payload = await response.json()
            return isinstance(payload, dict) and "current" in payload
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        return False


@dataclass
class ParsedCapWarning:
    """Normalized representation of a single MeteoAlarm/DMI CAP warning."""

    identifier: str
    region_codes: list[str]
    level_rank: int
    level: str
    severity: str
    awareness_type: str
    onset: str | None
    expires: str | None
    expires_utc: datetime | None
    sent: str | None
    translations: dict[str, dict[str, str]] = field(default_factory=dict)

    def to_localized_dict(self, language_code: str) -> dict[str, Any]:
        """Serialize this warning using the preferred language plus all CAP translations."""
        localized = (
            self.translations.get(language_code)
            or self.translations.get(WARNING_LANGUAGE_EN)
            or self.translations.get(WARNING_LANGUAGE_DA)
            or {}
        )
        serialized_translations: dict[str, dict[str, str]] = {
            lang_code: {
                "headline": fields.get("headline", ""),
                "event": fields.get("event", ""),
                "description": fields.get("description", ""),
                "impacts": fields.get("impacts", ""),
                "instruction": fields.get("instruction", ""),
            }
            for lang_code, fields in self.translations.items()
        }
        return {
            "id": self.identifier,
            "headline": localized.get("headline", ""),
            "event": localized.get("event", ""),
            "level": self.level,
            "level_rank": self.level_rank,
            "severity": self.severity,
            "type": self.awareness_type,
            "onset": self.onset,
            "expires": self.expires,
            "description": localized.get("description", ""),
            "impacts": localized.get("impacts", ""),
            "instruction": localized.get("instruction", ""),
            "translations": serialized_translations,
        }


@dataclass
class DynamicWeatherData:
    """Weather and geographic state for a single Dynamic Weather config entry."""

    latitude: float | None = None
    longitude: float | None = None
    region_code: str | None = None
    region_enum: str = REGION_OUTSIDE_DENMARK
    current: dict[str, Any] = field(default_factory=dict)
    uv_index: float | None = None
    hourly_forecast: list[Forecast] = field(default_factory=list)
    daily_forecast: list[Forecast] = field(default_factory=list)
    last_weather_fetch_utc: datetime | None = None


def _parse_iso_to_utc(timestamp_text: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime."""
    if not timestamp_text:
        return None
    parsed = dt_util.parse_datetime(timestamp_text)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _parse_awareness_level(raw_value: str | None) -> tuple[int, str]:
    """Parse CAP awareness_level (e.g. '2; yellow; Moderate') into (rank, level)."""
    if not raw_value:
        return (1, WARNING_LEVEL_NONE)
    parts = [part.strip() for part in raw_value.split(";")]
    try:
        rank = int(parts[0])
    except (ValueError, IndexError):
        return (1, WARNING_LEVEL_NONE)
    level = AWARENESS_RANK_TO_LEVEL.get(rank, WARNING_LEVEL_NONE)
    return (rank, level)


def _parse_awareness_type(raw_value: str | None) -> str:
    """Parse CAP awareness_type (e.g. '2; snow-ice') into a clean descriptor."""
    if not raw_value:
        return "unknown"
    parts = [part.strip() for part in raw_value.split(";")]
    if len(parts) >= 2 and parts[1]:
        return parts[1].lower()
    return parts[0].lower()


def _parse_cap_xml(xml_text: str) -> ParsedCapWarning | None:
    """Parse a MeteoAlarm/DMI CAP 1.2 XML alert payload."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as err:
        _LOGGER.debug("Failed to parse CAP XML payload: %s", err)
        return None

    status = (root.findtext(f"{CAP_NAMESPACE}status") or "").strip()
    message_type = (root.findtext(f"{CAP_NAMESPACE}msgType") or "").strip()
    if status != "Actual" or message_type == "Cancel":
        return None

    identifier = (root.findtext(f"{CAP_NAMESPACE}identifier") or "").strip()
    sent = (root.findtext(f"{CAP_NAMESPACE}sent") or "").strip() or None
    if not identifier:
        return None

    info_elements = root.findall(f"{CAP_NAMESPACE}info")
    if not info_elements:
        return None

    translations: dict[str, dict[str, str]] = {}
    region_codes: list[str] = []
    highest_rank = 1
    highest_level = WARNING_LEVEL_NONE
    severity = "Unknown"
    awareness_type = "unknown"
    onset: str | None = None
    expires: str | None = None

    for info in info_elements:
        raw_language = (info.findtext(f"{CAP_NAMESPACE}language") or "en").strip().lower()
        if raw_language.startswith("da"):
            language_key = WARNING_LANGUAGE_DA
        elif raw_language.startswith("en") or not raw_language:
            language_key = WARNING_LANGUAGE_EN
        else:
            language_key = raw_language.split("-", 1)[0]

        parameters: dict[str, str] = {}
        for param in info.findall(f"{CAP_NAMESPACE}parameter"):
            param_name = (param.findtext(f"{CAP_NAMESPACE}valueName") or "").strip()
            param_value = (param.findtext(f"{CAP_NAMESPACE}value") or "").strip()
            if param_name:
                parameters[param_name] = param_value

        rank, level = _parse_awareness_level(parameters.get("awareness_level"))
        if rank > highest_rank:
            highest_rank = rank
            highest_level = level

        if awareness_type == "unknown" and "awareness_type" in parameters:
            awareness_type = _parse_awareness_type(parameters["awareness_type"])

        info_severity = (info.findtext(f"{CAP_NAMESPACE}severity") or "").strip()
        if info_severity and severity == "Unknown":
            severity = info_severity

        if onset is None:
            onset = (info.findtext(f"{CAP_NAMESPACE}onset") or "").strip() or None
        if expires is None:
            expires = (info.findtext(f"{CAP_NAMESPACE}expires") or "").strip() or None

        for area in info.findall(f"{CAP_NAMESPACE}area"):
            for geocode in area.findall(f"{CAP_NAMESPACE}geocode"):
                value_name = (geocode.findtext(f"{CAP_NAMESPACE}valueName") or "").strip()
                value = (geocode.findtext(f"{CAP_NAMESPACE}value") or "").strip().upper()
                if value_name == "EMMA_ID" and value in DANISH_REGIONS:
                    if value not in region_codes:
                        region_codes.append(value)

        translations[language_key] = {
            "headline": (info.findtext(f"{CAP_NAMESPACE}headline") or "").strip(),
            "event": (info.findtext(f"{CAP_NAMESPACE}event") or "").strip(),
            "description": (info.findtext(f"{CAP_NAMESPACE}description") or "").strip(),
            "impacts": parameters.get("impacts", ""),
            "instruction": (info.findtext(f"{CAP_NAMESPACE}instruction") or "").strip(),
        }

    # Ignore non-warnings (green / level 1) or alerts outside Danish land regions
    if highest_rank < 2 or not region_codes:
        return None

    return ParsedCapWarning(
        identifier=identifier,
        region_codes=region_codes,
        level_rank=highest_rank,
        level=highest_level,
        severity=severity,
        awareness_type=awareness_type,
        onset=onset,
        expires=expires,
        expires_utc=_parse_iso_to_utc(expires),
        sent=sent,
        translations=translations,
    )


class MeteoAlarmDenmarkCoordinator(
    DataUpdateCoordinator[dict[str, list[ParsedCapWarning]]]
):
    """Shared coordinator fetching active MeteoAlarm/DMI CAP warnings for Denmark."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the shared Denmark weather warnings coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_meteoalarm_denmark",
            update_interval=timedelta(minutes=DEFAULT_ALERTS_INTERVAL_MINUTES),
        )
        self._cap_cache: dict[str, ParsedCapWarning | None] = {}
        self._last_success_utc: datetime | None = None
        self._is_unavailable_logged = False

    def _is_cache_fresh(self) -> bool:
        """Return True if cached alerts are still within the allowed stale window."""
        if self.data is None or self._last_success_utc is None:
            return False
        age = dt_util.utcnow() - self._last_success_utc
        return age <= timedelta(hours=MAX_STALE_ALERTS_HOURS)

    def _handle_fetch_failure(self, reason: str) -> dict[str, list[ParsedCapWarning]]:
        """Log unavailability once and either serve fresh cache or raise UpdateFailed."""
        if not self._is_unavailable_logged:
            _LOGGER.warning("MeteoAlarm Denmark feed unavailable: %s", reason)
            self._is_unavailable_logged = True

        if self._is_cache_fresh() and self.data is not None:
            return self._prune_expired_warnings(self.data)

        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="meteoalarm_connection_error",
            translation_placeholders={"error": reason},
        )

    async def _async_update_data(self) -> dict[str, list[ParsedCapWarning]]:
        """Fetch active Denmark CAP warnings from MeteoAlarm."""
        session = async_get_clientsession(self.hass)
        headers = {"User-Agent": HTTP_USER_AGENT}
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)

        try:
            async with session.get(
                METEOALARM_DENMARK_ATOM_URL, headers=headers, timeout=timeout
            ) as response:
                if response.status != 200:
                    return self._handle_fetch_failure(f"HTTP {response.status}")
                atom_text = await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            return self._handle_fetch_failure(str(err))

        try:
            atom_root = ET.fromstring(atom_text)
        except ET.ParseError as err:
            return self._handle_fetch_failure(f"Invalid XML: {err}")

        entries = atom_root.findall("atom:entry", ATOM_NAMESPACES)
        active_identifiers: set[str] = set()
        cap_requests: list[tuple[str, str]] = []

        for entry in entries:
            identifier = (
                entry.findtext("cap:identifier", namespaces=ATOM_NAMESPACES) or ""
            ).strip()
            cap_url: str | None = None
            for link in entry.findall("atom:link", ATOM_NAMESPACES):
                if link.attrib.get("type") == "application/cap+xml":
                    cap_url = link.attrib.get("href")
                    break

            if not identifier or not cap_url:
                continue

            active_identifiers.add(identifier)
            if identifier not in self._cap_cache:
                cap_requests.append((identifier, cap_url))

        if cap_requests:
            fetch_tasks = [
                self._async_fetch_cap_xml(session, headers, timeout, identifier, cap_url)
                for identifier, cap_url in cap_requests
            ]
            await asyncio.gather(*fetch_tasks)

        for cached_identifier in list(self._cap_cache):
            if cached_identifier not in active_identifiers:
                del self._cap_cache[cached_identifier]

        now_utc = dt_util.utcnow()
        warnings_by_region: dict[str, list[ParsedCapWarning]] = {
            region_code: [] for region_code in DANISH_REGIONS
        }

        for identifier in active_identifiers:
            warning = self._cap_cache.get(identifier)
            if warning is None:
                continue
            if warning.expires_utc is not None and warning.expires_utc <= now_utc:
                continue
            for region_code in warning.region_codes:
                if region_code in warnings_by_region:
                    warnings_by_region[region_code].append(warning)

        for region_warnings in warnings_by_region.values():
            region_warnings.sort(
                key=lambda item: (-item.level_rank, item.onset or "")
            )

        self._last_success_utc = now_utc
        if self._is_unavailable_logged:
            _LOGGER.info("MeteoAlarm Denmark feed connection restored")
            self._is_unavailable_logged = False

        return warnings_by_region

    async def _async_fetch_cap_xml(
        self,
        session: aiohttp.ClientSession,
        headers: dict[str, str],
        timeout: aiohttp.ClientTimeout,
        identifier: str,
        cap_url: str,
    ) -> None:
        """Fetch and parse a single CAP XML file and store it in the local cache."""
        try:
            async with session.get(cap_url, headers=headers, timeout=timeout) as response:
                if response.status != 200:
                    _LOGGER.debug(
                        "CAP XML URL %s returned HTTP %s", cap_url, response.status
                    )
                    return
                xml_text = await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.debug("Failed to fetch CAP XML %s: %s", cap_url, err)
            return

        self._cap_cache[identifier] = _parse_cap_xml(xml_text)

    @staticmethod
    def _prune_expired_warnings(
        warnings_by_region: dict[str, list[ParsedCapWarning]]
    ) -> dict[str, list[ParsedCapWarning]]:
        """Remove expired warnings from a cached region dictionary."""
        now_utc = dt_util.utcnow()
        return {
            region_code: [
                warning
                for warning in warning_list
                if warning.expires_utc is None or warning.expires_utc > now_utc
            ]
            for region_code, warning_list in warnings_by_region.items()
        }

    def get_active_warnings(
        self, region_code: str | None
    ) -> list[ParsedCapWarning]:
        """Return currently active warnings for a Danish region code."""
        if not region_code or not self.data:
            return []
        region_warnings = self.data.get(region_code.upper(), [])
        now_utc = dt_util.utcnow()
        return [
            warning
            for warning in region_warnings
            if warning.expires_utc is None or warning.expires_utc > now_utc
        ]


def resolve_effective_warning_language(
    hass: HomeAssistant, configured_language: str
) -> str:
    """Resolve the active warning text language ('da' or 'en')."""
    if configured_language == WARNING_LANGUAGE_DA:
        return WARNING_LANGUAGE_DA
    if configured_language == WARNING_LANGUAGE_EN:
        return WARNING_LANGUAGE_EN
    ha_language = (hass.config.language or "en").lower()
    if ha_language.startswith("da"):
        return WARNING_LANGUAGE_DA
    return WARNING_LANGUAGE_EN


class DynamicWeatherCoordinator(DataUpdateCoordinator[DynamicWeatherData]):
    """Coordinator managing weather forecasts and coordinates for one config entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the per-location weather coordinator."""
        self.entry = entry
        update_interval_minutes = int(
            self._get_config_value(
                CONF_UPDATE_INTERVAL_MINUTES, DEFAULT_UPDATE_INTERVAL_MINUTES
            )
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(minutes=update_interval_minutes),
        )
        self._last_fetched_latitude: float | None = None
        self._last_fetched_longitude: float | None = None
        self._unsub_state_listener: CALLBACK_TYPE | None = None
        self._unsub_debounce_timer: CALLBACK_TYPE | None = None
        self._is_unavailable_logged = False

    def _get_config_value(self, key: str, default: Any = None) -> Any:
        """Read a setting from entry options first, falling back to entry data."""
        if key in self.entry.options:
            return self.entry.options[key]
        return self.entry.data.get(key, default)

    @property
    def mode(self) -> str:
        """Return the tracking mode ('dynamic' or 'static')."""
        return str(self._get_config_value(CONF_MODE, MODE_DYNAMIC))

    @property
    def tracked_entity_id(self) -> str | None:
        """Return the tracked entity ID in dynamic mode, or zone entity in static mode."""
        if self.mode == MODE_DYNAMIC:
            value = self._get_config_value(CONF_TRACKED_ENTITY)
            return str(value) if value else None
        value = self._get_config_value(CONF_ZONE_ENTITY)
        return str(value) if value else None

    @property
    def distance_threshold_km(self) -> float:
        """Return the minimum distance movement in km before triggering a refresh."""
        return float(
            self._get_config_value(
                CONF_DISTANCE_THRESHOLD_KM, DEFAULT_DISTANCE_THRESHOLD_KM
            )
        )

    @property
    def warning_language(self) -> str:
        """Return the effective warning text language ('da' or 'en')."""
        configured = str(
            self._get_config_value(CONF_WARNING_LANGUAGE, DEFAULT_WARNING_LANGUAGE)
        )
        return resolve_effective_warning_language(self.hass, configured)

    def _resolve_coordinates(self) -> tuple[float | None, float | None]:
        """Resolve the current latitude and longitude for this entry."""
        source_entity_id = self.tracked_entity_id
        if source_entity_id:
            state = self.hass.states.get(source_entity_id)
            if state is not None:
                latitude = state.attributes.get("latitude")
                longitude = state.attributes.get("longitude")
                if latitude is not None and longitude is not None:
                    try:
                        return (float(latitude), float(longitude))
                    except (TypeError, ValueError):
                        pass

        stored_lat = self._get_config_value(CONF_LATITUDE)
        stored_lon = self._get_config_value(CONF_LONGITUDE)
        if stored_lat is not None and stored_lon is not None:
            return (float(stored_lat), float(stored_lon))

        if (
            self.data
            and self.data.latitude is not None
            and self.data.longitude is not None
        ):
            return (self.data.latitude, self.data.longitude)

        return (None, None)

    @callback
    def async_start_tracking(self) -> None:
        """Start listening to position changes on the tracked entity or zone."""
        source_entity_id = self.tracked_entity_id
        if not source_entity_id:
            return
        self._unsub_state_listener = async_track_state_change_event(
            self.hass,
            [source_entity_id],
            self._async_handle_entity_state_change,
        )

    @callback
    def async_stop_tracking(self) -> None:
        """Stop listening to position changes and cancel any pending debounce timer."""
        if self._unsub_state_listener is not None:
            self._unsub_state_listener()
            self._unsub_state_listener = None
        if self._unsub_debounce_timer is not None:
            self._unsub_debounce_timer()
            self._unsub_debounce_timer = None

    async def async_force_refresh(self) -> None:
        """Cancel any pending movement debounce timer and immediately fetch fresh data."""
        if self._unsub_debounce_timer is not None:
            self._unsub_debounce_timer()
            self._unsub_debounce_timer = None
        await self.async_refresh()

    @callback
    def _async_handle_entity_state_change(self, event: Event) -> None:
        """React to coordinate updates on the tracked person, device tracker, or zone."""
        new_state = event.data.get("new_state")
        if new_state is None:
            return

        raw_lat = new_state.attributes.get("latitude")
        raw_lon = new_state.attributes.get("longitude")
        if raw_lat is None or raw_lon is None:
            return

        try:
            new_lat = float(raw_lat)
            new_lon = float(raw_lon)
        except (TypeError, ValueError):
            return

        new_region_code = resolve_danish_region_code(new_lat, new_lon)
        new_region_enum = resolve_danish_region_enum(new_lat, new_lon)

        if self.data is not None:
            region_changed = self.data.region_enum != new_region_enum
            self.data.latitude = new_lat
            self.data.longitude = new_lon
            self.data.region_code = new_region_code
            self.data.region_enum = new_region_enum
            if region_changed:
                self.async_set_updated_data(self.data)

        is_initial_fetch = (
            self._last_fetched_latitude is None
            or self._last_fetched_longitude is None
        )
        should_fetch_weather = is_initial_fetch or (
            calculate_distance_km(
                self._last_fetched_latitude,
                self._last_fetched_longitude,
                new_lat,
                new_lon,
            )
            >= self.distance_threshold_km
        )

        if should_fetch_weather:
            if self._unsub_debounce_timer is not None:
                self._unsub_debounce_timer()
                self._unsub_debounce_timer = None
            if is_initial_fetch:
                self.hass.async_create_task(self.async_request_refresh())
            else:
                self._unsub_debounce_timer = async_call_later(
                    self.hass,
                    DEFAULT_MOVEMENT_DEBOUNCE_SECONDS,
                    self._async_debounced_refresh,
                )

    @callback
    def _async_debounced_refresh(self, _now: datetime) -> None:
        """Execute a weather refresh after the movement debounce period expires."""
        self._unsub_debounce_timer = None
        self.hass.async_create_task(self.async_request_refresh())

    def _is_weather_cache_fresh(self) -> bool:
        """Return True if cached weather data is still within the stale threshold."""
        if (
            self.data is None
            or not self.data.current
            or self.data.last_weather_fetch_utc is None
        ):
            return False
        age = dt_util.utcnow() - self.data.last_weather_fetch_utc
        return age <= timedelta(hours=MAX_STALE_WEATHER_HOURS)

    def _handle_weather_failure(
        self,
        reason: str,
        latitude: float,
        longitude: float,
        region_code: str | None,
        region_enum: str,
    ) -> DynamicWeatherData:
        """Log unavailability once and either retain fresh cache or raise UpdateFailed."""
        if not self._is_unavailable_logged:
            _LOGGER.warning(
                "Open-Meteo weather data unavailable for %s: %s",
                self.entry.title,
                reason,
            )
            self._is_unavailable_logged = True

        if self._is_weather_cache_fresh() and self.data is not None:
            self.data.latitude = latitude
            self.data.longitude = longitude
            self.data.region_code = region_code
            self.data.region_enum = region_enum
            return self.data

        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="open_meteo_connection_error",
            translation_placeholders={"location": self.entry.title, "error": reason},
        )

    async def _async_update_data(self) -> DynamicWeatherData:
        """Fetch current weather and hourly/daily forecasts from Open-Meteo."""
        latitude, longitude = self._resolve_coordinates()
        if latitude is None or longitude is None:
            _LOGGER.debug(
                "Coordinates not yet available for %s; awaiting entity state",
                self.entry.title,
            )
            return self.data or DynamicWeatherData()

        region_code = resolve_danish_region_code(latitude, longitude)
        region_enum = resolve_danish_region_enum(latitude, longitude)

        params = {
            "latitude": f"{latitude:.4f}",
            "longitude": f"{longitude:.4f}",
            "current": (
                "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
                "precipitation,weather_code,cloud_cover,pressure_msl,"
                "wind_speed_10m,wind_direction_10m,wind_gusts_10m"
            ),
            "hourly": (
                "temperature_2m,apparent_temperature,precipitation_probability,"
                "precipitation,weather_code,wind_speed_10m,wind_direction_10m,"
                "wind_gusts_10m,uv_index,relative_humidity_2m,pressure_msl,is_day"
            ),
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,"
                "apparent_temperature_max,apparent_temperature_min,"
                "precipitation_sum,precipitation_probability_max,"
                "wind_speed_10m_max,wind_gusts_10m_max,"
                "wind_direction_10m_dominant,uv_index_max"
            ),
            "wind_speed_unit": "ms",
            "timezone": "auto",
            "forecast_days": str(DEFAULT_FORECAST_DAYS),
        }

        session = async_get_clientsession(self.hass)
        headers = {"User-Agent": HTTP_USER_AGENT}
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)

        try:
            async with session.get(
                OPEN_METEO_FORECAST_URL,
                params=params,
                headers=headers,
                timeout=timeout,
            ) as response:
                if response.status != 200:
                    return self._handle_weather_failure(
                        f"HTTP {response.status}",
                        latitude,
                        longitude,
                        region_code,
                        region_enum,
                    )
                payload: dict[str, Any] = await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            return self._handle_weather_failure(
                str(err), latitude, longitude, region_code, region_enum
            )

        current = payload.get("current", {})
        hourly_raw = payload.get("hourly", {})
        daily_raw = payload.get("daily", {})
        utc_offset_seconds = int(payload.get("utc_offset_seconds", 0))
        local_tz = timezone(timedelta(seconds=utc_offset_seconds))

        current_uv_index, hourly_forecast = self._build_hourly_forecast(
            hourly_raw, current.get("time"), local_tz
        )
        daily_forecast = self._build_daily_forecast(daily_raw, local_tz)

        self._last_fetched_latitude = latitude
        self._last_fetched_longitude = longitude

        if self._is_unavailable_logged:
            _LOGGER.info(
                "Open-Meteo weather connection restored for %s", self.entry.title
            )
            self._is_unavailable_logged = False

        return DynamicWeatherData(
            latitude=latitude,
            longitude=longitude,
            region_code=region_code,
            region_enum=region_enum,
            current=current,
            uv_index=current_uv_index,
            hourly_forecast=hourly_forecast,
            daily_forecast=daily_forecast,
            last_weather_fetch_utc=dt_util.utcnow(),
        )

    @staticmethod
    def _build_hourly_forecast(
        hourly_raw: dict[str, list[Any]],
        current_time_text: str | None,
        local_tz: timezone,
    ) -> tuple[float | None, list[Forecast]]:
        """Transform Open-Meteo hourly arrays into Home Assistant Forecast dicts."""
        times = hourly_raw.get("time", [])
        if not times:
            return (None, [])

        current_hour_prefix = (
            f"{current_time_text[:13]}:00"
            if current_time_text and len(current_time_text) >= 13
            else None
        )

        start_index = 0
        if current_hour_prefix and current_hour_prefix in times:
            start_index = times.index(current_hour_prefix)

        uv_values = hourly_raw.get("uv_index", [])
        current_uv: float | None = None
        if start_index < len(uv_values) and uv_values[start_index] is not None:
            current_uv = round(float(uv_values[start_index]), 1)

        def _get_item(key: str, index: int) -> Any:
            values = hourly_raw.get(key, [])
            return values[index] if index < len(values) else None

        end_index = min(len(times), start_index + DEFAULT_FORECAST_HOURS)
        forecasts: list[Forecast] = []

        for index in range(start_index, end_index):
            raw_time = times[index]
            try:
                dt_obj = datetime.fromisoformat(raw_time).replace(tzinfo=local_tz)
                iso_time = dt_obj.isoformat()
            except ValueError:
                iso_time = raw_time

            is_day_value = _get_item("is_day", index)
            is_day = bool(is_day_value) if is_day_value is not None else True
            condition = map_wmo_code_to_condition(
                _get_item("weather_code", index), is_day=is_day
            )

            forecast_entry: Forecast = {
                "datetime": iso_time,
                "condition": condition,
                "native_temperature": _get_item("temperature_2m", index),
                "native_apparent_temperature": _get_item("apparent_temperature", index),
                "native_precipitation": _get_item("precipitation", index),
                "precipitation_probability": _get_item("precipitation_probability", index),
                "native_wind_speed": _get_item("wind_speed_10m", index),
                "wind_bearing": _get_item("wind_direction_10m", index),
                "native_wind_gust_speed": _get_item("wind_gusts_10m", index),
                "humidity": _get_item("relative_humidity_2m", index),
                "native_pressure": _get_item("pressure_msl", index),
                "uv_index": _get_item("uv_index", index),
            }
            forecasts.append(forecast_entry)

        return (current_uv, forecasts)

    @staticmethod
    def _build_daily_forecast(
        daily_raw: dict[str, list[Any]],
        local_tz: timezone,
    ) -> list[Forecast]:
        """Transform Open-Meteo daily arrays into Home Assistant Forecast dicts."""
        dates = daily_raw.get("time", [])
        if not dates:
            return []

        def _get_item(key: str, index: int) -> Any:
            values = daily_raw.get(key, [])
            return values[index] if index < len(values) else None

        forecasts: list[Forecast] = []
        for index, raw_date in enumerate(dates):
            try:
                dt_obj = datetime.fromisoformat(f"{raw_date}T12:00:00").replace(
                    tzinfo=local_tz
                )
                iso_date = dt_obj.isoformat()
            except ValueError:
                iso_date = raw_date

            condition = map_wmo_code_to_condition(
                _get_item("weather_code", index), is_day=True
            )

            forecast_entry: Forecast = {
                "datetime": iso_date,
                "condition": condition,
                "native_temperature": _get_item("temperature_2m_max", index),
                "native_templow": _get_item("temperature_2m_min", index),
                "native_apparent_temperature": _get_item(
                    "apparent_temperature_max", index
                ),
                "native_precipitation": _get_item("precipitation_sum", index),
                "precipitation_probability": _get_item(
                    "precipitation_probability_max", index
                ),
                "native_wind_speed": _get_item("wind_speed_10m_max", index),
                "native_wind_gust_speed": _get_item("wind_gusts_10m_max", index),
                "wind_bearing": _get_item("wind_direction_10m_dominant", index),
                "uv_index": _get_item("uv_index_max", index),
            }
            forecasts.append(forecast_entry)

        return forecasts
