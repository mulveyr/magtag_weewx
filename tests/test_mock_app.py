"""Mock independent boots, retaining only alarm.sleep_memory across wakes."""
import os,sys,types,runpy,time
sys.path.insert(0,'.')
os.environ['CIRCUITPY_WIFI_SSID']='test'
os.environ['CIRCUITPY_WIFI_PASSWORD']='test'
os.environ['TZ']='UTC'; time.tzset()
os.environ['WEEWX_MAGTAG_FEED_ENABLED']='0'
os.environ['WEEWX_ADAPTIVE_REFRESH']='0'
os.environ["WEEWX_FAST_NAVIGATION"]="0"
os.environ["WEEWX_SKIP_UNCHANGED_REFRESH"]="0"
for letter,name in zip('ABCD',('current','daily','wind','rain')): os.environ['WEEWX_BUTTON_'+letter+'_SCREENS']=name
# Emulate CircuitPython's one-argument next() in each mocked interpreter
# boot so the test exercises the same iterator API as the board.
def circuitpython_next(iterator):
    return next(iterator)
def run_device():
    return runpy.run_path('code.py',init_globals={'next':circuitpython_next})
class Stop(BaseException): pass
class Bitmap:
    def __init__(self,*a): pass
    def fill(self,v): pass
    def __setitem__(self,xy,v): assert 0<=xy[0]<296 and 0<=xy[1]<128
class Group(list): pass
class Display:
    width=296; height=128; time_to_refresh=0; busy=False
    count=0
    def refresh(self): self.count+=1
display=Display()
class Radio:
    connected=False
    enabled=False
    def connect(self,ssid,pw,timeout):
        assert self.enabled
        self.connected=True
radio=Radio()
class Response:
    status_code=200
    headers={'Date':'Thu, 17 Dec 2026 14:42:00 GMT'}
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def json(self): return {'ScriptData':{'current.outTemp.raw':28.4,'current.windSpeed.raw':5.2,'day.rain.sum.raw':0.02,'day.outTemp.max.raw':34,'day.outTemp.min.raw':20,'current.dewpoint.raw':18,'current.windchill.raw':22,'day.wind.max.raw':24,'day.outTemp.maxtime':'12:15 PM','day.outTemp.mintime':'7:01 AM','day.wind.maxtime':'8:18 AM','1h.rain.sum.raw':.01,'current.rainRate.raw':.04,'day.rainRate.max.raw':.12,'day.windSpeed.max.raw':12.5,'day.windSpeed.min.raw':0.,'day.windSpeed.maxtime':'11:10 AM','day.windSpeed.mintime':'12:01 AM'}}
class Session:
    calls=0
    def __init__(self,*a): pass
    def get(self,*a,**k):
        Session.calls+=1
        if Session.calls in (2,5,7,9): raise OSError('network unavailable')
        res=Response()
        if Session.calls==4: res.headers={}
        if Session.calls in (6,8): res.headers={'Date':'Fri, 18 Dec 2026 04:30:00 GMT'}
        return res
class Pin:
    def __init__(self,name): self.name=name
    def switch_to_output(self,value): self.value=value
    def switch_to_input(self,pull): self.value=not held
    def __enter__(self): return self
    def __exit__(self,*a): self.deinit()
    def deinit(self): pass
class ADC:
    def __init__(self,pin): self.value=round(voltage/6.6*65535)
    def __enter__(self): return self
    def __exit__(self,*a): pass
class PinAlarm:
    def __init__(self,pin,value,pull): self.pin=pin; self.value=value; self.pull=pull
class TimeAlarm:
    def __init__(self,monotonic_time): self.monotonic_time=monotonic_time
def mod(name,**kwargs):
    m=types.SimpleNamespace(**kwargs)
    sys.modules[name]=m
    return m
