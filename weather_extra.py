"""Additional environmental observations and compact-feed metadata."""
from weather_data import _sources, _measure, number, _event, clock_text
import time

DEFAULT_GROUPS=(("current","atmosphere","air_quality","solar","air_compare","indoor","co2_graph","indoor_pm_graph"),
 ("daily","temp_graph","pressure_graph","monthly"),("wind","wind_direction","wind_rose","wind_graph"),
 ("rain","rain_graph","rain_totals","stream_gauge"))
PAGE_IDS=("current","daily","wind","rain","atmosphere","air_quality","solar",
          "temp_graph","pressure_graph","monthly","wind_direction","wind_rose","wind_graph",
          "rain_graph","rain_totals","stream_gauge","alerts","air_compare","indoor","co2_graph","indoor_pm_graph","voc_graph","aqi_graph")
TITLES=("Current","Daily conditions","Wind","Rain","Atmosphere","Air quality","Sun and daylight",
        "Temperature history","Pressure history","Monthly statistics","Wind direction",
        "Daily wind rose","Wind history","Rain history","Rain totals","Stream gauge","Weather alerts","In / Out","Indoor","CO2","Indoor PM2.5","VOC index","Indoor AQI")
def parse_groups(getenv):
    """Map names to stable page IDs. Each page belongs to at most one button."""
    groups=[]
    used=[]
    for i,letter in enumerate("ABCD"):
        raw=getenv("WEEWX_BUTTON_"+letter+"_SCREENS")
        names=DEFAULT_GROUPS[i] if raw is None else tuple(v.strip().lower() for v in raw.split(",") if v.strip())
        if not names or any(n not in PAGE_IDS or n in used for n in names) or len(set(names))!=len(names):
            raise ValueError("Invalid/duplicate screen in button "+letter)
        used.extend(names)
        groups.append(tuple(PAGE_IDS.index(n) for n in names))
    return tuple(groups)
def nav_info(page,groups):
    for i,g in enumerate(groups):
        if page in g: return i,g.index(page),len(g)
    return 0,0,len(groups[0])
def next_page(page,button,groups):
    g=groups[button]
    return g[(g.index(page)+1)%len(g)] if page in g else g[0]
def valid_page(page,groups):
    return page if any(page in g for g in groups) else groups[0][0]
def _raw(s,key):
    for source in s:
        for suffix in (".raw",".formatted",""):
            v=number(source.get(key+suffix))
            if v is not None: return v
    return None
def _labeled(s,key,units):
    for source in s:
        v=source.get(key)
        if isinstance(v,str):
            parts=v.split()
            if len(parts)==2 and parts[1] in units:
                n=number(parts[0])
                if n is not None and n>=0: return n*units[parts[1]]
    return None
def _text(s,key):
    for source in s:
        v=source.get(key)
        if isinstance(v,str) and v: return v
    return None
def _pressure(s,field,units):
    for source in s:
        v=number(source.get(field+".inHg.raw"))
        if v is not None: return v
    v=_raw(s,field)
    return None if v is None else v if units=="US" else v/33.8638867
def unix_native(raw):
    try:
        return int(raw)-(1577836800-int(time.mktime((2020,1,1,0,0,0,0,-1,-1))))
    except (ValueError,TypeError,OverflowError,OSError): return None
def age_seconds(raw,epoch):
    n=unix_native(raw)
    if n is None or epoch is None: return None
    return max(0,epoch-n) if n<=epoch+120 else None
