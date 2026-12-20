# Dynamic Weather

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mathias-jakobsen&repository=mj-ha-dynamic-weather&category=integration)

Custom Home Assistant integration providing location-aware weather forecasts via Open-Meteo (CC BY 4.0) and concurrent Danish weather warnings via DMI / MeteoAlarm CAP feeds (CC BY 4.0), with zero API keys and zero external dependencies.

## Features

- **Dynamic mode**: Follows any `person` or `device_tracker` entity, refreshing weather forecasts automatically when the entity moves beyond a configurable distance threshold (with a 30-second debounce to filter GPS jitter) or on a regular schedule.
- **Static mode**: Tracks any Home Assistant `zone` entity or fixed map coordinates.
- **Danish MeteoAlarm / DMI warnings**: Shares a single Denmark CAP/Atom feed coordinator across all entries, resolves `DK001`–`DK008` locally via point-in-polygon without external geocoding calls, and exposes all concurrent warnings without overwriting.
- **Automatic multi-language support**: Full English and Danish UI/entity/state translations (`en` and `da`), plus automatic DMI CAP warning text matching Home Assistant's language (`auto`, `da`, or `en`).
- **Privacy-aware diagnostics**: Built-in Home Assistant diagnostics download with GPS coordinates automatically redacted.

## Entities created per location

- `weather.<name>`: Current conditions plus hourly (48 hours) and daily (7 days) forecasts via `weather.get_forecasts`.
- `binary_sensor.<name>_weather_warning`: `on` when at least one active yellow, orange, or red warning applies to the current Danish region, with full details in `warnings`.
- `sensor.<name>_weather_warning_level`: Enum state (`none`, `yellow`, `orange`, `red`).
- `sensor.<name>_weather_region`: Diagnostic enum state (`dk001`–`dk008` or `outside_denmark`).
- `sensor.<name>_uv_index`: Current UV index measurement.
- `button.<name>_refresh_weather`: Diagnostic button to force an immediate refresh of both Open-Meteo weather forecasts and Danish MeteoAlarm warnings.

## Installation

### HACS (recommended)

1. Click the **Open in HACS** badge above, or open **HACS -> Custom repositories** in Home Assistant.
2. Add `https://github.com/mathias-jakobsen/mj-ha-dynamic-weather` with category **Integration**.
3. Search for **Dynamic Weather** in HACS and click **Download**.
4. Restart Home Assistant.
5. Go to **Settings -> Devices & services -> Add integration -> Dynamic Weather**.

### Manual installation

1. Copy `custom_components/dynamic_weather/` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant.
3. Go to **Settings -> Devices & services -> Add integration -> Dynamic Weather**.

## Configuration parameters

- **Location mode**: Dynamic (follow person/device tracker) or Static (fixed location/zone).
- **Person or device tracker** *(dynamic)*: Source entity providing `latitude` and `longitude`.
- **Zone or map coordinates** *(static)*: Existing zone entity or fixed map pin.
- **Minimum movement before weather refresh** *(dynamic)*: Distance in km before triggering an extra forecast refresh (default `3.0 km`).
- **Weather update interval**: Polling interval in minutes (default `30 min`).
- **Warning text language**: `Automatic`, `Danish`, or `English`.

Existing entries can be updated via **Configure** (options) or **Reconfigure** (tracked entity, zone, or coordinates) without recreating entities.

## Data updates and outage handling

- Weather forecasts poll Open-Meteo every configured interval (default 30 minutes) or after movement beyond the distance threshold.
- Pressing `button.<name>_refresh_weather` cancels any pending movement debounce timer and immediately refreshes both the location's Open-Meteo forecast (using current coordinates) and the shared Danish MeteoAlarm warning feed.
- Danish MeteoAlarm warnings poll the shared Atom feed every 10 minutes and cache individual CAP XML files by warning identifier.
- On transient network failures, outages are logged once and cached data is retained up to 6 hours (weather) or 2 hours (warnings) before marking entities unavailable. Recovery is logged once.

## Known limitations

- Official MeteoAlarm warnings are currently scoped to Denmark's 8 land regions (`DK001`–`DK008`). Locations outside Denmark still receive full global Open-Meteo forecasts, while warning status safely reports `off` / `none`.

## Troubleshooting

- Download diagnostics from the integration device page to inspect coordinator status, active warnings, and region resolution (coordinates are redacted automatically).
- Enable debug logging for `custom_components.dynamic_weather` in `configuration.yaml` to inspect CAP XML and Open-Meteo fetches.

## Removal

1. Go to **Settings -> Devices & services -> Dynamic Weather** and delete all entries.
2. Uninstall the integration in HACS (or remove `/config/custom_components/dynamic_weather/`) and restart Home Assistant.
