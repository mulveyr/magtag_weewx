"""Regression: MagTag rejects time.localtime(0) despite its Unix epoch."""
import os, sys, time, calendar
sys.path.insert(0,'.')
os.environ['TZ']='UTC'; time.tzset()
import weather_data as wd
from weather_data import HIGH_TIME, LOW_TIME, GUST_TIME
# Values supplied by the real WeeWX response.
sample = {'ScriptData': {
    'day.outTemp.maxtime.raw':1797529834,
    'day.outTemp.mintime.raw':1797513054,
    'day.wind.maxtime.raw':1797528329,
    'day.outTemp.maxtime':'12:50:34 PM',
    'day.outTemp.mintime':'08:10:54 AM',
    'day.wind.maxtime':'12:25:29 PM',
    'current.outTemp.degree_F.raw':38.8,
    'current.windSpeed.mile_per_hour.raw':0.,
    'day.rain.sum.inch.raw':.01,
    'day.outTemp.max.degree_F.raw':39.,
    'day.outTemp.min.degree_F.raw':29.6,
    'current.dewpoint.degree_F.raw':24.887493182940183,
    'current.windchill.degree_F.raw':38.8,
    'current.heatindex.degree_F.raw':38.8,
    'day.wind.max.mile_per_hour.raw':10.,
    '1h.rain.sum.inch.raw':0.,
    'current.rainRate.inch_per_hour.raw':0.
}, 'LoopDataReport': {'day.rainRate.max.raw':0.0}}
class BoardTime:
    def __init__(self, offset=0, fail=False):
        self.offset, self.fail = offset, fail
    def localtime(self, native):
        unix=native+self.offset
        if native==0 or self.fail or not 946684800<=unix<=2147483647:
            raise OverflowError('timestamp out of range for platform time_t')
        return time.gmtime(unix)
    def mktime(self, stamp):
        return calendar.timegm(stamp)-self.offset
expected=(38.8,0.,.01,39.,29.6,24.89,38.8,38.8,10.,'12:50 PM','8:10 AM','12:25 PM',0.,0.,0.,None,None,None,None)
for fake in (BoardTime(), BoardTime(946684800), BoardTime(fail=True)):
    wd.time=fake
    assert wd.read_all_weather(sample)==expected, wd.read_all_weather(sample)
    actual=wd.read_all_weather(sample,zone='UTC')
    if fake.fail:
        assert actual[HIGH_TIME] is None and actual[LOW_TIME] is None and actual[GUST_TIME] is None
    else:
        assert actual[HIGH_TIME]=='5:50 PM' and actual[LOW_TIME]=='1:10 PM' and actual[GUST_TIME]=='5:25 PM', actual
wd.time=BoardTime()
sample['ScriptData']['day.outTemp.maxtime.raw']=4102444800
assert wd.read_all_weather(sample)==expected
del sample['ScriptData']['day.outTemp.maxtime']
actual=wd.read_all_weather(sample)
assert actual[HIGH_TIME] is None and actual[:9]==expected[:9]
print('CircuitPython restricted Unix time, 2000 epoch, overflow fallback and real station measurements passed')