held=False
voltage=3.92
mod('board',DISPLAY=display,NEOPIXEL_POWER='neo',SPEAKER_ENABLE='speaker',BUTTON_A='D11',BUTTON_B='D12',BUTTON_C='D14',BUTTON_D='D15',BATTERY='BATTERY')
mod('analogio',AnalogIn=ADC)
mod('digitalio',DigitalInOut=Pin,Pull=types.SimpleNamespace(UP='up'))
mod('displayio',Bitmap=Bitmap,Palette=lambda n:[0]*n,Group=Group,TileGrid=lambda *a,**k:None)
mod('wifi',radio=radio); mod('socketpool',SocketPool=lambda radio:object())
mod('adafruit_requests',Session=Session)
delays=[]
def exit_sleep(wake,*buttons,preserve_dios=()):
    assert not radio.enabled
    assert [(p.name,p.value) for p in preserve_dios]==[('neo',True),('speaker',False)]
    delays.append(round(wake.monotonic_time-time.monotonic()))
    assert len(buttons)==(0 if held or os.environ.get('WEEWX_BUTTON_WAKE')=='0' else 4)
    if buttons:
        assert [(b.pin,b.value,b.pull) for b in buttons]==[('D11',False,True),('D12',False,True),('D14',False,True),('D15',False,True)]
    alarm.wake_alarm=buttons[1] if Session.calls==2 else wake
    raise Stop()
alarm=mod('alarm',sleep_memory=bytearray(512),wake_alarm=None,
          time=types.SimpleNamespace(TimeAlarm=TimeAlarm),
          pin=types.SimpleNamespace(PinAlarm=PinAlarm),
          exit_and_deep_sleep_until_alarms=exit_sleep)
import weather_display
seen=[]
real_render=weather_display.render_page
def render(bitmap,values,stamp,status,battery,low,page,external_power=False):
    seen.append((values,stamp,status,battery,low,page,external_power)); real_render(bitmap,values,stamp,status,battery,low,page,external_power)
weather_display.render_page=render
real_sleep=time.sleep
time.sleep=lambda s: None
try:
    for i in range(9):
        radio.connected=False
        voltage=3.52 if i in (1,2,8) else 3.92
        os.environ['WEEWX_BUTTON_WAKE']='0' if i>=5 else '1'
        held=i==4
        try: run_device()
        except Stop: pass
finally:
    time.sleep=real_sleep
assert [s[2] for s in seen]==['Outdoor','Offline','Outdoor','Outdoor','Offline','Outdoor','Offline','Outdoor','Offline']
assert seen[0][:2]==seen[1][:2]==seen[2][:2]
assert all(s[0][14]==.12 and s[0][15:]==(12.5,0.,'11:10 AM','12:01 AM') for s in seen)
assert seen[3][1]==seen[4][1]=='Time unavailable'
assert delays==[300,3600,3600,300,60,1800,1800,1800,3600],delays
assert display.count==10
assert [s[5] for s in seen]==[0,0,1,1,1,1,1,1,1]
assert [s[4] for s in seen]==[False,True,True,False,False,False,False,False,True]
assert all(abs(s[3]-v)<.001 for s,v in zip(seen,[3.92,3.52,3.52,3.92,3.92,3.92,3.92,3.92,3.52]))
print('Nine independent boots: daytime, nighttime, disabled button, held button, low battery, offline timer fallback, cache and recovery passed')

# Direct selection for each independent manual wake; no polling window.
os.environ['WEEWX_BUTTON_WAKE']='1'
held=False
voltage=3.92
time.sleep=lambda s: None
try:
    for i,name in enumerate(('D11','D12','D14','D15')):
        alarm.wake_alarm=PinAlarm(name,False,True)
        radio.connected=False
        before=display.count
        try: run_device()
        except Stop: pass
        assert seen[-1][5]==i
        assert display.count==before+2 # Updating + weather
finally:
    time.sleep=real_sleep
print('All four independent direct button wakes and Updating screens passed')

# Reject all-four and pin retention; prove the firmware fallback stays deep.
attempts=[]
def reject_four(wake,*buttons,**kwargs):
    attempts.append(tuple(b.pin for b in buttons))
    if len(buttons)>2: raise RuntimeError('firmware rejects four alarms')
    assert attempts[-1]==('D11','D15')
    raise Stop()
alarm.exit_and_deep_sleep_until_alarms=reject_four
alarm.wake_alarm=None
radio.connected=False
time.sleep=lambda s:None
try:
    try: run_device()
    except Stop: pass
