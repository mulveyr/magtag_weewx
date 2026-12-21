#!/usr/bin/env bash
# Install/upgrade the Pi-side feed on Debian/Raspberry Pi OS.
set -euo pipefail
usage() {
    cat <<'HELP'
Usage: sudo bash pi/install.sh [--skip-apt]

Installs or upgrades magtag-feed.service and magtag-feed.timer,
preserving /etc/default/magtag-feed, WeeWX config and archive data.
Install missing Python dependencies via apt-get unless --skip-apt.
Requires an existing WeeWX LoopData installation.
HELP
}
skip_apt=0
case "${1:-}" in
    "") ;;
    --help|-h) usage; exit 0 ;;
    --skip-apt) skip_apt=1; shift ;;
    *) usage >&2; exit 2 ;;
esac
if [[ $# -ne 0 ]]; then usage >&2; exit 2; fi
if [[ $EUID -ne 0 ]]; then
    echo "Run this installer with sudo." >&2
    exit 1
fi
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
for file in magtag_feed.py magtag-feed.service magtag-feed.timer magtag-feed.default; do
    [[ -r "$here/$file" ]] || { echo "Missing package file: $file" >&2; exit 1; }
done
command -v systemctl >/dev/null || { echo "systemd is required." >&2; exit 1; }
# The bundled unit restricts writes to this existing web directory.
if [[ ! -d /var/www/html/weewx/loopdata ]]; then
    echo "Missing /var/www/html/weewx/loopdata; install/configure LoopData first." >&2
    echo "For custom web directories, adapt the service ReadWritePaths before installing." >&2
    exit 1
fi
if [[ ! -r /etc/weewx/weewx.conf ]]; then
    echo "Note: the default WeeWX config is not readable. Configure --weewx-config if using a custom path."
fi
if [[ ! -r /var/www/html/weewx/loopdata/loop-data.txt ]]; then
    echo "Note: the default LoopData file is missing. Check your configured --loop-file."
fi
if ! /usr/bin/python3 -c 'import configobj, pymysql' >/dev/null 2>&1; then
    if (( skip_apt )); then
        echo "Missing dependencies; install python3, python3-configobj and python3-pymysql." >&2
        exit 1
    fi
    command -v apt-get >/dev/null || { echo "apt-get unavailable; install the Python dependencies manually." >&2; exit 1; }
    apt-get update
    apt-get install -y python3 python3-configobj python3-pymysql
fi
/usr/bin/python3 -c 'import configobj, pymysql'
# Syntax check without writing bytecode into the package.
"/usr/bin/python3" -c 'import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text())' "$here/magtag_feed.py"
install -d -m 0755 /opt/magtag-feed
install -m 0755 "$here/magtag_feed.py" /opt/magtag-feed/magtag_feed.py
install -m 0644 "$here/magtag-feed.service" "$here/magtag-feed.timer" /etc/systemd/system/
if [[ ! -e /etc/default/magtag-feed && ! -L /etc/default/magtag-feed ]]; then
    install -m 0644 "$here/magtag-feed.default" /etc/default/magtag-feed
    echo "Created /etc/default/magtag-feed."
else
    echo "Preserved /etc/default/magtag-feed."
    if grep -qE -- '(^|[[:space:]])--database([=[:space:]]|$)' /etc/default/magtag-feed; then
        echo "WARNING: existing --database overrides auto-detection with a SQLite path."
        echo "Remove that option manually if WeeWX now uses MariaDB/MySQL."
    fi
fi
systemctl daemon-reload
systemctl enable --now magtag-feed.timer
systemctl restart magtag-feed.service
systemctl list-timers --all magtag-feed.timer --no-pager
echo "MagTag feed installed. Check with: bash $here/check.sh"
echo "A oneshot service normally becomes inactive after successful publication."
