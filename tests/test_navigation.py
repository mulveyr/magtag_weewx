"""Gesture debounce, long press, cache age, and conservative frame signatures."""
import sys
sys.path.insert(0,'.')
from weather_navigation import ButtonGestures,cache_usable,frame_signature
up=(True,True,True,True)
down=(False,True,True,True)
g=ButtonGestures(up,0,1)
assert g.poll(down,.01)==[]
assert g.poll(up,.02)==[]  # bounce
assert g.poll(down,.05)==[]
assert g.poll(down,.10)==[]
assert g.poll(up,.2)==[]
assert g.poll(up,.25)==[(0,False)]
assert g.poll(up,.26)==[]
assert g.poll(down,1)==[]
assert g.poll(down,1.05)==[]
assert g.poll(down,2.10)==[(0,True)]
assert g.poll(down,3)==[]
assert g.poll(up,4)==[]
assert g.poll(up,4.05)==[] # no short event after forced refresh
g=ButtonGestures(down,0,1)
assert g.poll(down,5)==[]  # wake button already consumed
assert g.poll(up,5.1)==[]
assert g.poll(up,5.15)==[]
assert cache_usable(10,129,120)
assert not cache_usable(10,130,120)
assert not cache_usable(None,100,120)
assert not cache_usable(10,10,0)
assert not cache_usable(10,9,120)
args=([1,2,3],"9:42 AM","Outdoor",(4.19,False),7,False)
groups=((0,4),(1,7),(2,),(3,))
a=frame_signature(*args,{"age":1,"history":{"temp":[1,2]}},groups)
b=frame_signature(*args,{"age":2,"history":{"temp":[1,2]}},groups)
c=frame_signature(*args,{"age":2,"history":{"temp":[1,3]}},groups)
assert a==b and a!=c
assert a!=frame_signature([1,2,3],"9:43 AM","Outdoor",(4.19,False),7,False,{"history":{"temp":[1,2]}},groups)
print('Debounce, long press, no double event, cache expiry and frame signatures passed')