finally:
    time.sleep=real_sleep
assert attempts==[('D11','D12','D14','D15'),('D11','D12','D14','D15'),('D11','D15')],attempts
print('Four-button rejection: two-button true deep-sleep fallback passed')

# If even the outer pair is rejected, do not crash or silently light-sleep.
attempts=[]
def reject_buttons(wake,*buttons,**kwargs):
    attempts.append(tuple(b.pin for b in buttons))
    if buttons: raise ValueError('firmware rejects button wake')
    raise Stop()
alarm.exit_and_deep_sleep_until_alarms=reject_buttons
alarm.wake_alarm=None
radio.connected=False
time.sleep=lambda s:None
try:
    try: run_device()
    except Stop: pass
finally:
    time.sleep=real_sleep
assert attempts==[('D11','D12','D14','D15'),('D11','D12','D14','D15'),('D11','D15'),()],attempts
print('Timer-only true deep sleep fallback passed')

# Real app path: change USB enumeration across sequential timer wakes.
# Low battery warning remains present in fast profile, while cadence changes.
supervisor=mod('supervisor',runtime=types.SimpleNamespace(usb_connected=True))
alarm.exit_and_deep_sleep_until_alarms=exit_sleep
alarm.wake_alarm=None
held=False
voltage=3.52
start_index=len(delays)
time.sleep=lambda s:None
try:
    for mode,host in (('auto',True),('auto',False),('external',False),('battery',True)):
        os.environ['WEEWX_POWER_MODE']=mode
        supervisor.runtime.usb_connected=host
        radio.connected=False
        try: run_device()
        except Stop: pass
        assert seen[-1][4] is True
finally:
    time.sleep=real_sleep
    os.environ.pop('WEEWX_POWER_MODE',None)
assert delays[start_index:]==[60,3600,60,3600],delays[start_index:]
assert [s[6] for s in seen[-4:]]==[True,False,True,False]
print('USB connect/disconnect, manual overrides and continued low-battery warning passed')

# Verify full app inference across independent boots and both memory sizes.
os.environ['WEEWX_POWER_MODE']='auto'
supervisor.runtime.usb_connected=False
for size in (512,256):
    alarm.sleep_memory=bytearray(size)
    alarm.wake_alarm=None
    start_index=len(delays)
    time.sleep=lambda s:None
    try:
        for voltage in (4.187,4.20,4.195,4.12,4.099,4.20,4.19,4.20,3.5):
            radio.connected=False
            try: run_device()
            except Stop: pass
    finally:
        time.sleep=real_sleep
    assert delays[start_index:]==[300,300,60,60,300,300,300,60,3600],delays[start_index:]
    assert [s[6] for s in seen[-9:]]==[False,False,True,True,False,False,False,True,False]
    assert bytes(alarm.sleep_memory[:3])==b'WX4' # Weather cache still retained.
print('Voltage power inference across deep sleep, hysteresis, re-entry, low battery and 256/512-byte memory passed')
# Confirm host power is immediate, and removing host starts a fresh inference window.
alarm.sleep_memory=bytearray(512)
alarm.wake_alarm=None
voltage=4.20
start_index=len(delays)
time.sleep=lambda s:None
try:
    for host in (True,False,False,False):
        supervisor.runtime.usb_connected=host
        radio.connected=False
        try: run_device()
        except Stop: pass
finally:
    time.sleep=real_sleep
assert delays[start_index:]==[60,300,300,60]
assert [s[6] for s in seen[-4:]]==[True,False,False,True]
print('Host detection takes precedence and USB disconnect restarts voltage inference')

# Compact-feed navigation and adaptive delay through complete mocked boots.
import weather_pages
from calendar import timegm
for letter in 'ABCD': os.environ.pop('WEEWX_BUTTON_'+letter+'_SCREENS',None)
os.environ.update(WEEWX_MAGTAG_FEED_ENABLED='1',WEEWX_ADAPTIVE_REFRESH='1',WEEWX_POWER_MODE='battery')
new_seen=[]; original_screen=weather_pages.render_screen
def screen(*args):
    new_seen.append((args[2],args[3],args[6],args[8]))
    return original_screen(*args)
