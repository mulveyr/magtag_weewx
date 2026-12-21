import sys,tempfile,sqlite3,json,os
from pathlib import Path
sys.path.insert(0,'pi')
import magtag_feed as f
now=1797519600
with tempfile.TemporaryDirectory() as t:
    root=Path(t); db=root/'weewx.sdb'
    c=sqlite3.connect(db)
    c.execute('CREATE TABLE archive(dateTime INTEGER,usUnits INTEGER,outTemp REAL,barometer REAL,windSpeed REAL,windGust REAL,rain REAL)')
    c.executemany('INSERT INTO archive VALUES(?,?,?,?,?,?,?)',[(now-300,1,32,30,10,20,.1),(now,16,0,1015.916601,16.09344,32.18688,.254)])
    c.commit();c.close()
    h=f.history(db,now)
    assert h['temp'][-1]==32 and h['pressure'][-1]==30 and h['wind'][-1]==10 and h['gust'][-1]==20 and h['rain'][-1]==.2,h
    assert h['rain'][-2] is None
    loop=root/'loop.json'; out=root/'magtag.json'
    loop.write_text(json.dumps({"ScriptData":None,"LoopDataReport":{"current.outTemp.raw":32,"current.pm2_5_aqi.raw":12,"irrelevant":1}}))
    f.main(['--loop-file',str(loop),'--database',str(db),'--output',str(out),'--no-usgs'])
    o=json.loads(out.read_text())
    assert o['schema']=='magtag-weather-1' and o['LoopDataReport']['current.pm2_5_aqi.raw']==12 and 'irrelevant' not in o['LoopDataReport']
    assert o['stream']=={} and not o['alerts_fresh']
    assert not list(root.glob('.magtag-*'))
features=[]
for param in ('00065','00060'):
    for delta,v in ((-86400,100),(-3600,1),(-600,2)):
        features.append({'properties':{'parameter_code':param,'time':f.iso(now+delta),'value':str(v),'time_series_id':param}})
s=f.parse_stream(features,'04232050','Allen Creek',now)
assert s['height']==2 and s['flow']==2 and s['height_trend']=='rising' and not s['stale']
assert f.parse_stream(features,'04232050','Allen Creek',now+7200)['stale']
print('Read-only SQLite mixed units, missing buckets, compact feed, atomic publish and USGS trend passed')

# Simulate the actual WeeWX binding layout (remote MariaDB, nondefault port).
conf={
 'StdArchive':{'data_binding':'wx_binding'},
 'DataBindings':{'wx_binding':{'database':'archive_mysql','table_name':'archive'}},
 'Databases':{'archive_sqlite':{'database_name':'old.sdb','database_type':'SQLite'},
              'archive_mysql':{'database_name':'weewx','database_type':'MySQL'}},
 'DatabaseTypes':{'MySQL':{'driver':'weedb.mysql','host':'example.invalid','port':'3307','user':'test','password':'not-real'},
                  'SQLite':{'SQLITE_ROOT':'/var/lib/weewx'}}
}
kind, options, table=f.archive_settings(conf)
assert kind=='mysql' and table=='archive' and options['port']=='3307'
assert options['database_name']=='weewx'
class Cursor:
    def __init__(self): self.query=[]; self.data=[]
    def __enter__(self): return self
    def __exit__(self,*exc): pass
    def execute(self,stmt,args=None):
        self.query.append((stmt,args))
        if stmt.startswith('SHOW COLUMNS'):
            self.data=[(x,) for x in ('dateTime','usUnits','outTemp','barometer','windSpeed','windGust','rain')]
        elif stmt.startswith('SELECT'):
            assert args==(now-48*3600,now)
            self.data=[(now-300,1,32,30,10,20,.1),(now,16,0,1015.916601,16.09344,32.18688,.254)]
        elif stmt!='START TRANSACTION READ ONLY': raise AssertionError(stmt)
    def fetchall(self): return self.data
class Connection:
    def __init__(self): self.cur=Cursor(); self.closed=False
    def cursor(self): return self.cur
    def close(self): self.closed=True
conn=Connection()
def connect(**kw):
    assert kw['host']=='example.invalid' and kw['port']==3307
    assert kw['database']=='weewx' and kw['password']=='not-real'
    assert kw['autocommit'] is False
    return conn
result=f.mysql_history(options,table,now,connect=connect)
assert result==h
assert conn.closed and conn.cur.query[0][0]=='START TRANSACTION READ ONLY'
assert len(conn.cur.query)==3
# Config with explicit database overrides default connection settings.
conf['Databases']['archive_mysql']['port']='3308'
assert f.archive_settings(conf)[1]['port']=='3308'
conf['DataBindings']['wx_binding']['database']='archive_sqlite'
assert str(f.archive_settings(conf)[1])=='/var/lib/weewx/old.sdb'
try: f.identifier('archive; DROP TABLE X')
except ValueError: pass
else: raise AssertionError('unsafe identifier accepted')
print('MariaDB binding resolution, nondefault port, mock read-only query, SQLite parity and identifier validation passed')
