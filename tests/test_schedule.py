"""Verify day/night transitions, midnight, DST, retry and low-battery precedence."""
import time,os,sys
sys.path.insert(0,'.')
os.environ['TZ']='UTC'; time.tzset()
from weather_data import http_date
from weather_schedule import choose_delay,parse_clock,parse_switch,in_night
start,end=parse_clock('23:00'),parse_clock('08:00')
def check(date,secs,night,**kw):
    epoch=http_date(date) if date else None
    result=choose_delay(epoch,kw.pop('zone','US/Eastern'),kw.pop('start',start),
                        kw.pop('end',end),300,1800,3600,60,**kw)
    assert result==(secs,night),(date,result,(secs,night),kw)

assert parse_switch('0') is False and parse_switch('1') is True
assert parse_switch('false') is False and parse_switch('true') is True
for bad in ('-1','2','maybe'):
    try: parse_switch(bad); assert False
    except ValueError: pass
for bad in ('24:00','8:00','12:60','xx:00',''):
    try: parse_clock(bad); assert False
    except ValueError: pass
assert in_night(23*60,start,end)
assert in_night(0,start,end)
assert not in_night(8*60,start,end)
assert not in_night(12*60,start,end)
assert in_night(11*60,10*60,14*60)
assert not in_night(14*60,10*60,14*60)
assert not in_night(0,start,start)
check('Thu, 17 Dec 2026 14:42:00 GMT',300,False)
check('Fri, 18 Dec 2026 04:00:00 GMT',1800,True)
check('Fri, 18 Dec 2026 08:00:00 GMT',1800,True)
check('Fri, 18 Dec 2026 13:00:00 GMT',300,False)
check('Fri, 18 Dec 2026 12:50:00 GMT',600,True)
check('Fri, 18 Dec 2026 03:58:00 GMT',120,False)
check('Fri, 18 Dec 2026 12:59:50 GMT',60,True)
check('Thu, 17 Dec 2026 14:42:00 GMT',3600,False,low=True)
check('Fri, 18 Dec 2026 12:50:00 GMT',3600,True,low=True)
check('Fri, 18 Dec 2026 08:00:00 GMT',1800,True,failed=True)
check('Thu, 17 Dec 2026 14:42:00 GMT',60,False,failed=True)
check('Thu, 17 Dec 2026 14:42:00 GMT',3600,False,failed=True,low=True)
check(None,1800,True,failed=True,night_hint=True)
check(None,60,False,failed=True)
check(None,3600,False,failed=True,low=True)
check('Wed, 01 Jul 2026 03:00:00 GMT',1800,True)
check('Sun, 08 Mar 2026 06:59:00 GMT',1800,True)
check('Sun, 08 Mar 2026 07:00:00 GMT',1800,True)
check('Sun, 01 Nov 2026 05:59:00 GMT',1800,True)
check('Sun, 01 Nov 2026 06:00:00 GMT',1800,True)
check('Fri, 18 Dec 2026 07:50:00 GMT',600,True,zone='UTC')
check('Fri, 18 Dec 2026 08:00:00 GMT',300,False,zone='UTC')
check('Fri, 18 Dec 2026 08:00:00 GMT',300,False,start=start,end=start)
check('Thu, 17 Dec 2026 16:00:00 GMT',1800,True,start=600,end=840)
assert choose_delay(None,'UTC',start,end,600,300,100,90,True,False,True)==(600,True)
print('Schedule: day/night, exact boundaries, overnight/low precedence, missing clock, custom window, UTC and DST passed')

from weather_schedule import parse_power_mode,select_power_profile
for mode in ("auto","external","battery"):
    assert parse_power_mode(mode.upper())==mode
for bad in ("foo","yes","0"):
    try: parse_power_mode(bad); assert False
    except ValueError: pass
def power_check(mode,host,low,date,want,source,failed=False):
    d,n,l,s=select_power_profile(mode,host,300,1800,60,300,low)
    assert s==source
    assert choose_delay(http_date(date),'US/Eastern',start,end,d,n,3600,60,l,failed)==want
day='Thu, 17 Dec 2026 14:42:00 GMT'
night='Fri, 18 Dec 2026 08:00:00 GMT'
power_check("auto",True,True,day,(60,False),"USB host")
power_check("auto",True,True,night,(300,True),"USB host")
power_check("auto",False,False,day,(300,False),"battery/unknown")
power_check("auto",False,True,night,(3600,True),"battery/unknown")
power_check("external",False,True,day,(60,False),"external (forced)")
power_check("external",False,False,night,(300,True),"external (forced)")
power_check("battery",True,True,day,(3600,False),"battery (forced)")
power_check("battery",True,False,night,(1800,True),"battery (forced)")
power_check("auto",True,True,night,(300,True),"USB host",failed=True)
assert select_power_profile("external",False,300,1800,120,600,False)[:3]==(120,600,False)
print('Power profile detection, external override, battery override, retry and throttling passed')

from weather_schedule import (update_voltage_power, EMPTY_POWER_STATE,
    pack_power_state, unpack_power_state, validate_power_thresholds, POWER_STATE_BYTES)
def sample_sequence(values,**kwargs):
    state=EMPTY_POWER_STATE
    states=[]
    for mv in values:
        state=update_voltage_power(state,mv,**kwargs)
        # Every transition is restored from emulated RTC sleep memory.
        state=unpack_power_state(pack_power_state(state))
        states.append(state)
    return states

states=sample_sequence([4187,4200,4195,4120,4100,4099,4200,4190,4200])
assert [s[0] for s in states]==[False,False,True,True,True,False,False,False,True]
assert sample_sequence([4150,4200,4190,4200])[-1]==(True,(4200,4190,4200))
assert not sample_sequence([4200,4170,4149,4200,4200])[-1][0]
assert not sample_sequence([4200,4200,None,4200,4200])[-1][0]
assert sample_sequence([4200,4200,4200,None])[-1]==EMPTY_POWER_STATE
assert sample_sequence([4200]*3,enabled=False)[-1]==EMPTY_POWER_STATE
assert not sample_sequence([4200]*4,cycles=5)[-1][0]
assert sample_sequence([4200]*5,cycles=5)[-1][0]
assert sample_sequence([4200,4200,4200],detect=4201)[-1]==EMPTY_POWER_STATE
assert sample_sequence([4200,4200,4200,4150],release=4160)[-1]==EMPTY_POWER_STATE
assert not sample_sequence([4200,4180,4200],stability=10)[-1][0]
assert unpack_power_state(bytes(POWER_STATE_BYTES))==EMPTY_POWER_STATE
assert unpack_power_state(b"VP1"+bytes([1,0])+bytes(POWER_STATE_BYTES-5))==EMPTY_POWER_STATE
validate_power_thresholds(4150,4100,40,3)
for args in ((4100,4150,40,3),(4150,4100,-1,3),(4150,4100,40,11)):
    try: validate_power_thresholds(*args); assert False
    except ValueError: pass
assert select_power_profile("auto",False,300,1800,60,300,False,True)==(60,300,False,"external (inferred voltage)")
assert select_power_profile("auto",False,300,1800,60,300,True,True)==(300,1800,True,"battery/unknown")
print('Stable sample window, hysteresis, invalid reading, configurable thresholds and power-state serialization passed')
