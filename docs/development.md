# Developer guide

[README](../README.md) · [Server setup](server.md) · [Settings](settings.md)

## Follow a button press

1. [code.py](../code.py) checks the wake alarm before importing the network and rendering modules. A manual wake can pulse the matching NeoPixel during startup.
2. [weather_navigation.py](../weather_navigation.py) debounces active-low inputs for 35 ms. A release emits a tap unless a hold already fired. The boot path handles the button that woke the board so the polling loop cannot count it twice.
3. [weather_extra.py](../weather_extra.py) maps a configured screen name to a stable page number. A different group starts at its first page. Repeated taps wrap within the current group.
4. The program reuses a recent successful query for a manual tap when available. A hold forces a request. [weather_dns.py](../weather_dns.py) retains one IPv4 address for a plain HTTP host and sends the original Host header. An address failure can retry the hostname once.
5. The compact response must use schema `magtag-weather-1` and pass the generation-age check. A failed compact request falls back to LoopData. [weather_data.py](../weather_data.py) builds the 19-field weather tuple. Additional observations, graphs and alert metadata live in a separate dictionary.
6. [weather_pages.py](../weather_pages.py) draws the selected layout using the glyphs and drawing functions in [weather_display.py](../weather_display.py). While the panel is busy, the interactive loop records further presses and draws the latest selection when permitted.
7. [weather_schedule.py](../weather_schedule.py) selects a power profile, resolves local schedule boundaries and applies retry and battery limits. The calling loop then checks for active weather, shuts down the radio and arms the alarms.

## State across wakes

Light sleep resumes the same interpreter with its graph data and monotonic cache timestamp. Deep sleep starts a fresh interpreter. The compact sleep record holds scalar readings, the successful query stamp, an estimated timer wake, night flag and page. Signature and DNS metadata fit when space permits. Power inference uses a separate sample buffer. A manual wake can precede the planned timer and cannot use that estimate as the current time.

A successful timer wake may skip an e-paper refresh when the frame signature matches. The signature includes the visible query stamp, status, battery, selected page and group layout. Failure to compute it causes a repaint. A display timeout forces deep sleep. The watchdog runs during active work when the board supports it.

## Understand the Pi feed

[magtag_feed.py](../pi/magtag_feed.py) filters LoopData fields, reads archive rows, adds optional observations and atomically replaces the output file. The service can publish live data even if history is unavailable. Keep these timestamps separate when debugging.

| Timestamp | What it measures |
| --- | --- |
| HTTP Date | Time of the web response used for the display clock |
| generated_at | When the publisher started building this compact feed |
| current.dateTime.unix_epoch.raw | Time of the station observation |
| current.mtDateTime.raw | Indoor sensor snapshot time |
| stream.observed_at | Earlier of the available latest stage and flow times |

Outdoor archive records mark the end of an interval. A reading stamped 10:00 belongs to the bucket ending at 10:00. The publisher converts each row from its WeeWX unit system before calculating means, gust maxima and rain totals. Empty buckets stay null. Indoor history uses a rolling 24-hour window and indoor daily statistics use midnight in the Pi's local time zone.

## Add a screen

Append its identifier and title to PAGE_IDS and TITLES in weather_extra.py. Keep the numeric ordering stable because the sleep record stores a page number. Add a compact title and rendering branch in weather_pages.py. If needed, update the Pi field list and parser, the ScriptData example and the settings template. Exercise the renderer with missing fields and the longest expected values. Keep all writes inside the 296 × 128 bitmap.

## Run the tests

Use Python 3.11 or newer on Linux, macOS or Windows with WSL. Run from the project root.

```bash
python3 tests/run.py
bash -n pi/install.sh
bash -n pi/check.sh
```

The [runner](../tests/run.py) starts each assertion script in a separate interpreter with UTC time and clean device settings. This isolates mocked board modules, clocks and environment changes. The tests use the standard library, a temporary SQLite archive and simulated MySQL connections. Expected outage messages in the simulated wake tests exercise recovery. Check the final pass line and exit status. The [GitHub workflow](../.github/workflows/tests.yml) runs the same checks.

On a real board, verify all four buttons, the hold gesture, a timer wake and recovery after temporarily losing the feed. Compare graph endpoints with the station archive. Test USB and battery separately. Check the service journal for the selected database and populated history buckets.
