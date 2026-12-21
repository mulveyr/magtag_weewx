#!/usr/bin/env bash
# Read-only systemd and HTTP diagnostics. Optional URL for another hostname.
set -euo pipefail
if [[ $# -gt 1 ]]; then echo "Usage: bash pi/check.sh [feed-url]" >&2; exit 2; fi
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    echo "Usage: bash pi/check.sh [feed-url]"
    exit 0
fi
url="${1:-http://pi4.local/weewx/loopdata/magtag.json}"
echo "== Timer =="
systemctl list-timers --all magtag-feed.timer --no-pager || true
echo "== Most recent service status =="
systemctl show magtag-feed.service -p ActiveState -p Result -p ExecMainStatus --no-pager || true
echo "== HTTP feed =="
/usr/bin/python3 - "$url" <<'PY'
import datetime, json, sys, time
from urllib.request import urlopen
try:
    with urlopen(sys.argv[1], timeout=10) as response:
        data=json.load(response)
except Exception as exc:
    print("Unable to read feed:",exc,file=sys.stderr)
    sys.exit(1)
bad=False
schema=data.get("schema")
print("Schema:",schema)
if schema!="magtag-weather-1":
    print("ERROR: unexpected schema"); bad=True
try:
    generated=int(data["generated_at"])
    age=int(time.time())-generated
    print("Generated:",datetime.datetime.fromtimestamp(generated).astimezone().isoformat(),"age:",age,"seconds")
    if not -120<=age<=240:
        print("WARNING: feed is stale or server clock is incorrect"); bad=True
except (KeyError,TypeError,ValueError,OverflowError):
    print("ERROR: invalid generation timestamp"); bad=True
history=data.get("history") or {}
print("History (populated / expected):")
for series in ("temp","pressure","wind","gust","rain"):
    values=history.get(series)
    n=sum(v is not None for v in values) if isinstance(values,list) else 0
    print(" ",series, str(n)+"/24")
    if n==0:
        print("   WARNING: no historical measurements"); bad=True
stream=data.get("stream") or {}
print("USGS:", stream.get("site","unavailable"), "stage:",stream.get("height"), "discharge:",stream.get("flow"), "stale:",stream.get("stale","unknown"))
print("NWS alert data:", "available" if data.get("alerts_fresh") else "not configured/unavailable")
if bad:
    print("Check: sudo journalctl -u magtag-feed.service -n 50 --no-pager")
sys.exit(int(bad))
PY
