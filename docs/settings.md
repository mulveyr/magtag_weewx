# MagTag settings

[README](../README.md) · [Operation](operation.md) · [Complete TOML example](../settings.example.toml)

Edit **CIRCUITPY/settings.toml** with a plain-text editor. Replace existing lines when using an example so each key appears once. Quote text, times and fractional thresholds. Use integers for seconds, milliseconds, millivolts and switches (1 on, 0 off). Save and reload the board.

## Network and observations

| Key | Default | Purpose |
| --- | --- | --- |
| CIRCUITPY_WIFI_SSID | required | Network name |
| CIRCUITPY_WIFI_PASSWORD | required | Network password |
| WEEWX_URL | `http://pi4.local/weewx/loopdata/loop-data.txt` | Direct LoopData JSON |
| WEEWX_MAGTAG_FEED_ENABLED | 1 | Try the compact feed first |
| WEEWX_MAGTAG_FEED_URL | sibling `magtag.json` | If omitted, derived from WEEWX_URL. The template sets both URLs explicitly. |
| WEEWX_FEED_MAX_AGE_SECONDS | 240 | Maximum compact feed generation age before fallback |
| WEEWX_STALE_SECONDS | 900 | Maximum station observation age before the stale warning |
| WEEWX_REPORT_UNITS | US | Units of generic report fields. US, METRIC or METRICWX. Explicit unit fields take precedence. Display uses US units. |
| WEEWX_TIMEZONE | US/Eastern | US/Eastern with daylight saving, or UTC. Used for display and night hours. |
| WEEWX_DNS_CACHE_SECONDS | 3600 | 0–86400. Zero disables local HTTP hostname caching. |

## Buttons and screens

Each group must contain at least one valid name. Use each name only once across all groups. The footer labels stay Current, Daily, Wind and Rain even when you move pages.

| Key | Default screen identifiers in order |
| --- | --- |
| WEEWX_BUTTON_A_SCREENS | current, atmosphere, air_quality, solar, air_compare, indoor, co2_graph, indoor_pm_graph |
| WEEWX_BUTTON_B_SCREENS | daily, temp_graph, pressure_graph, monthly |
| WEEWX_BUTTON_C_SCREENS | wind, wind_direction, wind_rose, wind_graph |
| WEEWX_BUTTON_D_SCREENS | rain, rain_graph, rain_totals, stream_gauge |

Add `alerts` for NWS event names, `voc_graph` for indoor VOC index history or `aqi_graph` for indoor AQI history. The [Pi guide](server.md) describes their sources.

For a station without indoor sensors, replace just the A line.

```toml
WEEWX_BUTTON_A_SCREENS = "current,atmosphere,air_quality,solar"
```

For direct LoopData with one page per button, use these five lines.

```toml
WEEWX_MAGTAG_FEED_ENABLED = 0
WEEWX_BUTTON_A_SCREENS = "current"
WEEWX_BUTTON_B_SCREENS = "daily"
WEEWX_BUTTON_C_SCREENS = "wind"
WEEWX_BUTTON_D_SCREENS = "rain"
```

| Key | Default | Effect |
| --- | --- | --- |
| WEEWX_BUTTON_WAKE | 1 | Enable button alarms during sleep |
| WEEWX_FAST_NAVIGATION | 1 | Enable tap/hold detection and interactive browsing. Zero shows a progress screen and performs one update per manual wake. |
| WEEWX_UPDATE_INDICATOR | led | Fast navigation feedback. Choose led, display or none. |
| WEEWX_BUTTON_LED_MAP | 3,2,1,0 | Physical light indices for A–D. Use a quoted permutation of 0–3. |
| WEEWX_MANUAL_CACHE_SECONDS | 120 | 0–3600. Reuse a successful query during a running session. Zero requests fresh data on each gesture. |
| WEEWX_NAVIGATION_WINDOW_SECONDS | 20 | 0–120. Zero closes the interactive window. |
| WEEWX_FORCE_REFRESH_HOLD_MS | 1000 | 250–5000 milliseconds measured while awake |
| WEEWX_SKIP_UNCHANGED_REFRESH | 1 | Allow identical successful automatic frames to skip repainting |
| WEEWX_EXTERNAL_SLIDESHOW | 0 | Advance on externally powered timer wakes |

