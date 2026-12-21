#!/usr/bin/env python3
"""Publish a small atomic JSON feed from local WeeWX LoopData and its configured archive.
SQLite or MariaDB/MySQL; never modifies the WeeWX database.
"""
import argparse, datetime as dt, json, math, os, re, sqlite3, tempfile, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PREFIXES=("current.outTemp","current.windSpeed","current.dewpoint","current.windchill","current.heatindex",
 "current.windDir","current.windGust","current.outHumidity","current.barometer","current.UV","current.radiation",
 "current.pm2_5","current.pm2_5_aqi","current.dateTime","day.outTemp.max","day.outTemp.min","day.outTemp.maxtime",
 "day.outTemp.mintime","day.windSpeed","day.wind.max","day.wind.maxtime","day.wind.gustdir",
 "day.wind.vecdir","day.windrose.banded","day.windrose.calm","day.windGust.max","day.windGust.maxtime",
 "day.rain.sum","day.rainRate.max","current.rainRate","1h.rain.sum","1h.outTemp.min","1h.outTemp.max",
 "day.pm2_5.max","trend.barometer","almanac.sunrise","almanac.sunset","almanac.sun.visible.second",
 "month.outTemp.max","month.outTemp.min","month.rain.sum","year.rain.sum","rainyear.rain.sum","week.rain.sum","24h.rain.sum")
AIR_NAMES=('mtTemp', 'mtHumidity', 'mtCO2', 'mtPM1', 'mtPM25', 'mtPM10', 'mtBattery', 'mtAlertCO2', 'mtAlertPM', 'mtAlertVOC', 'mtExternal', 'mtVOCIndex', 'mtVOCRaw', 'mtAQI', 'mtAQI25', 'mtAQI10', 'mtAQIMode', 'mtParticles03', 'mtParticles05', 'mtParticles10', 'mtParticles25', 'mtParticles50', 'mtParticles100', 'mtDateTime', 'mtAge', 'mtMaxAge', 'mtStale', 'mtAQICategory')
AIR_STATS=("mtTemp","mtHumidity","mtCO2","mtVOCIndex","mtPM1","mtPM25","mtPM10","mtAQI","mtBattery")
AIR_GRAPHS=("mtCO2","mtVOCIndex","mtPM25","mtAQI")
PREFIXES+=("current.pm10_0",)+tuple("current."+k for k in AIR_NAMES)

def air_key(name):
    return "current."+name+(".degree_F" if name=="mtTemp" else "")+".raw"

