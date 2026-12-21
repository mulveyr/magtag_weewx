"""Original Adafruit MagTag, CircuitPython 11 — WeeWX weather display."""
# Do the smallest possible amount of work before acknowledging a button
# wake. Firmware boot and code.py compilation happen before this timestamp.
import time
BOOT_STARTED=time.monotonic()
import alarm
import board
import digitalio
import os

UPDATE_INDICATOR=str(os.getenv("WEEWX_UPDATE_INDICATOR") or "led").lower()
BUTTON_LED_MAP=(3,2,1,0)
TIMING_LOG=str(os.getenv("WEEWX_TIMING_LOG") if os.getenv("WEEWX_TIMING_LOG") is not None else 1).lower() in ("1","true","yes","on")
early_fast=os.getenv("WEEWX_FAST_NAVIGATION")
early_fast=early_fast is None or str(early_fast).lower() in ("1","true","yes","on")
led_map=os.getenv("WEEWX_BUTTON_LED_MAP")
if led_map is not None:
    try:
        mapping=tuple(int(v.strip()) for v in str(led_map).split(","))
        if len(mapping)!=4 or sorted(mapping)!=[0,1,2,3]:
            raise ValueError("Expected a permutation of 0,1,2,3")
        BUTTON_LED_MAP=mapping
    except (TypeError,ValueError):
        print("Invalid WEEWX_BUTTON_LED_MAP; using original MagTag mapping")

def timing(stage,started=None):
    if TIMING_LOG:
        now=time.monotonic()
        if started is None:
            print("Timing +%.3fs: %s"%(now-BOOT_STARTED,stage))
        else:
            print("Timing +%.3fs: %s (%.3fs)"%(now-BOOT_STARTED,stage,now-started))

def button_pins():
    return (board.BUTTON_A,board.BUTTON_B,board.BUTTON_C,board.BUTTON_D)

def disable_unused_peripherals():
    # NeoPixel power is active-low; speaker enable is active-high.
    pins = []
    for name, off in (("NEOPIXEL_POWER", True), ("SPEAKER_ENABLE", False)):
        try:
            pin = digitalio.DigitalInOut(getattr(board, name))
            pin.switch_to_output(value=off)
            pins.append(pin)
        except (AttributeError, ValueError) as exc:
            print("Peripheral power pin unavailable:", name, exc)
    return tuple(pins)

def flash_button(index,pins):
    if UPDATE_INDICATOR!="led": return False
    power=None; pixel=None
    try:
        import neopixel_write
        # The retained power output was created by disable_unused_peripherals.
        # The first element might be the speaker if the power output failed.
        if not pins or not hasattr(board,"NEOPIXEL"): return False
        power=pins[0]
        if getattr(power,"value",None) is not True: return False
        power.value=False
        try:
            pixel=digitalio.DigitalInOut(board.NEOPIXEL)
            pixel.switch_to_output(value=False)
            time.sleep(.005)
            data=bytearray(12)
            pixel_index=BUTTON_LED_MAP[index]
            data[pixel_index*3:pixel_index*3+3]=bytes((8,8,8))
            neopixel_write.neopixel_write(pixel,data)
            time.sleep(.045)
            neopixel_write.neopixel_write(pixel,bytes(12))
        finally:
            power.value=True
        return True
    except Exception as exc:
        print("Button LED unavailable:",repr(exc))
        return False
    finally:
        if pixel is not None: pixel.deinit()

# Hold the peripheral power pins off through the rest of startup and sleep.
# Reuse them in main rather than claiming GPIO twice.
BOOT_PINS=disable_unused_peripherals()
BOOT_MANUAL=isinstance(alarm.wake_alarm,alarm.pin.PinAlarm)
BOOT_BUTTON=None
EARLY_ACK=False
if BOOT_MANUAL:
    for index,pin in enumerate(button_pins()):
        if alarm.wake_alarm.pin==pin:
            BOOT_BUTTON=index
            break
    if BOOT_BUTTON is not None and early_fast and UPDATE_INDICATOR=="led":
        EARLY_ACK=flash_button(BOOT_BUTTON,BOOT_PINS)
        timing("Early LED acknowledgement" if EARLY_ACK else "Early LED unavailable")
timing("Wake: "+("button" if BOOT_MANUAL else "timer" if alarm.wake_alarm is not None else "cold start"))
IMPORT_STARTED=time.monotonic()

import gc
import analogio
import json
import displayio
import wifi
import socketpool
import adafruit_requests
from weather_data import read_all_weather, http_date, clock_text, EMPTY_WEATHER, FIELD_COUNT, RAIN_RATE_MAX, WIND_HIGH, WIND_LOW, WIND_HIGH_TIME, WIND_LOW_TIME, GUST, GUST_TIME, apparent
from weather_extra import (parse_groups, next_page, valid_page, TITLES, read_extra, adaptive_reason)
from weather_pages import render_screen, render_pending
from weather_navigation import ButtonGestures, cache_usable, frame_signature
from weather_dns import DNSCache
from weather_schedule import (parse_clock, parse_switch, choose_delay, parse_power_mode,
    select_power_profile, validate_power_thresholds, update_voltage_power,
    EMPTY_POWER_STATE, POWER_STATE_BYTES, pack_power_state, unpack_power_state)
timing("Application imports complete",IMPORT_STARTED)

