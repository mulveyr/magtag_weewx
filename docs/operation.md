# Usage and operation

[Start here](../README.md) · [Settings](settings.md) · [Server checks](server.md)

## Browse the station

After a successful cold start the default view shows outdoor temperature, wind speed and today's rainfall. The highlighted footer identifies the active button. A title such as **Pressure 3/4** means the third page of a four-page group.

For a quick check of a passing shower, press **D** to see today's rain, the last hour, current rate and maximum rate today. Press **D** again for hourly bars. A third press gives totals for the last 24 hours, week, month and year. Press **A** to return to current conditions.

With fast navigation enabled, a brief LED pulse acknowledges a press. The board stays interactive for about 20 seconds after activity or a screen update. The e-paper panel needs time between refreshes. During that wait the program combines rapid taps and draws the final selection. A tap during network activity can be missed.

- **Tap** to select a group or advance one page. Within a running session the display can reuse readings for 120 seconds.
- **Hold** to force a new query without advancing. Keep holding for at least a second after the board wakes. Time spent booting does not count.
- **Release before sleep.** The board waits up to five seconds for release, then arms only released buttons. Firmware that rejects four wake pins can fall back to A and D, then timer only.

Timer wakes normally retain the selected page. With external slideshow enabled, each externally powered timer wake advances through the configured pages in A–D order.

## Read the numbers

**Queried** is the web server's HTTP response time. It can differ from the observation time. For example, a server can respond at 9:15 with an observation recorded at 8:50. If the station timestamp is present, that example exceeds the default 15-minute freshness limit. The clock on e-paper stays fixed until the next refresh.

| Display | Meaning and next step |
| --- | --- |
| `--` | The measurement is missing or unusable. Check the report field and sensor. A measured zero displays as zero. |
| `Stale data` | The station timestamp exceeds the configured age. Check WeeWX and LoopData generation. |
| `Offline` / `Last OK` | A request failed after a successful query. Displayed readings may be cached. Hold to retry. |
| `Query failed` | The query failed with no retained query stamp. Check Wi-Fi, server URL and serial output. |
| `Time unavailable` | The HTTP Date header is absent or unreadable. Check the server clock and web proxy. |
| `Weather alert` | A fresh NWS result contains an active event. Add the alerts page for event names. |
| `History unavailable` | The selected graph has no usable points. Check the Pi feed, archive binding and sensor columns. |
| `INDOOR STALE` / `No fresh indoor data` | No indoor snapshot passed the age and validity checks. Check the sensor receiver and its timestamps. |
| `Stream data stale` | The older available stream measurement is over an hour old or the feed marks it stale. |
| `RECHARGE` | Measured voltage is at or below the warning threshold. The footer shows volts, not a charge percentage. |

**Daily conditions** shows heat index at 80 °F or warmer, wind chill at 50 °F or colder with wind above 3 mph, and air temperature otherwise. Missing heat index or wind chill fields leave a blank value marked with dashes. Wind highs and lows use wind speed. The maximum gust is separate.

**Graphs** run oldest to newest. The Pi groups outdoor measurements into 24 completed hourly intervals for temperature, wind and rain. Pressure spans 48 hours in two-hour intervals. The wind line shows mean speed and dots show maximum gusts. Rain bars show totals. An empty interval breaks a line. The wind rose scales each direction to the busiest sector. The calm percentage counts calm samples separately.

**Stream gauge** shows stage in feet and flow in cubic feet per second. Each trend compares the newest reading with the earliest available reading within three hours of it. The displayed USGS time uses the earlier of the two latest timestamps when both exist.

## Understand power and scheduling

| Default profile | Day | Night, 23:00–08:00 |
| --- | ---: | ---: |
| Battery or unknown | 5 min | 30 min |
| External | 1 min | 5 min |

The delay starts after the update and any interactive window. The program can shorten a sleep to reach a schedule boundary. A daytime failure normally retries in 60 seconds. Nighttime retries respect the longer night interval.

On battery at or below 3.60 V, the default minimum sleep is one hour. This disables the interactive window, adaptive acceleration and light sleep. A confirmed USB host or forced external mode still displays a low-voltage warning but uses external timing. An inferred external supply loses priority when voltage is low.

Active weather can shorten a successful cycle to two minutes. Fresh alerts can shorten it to one minute. Neither rule lengthens an already shorter delay. See [adaptive settings](settings.md#adaptive-refresh) for thresholds.

## Diagnose a stalled display

1. Open the USB serial console and reset the MagTag. Check for `Set Wi-Fi` or `Check settings`. These startup conditions require editing the device settings and reloading.
2. Follow the log from Wi-Fi connection to the selected URL, query result, power profile and sleep delay. A compact-feed failure followed by a successful LoopData request explains why live readings work while graphs are missing.
3. If the hostname fails, try the server's LAN IPv4 address in both URLs. Confirm the same paths return JSON from another device. Run the [Pi diagnostics](server.md#verify-the-feed).
4. If the screen appears unchanged, check for `Display unchanged` in the log. A successful timer update can skip an identical frame. A manual refresh still repaints.
5. If only some buttons wake the board, check the reported wake count. If the screen stays offline, check for a scheduled deep sleep or watchdog reset. E-paper can retain an old image with no power.