weather_pages.render_screen=screen
urls=[]
class RichResponse(Response):
    def json(self):
        r=super().json(); r.update(schema='magtag-weather-1',generated_at=1797518520,
            history={'temp':[1,2,3]},stream={'name':'Allen Creek','height':1.2,'observed_at':1797518520})
        r['ScriptData']['current.dateTime.unix_epoch.raw']=1797518520
        return r
stale_feed=False
def rich_get(self,url,**kw):
    urls.append(url)
    if url.endswith('magtag.json'):
        r=RichResponse()
        if stale_feed:
            r.headers={'Date':'Thu, 17 Dec 2026 15:42:00 GMT'}
        return r
    return Response()
Session.get=rich_get
alarm.sleep_memory=bytearray(512); alarm.wake_alarm=None
voltage=3.92; start_index=len(delays)
time.sleep=lambda s:None
try:
    for pin in (None,'D11','D11','D11','D11','D14','D14','D15','D15','D15','D15'):
        if pin: alarm.wake_alarm=PinAlarm(pin,False,True)
        radio.connected=False
        try: run_device()
        except Stop: pass
    assert [x[2] for x in new_seen]==[0,4,5,6,17,2,10,3,13,14,15],new_seen
    assert all(x==120 for x in delays[start_index:])
    assert all(u.endswith('magtag.json') for u in urls)
    # Stale compact payload must fall back to the original endpoint.
    stale_feed=True; radio.connected=False
    try: run_device()
    except Stop: pass
    assert urls[-1].endswith('loop-data.txt')
    assert new_seen[-1][2]==15 and not new_seen[-1][3]['stream']
    # Low battery wins over active rain.
    voltage=3.52; stale_feed=False; radio.connected=False
    try: run_device()
    except Stop: pass
    assert delays[-1]==3600
finally:
    time.sleep=real_sleep
print('Complete app compact feed, button cycling, page retention, staleness fallback and adaptive low-battery precedence passed')

# Default fast path: fake monotonic clock, actual debounce intervals, display
# cooldown and busy time. Several presses during cooldown coalesce.
os.environ.update(WEEWX_FAST_NAVIGATION='1',WEEWX_SKIP_UNCHANGED_REFRESH='1',
                  WEEWX_NAVIGATION_WINDOW_SECONDS='5',WEEWX_MANUAL_CACHE_SECONDS='120',
                  WEEWX_UPDATE_INDICATOR='led',WEEWX_FORCE_REFRESH_HOLD_MS='1000')
os.environ['WEEWX_POWER_MODE']='battery'
alarm.sleep_memory=bytearray(512)
alarm.wake_alarm=PinAlarm('D11',False,True)
voltage=3.92
clock=[0.]
real_monotonic=time.monotonic
def fake_sleep(seconds): clock[0]+=max(0,seconds)
time.sleep=fake_sleep
time.monotonic=lambda:clock[0]
class TimedDisplay:
    width=296; height=128
    count=0; last=-100
    @property
    def busy(self): return clock[0]-self.last<.3
    @property
    def time_to_refresh(self): return max(0,2-(clock[0]-self.last))
    def refresh(self):
        assert self.time_to_refresh<=1e-6
        self.last=clock[0]; self.count+=1
timed=TimedDisplay()
sys.modules['board'].DISPLAY=timed
sys.modules['board'].NEOPIXEL='pixel'
presses={'D12':[(.5,.68)],'D14':[(.8,1.0)],'D15':[(2.8,4.15)]}
led_writes=[]
mod('neopixel_write',neopixel_write=lambda p,buf:led_writes.append(bytes(buf)))
# At bitmap allocation, the early pulse must already have happened.
boot_checkpoints=[]
class EarlyAckBitmap(Bitmap):
    def __init__(self,*args):
        boot_checkpoints.append((clock[0],list(led_writes)))
        super().__init__(*args)