URL = os.getenv("WEEWX_URL") or "http://pi4.local/weewx/loopdata/loop-data.txt"
FEED_URL = os.getenv("WEEWX_MAGTAG_FEED_URL") or URL.rsplit("/",1)[0]+"/magtag.json"
GROUPS=((0,),(1,),(2,),(3,))
FEED_ENABLED=True
ADAPTIVE=True
ADAPTIVE_NIGHT=True
ACTIVE_SECONDS, ALERT_SECONDS, STALE_SECONDS, FEED_MAX_AGE = 120,60,900,240
RAIN_THRESHOLD,GUST_THRESHOLD,TEMP_DELTA,PRESSURE_DELTA=.01,20.,5.,.08
SLIDESHOW=False
FAST_NAVIGATION=True
MANUAL_CACHE_SECONDS=120
NAVIGATION_WINDOW=20
FORCE_HOLD_MS=1000
SKIP_UNCHANGED=True
SLEEP_MODE="deep"
DNS_CACHE_SECONDS=3600
WATCHDOG_SECONDS=90
OFFLINE_DEEP_SLEEP=True
LIGHT_MAX_CYCLES=60
DISPLAY_TIMEOUT=30

# Keep the familiar daytime interval as the default; all scheduling knobs
# are ordinary top-level settings.toml values.
SETTINGS_ERROR = None
INTERVAL, NIGHT_INTERVAL, LOW_INTERVAL, RETRY = 300, 1800, 3600, 60
LOW_BATTERY_MV = 3600
BUTTON_WAKE = True
POWER_MODE = "auto"
VOLTAGE_DETECTION = True
DETECT_MV, RELEASE_MV, STABILITY_MV, DETECT_CYCLES = 4150, 4100, 40, 3
EXTERNAL_INTERVAL, EXTERNAL_NIGHT_INTERVAL = 60, 300
NIGHT_START, NIGHT_END = 23*60, 8*60
try:
    GROUPS=parse_groups(os.getenv)
    def switch(key,default):
        v=os.getenv(key)
        return parse_switch(default if v is None else v)
    FEED_ENABLED=switch("WEEWX_MAGTAG_FEED_ENABLED","1")
    ADAPTIVE=switch("WEEWX_ADAPTIVE_REFRESH","1")
    ADAPTIVE_NIGHT=switch("WEEWX_ADAPTIVE_NIGHT","1")
    SLIDESHOW=switch("WEEWX_EXTERNAL_SLIDESHOW","0")
    FAST_NAVIGATION=switch("WEEWX_FAST_NAVIGATION","1")
    SKIP_UNCHANGED=switch("WEEWX_SKIP_UNCHANGED_REFRESH","1")
    if UPDATE_INDICATOR not in ("led","display","none"):
        raise ValueError("Invalid update indicator")
    def bounded(key,default,minimum,maximum):
        raw=os.getenv(key)
        value=int(default if raw is None else raw)
        if not minimum<=value<=maximum: raise ValueError(key+" outside supported range")
        return value
    SLEEP_MODE=str(os.getenv("WEEWX_SLEEP_MODE") or "deep").lower()
    if SLEEP_MODE not in ("deep","light","auto"):
        raise ValueError("WEEWX_SLEEP_MODE must be deep, light or auto")
    DNS_CACHE_SECONDS=bounded("WEEWX_DNS_CACHE_SECONDS",3600,0,86400)
    WATCHDOG_SECONDS=bounded("WEEWX_WATCHDOG_SECONDS",90,0,512)
    OFFLINE_DEEP_SLEEP=switch("WEEWX_OFFLINE_DEEP_SLEEP","1")
    LIGHT_MAX_CYCLES=bounded("WEEWX_LIGHT_SLEEP_MAX_CYCLES",60,0,10000)
    MANUAL_CACHE_SECONDS=bounded("WEEWX_MANUAL_CACHE_SECONDS",120,0,3600)
    NAVIGATION_WINDOW=bounded("WEEWX_NAVIGATION_WINDOW_SECONDS",20,0,120)
    FORCE_HOLD_MS=bounded("WEEWX_FORCE_REFRESH_HOLD_MS",1000,250,5000)
    ACTIVE_SECONDS=max(60,int(os.getenv("WEEWX_ACTIVE_REFRESH_SECONDS") or 120))
    ALERT_SECONDS=max(60,int(os.getenv("WEEWX_ALERT_REFRESH_SECONDS") or 60))
    STALE_SECONDS=max(60,int(os.getenv("WEEWX_STALE_SECONDS") or 900))
    FEED_MAX_AGE=max(60,int(os.getenv("WEEWX_FEED_MAX_AGE_SECONDS") or 240))
    RAIN_THRESHOLD=float(os.getenv("WEEWX_ACTIVE_RAIN_RATE") or ".01")
    GUST_THRESHOLD=float(os.getenv("WEEWX_ACTIVE_GUST_MPH") or "20")
    TEMP_DELTA=float(os.getenv("WEEWX_ACTIVE_TEMP_CHANGE_F") or "5")
    PRESSURE_DELTA=float(os.getenv("WEEWX_ACTIVE_PRESSURE_DROP_INHG") or ".08")
    if not all(0<x<1000 for x in (RAIN_THRESHOLD,GUST_THRESHOLD,TEMP_DELTA,PRESSURE_DELTA)):
        raise ValueError("Adaptive thresholds must be positive")
    INTERVAL = max(60, int(os.getenv("WEEWX_REFRESH_SECONDS") or 300))
    NIGHT_INTERVAL = max(60, int(os.getenv("WEEWX_NIGHT_REFRESH_SECONDS") or 1800))
    LOW_INTERVAL = max(60, int(os.getenv("WEEWX_LOW_BATTERY_REFRESH_SECONDS") or 3600))
    RETRY = max(60, int(os.getenv("WEEWX_RETRY_SECONDS") or 60))
    POWER_MODE = parse_power_mode(os.getenv("WEEWX_POWER_MODE") or "auto")
    voltage_setting = os.getenv("WEEWX_VOLTAGE_POWER_DETECTION")
    VOLTAGE_DETECTION = parse_switch("1" if voltage_setting is None else voltage_setting)
    DETECT_MV = int(os.getenv("WEEWX_EXTERNAL_DETECT_MV") or 4150)
    RELEASE_MV = int(os.getenv("WEEWX_EXTERNAL_RELEASE_MV") or 4100)
    STABILITY_MV = int(os.getenv("WEEWX_EXTERNAL_STABILITY_MV") or 40)
    DETECT_CYCLES = int(os.getenv("WEEWX_EXTERNAL_DETECT_CYCLES") or 3)
    validate_power_thresholds(DETECT_MV, RELEASE_MV, STABILITY_MV, DETECT_CYCLES)
    EXTERNAL_INTERVAL = max(60,int(os.getenv("WEEWX_EXTERNAL_REFRESH_SECONDS") or 60))
    EXTERNAL_NIGHT_INTERVAL = max(60,int(os.getenv("WEEWX_EXTERNAL_NIGHT_REFRESH_SECONDS") or 300))
    LOW_BATTERY_MV = int(os.getenv("WEEWX_LOW_BATTERY_MV") or 3600)
    if not 2500 <= LOW_BATTERY_MV <= 4500:
        raise ValueError("WEEWX_LOW_BATTERY_MV outside usable voltage range")
    button_setting = os.getenv("WEEWX_BUTTON_WAKE")
    BUTTON_WAKE = parse_switch("1" if button_setting is None else button_setting)
    NIGHT_START = parse_clock(os.getenv("WEEWX_NIGHT_START") or "23:00")
    NIGHT_END = parse_clock(os.getenv("WEEWX_NIGHT_END") or "08:00")
