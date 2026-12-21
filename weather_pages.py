"""Extended MagTag views, 296 x 128. Keep all graph work bounded."""
import math
import weather_display as d
from weather_data import number
from weather_extra import nav_info,TITLES

def short_title(page,groups):
    group,n,total=nav_info(page,groups)
    name=TITLES[page]
    # The time occupies the right half of the header.
    if total>1:
        short=("Current","Daily","Wind","Rain","Atmosphere","Air quality","Sun / daylight",
               "Temp history","Pressure","Monthly","Wind dir","Wind rose","Wind history",
               "Rain history","Rain totals","Stream gauge","Alerts","In / Out","Indoor","CO2","PM2.5","VOC","AQI")[page]
        return "%s %d/%d"%(short,n+1,total)
    return name

def line(b,x,y,x2,y2):
    steps=max(abs(x2-x),abs(y2-y))
    if not steps: b[x,y]=1; return
    for i in range(steps+1):
        b[x+(x2-x)*i//steps,y+(y2-y)*i//steps]=1

def txt(b,s,x,y): d.text_at(b,str(s),d.SMALL,x,y)
def val(v,places=1):
    n=number(v)
    return "--" if n is None else (("%.0f" if places==0 else "%.2f" if places==2 else "%.1f")%n)
def cell(b,i,label,v,unit="",places=1):
    x=10+148*(i%2); y=17+40*(i//2)
    txt(b,label,x,y)
    value=val(v,places) if not isinstance(v,str) else v
    font=d.VALUE
    if d.width(value,font)+d.width(unit,d.SMALL)+3>137 or any(c not in font for c in value): font=d.SMALL
    d.text_at(b,value,font,x,y+13)
    if unit: txt(b,unit,x+d.width(value,font)+3,y+19 if font==d.VALUE else y+13)
def quad(b,cells):
    for i,args in enumerate(cells): cell(b,i,*args)
    d._line(b,9,56,287,56); d._line(b,147,18,147,95)
def compass(v):
    v=number(v)
    return "--" if v is None else ("N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW")[int((v+11.25)//22.5)%16]
def graph(b,series,unit,hours,bars=False,second=None):
    """Plot equally spaced time buckets. Gust dots share the wind scale."""
    if not isinstance(series,list): series=[]
    series=[number(x) for x in series[:48]]
    second=[number(x) for x in second[:48]] if isinstance(second,list) else []
    allv=[v for v in series+second if v is not None]
    if not allv:
        d._center(b,"History unavailable",d.SMALL,0,296,42)
        d._center(b,"Install Pi feed",d.SMALL,0,296,59); return
    lo=0 if bars else min(allv); hi=max(allv)
    if hi<=lo: hi=lo+1
    places=2 if unit in ("in","inHg") else 1
    txt(b,val(hi,places),3,17); txt(b,val(lo,places),3,74)
    x0,x1,y0,y1=56,287,20,76
    d._line(b,x0,y0,x0,y1); d._line(b,x0,y1,x1,y1)
    n=max(len(series),len(second),2)
    for j,arr in enumerate((series,second)):
        prev=None
        for i,v in enumerate(arr):
            # Missing buckets consume horizontal space and break the line.
            if v is None:
                prev = None
                continue
            x=x0+2+(x1-x0-4)*i//(n-1); y=y1-1-int((v-lo)/(hi-lo)*(y1-y0-2))
            if bars:
                for px in range(max(x0+1,x-2),min(x1,x+3)): d._line(b,px,y,px,y1-1)
            elif prev is not None:
                if j==0: line(b,*prev,x,y)
                else: b[x,y]=1
            else: b[x,y]=1
            prev=(x,y)
    txt(b,"-"+str(hours)+"h",55,79); d.right(b,("Wind/gust "+unit if second else "Last hr "+unit),d.SMALL,287,79)
def render_screen(b,values,stamp,status,battery,low,page,external,extra,groups):
    # The page ID selects the content. The group selects the highlighted
    # button, even when a user moves a page to a different group.
    group, _, _ = nav_info(page, groups)
    title = short_title(page, groups)
    d.set_nav(group,title)
    try:
        if page<4:
            d.render_page(b,values,stamp,status,battery,low,page,external)
            return
        b.fill(0); d._header(b,0,stamp,status)
        e=extra or {}; h=e.get("history",{})
        if page==4: quad(b,(("PRESSURE",e.get("pressure"),"inHg",2),("TREND",e.get("pressure_trend") or "--"),("HUMIDITY",e.get("humidity"),"%",0),("DEWPOINT",values[5],"F",1)))
        elif page==5: quad(b,(("AQI",e.get("aqi"),"",0),("PM2.5",e.get("pm25"),"ug/m3",1),("PM2.5 MAX",e.get("pm25_max"),"ug/m3",1),("UV INDEX",e.get("uv"),"",1)))
        elif page==6:
            secs=number(e.get("daylight")); daylight="--" if secs is None else "%dh %02dm"%(int(secs)//3600,(int(secs)//60)%60)
            quad(b,(("SUNRISE",e.get("sunrise") or "--"),("SUNSET",e.get("sunset") or "--"),("DAYLIGHT",daylight),("SOLAR",e.get("solar"),"W/m2",0)))
        elif page==7: graph(b,h.get("temp"),"F",24)
        elif page==8: graph(b,h.get("pressure"),"inHg",48)
        elif page==9: quad(b,(("MONTH HIGH",e.get("month_high"),"F"),("MONTH LOW",e.get("month_low"),"F"),("MONTH RAIN",e.get("month_rain"),"in",2),("YEAR RAIN",e.get("year_rain"),"in",2)))
        elif page==10: quad(b,(("NOW",compass(e.get("direction"))),("DAILY AVG",compass(e.get("avg_direction"))),("GUST DIR",compass(e.get("gust_direction"))),("AVG SPEED",e.get("avg_wind"),"mph")))
        elif page==11:
            rose=e.get("rose")
            if not rose or not max(rose):
                d._center(b,"Calm 100%" if rose and number(e.get("calm")) else "Wind rose unavailable",d.SMALL,0,296,42)
            else:
                # Normalize to the busiest sector. North is up and compass
                # angles increase clockwise, so screen y uses negative cosine.
                cx,cy=148,56; peak=max(rose)
                for i,v in enumerate(rose):
                    angle=i*math.pi/8; length=int(30*v/peak)
                    for k in (-.06,0,.06):
                        line(b,cx,cy,cx+int(math.sin(angle+k)*length),cy-int(math.cos(angle+k)*length))
                txt(b,"N",144,16); txt(b,"S",144,82); txt(b,"W",104,49); txt(b,"E",184,49)
                calm=number(e.get("calm"))
                if calm is not None and sum(rose)+calm>0: txt(b,"Calm "+val(100*calm/(sum(rose)+calm),0)+"%",12,18)
        elif page==12:
            graph(b,h.get("wind"),"mph",24,second=h.get("gust"))

        elif page==13: graph(b,h.get("rain"),"in",24,True)
        elif page==14: quad(b,(("LAST 24H",e.get("rain24"),"in",2),("WEEK",e.get("week_rain"),"in",2),("MONTH",e.get("month_rain"),"in",2),("YEAR",e.get("year_rain"),"in",2)))
        elif page==15:
            s=e.get("stream",{}); txt(b,str(s.get("name","Allen Creek"))[:28],10,17)
            cell(b,2,"HEIGHT",s.get("height"),"ft",2); cell(b,3,"DISCHARGE",s.get("flow"),"cfs",1)
            txt(b,"Height "+str(s.get("height_trend","--"))+"  Flow "+str(s.get("flow_trend","--")),10,33)
            txt(b,str(s.get("observed","No stream data"))[:35],10,46)
            if s.get("stale"): txt(b,"Stream data stale",166,17)
        elif page in (17,18):
            a=e.get("indoor") or {}
            if page==17:
                quad(b,(("INDOOR AQI" if a else "INDOOR STALE",a.get("AQI"),"",0),
                        ("OUTDOOR AQI",e.get("aqi"),"",0),("IN PM2.5 HIGH" if a.get("AlertPM") else "IN PM2.5",a.get("PM25"),"ug/m3"),
                        ("OUT PM2.5",e.get("pm25"),"ug/m3")))
            elif a:
                quad(b,(("CO2 HIGH" if a.get("AlertCO2") else "CO2",a.get("CO2"),"ppm",0),
                        ("VOC HIGH" if a.get("AlertVOC") else "VOC INDEX",a.get("VOCIndex"),"",0),
                        ("INDOOR TEMP",a.get("Temp.degree_F"),"F"),("HUMIDITY",a.get("Humidity"),"%",0)))
            else:
                d._center(b,"No fresh indoor data",d.SMALL,0,296,43)
        elif page in (19,20,21,22):
            key,unit=(("mtCO2","ppm"),("mtPM25","ug/m3"),("mtVOCIndex","index"),("mtAQI","AQI"))[page-19]
            graph(b,h.get(key),unit,24)
        elif page==16:
            if not e.get("alerts_available"):
                d._center(b,"NWS alerts unavailable",d.SMALL,0,296,33)
                d._center(b,"Configure Pi forecast zone",d.SMALL,0,296,55)
            elif not e.get("alerts"):
                d._center(b,"No active NWS alerts",d.SMALL,0,296,42)
            else:
                y=17
                for alert in e["alerts"][:4]:
                    words=str(alert).split(); row=""
                    for word in words:
                        if d.width(row+" "+word,d.SMALL)>272:
                            txt(b,row,10,y); y+=15; row=word
                        else: row=(row+" "+word).strip()
                        if y>82: break
                    if y>82: break
                    txt(b,row,10,y); y+=17
                    if y>82: break
        d._footer(b,battery,low,page,external)
    finally: d.set_nav()

def render_pending(b,page,groups):
    group,_,_=nav_info(page,groups)
    d.set_nav(group,TITLES[page])
    try: d.render_updating(b,0)
    finally: d.set_nav()
