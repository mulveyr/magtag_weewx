# WeeWX and Raspberry Pi setup

[README](../README.md) · [Device settings](settings.md) · [Feed implementation](../pi/magtag_feed.py)

## Check LoopData first

The Pi service expects an existing WeeWX installation with LoopData and a web server. It reads a local JSON file and publishes a second file in the same web directory. The MagTag needs network access to the web server. Only the Pi needs database access.

1. Check that `/var/www/html/weewx/loopdata/loop-data.txt` contains JSON and updates as the station reports. Check that the corresponding web URL returns the same data.
2. If observations are missing, back up `/etc/weewx/weewx.conf`. Merge the relevant field groups from [weewx-scriptdata.conf](../pi/weewx-scriptdata.conf) into the existing **StdReport → ScriptData → LoopData → fields** section. Add only supported observations. Skip the `magtag_air` group without a MagTag Air receiver. Avoid duplicate sections.
3. After a configuration change, run `sudo systemctl restart weewx`. Check the new LoopData file before continuing.

The device accepts ScriptData, LoopDataReport and flat JSON fields. Explicit units such as `current.outTemp.degree_F.raw` simplify conversion. Supply `current.dateTime.unix_epoch.raw` for stale detection. Check that the web server sends a valid HTTP Date header.

## Install the compact feed

Copy the entire **pi/** directory to the WeeWX host. Run these commands from its parent directory.

```bash
sudo bash pi/install.sh
bash pi/check.sh http://localhost/weewx/loopdata/magtag.json
```

The installer checks for systemd and the default web directory. It uses apt when needed for Python 3, ConfigObj and PyMySQL. Use `--skip-apt` when dependencies are already installed. It installs the publisher under `/opt/magtag-feed`, installs two units under `/etc/systemd/system`, preserves an existing `/etc/default/magtag-feed`, enables the timer and starts a publication.

The bundled service runs as root with a read-only system filesystem and a writable LoopData directory. It uses a private temporary directory and hides home directories. For custom paths, review the installer's directory check, service ReadWritePaths and file permissions together. Keep the archive and configuration accessible to the service.

The timer requests a run 30 seconds after boot and approximately 60 seconds after each completed run. A successful one-shot service normally shows **inactive** between runs.

## Select the data sources

**Weather archive.** The publisher reads the active StdArchive binding from the WeeWX configuration. It supports SQLite and MariaDB/MySQL, including a configured remote host and port. Database credentials stay in WeeWX configuration. The publisher opens SQLite read-only and starts a read-only MySQL transaction. An unavailable archive can leave live readings working with empty history.

**Indoor air.** Live readings require the receiver's `current.mt*` fields, a timestamp and a clear stale flag. The default freshness limit is 150 seconds. Indoor history requires a `magtag_binding` pointing to the MariaDB/MySQL table `magtag_air` with WeeWX METRIC records. The publisher chooses the newer snapshot from the archive and live data. The receiver and its database schema are separate from this display project.

**Stream and alerts.** Edit `/etc/default/magtag-feed` with `sudoedit /etc/default/magtag-feed`. Keep one MAGTAG_FEED_ARGS assignment. This example selects Allen Creek and enables NWS polling. Replace the example zone with your station's forecast zone.

```sh
MAGTAG_FEED_ARGS="--site 04232050 --usgs-seconds 300 --nws-zone NYZ003 --alert-seconds 300"
```

To show event names, also append `,alerts` to a button group on the MagTag. The page displays a short list of names. It distinguishes an unavailable feed from a fresh result with no events.

| Option | Meaning |
| --- | --- |
| `--site`, `--stream-name` | Numeric USGS station ID including leading zeros and a display label. Defaults are 04232050 and Allen Creek. Change both together. |
| `--usgs-seconds`, `--no-usgs` | Poll every 300 seconds by default or disable stream retrieval |
| `--nws-zone`, `--alert-seconds` | No zone by default. When configured, poll every 300 seconds. |
| `--weewx-config` | Defaults to /etc/weewx/weewx.conf |
| `--database` | Explicit SQLite file override. Omit for automatic binding selection or MariaDB/MySQL. |
| `--loop-file`, `--output` | Input loop-data.txt and output magtag.json under /var/www/html/weewx/loopdata by default |

The publisher limits remote polling to at most once per minute for each source. It can retain a prior reading during a remote outage. The stream timestamp remains tied to the readings. Alert freshness expires after the longer of ten minutes and twice the alert polling interval.

After changing arguments, run `sudo systemctl restart magtag-feed.service`. The timer will continue using the saved options.

## Verify the feed

```bash
systemctl list-timers --all magtag-feed.timer
sudo journalctl -u magtag-feed.service -n 50 --no-pager
bash pi/check.sh http://localhost/weewx/loopdata/magtag.json
```

Expect schema `magtag-weather-1`, a recent generation timestamp and counts for five outdoor history series. The check flags ages over 240 seconds or more than 120 seconds in the future. It returns a failure if any outdoor series has zero populated buckets, including for absent sensors. Inspect the counts before diagnosing a service failure.

For an installed indoor receiver, also run `python3 pi/check_feeds.py /var/www/html/weewx/loopdata`. This checks both local files and expects indoor archive history. Skip it on outdoor-only systems.

Finally open the feed using the hostname or LAN address the MagTag will use. A successful localhost check alone cannot confirm Wi-Fi reachability. To stop automatic publication use `sudo systemctl disable --now magtag-feed.timer`. Set the device to direct LoopData mode if it should stop trying the compact feed.