sys.modules['displayio'].Bitmap=EarlyAckBitmap
class TimedPin(Pin):
    def __init__(self,name): super().__init__(name); self.input=False; self._value=True
    def switch_to_input(self,pull): self.input=True
    def switch_to_output(self,value): self.input=False; self._value=value
    @property
    def value(self):
        if self.input: return not any(a<=clock[0]<b for a,b in presses.get(self.name,[]))
        return self._value
    @value.setter
    def value(self,v): self._value=v
sys.modules['digitalio'].DigitalInOut=TimedPin
radio.connected=False
before=len(urls); start_seen=len(new_seen)
try:
    try: run_device()
    except Stop: pass
    assert timed.count==3,timed.count
    assert len(boot_checkpoints)==1
    assert boot_checkpoints[0][1]==[bytes((0,)*9+(8,8,8)),bytes(12)],boot_checkpoints
    assert boot_checkpoints[0][0]<.1,boot_checkpoints
    assert [x[2] for x in new_seen[start_seen:]]==[4,2,2],new_seen[start_seen:]
    assert len(urls)-before==2,urls[before:]
    assert any(any(buf) for buf in led_writes) and not any(led_writes[-1])
    # Original MagTag: left-to-right buttons A/B/C/D drive reversed hardware
    # indices 3/2/1/0. Test every visible LED pulse, including queued presses.
    assert [tuple(i for i in range(4) if any(buf[i*3:i*3+3]))
            for buf in led_writes if any(buf)]==[(3,),(2,),(1,),(0,)]
    assert clock[0]>=9 and clock[0]<15,clock
    # Low battery bypasses the awake window; one refresh and one fetch.
    presses.clear(); timed.last=-100; timed.count=0; clock[0]=0
    alarm.wake_alarm=PinAlarm('D11',False,True); voltage=3.52
    radio.connected=False; before=len(urls)
    try: run_device()
    except Stop: pass
    assert timed.count==1 and len(urls)-before==1 and delays[-1]==3600
    assert clock[0]<3
    # An identical timer frame skips the second repaint, including query time.
    timed.last=-100; timed.count=0; clock[0]=0
    voltage=3.92; alarm.sleep_memory=bytearray(512); alarm.wake_alarm=None
    for _ in range(2):
        radio.connected=False
        try: run_device()
        except Stop: pass
    assert timed.count==1,timed.count
    # Alternate wiring is configurable; no settings edit needed for original.
    os.environ['WEEWX_BUTTON_LED_MAP']='0,1,2,3'
    alarm.wake_alarm=PinAlarm('D11',False,True)
    timed.last=-100; clock[0]=0; radio.connected=False; led_writes.clear()
    try: run_device()
    except Stop: pass
    assert [tuple(i for i in range(4) if any(buf[i*3:i*3+3]))
            for buf in led_writes if any(buf)]==[(0,)]
    # Bad maps cannot prevent a weather update.
    os.environ['WEEWX_BUTTON_LED_MAP']='0,0,2,7'
    alarm.wake_alarm=PinAlarm('D11',False,True)
    timed.last=-100; clock[0]=0; radio.connected=False; led_writes.clear()
    try: run_device()
    except Stop: pass
    assert [tuple(i for i in range(4) if any(buf[i*3:i*3+3]))
            for buf in led_writes if any(buf)]==[(3,)]
    os.environ.pop('WEEWX_BUTTON_LED_MAP',None)
    # Timer wakes never flash even with early LED enabled.
    alarm.wake_alarm=TimeAlarm(clock[0])
    timed.last=-100; clock[0]=0; radio.connected=False; led_writes.clear()
    try: run_device()
    except Stop: pass
    assert not led_writes
    # Preserve indicator selection: none means no flash during a manual wake.
    os.environ['WEEWX_UPDATE_INDICATOR']='none'
    alarm.wake_alarm=PinAlarm('D11',False,True)
    timed.last=-100; clock[0]=0; radio.connected=False; led_writes.clear()
    try: run_device()
    except Stop: pass
    assert not led_writes
    os.environ['WEEWX_UPDATE_INDICATOR']='led'
finally:
    time.sleep=real_sleep
    time.monotonic=real_monotonic
print('Fast navigation: LED feedback, coalesced button changes, cached graph data, forced refresh, low-battery bypass, identical timer frame passed')

