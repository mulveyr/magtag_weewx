"""Run from the weather package root."""
import sys
sys.path[:0]=[".","pi"]
import magtag_feed as f
from weather_extra import read_extra,unix_native
now=1797696000
raw={"current.mtTemp.degree_F.raw":68,"current.mtCO2.raw":811,"current.mtPM25.raw":5,
     "current.mtAQI.raw":55,"current.mtAQIMode.raw":3,"current.mtDateTime.raw":now-60,
     "current.mtStale.raw":0,"current.pm2_5_aqi.raw":81,"current.pm10_0.raw":42,"current.pm2_5.raw":26}
for source in (raw,{"ScriptData":raw},{"LoopDataReport":raw}):
    for offset in (0,90,91):
        data=f.compact(source)
        f.add_indoor(data,"/nonexistent/config",now+offset)
        fresh=offset<=90
        assert data["indoor"]["stale"]!=fresh
        assert data["indoor"]["aqiCategory"]==("Moderate" if fresh else None)
        assert data["ScriptData"]["current.mtCO2.raw"]==(811 if fresh else None)
        for obj in (data,source):
            e=read_extra(obj,epoch=unix_native(now+offset))
            assert e["aqi"]==81 and e["pm25"]==26
            assert ("indoor" in e)==fresh
            if fresh: assert e["indoor"]["PM25"]==5 and e["indoor"]["AQI"]==55
        assert not read_extra(data,epoch=None).get("indoor")
cols=("mtTemp","mtCO2","mtVOCIndex")
rows=[(now-3600,16,0,520,200),(now-100,16,20,750,100),(now,16,22,850,None)]
last,stats,bins,day=f.indoor_archive(cols,lambda *a:rows,now)
assert bins["mtCO2"][-2:]==[520,800] and bins["mtCO2"][0] is None
assert stats["mtTemp"]["max"]==71.6 and "mtVOCIndex" not in last
assert bins["mtVOCIndex"][-1]==100
assert f.indoor_archive(cols,lambda *a:[],now)[0]=={}
print("Indoor raw and compact feeds, stale cutoff, missing VOC, AirLink isolation and aggregates passed")
