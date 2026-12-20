# Changelog

All notable changes to Dynamic Weather are documented in this file.

## [v1.2.0] - 2026-12-20

### Added
- **HACS packaging:** Added `hacs.json`, GitHub Actions validation (`hassfest`, `hacs/action`, and asset/translation checks), and standalone repository documentation.
- **Platinum quality scale:** Complete UI config, reconfigure, and options flows, typed `ConfigEntry.runtime_data`, privacy-redacted diagnostics, local brand icons (`256x256` and `512x512`), and full English and Danish translations.
- **Dynamic forecasts and Danish warnings:** Location-following Open-Meteo forecasts (hourly and daily), shared Danish MeteoAlarm / DMI CAP warning coordinator with local `DK001`–`DK008` polygon resolution, UV index sensor, and manual refresh button.