# The light sleep API returns the alarm to the same interpreter. Reuse the
# full graph snapshot on short button wakes, and query again on timer wakes.
time.sleep=fake_sleep
time.monotonic=lambda:clock[0]
try:
    os.environ.update(WEEWX_SLEEP_MODE='light',WEEWX_POWER_MODE='battery',
                      WEEWX_NAVIGATION_WINDOW_SECONDS='0',WEEWX_SKIP_UNCHANGED_REFRESH='0')
    alarm.sleep_memory=bytearray(512); alarm.wake_alarm=None
    clock[0]=0; timed.last=-100; voltage=3.92; radio.connected=False
    led_writes.clear(); presses.clear(); boot_checkpoints.clear()
    light_calls=[]
    def light_sleep(timer,*buttons):
        assert not radio.enabled and len(buttons)==4
        light_calls.append(timer)
        if len(light_calls)<=2:
            clock[0]+=5
            return buttons[len(light_calls)-1]
        if len(light_calls)==3:
            clock[0]=timer.monotonic_time
            return timer
        raise Stop()
    alarm.light_sleep_until_alarms=light_sleep
    before=len(urls); start_seen=len(new_seen); deep_before=len(delays)
    try: run_device()
    except Stop: pass
    assert len(light_calls)==4 and len(delays)==deep_before
    assert len(urls)-before==2,urls[before:]
    assert [x[2] for x in new_seen[start_seen:]]==[0,4,1,1],new_seen[start_seen:]
    assert len(boot_checkpoints)==1 and len([b for b in led_writes if any(b)])==2
    # Low battery always uses deep sleep, including configured light mode.
    voltage=3.52; alarm.wake_alarm=None; alarm.sleep_memory=bytearray(512)
    try: run_device()
    except Stop: pass
    assert len(light_calls)==4 and delays[-1]==3600
    # A missing light-sleep implementation cannot strand the monitor.
    voltage=3.92; alarm.wake_alarm=None; alarm.sleep_memory=bytearray(512)
    def unsupported(*args): raise NotImplementedError('light sleep')
    alarm.light_sleep_until_alarms=unsupported
    deep_before=len(delays)
    try: run_device()
    except Stop: pass
    assert len(delays)==deep_before+1
    # Auto chooses light on external power and deep on battery.
    os.environ.update(WEEWX_SLEEP_MODE='auto',WEEWX_POWER_MODE='external')
    def one_light(*args): light_calls.append(args[0]); raise Stop()
    alarm.light_sleep_until_alarms=one_light
    try: run_device()
    except Stop: pass
    assert len(light_calls)==5
    os.environ['WEEWX_POWER_MODE']='battery'
    deep_before=len(delays)
    try: run_device()
    except Stop: pass
    assert len(delays)==deep_before+1

    # DNS cache survives independent simulated deep boots; failed address
    # is evicted and original hostname retried, with the next boot resolving.
    os.environ.update(WEEWX_SLEEP_MODE='deep',WEEWX_DNS_CACHE_SECONDS='3600')
    alarm.sleep_memory=bytearray(512); alarm.wake_alarm=None
    dns_calls=[]; http_calls=[]; fail_address=[False]
    class Pool:
        def getaddrinfo(self,host,port):
            dns_calls.append((host,port))
            return [(2,1,0,'',('192.0.2.6',port))]
    sys.modules['socketpool'].SocketPool=lambda radio:Pool()
    def dns_get(self,url,**kw):
        http_calls.append((url,kw['headers']))
        if fail_address[0] and '192.0.2.6' in url:
            fail_address[0]=False
            raise OSError('address moved')
        return RichResponse()
    Session.get=dns_get
    for i in range(2):
        radio.connected=False
        try: run_device()
        except Stop: pass
    assert len(dns_calls)==1,dns_calls
    assert len(http_calls)==2 and all('192.0.2.6' in u and h['Host']=='pi4.local' for u,h in http_calls)
    fail_address[0]=True
    try: run_device()
    except Stop: pass
    assert http_calls[-1][0].startswith('http://pi4.local/'),http_calls
    try: run_device()
    except Stop: pass
    assert len(dns_calls)==2 and '192.0.2.6' in http_calls[-1][0]
