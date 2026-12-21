import sys,time,os
sys.path.insert(0,'.')
from weather_extra import *
from weather_data import *
from weather_pages import *
from weather_display import SMALL
# No hardware dependencies: bitmap checks every coordinate.
class Bitmap:
    def __init__(self): self.fill(0)
    def fill(self,v): self.pixels={}
    def __setitem__(self,xy,v):
        assert 0<=xy[0]<296 and 0<=xy[1]<128,xy
        self.pixels[xy]=v
groups=parse_groups(lambda k:None)
assert sorted(p for g in groups for p in g)==list(range(16))+[17,18,19,20]
for i,g in enumerate(groups):
    assert next_page(-1,i,groups)==g[0]
    for j,p in enumerate(g):
        assert next_page(p,i,groups)==g[(j+1)%len(g)]
        assert nav_info(p,groups)==(i,j,len(g))
try: parse_groups(lambda k:"current" if k.endswith("_B_SCREENS") else None)
except ValueError: pass
else: raise AssertionError("Duplicate group accepted")
groups=parse_groups(lambda k:"current,atmosphere,air_quality,solar,alerts" if k.endswith("_A_SCREENS") else None)
p={"ScriptData":{"current.outTemp.degree_F.raw":34.5,"current.windSpeed.mile_per_hour.raw":8.9,"current.rainRate.inch_per_hour.raw":.03,
"current.dateTime.unix_epoch.raw":1797518520,"current.windGust.mile_per_hour.raw":25,"current.barometer.inHg.raw":29.99,"trend.barometer.inHg.raw":-.09,
"current.outHumidity.raw":76,"current.pm2_5_aqi.raw":12,"current.pm2_5.raw":4,"current.windDir.raw":180,"day.windrose.banded":[[i,1] for i in range(16)],
"day.windrose.calm":100,"current.UV.raw":2,"current.radiation.raw":22,"almanac.sunrise.raw":1797510939,"almanac.sunset.raw":1797543406,"almanac.sun.visible.second.raw":32467,
"1h.outTemp.max.degree_F.raw":40,"1h.outTemp.min.degree_F.raw":30},
"history":{"temp":[28+i/2 for i in range(24)],"pressure":[29.7+i/100 for i in range(24)],"wind":[i%10 for i in range(24)],"gust":[i%10+3 for i in range(24)],"rain":[(i%3)*.01 for i in range(24)]},
"stream":{"name":"Allen Creek","height":1.36,"flow":32.8,"height_trend":"rising","flow_trend":"steady","observed_at":1797518520},
"alerts":["Winter Weather Advisory"],"alerts_ok":1797518520,"alerts_fresh":True,"nws_zone":"TEST"}
v=read_all_weather(p)
e=read_extra(p,epoch=unix_native(1797518520)+20)
assert e["age"]==20 and e["pressure"]==29.99 and e["aqi"]==12 and e["sunrise"]=="7:35 AM"
assert adaptive_reason(v,e)=="weather alert"
e["alert_active"]=False
assert adaptive_reason(v,e)=="active rain"
v=list(v); v[RAIN_RATE]=0
assert adaptive_reason(v,e)=="strong current gust"
e["gust_now"]=0
assert adaptive_reason(v,e)=="rapid temperature change"
e["temp_hour_max"]=e["temp_hour_min"]
assert adaptive_reason(v,e)=="falling pressure"
e["age"]=1000
assert adaptive_reason(v,e) is None
bitmap=Bitmap()
for screen in range(23):
    for vals,extras in ((v,e),(EMPTY_WEATHER,{})):
        render_screen(bitmap,vals,"9:42 AM","Outdoor",4.12,False,screen,True,extras,groups)
        group=nav_info(screen,groups)[0]
        assert bitmap.pixels[(group*74+2,114)]==1
    render_pending(bitmap,screen,groups)
print("All 23 screens, group wrap/reorder, empty data, bounds, alerts, and adaptive triggers passed")
