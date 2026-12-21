"""Debounced button gestures and awake-window cache. No hardware dependencies."""
class ButtonGestures:
    def __init__(self, levels, now, hold_seconds=1.0, debounce=.035):
        self.raw=list(levels)
        self.stable=list(levels)
        self.changed=[now]*len(levels)
        self.started=[None]*len(levels)
        # Initially-held buttons were handled by the boot wake path.
        self.fired=[not level for level in levels]
        self.hold=hold_seconds
        self.debounce=debounce

    def poll(self, levels, now):
        # Active-low buttons emit a short press on release or a single hold
        # while still down. The fired flag suppresses a second event on release.
        events=[]
        for i,level in enumerate(levels):
            if level!=self.raw[i]:
                self.raw[i]=level
                self.changed[i]=now
            if level!=self.stable[i] and now-self.changed[i]>=self.debounce:
                self.stable[i]=level
                if not level:
                    self.started[i]=now
                    self.fired[i]=False
                else:
                    if self.started[i] is not None and not self.fired[i]:
                        events.append((i,False))
                    self.started[i]=None
                    self.fired[i]=False
            if not self.stable[i] and self.started[i] is not None and not self.fired[i]:
                if now-self.started[i]>=self.hold:
                    self.fired[i]=True
                    events.append((i,True))
        return events

def cache_usable(last_query,now,max_age):
    return last_query is not None and max_age>0 and 0<=now-last_query<max_age

def frame_signature(values,stamp,status,battery,page,external,extra,groups):
    """Conservative, deterministic signature; None disables skip-on-identical."""
    try:
        import binascii,json
        # A conservative key includes more data than a particular page needs.
        # Exclude only non-rendered freshness counters; status is included.
        fields={k:v for k,v in extra.items() if k not in ("age","generated_age")} if page>=4 else {}
        data=json.dumps([list(values),stamp,status,battery,page,external,fields,groups])
        return "%08x"%binascii.crc32(data.encode("utf-8"))
    except (ImportError,AttributeError,ValueError,TypeError,MemoryError):
        return None