finally:
    time.sleep=real_sleep
    time.monotonic=real_monotonic
print('Light resume, low-battery override, auto mode, fallback, deep-retained DNS and hostname retry passed')

# A transient outage in a long-running light session must produce Offline,
# release the radio and restart cleanly through alarm sleep. Watchdog is
# armed only during work; it never counts down during intentional sleep.
time.sleep=fake_sleep
time.monotonic=lambda:clock[0]
try:
    os.environ.update(WEEWX_SLEEP_MODE='light',WEEWX_POWER_MODE='battery',
                      WEEWX_OFFLINE_DEEP_SLEEP='1',WEEWX_WATCHDOG_SECONDS='90',
                      WEEWX_LIGHT_SLEEP_MAX_CYCLES='60')
    alarm.sleep_memory=bytearray(512); alarm.wake_alarm=None
    clock[0]=0; timed.last=-100; voltage=3.92; radio.connected=False
    class WD:
        mode=None
        timeout=0
        feeds=0
        def feed(self):
            assert self.mode=='reset'
            self.feeds+=1
    wd=WD()
    mod('microcontroller',watchdog=wd,cpu=types.SimpleNamespace(reset_reason='power'),
        ResetReason=types.SimpleNamespace(WATCHDOG='watchdog'))
    mod('watchdog',WatchDogMode=types.SimpleNamespace(RESET='reset'))
    cleanup=[]
    def close_all(pool,release_references=False):
        assert radio.enabled and release_references
        cleanup.append(pool)
    mod('adafruit_connection_manager',connection_manager_close_all=close_all)
    outage=[False]; light_count=[0]
    def outage_get(self,url,**kw):
        assert kw['headers']['Connection']=='close'
        assert wd.mode=='reset'
        if outage[0]: raise OSError('simulated outage')
        return RichResponse()
    Session.get=outage_get
    def outage_light(timer,*buttons):
        assert wd.mode is None and not radio.enabled
        light_count[0]+=1
        if light_count[0]==1:
            outage[0]=True
            clock[0]=timer.monotonic_time
            return timer
        raise Stop()
    alarm.light_sleep_until_alarms=outage_light
    original_exit=alarm.exit_and_deep_sleep_until_alarms
    def guarded_deep(*args,**kwargs):
        assert wd.mode is None and not radio.enabled
        original_exit(*args,**kwargs)
    alarm.exit_and_deep_sleep_until_alarms=guarded_deep
    d=len(delays)
    try: run_device()
    except Stop: pass
    assert light_count[0]==1 and len(delays)==d+1 and delays[-1]==60
    assert new_seen[-1][1]=='Offline',new_seen[-1]
    assert cleanup and wd.feeds>0
    outage[0]=False
    radio.connected=False
    try: run_device()
    except Stop: pass
    assert light_count[0]==2 and new_seen[-1][1]!='Offline'
    # Invalid wake result is never treated as successful program completion.
    alarm.light_sleep_until_alarms=lambda *a:None
    d=len(delays)
    try: run_device()
    except Stop: pass
    assert len(delays)==d+1
    # Display permanently busy, including on the offline render path.
    class BrokenDisplay(TimedDisplay):
        @property
        def busy(self): return True
    sys.modules['board'].DISPLAY=BrokenDisplay()
    d=len(delays); started=clock[0]
    try: run_device()
    except Stop: pass
    assert len(delays)==d+1 and 30<=clock[0]-started<35
    sys.modules['board'].DISPLAY=timed
    # Periodic maintenance reboot bounds the runtime of a light session.
    os.environ['WEEWX_LIGHT_SLEEP_MAX_CYCLES']='1'
    def timer_light(timer,*buttons):
        clock[0]=timer.monotonic_time
        return timer
    alarm.light_sleep_until_alarms=timer_light
    d=len(delays)
    try: run_device()
    except Stop: pass
    assert len(delays)==d+1
finally:
    time.sleep=real_sleep
    time.monotonic=real_monotonic
print('Offline recovery, socket cleanup, watchdog lifecycle, invalid wake, stuck display and maintenance restart passed')
