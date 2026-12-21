"""Single-host IPv4 cache for local HTTP feeds. No TLS URL rewriting."""
import time

def ipv4(value):
    try:
        parts=str(value).split(".")
        return len(parts)==4 and all(p and p.isdigit() and 0<=int(p)<=255 for p in parts)
    except (ValueError,TypeError):
        return False

def http_target(url):
    # Only plain HTTP with a simple hostname. Existing IP URLs and HTTPS
    # are left alone, preserving certificate checks and other URL semantics.
    if not url.startswith("http://"): return None
    authority=url[7:].split("/",1)[0]
    if not authority or any(c in authority for c in "@[]?#"): return None
    parts=authority.split(":")
    if len(parts)>2: return None
    host=parts[0]
    if ipv4(host): return None
    try:
        port=80 if len(parts)==1 else int(parts[1])
        if not 1<=port<=65535: return None
    except ValueError: return None
    return host.lower(),port,authority

class DNSCache:
    def __init__(self,ttl,clock=None):
        self.ttl=ttl
        self.clock=clock or time.monotonic
        self.host=None
        self.address=None
        self.expires=0

    def invalidate(self):
        self.host=None; self.address=None; self.expires=0

    def snapshot(self,sleep_seconds=0):
        # A deep wake starts a new monotonic clock. Save the remaining
        # lifetime after planned sleep instead of an absolute expiry.
        remaining=int(self.expires-self.clock()-sleep_seconds)
        if self.host and self.address and remaining>0 and self.ttl>0:
            return [self.host,self.address,min(self.ttl,remaining)]
        return None

    def restore(self,state):
        self.invalidate()
        try:
            host,address,remaining=state
            if self.ttl>0 and isinstance(host,str) and len(host)<=253 and ipv4(address) and int(remaining)>0:
                self.host=host; self.address=str(address)
                self.expires=self.clock()+min(self.ttl,int(remaining))
        except (TypeError,ValueError): pass

    def target(self,url,pool):
        info=http_target(url)
        if self.ttl<=0 or info is None: return url,{},False
        host,port,authority=info
        if self.host!=host or self.clock()>=self.expires:
            self.invalidate()
            try:
                records=pool.getaddrinfo(host,port)
                # CircuitPython returns getaddrinfo records; accept either
                # a single record or a sequence of records.
                if len(records)==5 and isinstance(records[0],int):
                    records=(records,)
                for record in records:
                    address=str(record[4][0])
                    if ipv4(address):
                        self.host=host; self.address=address
                        self.expires=self.clock()+self.ttl
                        print("DNS cache resolved",host,address)
                        break
            except Exception as exc:
                print("DNS resolution unavailable:",repr(exc))
        else:
            print("DNS cache hit",host,self.address)
        if self.host!=host or not self.address: return url,{},False
        return "http://"+self.address+(":"+str(port) if port!=80 else "")+url[7+len(authority):],{"Host":authority},True