def read_extra(payload,units="US",zone="US/Eastern",epoch=None):
    s=_sources(payload); result={}
    # Keep the snapshot together. Missing sensor values must stay missing.
    for source in s:
        stamp=_raw_int((source,),"current.mtDateTime.raw")
        if stamp is None: continue
        age=age_seconds(stamp,epoch)
        limit=number(source.get("current.mtMaxAge.raw")) or 150
        result["indoor_age"]=age
        result["indoor_limit"]=limit
        if age is not None and age<=limit and number(source.get("current.mtStale.raw"))==0:
            result["indoor"]={k:number(source.get("current.mt"+k+".raw")) for k in
                ("CO2","VOCIndex","PM25","AQI","Temp.degree_F","Humidity","AlertCO2","AlertPM","AlertVOC")}
        break
    for k,field in (("humidity","current.outHumidity"),("uv","current.UV"),("solar","current.radiation"),
                    ("pm25","current.pm2_5"),("aqi","current.pm2_5_aqi"),
                    ("pm25_max","day.pm2_5.max"),("direction","current.windDir"),
                    ("gust_direction","day.wind.gustdir"),("avg_direction","day.wind.vecdir")):
        result[k]=_raw(s,field)
    for k,field in (("pressure","current.barometer"),("pressure_change","trend.barometer")):
        result[k]=_pressure(s,field,units)
    result["pressure_trend"]=_text(s,"trend.barometer.desc")
    for k,f,u in (("month_high","month.outTemp.max","degree_F"),("month_low","month.outTemp.min","degree_F"),
        ("month_rain","month.rain.sum","inch"),("year_rain","year.rain.sum","inch"),
        ("rainyear","rainyear.rain.sum","inch"),("week_rain","week.rain.sum","inch"),
        ("rain24","24h.rain.sum","inch"),("avg_wind","day.windSpeed.avg","mile_per_hour"),
        ("gust_now","current.windGust","mile_per_hour"),("temp_hour_min","1h.outTemp.min","degree_F"),
        ("temp_hour_max","1h.outTemp.max","degree_F")):
        result[k]=_measure(s,f,u,units)
    if result["pm25"] is None:
        result["pm25"]=_labeled(s,"current.pm2_5",{"µg/m³":1,"ug/m3":1})
    if result["avg_wind"] is None:
        result["avg_wind"]=_labeled(s,"day.windSpeed.avg",{"mph":1,"km/h":1/1.609344,"m/s":2.23693629})
    for key,field in (("direction","current.windDir"),("gust_direction","day.wind.gustdir"),("avg_direction","day.wind.vecdir")):
        if result[key] is None:
            direction=_text(s,field+".ordinal_compass")
            names=("N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW")
            if direction in names: result[key]=names.index(direction)*22.5
    for k,f in (("sunrise","almanac.sunrise"),("sunset","almanac.sunset")):
        result[k]=_event(s,f,zone)
    result["daylight"]=_raw(s,"almanac.sun.visible.second")
    # Each compass sector contains several speed bands. Sum across bands
    # to get direction frequencies while keeping calm samples separate.
    rose=None
    for src in s:
        matrix=src.get("day.windrose.banded")
        if isinstance(matrix,list) and len(matrix)==16:
            try:
                rose=[sum(max(0,float(x)) for x in row) for row in matrix]
                break
            except (ValueError,TypeError): pass
    result["rose"]=rose
    result["calm"]=_raw(s,"day.windrose.calm")
    history=payload.get("history")
    result["history"]=history if isinstance(history,dict) else {}
    stream=payload.get("stream")
    result["stream"]=stream if isinstance(stream,dict) else {}
    if result["stream"]:
        stream=result["stream"]
        n=unix_native(stream.get("observed_at"))
        age=age_seconds(stream.get("observed_at"),epoch)
        if n is not None:
            try: stream["observed"]="USGS "+clock_text(n,zone)+( " stale" if stream.get("stale") or age is not None and age>3600 else "")
            except (ValueError,OverflowError,OSError): pass
        if age is not None and age>3600: stream["stale"]=True
    alert=payload.get("alerts")
    result["alerts"]=alert if isinstance(alert,list) else []
    result["alerts_available"]=bool(payload.get("nws_zone") and payload.get("alerts_ok") and payload.get("alerts_fresh"))
    result["alert_active"]=bool(result["alerts"]) and result["alerts_available"]
    result["age"]=age_seconds(_raw_int(s,"current.dateTime.unix_epoch.raw"),epoch)
    result["generated_age"]=age_seconds(payload.get("generated_at"),epoch)
    return result
def _raw_int(s,key):
    for src in s:
        v=src.get(key)
        if v is not None:
            try: return int(v)
            except (TypeError,ValueError,OverflowError): pass
    return None
def adaptive_reason(values,extra,rain_threshold=.01,gust_threshold=20,temp_delta=5,pressure_delta=.08,stale_seconds=900):
    from weather_data import RAIN_RATE
    age=extra.get("age")
    # Alerts have an independent freshness check on the Pi. An old station
    # reading must not suppress a current alert.
    if extra.get("alert_active"): return "weather alert"
    if age is not None and age>stale_seconds: return None
    rate=values[RAIN_RATE]
    if rate is not None and rate>=rain_threshold: return "active rain"
    gust=extra.get("gust_now")
    if gust is not None and gust>=gust_threshold: return "strong current gust"
    hi,lo=extra.get("temp_hour_max"),extra.get("temp_hour_min")
    if hi is not None and lo is not None and hi-lo>=temp_delta: return "rapid temperature change"
    trend=extra.get("pressure_change")
    if trend is not None and trend<=-pressure_delta: return "falling pressure"
    return None