except (ValueError, TypeError, OverflowError) as exc:
    SETTINGS_ERROR = str(exc)
UNITS = (os.getenv("WEEWX_REPORT_UNITS") or "US").upper()
ZONE = os.getenv("WEEWX_TIMEZONE") or "US/Eastern"
SSID = os.getenv("CIRCUITPY_WIFI_SSID")
PASSWORD = os.getenv("CIRCUITPY_WIFI_PASSWORD")
DNS_CACHE=DNSCache(DNS_CACHE_SECONDS)
ACTIVE_POOL=None
WATCHDOG=None
WATCHDOG_MODE=None
if WATCHDOG_SECONDS:
    try:
        import microcontroller
        from watchdog import WatchDogMode
        WATCHDOG=microcontroller.watchdog
        WATCHDOG_MODE=WatchDogMode.RESET
        if microcontroller.cpu.reset_reason==microcontroller.ResetReason.WATCHDOG:
            print("Recovered from watchdog reset")
    except (ImportError,AttributeError,RuntimeError) as exc:
        print("Watchdog unavailable:",repr(exc))

def watchdog_start():
    global WATCHDOG
    if WATCHDOG is None: return
    try:
        WATCHDOG.timeout=max(30,WATCHDOG_SECONDS)
        WATCHDOG.mode=WATCHDOG_MODE
        WATCHDOG.feed()
    except (ValueError,RuntimeError,NotImplementedError,AttributeError) as exc:
        print("Watchdog setup unavailable:",repr(exc))
        WATCHDOG=None

def watchdog_feed():
    if WATCHDOG is not None: WATCHDOG.feed()

def watchdog_pause():
    if WATCHDOG is not None:
        WATCHDOG.mode=None

def wait_for_display(cooldown=False):
    deadline=time.monotonic()+DISPLAY_TIMEOUT
    while display.busy or (cooldown and display.time_to_refresh>0):
        if time.monotonic()>=deadline:
            raise RuntimeError("E-paper busy/cooldown timeout")
        time.sleep(.1)
    if cooldown: time.sleep(.3)


display = board.DISPLAY
# Use the landscape orientation initialized by the firmware, or rotate if portrait.
if display.width < display.height:
    display.rotation = (display.rotation + 90) % 360
if (display.width, display.height) != (296,128):
    raise RuntimeError("Expected original MagTag 296x128 landscape display")

bitmap = displayio.Bitmap(296,128,2)
palette = displayio.Palette(2)
palette[0] = 0xFFFFFF
palette[1] = 0x000000
group = displayio.Group()
group.append(displayio.TileGrid(bitmap, pixel_shader=palette))
display.root_group = group
timing("Display initialized")

def show(values, stamp, status, battery=None, page=0, external_power=False, extra=None):
    low = battery is not None and battery*1000 <= LOW_BATTERY_MV
    render_screen(bitmap, values, stamp, status, battery, low, page, external_power, extra or {}, GROUPS)
    # Respect the panel driver's minimum e-paper refresh interval.
    watchdog_feed()
    wait_for_display(True)
    display.refresh()
    wait_for_display()

