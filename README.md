# MagTag WeeWX Weather Display

View your WeeWX station on an original Adafruit MagTag. The 296 × 128 e-paper display shows current conditions, daily extremes, wind, rainfall and history graphs. Four buttons switch between groups of screens. The display sleeps between updates and can refresh more often during active weather.

![Sixteen example MagTag screens showing current weather, graphs, wind, rain and stream conditions](docs/screens.png)

*Example layout with four pages per button. The default configuration also includes four indoor air pages under A.*

## Choose a setup

| Setup | What you get |
| --- | --- |
| **WeeWX with LoopData** | Live readings and summaries available in your station's JSON report. The MagTag can read this file directly. |
| **LoopData plus the included Pi service** | A smaller JSON feed, archive graphs, USGS stream readings and optional National Weather Service alerts. The service runs on the WeeWX host. |
| **Indoor monitoring** | Live air quality from an existing MagTag Air data source. Indoor graphs require its MariaDB/MySQL archive binding. |

The display has **20 default screens**. You can remove pages for sensors you don't have or enable three more for alerts, VOC history and indoor AQI history.

## Quick start

Use an original ESP32-S2 MagTag running [CircuitPython 11](https://circuitpython.org/board/adafruit_magtag_2.9_grayscale/), a USB data cable and Wi-Fi access to your WeeWX web server. The server examples assume WeeWX 5.6, [LoopData](https://chaunceygardiner.github.io/weewx-loopdata/field-reference.html) and a Debian-based Raspberry Pi.

1. Open your LoopData URL in a browser on the same network. The example is `http://pi4.local/weewx/loopdata/loop-data.txt`. Look for JSON containing fields such as `current.outTemp.degree_F.raw`. See the [server guide](docs/server.md) to configure the report and install the optional compact feed.
2. Connect the MagTag and back up its **CIRCUITPY** drive. Copy [settings.example.toml](settings.example.toml) to the drive root as **settings.toml**. Edit the device copy. Set the Wi-Fi credentials and change **both URLs** to your server. If you only have LoopData, set `WEEWX_MAGTAG_FEED_ENABLED = 0`.
3. Copy the two files in [lib/](lib/) into **CIRCUITPY/lib/**. Copy all seven `weather_*.py` files to the drive root. Copy [code.py](code.py) last. The server, tests and documentation stay on your computer.
4. Let the board reload or press Reset once after copying. Check the temperature and query time against your station. Tap **B** for daily conditions and **B** again for the temperature graph. With LoopData alone, the graph can show *History unavailable*.

Keep the device's settings.toml and the server's weewx.conf private. The example file contains placeholders. The web feed can include indoor measurements, so check who can access the configured web directory.

## Buttons

| Button | Default pages in order |
| --- | --- |
| A · Current | Current, atmosphere, air quality, daylight, indoor/outdoor comparison, indoor conditions, CO₂ history, indoor PM2.5 history |
| B · Daily | Daily conditions, temperature history, pressure history, monthly statistics |
| C · Wind | Wind extremes, direction, wind rose, wind and gust history |
| D · Rain | Rain, rain history, rain totals, stream gauge |

Tap a different button to open its first page. Tap the same button to advance, wrapping back to the start. Hold a button to refresh the current page. The default hold threshold is one second **after the board starts reading the button**.

## Documentation

- [Usage and operation](docs/operation.md) covers controls, status messages, graphs, power and troubleshooting.
- [Settings reference](docs/settings.md) includes screen identifiers, timing limits and configuration examples.
- [WeeWX and Pi setup](docs/server.md) covers the archive, systemd, indoor sensors, USGS and NWS.
- [Developer guide](docs/development.md) describes the algorithms and how to run the hardware-free tests.

The display embeds DejaVu glyphs and its own icons. See the [font license](FONT-LICENSE.txt) and [Adafruit library notices](support/licenses/).