def indoor_archive(columns,read_rows,now):
    """Pi local calendar day plus 24 consecutive elapsed hours, oldest first."""
    names=[n for n in AIR_NAMES[:-5] if n in columns]
    if not names: raise ValueError("No MagTag observations")
    day=int(dt.datetime.fromtimestamp(now).replace(hour=0,minute=0,second=0,microsecond=0,fold=0).timestamp())
    start=now-86400
    samples={n:[] for n in AIR_STATS}
    bins={n:[[] for _ in range(24)] for n in AIR_GRAPHS}
    latest={}
    for stamp,units,*values in read_rows(names,min(day-1,start),now):
        if units!=16: continue  # Receiver writes WeeWX METRIC
        latest={"mtDateTime":int(stamp)}
        for name,value in zip(names,values):
            v=finite(value)
            if v is None: continue
            if name=="mtTemp": v=round(v*1.8+32,2)
            latest[name]=v
            if stamp>=day and name in samples: samples[name].append(v)
            if stamp>start and name in bins:
                bins[name][(int(stamp)-start-1)//3600].append(v)
    def avg(a): return round(sum(a)/len(a),3) if a else None
    daily={n:dict(min=min(a),max=max(a),avg=avg(a),count=len(a)) for n,a in samples.items() if a}
    return latest,daily,{n:[avg(a) for a in groups] for n,groups in bins.items()},day

def add_indoor(out,config,now):
    # Prefer the newest complete snapshot. Mixing individual fields from
    # different timestamps could make an old sensor look current.
    reports=(out["ScriptData"],out["LoopDataReport"])
    def snapshot(report):
        return {n:finite(report.get(air_key(n))) for n in AIR_NAMES}
    live=max(map(snapshot,reports),key=lambda v:v.get("mtDateTime") or 0)
    limit=live.get("mtMaxAge") or 150
    info=out["indoor"]={"daily":{},"historyAvailable":False}
    try:
        from configobj import ConfigObj
        conf=ConfigObj(str(config),encoding="utf-8",interpolation=False,list_values=False,file_error=True)
        if "magtag_binding" in conf["DataBindings"]:
            kind,options,table=archive_settings(conf,"magtag_binding")
            if kind!="mysql" or table!="magtag_air": raise ValueError("Unexpected indoor binding")
            limit=int(conf.get("MagTagAir",{}).get("max_age",150))
            last,daily,graph,day=mysql_history(options,table,now,aggregate=indoor_archive)
            if last and last["mtDateTime"]>=(live.get("mtDateTime") or 0): live=last
            info.update(daily=daily,dayStart=day,historyStart=now-86400,stepSeconds=3600,historyAvailable=True)
            out["history"].update(graph)
    except Exception as exc:
        print("Indoor archive unavailable, using LOOP:",type(exc).__name__,flush=True)
    stamp=int(live["mtDateTime"]) if live.get("mtDateTime") else None
    age=now-int(stamp) if stamp else None
    stale=age is None or not 0<=age<=limit or bool(live.get("mtStale"))
    current={} if stale else {n:live.get(n) for n in AIR_NAMES[:-5]}
    aqi=current.get("mtAQI")
    code=None if aqi is None else 1+sum(aqi>x for x in (50,100,150,200,300))
    category=(None,"Good","Moderate","Unhealthy for Sensitive Groups","Unhealthy","Very Unhealthy","Hazardous")[code or 0]
    mode={1:"Spot",2:"Recent",3:"NowCast"}.get(current.get("mtAQIMode"))
    info.update(timestamp=stamp,ageSeconds=age,stale=stale,aqiCategory=category,aqiMethod=mode)
    current.update(mtDateTime=stamp,mtAge=age,mtStale=int(stale),mtMaxAge=limit,mtAQICategory=code)
    for report in reports:
        if report is reports[0] or any(k.startswith("current.mt") for k in report):
            for k in list(report):
                if k.startswith("current.mt"): del report[k]
            report.update({air_key(n):current.get(n) for n in AIR_NAMES})

def finite(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except (TypeError,ValueError,OverflowError): return None
def clean(value):
    if isinstance(value,float) and not math.isfinite(value): return None
    if isinstance(value,list): return [clean(x) for x in value]
    if isinstance(value,dict): return {k:clean(v) for k,v in value.items()}
    return value
def compact(source):
    result={"ScriptData":{},"LoopDataReport":{}}
    for name in ("ScriptData","LoopDataReport"):
        data=source.get(name,{})
        if isinstance(data,dict):
            result[name]={k:v for k,v in data.items() if any(k==p or k.startswith(p+".") or (p=="current.pm2_5" and k.startswith("current.pm2_5_aqi.")) for p in PREFIXES)}
    # Flat LoopData fields share the ScriptData namespace.
    result["ScriptData"].update({k:v for k,v in source.items() if isinstance(k,str) and any(k==p or k.startswith(p+".") for p in PREFIXES)})
    for fields in result.values():
        for key,value in list(fields.items()):
            if key in ("almanac.sunrise.raw","almanac.sunset.raw","current.dateTime.unix_epoch.raw") or key.endswith("time.raw"):
                if finite(value) is not None: fields[key]=int(float(value))
    if not any(result.values()): raise ValueError("No recognized LoopData observations")
    return clean(result)
def normalize(value,us,kind):
    v=finite(value)
    if v is None or us not in (1,16,17): return None
    if kind=="temp": return v if us==1 else v*1.8+32
    if kind=="pressure": return v if us==1 else v/33.8638867
    if kind in ("wind","gust"): return v if us==1 else v/1.609344 if us==16 else v*2.23693629
    if kind=="rain": return v if us==1 else v/2.54 if us==16 else v/25.4
    return v
DEFAULT_CONFIG="/etc/weewx/weewx.conf"
DEFAULT_SQLITE="/var/lib/weewx/weewx.sdb"
def identifier(name):
    # Only simple SQL identifiers from trusted WeeWX configuration.
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name):
        raise ValueError("Unsupported archive table name")
    return name

def archive_settings(conf,binding=None):
    binding=binding or str(conf.get("StdArchive",{}).get("data_binding","wx_binding"))
    bind=conf["DataBindings"][binding]
    database=conf["Databases"][bind["database"]]
    kind=str(database.get("database_type",""))
    # Merge type defaults first so per-database connection settings win.
    options=dict(conf.get("DatabaseTypes",{}).get(kind,{}))
    options.update(database)
    driver=str(options.get("driver","")).lower()
    table=identifier(str(bind.get("table_name","archive")))
    if kind.lower() in ("mysql","mariadb") or driver.endswith(".mysql"):
        return "mysql",options,table
    if kind.lower()=="sqlite" or driver.endswith(".sqlite"):
        root=Path(str(conf.get("WEEWX_ROOT","/")))
        base=root/str(options.get("SQLITE_ROOT","/var/lib/weewx"))
        return "sqlite",base/str(options["database_name"]),table
    raise ValueError("Unsupported WeeWX database type: "+kind)

def read_archive_config(path):
    try:
        from configobj import ConfigObj
    except ImportError as exc:
        raise RuntimeError("Install python3-configobj to read WeeWX configuration") from exc
    try:
        conf=ConfigObj(str(path),encoding="utf-8",interpolation=False,list_values=False,file_error=True)
    except Exception as exc:
        # A parser exception can contain the original line, including credentials.
        raise RuntimeError("Cannot parse WeeWX configuration; check file and permissions") from exc
    try:
        return archive_settings(conf)
    except KeyError as exc:
        raise ValueError("WeeWX archive database binding is incomplete") from exc

def aggregate_history(columns,read_rows,now):
    # Archive timestamps denote the END of each archive interval.
    end=int(now)//3600*3600
    # Map output series to (archive column, seconds per bucket, reducer, decimals).
    specs={"temp":("outTemp",3600,"avg",1),"pressure":("barometer",7200,"avg",3),
           "wind":("windSpeed",3600,"avg",1),"gust":("windGust",3600,"max",1),
           "rain":("rain",3600,"sum",3)}
    if not {"dateTime","usUnits"}<=columns: raise ValueError("archive table lacks required columns")
    active=[(k,v) for k,v in specs.items() if v[0] in columns]
    fields=[v[0] for _,v in active]
    buckets={k:[[] for _ in range(24)] for k in specs}
    if fields:
        for row in read_rows(fields,end-48*3600,end):
            stamp,us=row[:2]
            for i,(key,(_,span,_,_)) in enumerate(active):
                # Buckets are open on the left and closed on the right.
                # Subtract one second so a record at 10:00 belongs to the
                # interval ending at 10:00, including the last bucket.
                index=int((stamp-1-(end-24*span))//span)
                if 0<=index<24:
                    v=normalize(row[i+2],us,key)
                    if v is not None: buckets[key][index].append(v)
    result={}
    # Keep gaps distinct from true zero rain or calm wind. Only round the
    # final aggregate so small contributions survive unit conversion.
    for key, (_, _, operation, precision) in specs.items():
        series = []
        for samples in buckets[key]:
            if not samples:
                series.append(None)
                continue
            if operation == "avg":
                value = sum(samples) / len(samples)
            elif operation == "max":
                value = max(samples)
            else:
                value = sum(samples)
            series.append(round(value, precision))
        result[key] = series
    result["end"]=end
    return result

def history(db,now,table="archive"):
    table=identifier(table)
    con=sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro",uri=True,timeout=2)
    try:
        columns={r[1] for r in con.execute("PRAGMA table_info("+table+")")}
        def rows(fields,start,end):
            query="SELECT dateTime,usUnits,"+",".join(fields)+" FROM "+table+" WHERE dateTime>? AND dateTime<=? ORDER BY dateTime"
            return con.execute(query,(start,end))
        return aggregate_history(columns,rows,now)
    finally: con.close()

def mysql_history(options,table,now,connect=None,aggregate=aggregate_history):
    table=identifier(table)
    if connect is None:
        try:
            import pymysql
        except ImportError as exc:
            raise RuntimeError("Install python3-pymysql for the MariaDB/MySQL archive") from exc
        connect=pymysql.connect
    params=dict(host=str(options.get("host","localhost")),port=int(options.get("port",3306)),
        user=str(options.get("user","")),password=str(options.get("password","")),
        database=str(options["database_name"]),connect_timeout=5,read_timeout=8,
        write_timeout=8,autocommit=False,charset="utf8mb4")
    if options.get("unix_socket"): params["unix_socket"]=str(options["unix_socket"])
    if options.get("ssl_ca"):
        params["ssl"]={"ca":str(options["ssl_ca"]),"check_hostname":True}
        params["ssl_verify_cert"]=True
        params["ssl_verify_identity"]=True
    # Query credentials remain in process memory; never placed in argv or feed.
    con=connect(**params)
    try:
        with con.cursor() as cur:
            cur.execute("START TRANSACTION READ ONLY")
            cur.execute("SHOW COLUMNS FROM `"+table+"`")
            columns={r[0] for r in cur.fetchall()}
            def rows(fields,start,end):
                query="SELECT `dateTime`,`usUnits`,"+",".join("`"+f+"`" for f in fields)+" FROM `"+table+"` WHERE `dateTime`>%s AND `dateTime`<=%s ORDER BY `dateTime`"
                cur.execute(query,(start,end))
                return cur.fetchall()
            return aggregate(columns,rows,now)
    finally:
        con.close()

def configured_history(config,explicit_db,now):
    if explicit_db:
        print("Archive backend: SQLite (explicit override)",flush=True)
        return history(explicit_db,now)
    if not Path(config).is_file():
        if config!=DEFAULT_CONFIG: raise ValueError("Configured WeeWX configuration file does not exist")
        print("WeeWX configuration not found; using default SQLite archive",flush=True)
        return history(DEFAULT_SQLITE,now)
    kind,options,table=read_archive_config(config)
    print("Archive backend:", "MariaDB/MySQL" if kind=="mysql" else "SQLite", "table:",table,flush=True)
    return mysql_history(options,table,now) if kind=="mysql" else history(options,now,table)

def get_json(url,timeout=9):
    req=Request(url,headers={"User-Agent":"MagTagEnvironment/1.0 local weather display","Accept":"application/json"})
    with urlopen(req,timeout=timeout) as response:
        return json.load(response)
def iso(ts): return dt.datetime.fromtimestamp(ts,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def parse_stream(features,site,name,now):
    out={"site":site,"name":name}
    times=[]
    for param,key in (("00065","height"),("00060","flow")):
        groups={}
        for f in features:
            p=f.get("properties",{})
            if p.get("parameter_code")!=param: continue
            v=finite(p.get("value")); t=p.get("time")
            if v is None or v<0 or not isinstance(t,str): continue
            try: stamp=dt.datetime.fromisoformat(t.replace("Z","+00:00")).timestamp()
            except ValueError: continue
            if stamp>now+120: continue
            groups.setdefault(p.get("time_series_id",""),{})[stamp]=v
        if not groups: continue
        # Keep measurements and trends within one time series.
        g=max(groups.values(),key=lambda a:max(a))
        ts=sorted(g); last=ts[-1]; v=g[last]
        out[key]=round(v,2); out[key+"_time"]=int(last); times.append(last)
        recent=[t for t in ts if t>=last-3*3600]
        if len(recent)>1:
            earlier=g[recent[0]]; delta=v-earlier
            out[key+"_trend"]="rising" if delta>0.01 else "falling" if delta<-.01 else "steady"
    if times:
        out["observed_at"]=int(min(times))
        out["stale"]=now-min(times)>3600
    else: out["stale"]=True
    return out
def fetch_stream(site,name,now):
    # Modern USGS continuous measurements, two parameter requests so each
    # is bounded independently. Query 48 hours to show stale last values.
    features=[]
    for code in ("00065","00060"):
        query=urlencode({"monitoring_location_id":"USGS-"+site,"parameter_code":code,
           "datetime":iso(now-48*3600)+"/"+iso(now),"limit":1000,"f":"json"})
        try:
            payload=get_json("https://api.waterdata.usgs.gov/ogcapi/v0/collections/continuous/items?"+query)
            features.extend(payload.get("features",[]))
        except Exception as exc: print("USGS",code,"unavailable:",exc)
    out=parse_stream(features,site,name,now)
    if not any(k in out for k in ("height","flow")): raise ValueError("No usable USGS records")
    return out
def fetch_alerts(zone):
    if not zone: return []
    url="https://api.weather.gov/alerts/active?"+urlencode({"zone":zone})
    r=get_json(url)
    return [str(f.get("properties",{}).get("event","Weather alert"))[:70] for f in r.get("features",[])][:5]
def atomic_write(path,content):
    # Stage in the destination directory so replacement is atomic for
    # readers, even if the web root lives on a separate filesystem.
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix=".magtag-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as out:
            json.dump(content,out,separators=(",",":"),allow_nan=False)
            out.write("\n")
        os.chmod(temp,0o644); os.replace(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)
def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--loop-file",default="/var/www/html/weewx/loopdata/loop-data.txt")
    p.add_argument("--database",help="Explicit SQLite archive path; overrides WeeWX configuration")
    p.add_argument("--weewx-config",default=DEFAULT_CONFIG,help="Read active archive binding from this file")
    p.add_argument("--output",default="/var/www/html/weewx/loopdata/magtag.json")
    p.add_argument("--site",default="04232050"); p.add_argument("--stream-name",default="Allen Creek")
    p.add_argument("--usgs-seconds",type=int,default=300)
    p.add_argument("--nws-zone",default=""); p.add_argument("--alert-seconds",type=int,default=300)
    p.add_argument("--no-usgs",action="store_true")
    args=p.parse_args(argv); now=int(time.time()); prev={}
    try: prev=json.loads(Path(args.output).read_text())
    except (OSError,ValueError): pass
    source=json.loads(Path(args.loop_file).read_text()); out=compact(source)
    out.update(schema="magtag-weather-1",generated_at=now)
    try:
        out["history"]=configured_history(args.weewx_config,args.database,now)
        counts={k:sum(v is not None for v in vs) for k,vs in out["history"].items() if isinstance(vs,list)}
        print("Historical populated buckets:",counts,flush=True)
        if not any(counts.values()): print("Archive has no usable measurements in the last 48 hours",flush=True)
    except Exception as exc:
        # Database driver exceptions normally include host/user/error details, never password.
        # Avoid logging untrusted exception text from configuration or connection arguments.
        if isinstance(exc,(RuntimeError,ValueError,OSError,sqlite3.Error)):
            print("Archive unavailable:",exc,flush=True)
        else:
            print("Archive unavailable:",type(exc).__name__, str(exc.args[0]) if exc.args and isinstance(exc.args[0],int) else "",flush=True)
        out["history"]={}
    stream=prev.get("stream",{}) if prev.get("stream",{}).get("site")==args.site else {}
    checked=prev.get("usgs_checked",0) if stream else 0
    if args.no_usgs: stream={}; checked=0
    elif now-checked>=max(60,args.usgs_seconds):
        checked=now
        try:
            new=fetch_stream(args.site,args.stream_name,now)
            # Retain independently missing parameter only with original timestamp,
            # never masquerade it as a fresh reading.
            for key in ("height","flow"):
                if key not in new and key in stream:
                    for suffix in ("","_time","_trend"):
                        if key+suffix in stream: new[key+suffix]=stream[key+suffix]
            stream=new
        except Exception as exc: print("USGS unavailable:",exc)
    if stream:
        times=[stream[k] for k in ("height_time","flow_time") if k in stream]
        if times: stream["observed_at"]=min(times)
        stream["stale"]=not times or now-min(times)>3600
    out["stream"]=stream; out["usgs_checked"]=checked
    alerts=prev.get("alerts",[]) if prev.get("nws_zone")==args.nws_zone else []
    last_ok=int(prev.get("alerts_ok",0)) if prev.get("nws_zone")==args.nws_zone else 0
    alert_check=int(prev.get("alerts_checked",0)) if prev.get("nws_zone")==args.nws_zone else 0
    if args.nws_zone and now-alert_check>=max(60,args.alert_seconds):
        alert_check=now
        try: alerts=fetch_alerts(args.nws_zone); last_ok=now
        except Exception as exc: print("NWS alerts unavailable:",exc)
    out.update(alerts=alerts if args.nws_zone and now-last_ok<=max(600,args.alert_seconds*2) else [],
               alerts_ok=last_ok,alerts_checked=alert_check,nws_zone=args.nws_zone,
               alerts_fresh=bool(args.nws_zone and last_ok and now-last_ok<=max(600,args.alert_seconds*2)))
    add_indoor(out,args.weewx_config,int(time.time()))
    atomic_write(args.output,out)
    print("Published",args.output,Path(args.output).stat().st_size,"bytes")
if __name__=="__main__": main()