def fetch_one(session,url,compact=False):
    """Retry the hostname once if an IP request fails.

    A payload validation error already reached the server. Resolving its
    address again cannot fix stale or malformed observations.
    """
    target,headers,cached=DNS_CACHE.target(url,ACTIVE_POOL)
    headers["Cache-Control"]="no-cache"
    try:
        return read_response(session,target,headers,compact)
    except Exception as exc:
        if not cached or isinstance(exc,ValueError): raise
        print("Cached address failed; retrying hostname",url)
        DNS_CACHE.invalidate()
        return read_response(session,url,{"Cache-Control":"no-cache"},compact)

def read_response(session,url,headers,compact=False):
    watchdog_feed()
    headers["Connection"]="close"
    with session.get(url, timeout=8 if compact else 15, headers=headers) as response:
        if response.status_code != 200:
            raise RuntimeError("HTTP %d" % response.status_code)
        # Keep the HTTP query clock separate from station and feed timestamps.
        epoch = None
        for key in response.headers:
            if key.lower() == "date":
                try: epoch = http_date(response.headers[key])
                except (ValueError, IndexError, OverflowError): pass
                break
        payload=response.json()
        if compact and payload.get("schema")!="magtag-weather-1":
            raise ValueError("Invalid compact-feed schema")
        data=read_all_weather(payload, UNITS, ZONE)
        extra=read_extra(payload,UNITS,ZONE,epoch)
        if compact and (extra["generated_age"] is None or extra["generated_age"]>FEED_MAX_AGE):
            raise ValueError("Compact feed stale or missing clock")
        return data,epoch,extra

def fetch(session):
    if FEED_ENABLED:
        try:
            print("GET compact",FEED_URL)
            return fetch_one(session,FEED_URL,True)
        except Exception as exc:
            print("Compact feed unavailable, using LoopData:",repr(exc))
    return fetch_one(session,URL)

# Retained RTC memory is not flash and needs no filesystem writes.
CACHE_MAGIC = b"WX4"
CACHE_LIMIT = 256

def power_slot():
    size=len(alarm.sleep_memory)
    if size>=CACHE_LIMIT+POWER_STATE_BYTES:
        return CACHE_LIMIT
    if size>=CACHE_LIMIT:
        return CACHE_LIMIT-POWER_STATE_BYTES
    return None

def load_power_state():
    slot=power_slot()
    if alarm.wake_alarm is None or slot is None:
        return EMPTY_POWER_STATE
    return unpack_power_state(bytes(alarm.sleep_memory[slot:slot+POWER_STATE_BYTES]))

def save_power_state(state):
    slot=power_slot()
    if slot is not None:
        alarm.sleep_memory[slot:slot+POWER_STATE_BYTES]=pack_power_state(state)

def load_cache():
    empty = (EMPTY_WEATHER,None,None,False,0,None,None)
    if alarm.wake_alarm is None or len(alarm.sleep_memory) < CACHE_LIMIT:
        return empty
    try:
        raw=bytes(alarm.sleep_memory[:CACHE_LIMIT])
        # The packet holds a three-byte marker, a one-byte length and JSON.
        # Only accept layouts that save_cache can produce on this board.
        if raw[:3] != CACHE_MAGIC:
            return empty
        size = raw[3]
        if not 0 < size <= power_slot() - 4:
            return empty
        data = json.loads(raw[4:4+size].decode("utf-8"))
        if not isinstance(data, list) or len(data) not in (5, 6, 7):
            return empty
        values, stamp, planned, night, page = data[:5]
        signature = data[5] if len(data) >= 6 else None
        dns_state = data[6] if len(data) == 7 else None
        if len(values)!=FIELD_COUNT or page not in range(len(TITLES)): return empty
        if stamp is not None and not isinstance(stamp,str): return empty
        if planned is not None and not isinstance(planned,int): return empty
        return tuple(values),stamp,planned,bool(night),page,signature,dns_state
    except (ValueError,TypeError,IndexError):
        return empty

def save_cache(values,stamp,planned,night,page,signature=None,dns_state=None):
    if len(alarm.sleep_memory)<CACHE_LIMIT: return
    limit=power_slot()
    if limit is None: return
    # Try optional metadata in priority order. Preserve the core readings
    # and selected page even when the DNS record or checksum will not fit.
    record=[values,stamp,planned,night,page]
    options=[]
    if dns_state is not None: options.append(record+[signature,dns_state])
    if dns_state is not None: options.append(record+[None,dns_state])
    if signature is not None: options.append(record+[signature])
    options.append(record)
    for option in options:
        raw=json.dumps(option).encode("utf-8")
        if len(raw)<=limit-4: break
    if len(raw)<=limit-4:
        packet=CACHE_MAGIC+bytes([len(raw)])+raw
        alarm.sleep_memory[:limit]=packet+bytes(limit-len(packet))
    else:
        print("Sleep cache overflow")
        alarm.sleep_memory[:4]=bytes(4)

def dns_slot():
    slot=CACHE_LIMIT+POWER_STATE_BYTES
    return slot if len(alarm.sleep_memory)>=slot+80 else None

def read_dns_slot():
    slot=dns_slot()
    if slot is None: return None
    try:
        raw=bytes(alarm.sleep_memory[slot:slot+80])
        if raw[:3]!=b"DN1" or not 0<raw[3]<=76: return None
        return json.loads(raw[4:4+raw[3]].decode("utf-8"))
    except (ValueError,TypeError,IndexError): return None

