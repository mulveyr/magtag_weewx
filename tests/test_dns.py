"""Pure tests for local HTTP DNS TTL and deep-sleep persistence."""
import sys
sys.path.insert(0,'.')
from weather_dns import DNSCache
clock=[100.]
calls=[]
class Pool:
    def getaddrinfo(self,host,port):
        calls.append((host,port))
        return [(2,1,0,'',('192.0.2.6',port))]
pool=Pool()
cache=DNSCache(3600,lambda:clock[0])
url='http://pi4.local/weewx/loopdata/magtag.json'
assert cache.target(url,pool)==('http://192.0.2.6/weewx/loopdata/magtag.json',{'Host':'pi4.local'},True)
assert cache.target('http://pi4.local:8080/test',pool)==('http://192.0.2.6:8080/test',{'Host':'pi4.local:8080'},True)
assert len(calls)==1
for other in ('https://pi4.local/test','http://192.0.2.6/test'):
    assert cache.target(other,pool)==(other,{},False)
clock[0]+=100
saved=cache.snapshot(300)
assert saved==['pi4.local','192.0.2.6',3200]
clock[0]=0
cache=DNSCache(3600,lambda:clock[0])
cache.restore(saved)
assert cache.target(url,pool)[2] and len(calls)==1
clock[0]=3200
assert cache.target(url,pool)[2] and len(calls)==2
assert cache.snapshot(3600) is None
cache.invalidate()
assert cache.target(url,pool)[2] and len(calls)==3
cache=DNSCache(0,lambda:clock[0])
cache.restore(saved)
assert cache.target(url,pool)==(url,{},False)
assert len(calls)==3
print('DNS TTL, Host header, deep retention, IP/TLS bypass, invalidation and disabling passed')
