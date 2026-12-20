"""Constants for the Dynamic Weather integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "dynamic_weather"
PLATFORMS: list[Platform] = [
    Platform.WEATHER,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.BUTTON,
]

# Configuration and option keys
CONF_MODE = "mode"
CONF_TRACKED_ENTITY = "tracked_entity"
CONF_ZONE_ENTITY = "zone_entity"
CONF_DISTANCE_THRESHOLD_KM = "distance_threshold_km"
CONF_UPDATE_INTERVAL_MINUTES = "update_interval_minutes"
CONF_WARNING_LANGUAGE = "warning_language"

# Location tracking modes
MODE_DYNAMIC = "dynamic"
MODE_STATIC = "static"

# Warning text language options
WARNING_LANGUAGE_AUTO = "auto"
WARNING_LANGUAGE_DA = "da"
WARNING_LANGUAGE_EN = "en"

# Default settings
DEFAULT_DISTANCE_THRESHOLD_KM = 3.0
DEFAULT_UPDATE_INTERVAL_MINUTES = 30
DEFAULT_ALERTS_INTERVAL_MINUTES = 10
DEFAULT_MOVEMENT_DEBOUNCE_SECONDS = 30
DEFAULT_WARNING_LANGUAGE = WARNING_LANGUAGE_AUTO
DEFAULT_FORECAST_HOURS = 48
DEFAULT_FORECAST_DAYS = 7
MAX_STALE_WEATHER_HOURS = 6
MAX_STALE_ALERTS_HOURS = 2

# External API endpoints (free, no API key required)
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
METEOALARM_DENMARK_ATOM_URL = (
    "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-denmark"
)
HTTP_USER_AGENT = "HomeAssistant-DynamicWeather/1.0"
HTTP_TIMEOUT_SECONDS = 15

# Danish MeteoAlarm land region codes (EMMA_ID) and official Danish names
DANISH_REGIONS: dict[str, str] = {
    "DK001": "Nordjylland",
    "DK002": "Midt- og Vestjylland",
    "DK003": "Bornholm",
    "DK004": "Østjylland",
    "DK005": "Syd- og Sønderjylland",
    "DK006": "Fyn",
    "DK007": "Vest- og Sydsjælland samt Lolland-Falster",
    "DK008": "København og Nordsjælland",
}

REGION_OUTSIDE_DENMARK = "outside_denmark"
REGION_ENUM_OPTIONS: list[str] = [
    code.lower() for code in DANISH_REGIONS
] + [REGION_OUTSIDE_DENMARK]

# MeteoAlarm awareness level constants
WARNING_LEVEL_NONE = "none"
WARNING_LEVEL_YELLOW = "yellow"
WARNING_LEVEL_ORANGE = "orange"
WARNING_LEVEL_RED = "red"

WARNING_LEVEL_ENUM_OPTIONS: list[str] = [
    WARNING_LEVEL_NONE,
    WARNING_LEVEL_YELLOW,
    WARNING_LEVEL_ORANGE,
    WARNING_LEVEL_RED,
]

AWARENESS_LEVEL_RANK: dict[str, int] = {
    WARNING_LEVEL_NONE: 1,
    WARNING_LEVEL_YELLOW: 2,
    WARNING_LEVEL_ORANGE: 3,
    WARNING_LEVEL_RED: 4,
}

AWARENESS_RANK_TO_LEVEL: dict[int, str] = {
    1: WARNING_LEVEL_NONE,
    2: WARNING_LEVEL_YELLOW,
    3: WARNING_LEVEL_ORANGE,
    4: WARNING_LEVEL_RED,
}

# WMO weather interpretation codes mapped to Home Assistant weather conditions
# Reference: https://open-meteo.com/en/docs
WMO_CODE_TO_CONDITION: dict[int, str] = {
    0: "sunny",
    1: "partlycloudy",
    2: "partlycloudy",
    3: "cloudy",
    45: "fog",
    48: "fog",
    51: "rainy",
    53: "rainy",
    55: "rainy",
    56: "snowy-rainy",
    57: "snowy-rainy",
    61: "rainy",
    63: "rainy",
    65: "pouring",
    66: "snowy-rainy",
    67: "snowy-rainy",
    71: "snowy",
    73: "snowy",
    75: "snowy",
    77: "snowy",
    80: "rainy",
    81: "rainy",
    82: "pouring",
    85: "snowy",
    86: "snowy",
    95: "lightning",
    96: "lightning-rainy",
    99: "lightning-rainy",
}


def map_wmo_code_to_condition(
    weather_code: int | None, is_day: bool = True
) -> str | None:
    """Convert an Open-Meteo WMO weather code to a Home Assistant condition."""
    if weather_code is None:
        return None
    condition = WMO_CODE_TO_CONDITION.get(int(weather_code), "cloudy")
    if condition == "sunny" and not is_day:
        return "clear-night"
    return condition
