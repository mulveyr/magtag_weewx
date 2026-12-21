"""Pure, CircuitPython-compatible scheduling helpers."""
import time
from weather_data import eastern_offset

def parse_clock(value):
    """HH:MM as minutes past local midnight."""
    parts = value.split(":")
    if len(parts) != 2 or len(parts[0]) != 2 or len(parts[1]) != 2:
        raise ValueError("Expected HH:MM (24-hour time)")
    hour, minute = int(parts[0]), int(parts[1])
    if not 0 <= hour < 24 or not 0 <= minute < 60:
        raise ValueError("Invalid time of day")
    return hour*60+minute

def parse_switch(value):
    value = str(value).lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise ValueError("Expected 0 or 1")

def in_night(minute, start, end):
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end

def offset(epoch, zone):
    return eastern_offset(epoch) if zone == "US/Eastern" else 0

def local_time(epoch, zone):
    return time.localtime(epoch + offset(epoch, zone)*3600)

def seconds_until(epoch, zone, boundary):
    """Seconds to next local HH:MM, accounting for DST for ordinary times."""
    tz = offset(epoch, zone)
    local = local_time(epoch, zone)
    elapsed = local.tm_hour*3600 + local.tm_min*60 + local.tm_sec
    wall = epoch + tz*3600 - elapsed + boundary*60
    if boundary*60 <= elapsed:
        wall += 86400
    # A boundary may use a different offset from the current instant.
    # Round-trip both Eastern offsets and take the first valid future time.
    possible = []
    for off in ((-4,-5) if zone == "US/Eastern" else (0,)):
        utc = wall - off*3600
        if utc > epoch and offset(utc, zone) == off:
            possible.append(utc-epoch)
    # If an unusual configured boundary falls in the skipped DST hour,
    # re-evaluate on a subsequent wake rather than inventing a wall time.
    return min(possible) if possible else None

def choose_delay(epoch, zone, start, end, day_seconds, night_seconds,
                 low_seconds, retry_seconds, low=False, failed=False,
                 night_hint=False):
    """Return (sleep seconds, overnight mode); nighttime/low never speed up retries."""
    if epoch is not None:
        local = local_time(epoch, zone)
        night = in_night(local.tm_hour*60+local.tm_min, start, end)
    else:
        night = bool(night_hint) and start != end

    def duration(n):
        base = retry_seconds if failed else day_seconds
        if n:
            base = max(base, day_seconds, night_seconds)
        if low:
            base = max(base, low_seconds)
        return max(60,base)

    delay = duration(night)
    # Recheck at the next schedule boundary rather than sleeping past it
    # when the normal cadence changes. Low-battery duration is a minimum:
    # don't shorten a low-battery sleep for a schedule boundary.
    if epoch is not None and start != end and not low and duration(not night) != delay:
        remaining = seconds_until(epoch,zone,end if night else start)
        if remaining is not None:
            delay = min(delay,max(60,remaining))
    return int(delay),night


def parse_power_mode(value):
    mode=str(value).strip().lower()
    if mode not in ("auto","external","battery"):
        raise ValueError("WEEWX_POWER_MODE must be auto, external, or battery")
    return mode

def select_power_profile(mode, usb_connected, day, night, external_day, external_night, low, inferred=False):
    """Return (day, night, battery throttling, source description).

    USB enum is evidence of a host connection, not a VBUS measurement.
    Inferred external power is a voltage heuristic, never confirmed USB.
    Low-battery protection still wins over inference.
    """
    if mode == "external":
        return external_day,external_night,False,"external (forced)"
    if mode == "auto" and usb_connected:
        return external_day,external_night,False,"USB host"
    if mode == "auto" and inferred and not low:
        return external_day,external_night,False,"external (inferred voltage)"
    return day,night,low,"battery (forced)" if mode=="battery" else "battery/unknown"


MAX_POWER_SAMPLES = 10
EMPTY_POWER_STATE = (False, ())
# Three-byte marker, inferred flag, sample count, up to ten uint16 mV values.
POWER_STATE_BYTES = 5 + 2*MAX_POWER_SAMPLES

def validate_power_thresholds(detect, release, stability, cycles):
    if not 2500 <= release < detect <= 4500:
        raise ValueError("External detection/release must satisfy 2500 <= release < detect <= 4500")
    if not 0 <= stability <= 250:
        raise ValueError("External stability must be 0-250 mV")
    if not 2 <= cycles <= MAX_POWER_SAMPLES:
        raise ValueError("External detection cycles must be 2-10")

def update_voltage_power(state, millivolts, enabled=True, detect=4150,
                         release=4100, stability=40, cycles=3):
    """Rolling consecutive wake readings with release hysteresis.
    A missing reading or disabled detection clears the guess.
    """
    if not enabled or millivolts is None or not 2500 <= millivolts <= 4500:
        return EMPTY_POWER_STATE
    inferred, old = state
    if inferred:
        if millivolts < release:
            return EMPTY_POWER_STATE
        return True, (millivolts,)
    if millivolts < detect:
        return EMPTY_POWER_STATE
    samples = tuple(old[-(cycles-1):]) + (millivolts,)
    # Keep only the latest consecutive readings whose range fits the band.
    while max(samples)-min(samples) > stability:
        samples = samples[1:]
    return len(samples)>=cycles, samples

def pack_power_state(state):
    inferred, samples = state
    samples=tuple(samples[-MAX_POWER_SAMPLES:])
    raw=bytearray(POWER_STATE_BYTES)
    raw[:3]=b"VP1"
    raw[3]=int(inferred)
    raw[4]=len(samples)
    for i,v in enumerate(samples):
        raw[5+2*i]=v>>8
        raw[6+2*i]=v&255
    return raw

def unpack_power_state(raw):
    if len(raw)!=POWER_STATE_BYTES or raw[:3]!=b"VP1":
        return EMPTY_POWER_STATE
    inferred,n=raw[3],raw[4]
    if inferred not in (0,1) or not 0<=n<=MAX_POWER_SAMPLES or (inferred and not n):
        return EMPTY_POWER_STATE
    samples=tuple((raw[5+2*i]<<8)|raw[6+2*i] for i in range(n))
    if any(not 2500<=v<=4500 for v in samples):
        return EMPTY_POWER_STATE
    return bool(inferred),samples
