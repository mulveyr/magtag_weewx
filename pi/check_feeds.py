"""Check freshness of MagTag Air readings in both files on the WeeWX host."""
from pathlib import Path
import json,time,sys
root=Path(sys.argv[1] if len(sys.argv)>1 else '/var/www/html/weewx/loopdata')
failed=False
for name in ('loop-data.txt','magtag.json'):
    try:
        doc=json.loads((root/name).read_text())
        report=next((r for r in (doc.get('ScriptData'),doc.get('LoopDataReport'),doc)
                     if isinstance(r,dict) and r.get('current.mtDateTime.raw')),None)
        if report is None: raise ValueError('No snapshot yet or missing field declaration')
        age=int(time.time())-int(report['current.mtDateTime.raw'])
        fresh=0<=age<=int(report.get('current.mtMaxAge.raw',150)) and report.get('current.mtStale.raw')==0
        failed|=not fresh
        print(name,'fresh' if fresh else 'STALE',age,'seconds')
        for n in ('mtTemp.degree_F','mtHumidity','mtCO2','mtVOCIndex','mtPM25','mtAQI','pm2_5','pm2_5_aqi'):
            print(' ',n,report.get('current.'+n+'.raw'))
        if name=='magtag.json':
            info=doc.get('indoor',{})
            print('History available',info.get('historyAvailable'),'AQI method',info.get('aqiMethod'))
            failed|=not info.get('historyAvailable')
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print(name,exc)
        failed=True
sys.exit(int(failed))
