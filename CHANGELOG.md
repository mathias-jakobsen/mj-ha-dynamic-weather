# Changelog

All notable changes to Dynamic Weather are documented in this file.

## [v1.3.0] - 2026-12-29

### Added
- **Per-user multilingual weather warning attributes:** Included all available CAP language variants (`da`, `en`, etc.) in a `translations` dictionary on each entry of the `warnings` attribute on the weather warning binary sensor so dashboards and multi-user households can render warnings in each user's language while preserving full backwards compatibility.

### Improved
- **Home Assistant Platinum quality and categories:** Added offline unit test coverage completing Platinum `quality_scale.yaml` rules, added official Home Assistant integration categories (`weather_alerts.forecasts`, `weather_alerts.public_warnings`), and standardized GitHub documentation.

### Fixed
- **Immediate initial weather fetch on dynamic locations:** Skipped the 30-second movement debounce when a dynamic location receives its first coordinates after startup so conditions and forecasts populate right away.
- **Native coordinator forecast subscriptions:** Implemented native hourly and daily forecast callbacks on the weather entity so forecast subscribers receive live pushes automatically on every coordinator update.

## [v1.3.0-beta02] - 2026-12-21

### Fixed
- **Immediate initial weather fetch on dynamic entities:** Skipped the 30-second movement debounce when a dynamic location receives its very first coordinates after Home Assistant startup so weather conditions and forecasts populate immediately (keeping the 30-second debounce for subsequent GPS movement).
- **Native coordinator forecast subscriptions:** Implemented `@callback _async_forecast_hourly` and `@callback _async_forecast_daily` on `SingleCoordinatorWeatherEntity` so Home Assistant forecast subscribers receive live pushes automatically on every coordinator update.

## [v1.3.0-beta01] - 2026-12-21

### Added
- **Per-user multilingual warning attributes:** Included all available CAP language variants (`da`, `en`, etc.) in a `translations` dictionary on each entry of the `warnings` attribute on `binary_sensor.<name>_weather_warning`, allowing dashboards and multi-user Home Assistant households to display Danish and English warning texts per logged-in user while keeping top-level fields backwards-compatible with the configured `warning_language`.

## [v1.2.0] - 2026-12-20

### Added
- **HACS packaging:** Added `hacs.json`, GitHub Actions validation (`hassfest`, `hacs/action`, and asset/translation checks), and standalone repository documentation.
- **Platinum quality scale:** Complete UI config, reconfigure, and options flows, typed `ConfigEntry.runtime_data`, privacy-redacted diagnostics, local brand icons (`256x256` and `512x512`), and full English and Danish translations.
- **Dynamic forecasts and Danish warnings:** Location-following Open-Meteo forecasts (hourly and daily), shared Danish MeteoAlarm / DMI CAP warning coordinator with local `DK001`–`DK008` polygon resolution, UV index sensor, and manual refresh button.
