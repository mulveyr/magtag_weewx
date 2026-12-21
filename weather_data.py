"""LoopData parsing and HTTP query clock (CircuitPython-compatible)."""
import math
import time

def number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError, OverflowError):
        return None

MONTHS = ("Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec")

def http_date(value):
    # HTTP Date is UTC, e.g. Thu, 17 Dec 2026 14:39:00 GMT.
    p = value.split()
    if len(p) != 6 or p[5] != "GMT":
        raise ValueError("Invalid HTTP Date")
    h, m, s = (int(x) for x in p[4].split(":"))
    return time.mktime((int(p[3]), MONTHS.index(p[2])+1, int(p[1]),
                        h, m, s, 0, -1, -1))

def eastern_offset(epoch):
    """US Eastern DST rules since 2007; transitions expressed in UTC."""
    y = time.localtime(epoch).tm_year
    march = time.mktime((y,3,1,0,0,0,0,-1,-1))
    november = time.mktime((y,11,1,0,0,0,0,-1,-1))
    # Monday=0, Sunday=6. Spring change at 07:00 UTC, fall at 06:00 UTC.
    start = march + ((6-time.localtime(march).tm_wday)%7+7)*86400+7*3600
    end = november + ((6-time.localtime(november).tm_wday)%7)*86400+6*3600
    return -4 if start <= epoch < end else -5

def clock_text(epoch, zone="US/Eastern"):
    if epoch is None:
        return "Time unavailable"
    offset = eastern_offset(epoch) if zone == "US/Eastern" else 0
    t = time.localtime(epoch + offset*3600)
    hour = t.tm_hour
    return "%d:%02d %s%s" % (hour%12 or 12,t.tm_min,
                             "AM" if hour < 12 else "PM",
                             " UTC" if zone == "UTC" else "")

# Extended page data. The first three positions remain compatible with render().
FIELD_COUNT = 19
EMPTY_WEATHER = (None,) * FIELD_COUNT
TEMP, WIND, RAIN_TODAY, HIGH, LOW, DEW, CHILL, HEAT, GUST, HIGH_TIME, LOW_TIME, GUST_TIME, RAIN_HOUR, RAIN_RATE, RAIN_RATE_MAX, WIND_HIGH, WIND_LOW, WIND_HIGH_TIME, WIND_LOW_TIME = range(FIELD_COUNT)

def _sources(payload):
    return tuple(s for s in (payload.get("ScriptData"),payload.get("LoopDataReport"),payload)
                 if isinstance(s,dict))

def _measure(sources, field, unit, report_units):
    # Search every source for an explicit unit before converting a generic
    # value. This prevents converting a Fahrenheit value twice on metric sites.
    for s in sources:
        v=number(s.get(field+"."+unit+".raw"))
        if v is not None: break
    else:
        v=None
        for s in sources:
            for suffix in (".raw",".formatted"):
                v=number(s.get(field+suffix))
                if v is not None: break
            if v is not None: break
        if v is not None and report_units != "US":
            if unit=="degree_F": v=v*1.8+32
            elif unit=="mile_per_hour": v=v/1.609344 if report_units=="METRIC" else v*2.23693629
            elif unit in ("inch","inch_per_hour"): v=v/2.54 if report_units=="METRIC" else v/25.4
    if v is None: return None
    if unit=="degree_F":
        return round(v,2) if -150<=v<=160 else None
    return round(v,2) if v>=0 else None

def _event(sources, field, zone):
    # WeeWX raw timestamps are Unix seconds; CircuitPython may use 2000 epoch.
    for s in sources:
        try:
            # Preserve integer seconds; converting a Unix timestamp to a
            # 32-bit CircuitPython float can round away a minute.
            rv=s.get(field+".raw")
            raw=int(rv) if rv is not None and not isinstance(rv,bool) else None
        except (ValueError,TypeError,OverflowError):
            raw=None
        if raw is not None and 946684800<=raw<=4102444800:
            try:
                # Probe a supported date, not localtime(0): CircuitPython
                # rejects dates before 2000 even when its epoch is 1970.
                reference = int(time.mktime((2020,1,1,0,0,0,0,-1,-1)))
                epoch = raw - (1577836800 - reference)
                return clock_text(epoch,zone).replace(" UTC","")
            except (ValueError,TypeError,OverflowError,OSError):
                # A bad event time must not discard otherwise valid weather.
                pass
    # Explicit time-only field (station local time), then standard day time.
    # Raw is preferred, but UTC mode must not relabel a station-local string.
    if zone!="US/Eastern": return None
    for s in sources:
        for key in (field+'.format("%H:%M")',field+".formatted",field):
            v=s.get(key)
            if not isinstance(v,str): continue
            try:
                parts=v.strip().upper().split()
                p=parts[0].split(":")
                h,m=int(p[0]),int(p[1])
                if len(parts)==2 and parts[1] in ("AM","PM") and 1<=h<=12:
                    h=h%12+(12 if parts[1]=="PM" else 0)
                if 0<=h<24 and 0<=m<60:
                    return "%d:%02d %s"%(h%12 or 12,m,"AM" if h<12 else "PM")
            except (ValueError,IndexError): pass
    return None

def read_all_weather(payload, report_units="US", zone="US/Eastern"):
    """Build the fixed 19-field sleep record. Preserve missing values as None."""
    if not isinstance(payload,dict): raise ValueError("Expected JSON object")
    s=_sources(payload)
    def m(field,unit): return _measure(s,field,unit,report_units)
    def e(field): return _event(s,field,zone)
    def paired(field):
        return m(field+".max","mile_per_hour"),e(field+".maxtime")
    # A maximum and its time must come from the same WeeWX field.
    gust,gt=paired("day.wind")
    if gust is None: gust,gt=paired("day.windGust")
    result=(m("current.outTemp","degree_F"),m("current.windSpeed","mile_per_hour"),
            m("day.rain.sum","inch"),m("day.outTemp.max","degree_F"),m("day.outTemp.min","degree_F"),
            m("current.dewpoint","degree_F"),m("current.windchill","degree_F"),
            m("current.heatindex","degree_F"),gust,e("day.outTemp.maxtime"),e("day.outTemp.mintime"),gt,
            m("1h.rain.sum","inch"),m("current.rainRate","inch_per_hour"),
            m("day.rainRate.max","inch_per_hour"),
            m("day.windSpeed.max","mile_per_hour"),m("day.windSpeed.min","mile_per_hour"),
            e("day.windSpeed.maxtime"),e("day.windSpeed.mintime"))
    if all(v is None for v in result): raise ValueError("No usable LoopData fields")
    return result

def apparent(values):
    temp,wind=values[TEMP],values[WIND]
    if temp is None: return "FEELS LIKE",None
    if temp>=80: return "HEAT INDEX",values[HEAT]
    if temp<=50 and wind is not None and wind>3: return "WIND CHILL",values[CHILL]
    return "FEELS LIKE",temp