def write_dns_slot(state):
    slot=dns_slot()
    if slot is None: return False
    raw=json.dumps(state).encode("utf-8") if state is not None else b""
    if not raw or len(raw)>76:
        alarm.sleep_memory[slot:slot+80]=bytes(80)
        return state is None
    packet=b"DN1"+bytes([len(raw)])+raw
    alarm.sleep_memory[slot:slot+80]=packet+bytes(80-len(packet))
    return True

def show_updating(page):
    render_pending(bitmap,page,GROUPS)
    watchdog_feed()
    wait_for_display(True)
    display.refresh()
    wait_for_display()

def read_battery():
    """Average the original MagTag's divided battery-voltage ADC."""
    try:
        with analogio.AnalogIn(board.BATTERY) as adc:
            total = 0
            for _ in range(8):
                total += adc.value
                time.sleep(0.02)
        # Same 2:1 divider and 3.3 V full-scale used by Adafruit's MagTag library.
        voltage = total / 8 / 65535 * 3.3 * 2
        # Unconnected battery pins may give implausible readings.
        if 2.5 <= voltage <= 4.5:
            return voltage
    except (ValueError, OSError, AttributeError) as exc:
        print("Battery reading unavailable:", repr(exc))
    return None

def usb_host_connected():
    # Enumeration is sufficient to identify a USB host, but does not
    # prove that a wall charger is absent when False.
    try:
        import supervisor
        return bool(supervisor.runtime.usb_connected)
    except (ImportError, AttributeError, RuntimeError, OSError):
        return False

def button_alarms():
    # Try all four active-low RTC-capable buttons on CircuitPython 11.
    pins=button_pins()
    inputs=[]
    released=[]
    try:
        for pin in pins:
            p=digitalio.DigitalInOut(pin)
            p.switch_to_input(pull=digitalio.Pull.UP)
            inputs.append(p)
        for _ in range(100):
            if all(p.value for p in inputs): break
            time.sleep(0.05)
        released=[pin for pin,p in zip(pins,inputs) if p.value]
    except (ValueError,NotImplementedError,AttributeError,RuntimeError) as exc:
        print("Button wake unavailable:",repr(exc))
    finally:
        for p in inputs: p.deinit()
    result=[]
    for pin in released:
        try: result.append(alarm.pin.PinAlarm(pin=pin,value=False,pull=True))
        except (ValueError,NotImplementedError,AttributeError,RuntimeError) as exc:
            print("Button wake unavailable:",repr(exc))
    return tuple(result)

def sleep_for(seconds, pins, values, stamp, epoch, anchor, night, page, power_state, signature=None,mode="deep"):
    gc.collect()
    watchdog_feed()
    buttons = button_alarms() if BUTTON_WAKE else ()
    # Approximate the next TIMED wake using the most recent HTTP Date and
    # elapsed monotonic time. A manual wake must not use this future value.
    planned = None if epoch is None else int(epoch) + int(time.monotonic()-anchor) + seconds
    try:
        dns_state=DNS_CACHE.snapshot(seconds+2)
        if write_dns_slot(dns_state): dns_state=None
        save_cache(values,stamp,planned,night,page,signature,dns_state)
        save_power_state(power_state)
    except (ValueError,TypeError,OSError) as exc:
        print("Sleep cache unavailable:",exc)
    def alarms_for_wake(selected):
        wake = alarm.time.TimeAlarm(monotonic_time=time.monotonic()+seconds)
        return (wake,) + selected
    # Attempt all four alarms with peripheral power held off. Some firmware
    # may not support pin preservation and/or more than two low-level alarms.
    sleep_errors = (ValueError, NotImplementedError, RuntimeError, OSError)
    if mode=="light":
        print("Light sleep for",seconds,"seconds; button wake:",len(buttons))
        try:
            # No watchdog countdown during intentional sleep. A light wake
            # re-arms it before application processing.
            watchdog_pause()
            resumed=alarm.light_sleep_until_alarms(*alarms_for_wake(buttons))
            watchdog_start()
            if isinstance(resumed,(alarm.time.TimeAlarm,alarm.pin.PinAlarm)):
                return resumed
            print("Light sleep returned no valid alarm; recovering in deep sleep")
        except (AttributeError,ValueError,NotImplementedError,RuntimeError,OSError) as exc:
            watchdog_start()
            print("Light sleep unavailable; falling back to deep sleep:",repr(exc))
    watchdog_pause()
    print("Deep sleep for", seconds, "seconds; button wake:", len(buttons))
    try:
        alarm.exit_and_deep_sleep_until_alarms(*alarms_for_wake(buttons), preserve_dios=pins)
    except sleep_errors as exc:
        print("Retry sleep without pin retention:", exc)
        for pin in pins:
            pin.deinit()
        try:
            alarm.exit_and_deep_sleep_until_alarms(*alarms_for_wake(buttons))
        except sleep_errors as exc:
            # Prefer true deep sleep over unexpectedly using light sleep.
            # For firmware rejecting four alarms, retain the outer buttons.
            fallback = tuple(b for b in buttons if b.pin in (board.BUTTON_A,board.BUTTON_D))
            if fallback and fallback != buttons:
                print("Four-button deep sleep rejected; trying A/D only:", exc)
                try:
                    alarm.exit_and_deep_sleep_until_alarms(*alarms_for_wake(fallback))
                except sleep_errors as fallback_error:
                    print("A/D deep sleep rejected:", fallback_error)
            print("Timer-only sleep fallback:", exc)
            alarm.exit_and_deep_sleep_until_alarms(*alarms_for_wake(()))