## Sleep and power

Use positive refresh intervals of at least 60 seconds. Start and end are local 24-hour times. Equal times disable night scheduling.

| Key | Default | Effect |
| --- | --- | --- |
| WEEWX_SLEEP_MODE | deep | deep restarts the interpreter, light keeps it in memory, auto requests light on external power and deep on battery |
| WEEWX_POWER_MODE | auto | auto uses host detection and optional voltage inference. Choose battery or external to force a profile. |
| WEEWX_REFRESH_SECONDS | 300 | Battery day |
| WEEWX_NIGHT_START | 23:00 | First minute of night |
| WEEWX_NIGHT_END | 08:00 | First minute of day |
| WEEWX_NIGHT_REFRESH_SECONDS | 1800 | Battery night |
| WEEWX_EXTERNAL_REFRESH_SECONDS | 60 | External day |
| WEEWX_EXTERNAL_NIGHT_REFRESH_SECONDS | 300 | External night |
| WEEWX_RETRY_SECONDS | 60 | Failed update delay, subject to night and battery limits |
| WEEWX_LOW_BATTERY_MV | 3600 | Warning at or below this voltage, 2500–4500 mV |
| WEEWX_LOW_BATTERY_REFRESH_SECONDS | 3600 | Minimum delay during low-battery throttling |
| WEEWX_VOLTAGE_POWER_DETECTION | 1 | Allow inference when automatic mode sees no USB host |
| WEEWX_EXTERNAL_DETECT_MV | 4150 | Minimum voltage for each qualifying reading, at most 4500 mV |
| WEEWX_EXTERNAL_RELEASE_MV | 4100 | Drop inference below this threshold. At least 2500 mV and below detect. |
| WEEWX_EXTERNAL_STABILITY_MV | 40 | Maximum spread across qualifying samples, 0–250 mV |
| WEEWX_EXTERNAL_DETECT_CYCLES | 3 | Consecutive qualifying readings, 2–10 |

USB host detection can miss a wall charger. A full battery can also resemble external power. For an always-plugged-in display use `WEEWX_POWER_MODE = "external"` if desired. Switch back before relying on battery throttling.

## Adaptive refresh

| Key | Default | Effect |
| --- | --- | --- |
| WEEWX_ADAPTIVE_REFRESH | 1 | Allow active conditions to shorten sleep |
| WEEWX_ADAPTIVE_NIGHT | 1 | Also allow this during night hours |
| WEEWX_ACTIVE_REFRESH_SECONDS | 120 | Maximum delay during active weather |
| WEEWX_ALERT_REFRESH_SECONDS | 60 | Maximum delay during a fresh NWS alert |
| WEEWX_ACTIVE_RAIN_RATE | "0.01" | Current rainfall rate in inches/hour |
| WEEWX_ACTIVE_GUST_MPH | "20" | Current gust in mph |
| WEEWX_ACTIVE_TEMP_CHANGE_F | "5" | Difference between the past hour's high and low in °F |
| WEEWX_ACTIVE_PRESSURE_DROP_INHG | "0.08" | Barometer trend drop in inches of mercury |

Each threshold must be greater than zero and below 1000. The first matching condition wins in alert, rain, gust, temperature and pressure order. A known stale station timestamp suppresses station triggers. The alert check uses its own timestamp.

## Recovery and logging

| Key | Default | Effect |
| --- | --- | --- |
| WEEWX_WATCHDOG_SECONDS | 90 | Active-work reset timeout when supported. Zero disables it. Values 1–29 use 30 seconds. Maximum 512. |
| WEEWX_OFFLINE_DEEP_SLEEP | 1 | Force a clean deep wake after a failed query |
| WEEWX_LIGHT_SLEEP_MAX_CYCLES | 60 | Deep restart after this many light wakes. Range 0–10000. Zero disables periodic restarts. |
| WEEWX_TIMING_LOG | 1 | Print timing checkpoints over serial. Other diagnostics still print when disabled. |
