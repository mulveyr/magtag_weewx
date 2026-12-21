import sys, os, time
os.environ['TZ']='UTC'; time.tzset()
sys.path.insert(0,'.')
from weather_data import read_all_weather, clock_text, http_date

# Check the current screen fields using the parser the device runs.
def current(payload, units="US"):
    return read_all_weather(payload, units)[:3]

assert current({'ScriptData':{'current.outTemp.degree_F.raw':28.4,'current.windSpeed.mile_per_hour.raw':5.2,'day.rain.sum.inch.raw':0.02}},'METRIC') == (28.4,5.2,.02)
assert current({'LoopDataReport':{'current.outTemp.raw':32,'current.windSpeed.raw':0,'day.rain.sum.raw':0}})==(32.,0.,0.)
assert current({'current.outTemp.formatted':'45.1','day.rain.sum.raw':0})==(45.1,None,0.)
v=current({'LoopDataReport':{'current.outTemp.raw':0,'current.windSpeed.raw':16.09344,'day.rain.sum.raw':2.54}},'METRIC')
assert all(abs(a-b)<.00001 for a,b in zip(v,(32,10,1)))
v=current({'current.outTemp.raw':0,'current.windSpeed.raw':1,'day.rain.sum.raw':25.4},'METRICWX')
assert all(abs(a-b)<.00001 for a,b in zip(v,(32,2.24,1)))
assert current({'current.outTemp.raw':float('nan'),'day.rain.sum.raw':0})==(None,None,0.)
try: current({'x':1}); assert False
except ValueError: pass
for date,expected in [('Thu, 17 Dec 2026 14:42:00 GMT','9:42 AM'),('Wed, 01 Jul 2026 14:42:00 GMT','10:42 AM'),('Sun, 08 Mar 2026 06:59:00 GMT','1:59 AM'),('Sun, 08 Mar 2026 07:00:00 GMT','3:00 AM'),('Sun, 01 Nov 2026 05:59:00 GMT','1:59 AM'),('Sun, 01 Nov 2026 06:00:00 GMT','1:00 AM')]:
    assert clock_text(http_date(date))==expected,(date,clock_text(http_date(date)))
assert clock_text(None)=='Time unavailable'
assert clock_text(http_date('Thu, 17 Dec 2026 14:42:00 GMT'),'UTC')=='2:42 PM UTC'
print('Parser and Eastern/UTC clock tests passed')