def close_connections():
    # adafruit_requests can retain free sockets in its connection manager even
    # after a Response context exits. Clear them while the radio is still on.
    if ACTIVE_POOL is not None:
        try:
            import adafruit_connection_manager as manager
            manager.connection_manager_close_all(ACTIVE_POOL,release_references=True)
        except ImportError:
            pass
        except Exception as exc:
            print("Socket cleanup:",repr(exc))

def wifi_off():
    try:
        if wifi.radio.enabled:
            close_connections()
            wifi.radio.enabled=False
    except Exception as exc: print("Wi-Fi shutdown:",exc)

def open_buttons():
    inputs=[]
    try:
        for pin in button_pins():
            p=digitalio.DigitalInOut(pin)
            inputs.append(p)
            p.switch_to_input(pull=digitalio.Pull.UP)
        return inputs
    except Exception as exc:
        for p in inputs: p.deinit()
        print("Awake navigation unavailable:",repr(exc))
        return []

def page_status(values,extra,page,elapsed=0):
    required=((0,1,2),(3,4,5),(WIND_HIGH,WIND_LOW,GUST,WIND_HIGH_TIME,WIND_LOW_TIME,GUST_TIME),(2,12,13,RAIN_RATE_MAX))[page] if page<4 else ()
    incomplete=any(values[i] is None for i in required)
    if page==1 and apparent(values)[1] is None: incomplete=True
    if extra.get("age") is not None and extra["age"]+elapsed>STALE_SECONDS: return "Stale data"
    if extra.get("alert_active"): return "Weather alert"
    return "Partial data" if incomplete else "Outdoor"

def query_weather(session,values,stamp,extra):
    """Return new state without discarding the last good observation on failure."""
    global ACTIVE_POOL
    started=time.monotonic()
    watchdog_feed()
    try:
        if not wifi.radio.enabled:
            wifi.radio.enabled=True
            session=None
        if not wifi.radio.connected:
            print("Connecting to Wi-Fi")
            wifi.radio.connect(SSID,PASSWORD,timeout=15)
            timing("Wi-Fi connected",started)
            session=None
        if session is None:
            if ACTIVE_POOL is None:
                ACTIVE_POOL=socketpool.SocketPool(wifi.radio)
            session=adafruit_requests.Session(ACTIVE_POOL)
        print("GET",URL)
        query_started=time.monotonic()
        new_values,epoch,new_extra=fetch(session)
        timing("Weather query complete",query_started)
        stamp=clock_text(epoch,ZONE)
        print(new_values,stamp)
        return session,new_values,stamp,new_extra,epoch,False
    except Exception as exc:
        timing("Weather query failed",started)
        print("Weather query failed:",repr(exc))
        DNS_CACHE.invalidate()
        wifi_off()
        gc.collect()
        return None,values,stamp,extra,None,True

def main():
    global BOOT_STARTED
    pins=BOOT_PINS
    timing("Main started")
    if not SSID or PASSWORD is None:
        show((None,None,None), None, "Set Wi-Fi")
        print("Set CIRCUITPY_WIFI_SSID and CIRCUITPY_WIFI_PASSWORD in settings.toml")
        return
    if SETTINGS_ERROR is not None or UNITS not in ("US","METRIC","METRICWX") or ZONE not in ("US/Eastern","UTC"):
        show((None,None,None), None, "Check settings")
        print("Invalid settings:", SETTINGS_ERROR or "WEEWX_REPORT_UNITS or WEEWX_TIMEZONE")
        return

    values,stamp,planned,night_hint,page,previous_signature,dns_state=load_cache()
    if alarm.wake_alarm is not None:
        DNS_CACHE.restore(read_dns_slot() or dns_state)
    wake=alarm.wake_alarm
    early_ack=EARLY_ACK
    state={"values":values,"stamp":stamp,"page":page,"night":night_hint,
           "signature":previous_signature,"extra":{},"last_query":None,
           "epoch":planned if isinstance(wake,alarm.time.TimeAlarm) else None,
           "anchor":time.monotonic(),"power_state":load_power_state(),"failed":False,"light_cycles":0}
    watchdog_start()
    while True:
        watchdog_feed()
        try:
            wake,state=run_cycle(pins,wake,state,early_ack)
        except Exception as exc:
            # Unhandled errors must not leave a latched e-paper image with
            # code.py stopped. Take a scheduled clean restart instead.
            print("Cycle failed; recovering:",repr(exc))
            try:
                import traceback
                traceback.print_exception(exc)
            except Exception:
                pass  # Logging must never prevent a recovery wake.
            wifi_off()
            watchdog_pause()
            try:
                alarm.exit_and_deep_sleep_until_alarms(
                    alarm.time.TimeAlarm(monotonic_time=time.monotonic()+RETRY),
                    preserve_dios=pins)
            except (ValueError,RuntimeError,NotImplementedError,OSError):
                alarm.exit_and_deep_sleep_until_alarms(
                    alarm.time.TimeAlarm(monotonic_time=time.monotonic()+RETRY))
            return
        if wake is None: return
        # Light sleep resumes in this same interpreter (alarm.wake_alarm is
        # not relied on). A new deep-sleep boot follows the original path.
        BOOT_STARTED=time.monotonic()
        early_ack=False
        if isinstance(wake,alarm.pin.PinAlarm) and FAST_NAVIGATION:
            for index,pin in enumerate(button_pins()):
                if wake.pin==pin:
                    early_ack=flash_button(index,pins)
                    break
        timing("Light sleep resumed: "+("button" if isinstance(wake,alarm.pin.PinAlarm) else "timer"))

