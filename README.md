<img src="custom_components/dynamic_weather/brand/icon.png" alt="Dynamic Weather icon" width="64" height="64">

# Dynamic Weather

[![Latest release](https://img.shields.io/github/v/release/mathias-jakobsen/mj-ha-dynamic-weather)](https://github.com/mathias-jakobsen/mj-ha-dynamic-weather/releases)
[![Validate](https://github.com/mathias-jakobsen/mj-ha-dynamic-weather/actions/workflows/validate.yaml/badge.svg)](https://github.com/mathias-jakobsen/mj-ha-dynamic-weather/actions/workflows/validate.yaml)
[![License](https://img.shields.io/github/license/mathias-jakobsen/mj-ha-dynamic-weather)](LICENSE)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mathias-jakobsen&repository=mj-ha-dynamic-weather&category=integration)

Get accurate local weather forecasts wherever you are — following your phone or a fixed Home Assistant zone — alongside official Danish weather warnings from DMI / MeteoAlarm. Powered by Open-Meteo and CAP feeds with zero API keys required.

## Features

- **Follows you automatically (dynamic mode)**: Tracks any `person` or `device_tracker` entity and refreshes the forecast automatically when you travel beyond a configurable distance (with a 30-second debounce to filter GPS jitter).
- **Fixed locations (static mode)**: Track any Home Assistant `zone` or fixed map pin (for example Home, Work, or a vacation cottage).
- **Official Danish weather warnings**: Shares a single DMI / MeteoAlarm CAP feed across all entries, maps locations to `DK001`–`DK008` locally without external geocoding, and exposes all concurrent warnings without overwriting.
- **Hourly, daily, and UV forecasts**: Provides 48-hour hourly forecasts, 7-day daily forecasts, and a dedicated UV index sensor.
- **Full English and Danish support**: Complete English and Danish UI translations plus automatic warning text language matching Home Assistant (`auto`, `da`, or `en`).
- **Privacy-safe diagnostics**: Built-in diagnostics download with GPS coordinates automatically redacted.

## Installation

### Install with HACS (recommended)

1. Click the **Open in HACS** button above (or open **HACS -> Custom repositories** and add `https://github.com/mathias-jakobsen/mj-ha-dynamic-weather` with category **Integration**).
2. Search for **Dynamic Weather** in HACS and click **Download**.
3. Restart Home Assistant.
4. Go to **Settings -> Devices & services -> Add integration** and search for **Dynamic Weather**.

<details>
<summary>Manual installation</summary>

1. Copy `custom_components/dynamic_weather/` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant.
3. Go to **Settings -> Devices & services -> Add integration** and search for **Dynamic Weather**.

</details>

## Configuration

When adding a location, choose either **Dynamic** or **Static** mode:

- **Location mode**: `Dynamic` (follow a person or device tracker) or `Static` (fixed zone or map coordinates).
- **Person or device tracker** *(dynamic)*: Source entity providing `latitude` and `longitude`.
- **Zone or map coordinates** *(static)*: Existing Home Assistant zone or fixed map pin.
- **Minimum movement before weather refresh** *(dynamic)*: Distance in km before triggering an extra refresh (default `3.0 km`).
- **Weather update interval**: Polling interval in minutes (default `30 min`).
- **Warning text language**: `Automatic`, `Danish`, or `English`.

Existing entries can be updated anytime via **Configure** (options) or **Reconfigure** (tracked entity, zone, or coordinates) without recreating entities.

## Entities

Each configured location creates the following entities grouped under one service device:

| Platform | Entity | Purpose |
| :--- | :--- | :--- |
| `weather` | `<name>` | Current conditions plus hourly (48 hours) and daily (7 days) forecasts via `weather.get_forecasts`. |
| `binary_sensor` | `<name>_weather_warning` | `on` when at least one active yellow, orange, or red warning applies to the current Danish region, with full details in `warnings`. |
| `sensor` | `<name>_weather_warning_level` | Highest active warning level (`none`, `yellow`, `orange`, `red`). |
| `sensor` | `<name>_uv_index` | Current UV index measurement. |
| `sensor` | `<name>_weather_region` | Diagnostic region state (`dk001`–`dk008` or `outside_denmark`). |
| `button` | `<name>_refresh_weather` | Diagnostic button to immediately refresh both the Open-Meteo forecast and Danish weather warnings. |

## Data updates

- Weather forecasts poll Open-Meteo at the configured interval (default `30 minutes`) or when a tracked person moves beyond the distance threshold.
- Pressing `button.<name>_refresh_weather` cancels any pending movement debounce timer and immediately refreshes both the forecast and the shared Danish warning feed.
- Danish MeteoAlarm warnings poll the shared Atom feed every `10 minutes` and cache individual CAP XML files by warning ID.
- On transient network failures, outages are logged once and cached data is retained for up to `6 hours` (weather) or `2 hours` (warnings) before marking entities unavailable. Recovery is logged once.

## Known limitations

- Official MeteoAlarm warnings are scoped to Denmark's 8 land regions (`DK001`–`DK008`). Locations outside Denmark still receive full global Open-Meteo forecasts, while warning status safely reports `off` / `none`.
- Weather data is provided by Open-Meteo (CC BY 4.0) and DMI / MeteoAlarm (CC BY 4.0).

## Troubleshooting

- **Forecast does not update immediately after moving**: Dynamic mode waits 30 seconds after movement to filter GPS jitter and only refreshes once distance exceeds your configured threshold. Press `button.<name>_refresh_weather` to refresh immediately.
- **Inspecting region resolution or warnings**: Download diagnostics from the integration device page (coordinates are redacted automatically), or enable debug logging for `custom_components.dynamic_weather`.

## Removal

1. Go to **Settings -> Devices & services -> Dynamic Weather** and delete all entries.
2. Uninstall the integration in HACS (or delete `/config/custom_components/dynamic_weather/`) and restart Home Assistant.

## License

Licensed under the [MIT License](LICENSE).
