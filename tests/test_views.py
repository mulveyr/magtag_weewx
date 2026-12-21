import sys,os,time
sys.path.insert(0,'.')
os.environ['TZ']='UTC'; time.tzset()
from weather_data import *
from weather_display import render_page,render_updating
s={'current.outTemp.degree_F.raw':28.4,'current.windSpeed.mile_per_hour.raw':5.2,
'day.rain.sum.inch.raw':.02,'day.outTemp.max.degree_F.raw':34.5,'day.outTemp.min.degree_F.raw':20.4,
'current.dewpoint.degree_F.raw':18.2,'current.windchill.degree_F.raw':22.1,
'day.wind.max.mile_per_hour.raw':23.6,'day.outTemp.maxtime':'12:15:00 PM',
'day.outTemp.mintime':'07:01:00 AM','day.wind.maxtime':'08:18:00',
'1h.rain.sum.inch.raw':.01,'current.rainRate.inch_per_hour.raw':.04,'day.rainRate.max.inch_per_hour.raw':.12,
'day.windSpeed.max.mile_per_hour.raw':14.5,'day.windSpeed.min.mile_per_hour.raw':0.,
'day.windSpeed.maxtime':'10:28:00 AM','day.windSpeed.mintime':'01:22:00 AM'}
values=read_all_weather({'ScriptData':s})
assert values==(28.4,5.2,.02,34.5,20.4,18.2,22.1,None,23.6,'12:15 PM','7:01 AM','8:18 AM',.01,.04,.12,14.5,0.,'10:28 AM','1:22 AM'),values
assert apparent(values)==('WIND CHILL',22.1)
summer=list(values);summer[TEMP]=90;summer[HEAT]=95
assert apparent(summer)==('HEAT INDEX',95)
mild=list(values);mild[TEMP]=65
assert apparent(mild)==('FEELS LIKE',65)
assert read_all_weather({'current.outTemp.raw':0,'current.windSpeed.raw':16.09344,'day.rain.sum.raw':2.54,'current.rainRate.raw':2.54},'METRIC')[0:3]==(32.,10.,1.)
assert read_all_weather({'current.outTemp.raw':0,'current.rainRate.raw':25.4},'METRICWX')[RAIN_RATE]==1
assert read_all_weather({'current.outTemp.raw':20,'day.outTemp.maxtime.raw':1797518520},zone='UTC')[HIGH_TIME]=='2:42 PM'
assert read_all_weather({'LoopDataReport':{'day.rainRate.max.raw':0.0}})[RAIN_RATE_MAX]==0.0
assert read_all_weather({'LoopDataReport':{'day.rainRate.max.raw':2.54}},'METRIC')[RAIN_RATE_MAX]==1.
assert read_all_weather({'LoopDataReport':{'day.rainRate.max.raw':25.4}},'METRICWX')[RAIN_RATE_MAX]==1.
assert read_all_weather({'ScriptData':{'day.rainRate.max.inch_per_hour.raw':.12,
'day.windSpeed.max.mile_per_hour.raw':14.5,'day.windSpeed.min.mile_per_hour.raw':0.,
'day.windSpeed.maxtime':'10:28:00 AM','day.windSpeed.mintime':'01:22:00 AM'},'LoopDataReport':{'day.rainRate.max.raw':100}},'METRICWX')[RAIN_RATE_MAX]==.12
assert read_all_weather({'current.outTemp.raw':20})[RAIN_RATE_MAX] is None
assert read_all_weather({'current.outTemp.raw':20,'day.rainRate.max.raw':-1})[RAIN_RATE_MAX] is None
assert read_all_weather({'current.outTemp.raw':20,'day.outTemp.max.raw':30,'day.outTemp.min.raw':10,'day.wind.max.raw':20})[WIND_HIGH:]==(None,None,None,None)
assert read_all_weather({'day.windSpeed.max.raw':16.09344,'day.windSpeed.min.raw':0},'METRIC')[WIND_HIGH:WIND_LOW+1]==(10.,0.)
assert read_all_weather({'day.windSpeed.max.raw':4.4704,'day.windSpeed.min.raw':0},'METRICWX')[WIND_HIGH:WIND_LOW+1]==(10.,0.)
assert read_all_weather({'day.windSpeed.max.raw':12,'day.windSpeed.maxtime.raw':1797518520},zone='UTC')[WIND_HIGH_TIME]=='2:42 PM'
class Bitmap:
    def __init__(self): self.pixels={}
    def fill(self,v): self.pixels={}
    def __setitem__(self,xy,v):
        assert 0<=xy[0]<296 and 0<=xy[1]<128
        self.pixels[xy]=v
bitmap=Bitmap()
for p in range(4):
    for v in (values,EMPTY_WEATHER):
        render_page(bitmap,v,'9:42 AM','Outdoor',3.52,True,p)
    render_updating(bitmap,p)
print('Four views, missing values, event times, units, wind chill/heat index and rendering passed')
# Bottom labels are present even on the Updating and recharge screens.
for p in range(4):
    for low in (False,True):
        render_page(bitmap,values,'9:42 AM','Outdoor',3.52,low,p)
        assert all(bitmap.pixels[(x,113)]==1 for x in range(296))
        assert bitmap.pixels[(p*74+2,114)]==1
        assert bitmap.pixels.get((((p+1)%4)*74+2,114),0)==0
    render_updating(bitmap,p)
    assert bitmap.pixels[(p*74+2,114)]==1
print('Persistent four-button labels and active-page highlighting passed')

import weather_display as display
orig=display.text_at
drawn=[]
def capture(bitmap,text,font,x,y,ink=1):
    drawn.append(str(text))
    return orig(bitmap,text,font,x,y,ink)
display.text_at=capture
try:
    render_page(bitmap,values,'9:42 AM','Outdoor',3.92,False,2)
finally:
    display.text_at=orig
assert all(x in drawn for x in ('HIGH WIND','LOW WIND','14.5','0.0','23.6','10:28 AM','1:22 AM','8:18 AM'))
assert '34.5' not in drawn and '20.4' not in drawn
print('Wind page renders wind extrema, not temperature extrema')

# The source label is accurate on every page, including invalid voltage and
# rechargeable-battery warnings while USB power is confirmed.
display.text_at=capture
try:
    for page in range(4):
        for external in (False,True):
            label="External" if external else "Battery"
            drawn.clear()
            render_page(bitmap,values,'9:42 AM','Outdoor',4.19,False,page,external)
            assert label+" 4.19 V" in drawn
            drawn.clear()
            render_page(bitmap,values,'9:42 AM','Outdoor',3.52,True,page,external)
            assert label+" 3.52 V - RECHARGE" in drawn
            drawn.clear()
            render_page(bitmap,values,'9:42 AM','Offline',None,False,page,external)
            assert label+" --" in drawn
finally:
    display.text_at=orig
print('Power status label and low-battery warning on all four pages passed')