def run_cycle(pins,wake,state,early_ack):
    """Handle one wake and return the next alarm and state after light sleep.

    A manual wake can start an interactive session. Timer wakes fetch once.
    Both paths release the radio before choosing a delay and sleep mode.
    """
    manual=isinstance(wake,alarm.pin.PinAlarm)
    values,stamp,page=state["values"],state["stamp"],valid_page(state["page"],GROUPS)
    night_hint,previous_signature=state["night"],state["signature"]
    extra=state["extra"]
    last_query=state["last_query"]
    schedule_epoch,anchor=state["epoch"],state["anchor"]
    fast=manual and FAST_NAVIGATION
    inputs=[]
    gestures=None
    session=None
    battery=None
    force=False
    # Light sleep preserves the full data set; deep sleep preserves scalars only.
    if manual:
        index=None
        for i,pin in enumerate(button_pins()):
            if wake.pin==pin:
                index=i
                break
        if index is not None:
            if fast:
                if not early_ack:
                    flash_button(index,pins)
                    timing("Deferred LED acknowledgement")
                inputs=open_buttons()
                if inputs:
                    started=time.monotonic()
                    # The hardware cannot report how long a key was held
                    # before the interpreter started. Measure only while awake.
                    while not inputs[index].value and time.monotonic()-started<FORCE_HOLD_MS/1000:
                        time.sleep(.025)
                    force=not inputs[index].value
                    timing("Initial button gesture classified",started)
                    gestures=ButtonGestures([p.value for p in inputs],time.monotonic(),FORCE_HOLD_MS/1000)
            if not force: page=next_page(page,index,GROUPS)
        print("Manual refresh:",TITLES[page])
        if not fast or UPDATE_INDICATOR=="display":
            try: show_updating(page)
            except Exception as exc: print("Updating screen failed:",repr(exc))
    # Measure before enabling Wi-Fi if planning an awake session.
    if fast:
        wifi_off()
        battery=read_battery()
    # Only a running interpreter has a reliable monotonic query time.
    # A deep wake must fetch history again, even if scalar values survived.
    if (fast and not force and not state["failed"]
            and cache_usable(last_query, time.monotonic(), MANUAL_CACHE_SECONDS)):
        failed=False
        last_attempt=last_query
        print("Light sleep: cached observations",TITLES[page])
    else:
        session,values,stamp,extra,epoch,failed=query_weather(session,values,stamp,extra)
        last_attempt=time.monotonic()
        if not failed: last_query=last_attempt
        if epoch is not None: schedule_epoch,anchor=int(epoch),last_attempt
    if not fast:
        wifi_off()
        battery=read_battery()
    print("Battery voltage:",battery)
    low=battery is not None and battery*1000<=LOW_BATTERY_MV
    host=usb_host_connected()
    power_mv=None if battery is None else int(battery*1000+.5)
    power_state=update_voltage_power(state["power_state"],power_mv,
        VOLTAGE_DETECTION and POWER_MODE=="auto" and not host and not low,
        DETECT_MV,RELEASE_MV,STABILITY_MV,DETECT_CYCLES)
    if VOLTAGE_DETECTION and POWER_MODE=="auto" and not host:
        print("Voltage power inference:",power_mv,"mV; stable samples:",power_state[1],"inferred:",power_state[0])
    day_interval,night_interval,throttle_low,source=select_power_profile(
        POWER_MODE,host,INTERVAL,NIGHT_INTERVAL,EXTERNAL_INTERVAL,EXTERNAL_NIGHT_INTERVAL,low,power_state[0])
    external_power=source in ("USB host","external (forced)","external (inferred voltage)")
    if SLIDESHOW and external_power and not manual and wake is not None:
        order=tuple(p for g in GROUPS for p in g)
        page=order[(order.index(page)+1)%len(order)]
    window=fast and gestures is not None and NAVIGATION_WINDOW>0 and not throttle_low
    if not window: wifi_off()

    signature=None
    pending=True
    display_failed=False
    deadline=time.monotonic()+NAVIGATION_WINDOW
    ready_after=0
    wait_started=time.monotonic()
    try:
        while True:
            # While waiting for the panel's permitted refresh time, keep
            # polling and coalesce rapid presses to the final selected page.
            if window:
                before=gestures.stable[:]
                events=gestures.poll([p.value for p in inputs],time.monotonic())
                for i,(old,new) in enumerate(zip(before,gestures.stable)):
                    if old and not new:
                        flash_button(i,pins)
                        deadline=time.monotonic()+NAVIGATION_WINDOW
                if events:
                    force_query=False
                    for index,force in events:
                        if force: force_query=True
                        else: page=next_page(page,index,GROUPS)
                    now_mono=time.monotonic()
                    want_query=force_query or not cache_usable(last_query,now_mono,MANUAL_CACHE_SECONDS)
                    # A failed query should not block every subsequent short
                    # press. A deliberate hold always retries immediately.
                    retry_ok=not failed or now_mono-last_attempt>=min(RETRY,MANUAL_CACHE_SECONDS)
                    if force_query or (want_query and retry_ok):
                        if UPDATE_INDICATOR=="display":
                            try: show_updating(page)
                            except Exception as exc: print("Updating screen failed:",repr(exc))
                        session,values,stamp,extra,epoch,failed=query_weather(session,values,stamp,extra)
                        last_attempt=time.monotonic()
                        if not failed: last_query=last_attempt
                        if epoch is not None: schedule_epoch,anchor=int(epoch),last_attempt
                    else: print("Navigation: cached observations",TITLES[page])
                    if not pending: wait_started=time.monotonic()
                    pending=True
                    deadline=time.monotonic()+NAVIGATION_WINDOW
            if pending:
                if window:
                    wait=display.time_to_refresh
                    if wait>0: ready_after=max(ready_after,time.monotonic()+wait+.3)
                    if display.busy or time.monotonic()<ready_after:
                        if time.monotonic()-wait_started>=DISPLAY_TIMEOUT:
                            print("Display wait timed out")
                            display_failed=True
                            break
                        time.sleep(.025)
                        continue
                elapsed=0 if last_query is None else int(time.monotonic()-last_query)
                if extra.get("indoor") and (failed or extra["indoor_age"]+elapsed>extra["indoor_limit"]):
                    extra.pop("indoor",None)
                status=("Offline" if stamp is not None else "Query failed") if failed else page_status(values,extra,page,elapsed)
                # A displayed query time is part of the signature. Never skip
                # a repaint if the visible timestamp or page has changed.
                sig=frame_signature(values,stamp,status,
                    None if battery is None else (round(battery,2),low),
                    page,external_power,extra,GROUPS) if SKIP_UNCHANGED else None
                try:
                    repaint_started=time.monotonic()
                    if not manual and not failed and sig is not None and sig==previous_signature:
                        print("Display unchanged; refresh skipped")
                    elif window:
                        render_screen(bitmap,values,stamp,status,battery,low,page,external_power,extra,GROUPS)
                        display.refresh()
                    else: show(values,stamp,status,battery,page,external_power,extra)
                    timing("Display submitted" if window else "Display update complete",repaint_started)
                    signature=sig
                except Exception as exc:
                    print("Display refresh failed:",repr(exc))
                    signature=None
                    display_failed=True
                    break
                pending=False
                wait_started=time.monotonic()
                watchdog_feed()
                deadline=time.monotonic()+NAVIGATION_WINDOW
            if not window: break
            # Do not leave before a pending display write completes.
            deciding=any(not level and not fired for level,fired in zip(gestures.raw,gestures.fired))
            if display.busy and time.monotonic()-wait_started>=DISPLAY_TIMEOUT:
                print("Display busy timeout")
                display_failed=True
                break
            if not display.busy:
                if time.monotonic()>=deadline and not deciding: break
                watchdog_feed()
            time.sleep(.025)
    finally:
        for p in inputs: p.deinit()
        wifi_off()
    # If a render failed while the display was busy, wait for the hardware
    # before sleep. A timeout forces a clean restart.
    if not display_failed:
        try: wait_for_display()
        except RuntimeError as exc:
            print("Display refresh incomplete:",repr(exc))
            display_failed=True
    failed=failed or display_failed
    now=None if schedule_epoch is None else schedule_epoch+int(time.monotonic()-anchor)
    delay,night=choose_delay(now,ZONE,NIGHT_START,NIGHT_END,
                        day_interval,night_interval,LOW_INTERVAL,RETRY,
                        throttle_low,failed,night_hint)
    schedule_extra=extra
    if last_query is not None and extra.get("age") is not None:
        schedule_extra=dict(extra)
        schedule_extra["age"]+=int(time.monotonic()-last_query)
    # Active weather can shorten a normal delay. Preserve error backoff
    # and the low-battery minimum even if the last reading showed a storm.
    reason = None
    if ADAPTIVE and not failed and not throttle_low and (not night or ADAPTIVE_NIGHT):
        reason = adaptive_reason(
            values, schedule_extra, RAIN_THRESHOLD, GUST_THRESHOLD,
            TEMP_DELTA, PRESSURE_DELTA, STALE_SECONDS
        )
    if reason:
        delay=min(delay,ALERT_SECONDS if reason=="weather alert" else ACTIVE_SECONDS)
        print("Adaptive refresh:",reason)
    print("Power:",source,"day interval:",day_interval,"night interval:",night_interval)
    print("Schedule:","night" if night else "day","low battery:",low,
          "low battery throttling:",throttle_low,"retry:",failed,
          "clock:","estimated/known" if now is not None else "unknown")
    prefer_light = SLEEP_MODE == "light" or (SLEEP_MODE == "auto" and external_power)
    mode = "light" if prefer_light and not throttle_low else "deep"
    light_cycles=state.get("light_cycles",0)
    if display_failed or (failed and OFFLINE_DEEP_SLEEP):
        mode="deep"
        print("Recovery: deep sleep after failed update")
    elif mode=="light" and LIGHT_MAX_CYCLES and light_cycles>=LIGHT_MAX_CYCLES:
        mode="deep"
        print("Maintenance: scheduled clean restart after",light_cycles,"light wakes")
    timing("Entering "+mode+" sleep")
    next_state={"values":values,"stamp":stamp,"page":page,"night":night,
                "signature":signature,"extra":extra,"last_query":last_query,
                "epoch":schedule_epoch,"anchor":anchor,"power_state":power_state,"failed":failed,"light_cycles":light_cycles+1}
    resumed=sleep_for(delay,pins,values,stamp,schedule_epoch,anchor,night,page,power_state,signature,mode)
    return resumed,next_state

main()
