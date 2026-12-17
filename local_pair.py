"""Operator-authorized two-profile local mailbox. No network/authentication here.
Only used in an explicitly enabled, physically controlled loopback experiment.
"""
import base64, json, re, sqlite3, time
from pathlib import Path
from contextlib import closing

PROFILE = re.compile(r'/steam/[0-9]{17}', re.ASCII)

def valid_profile(profile):
    return isinstance(profile,str) and PROFILE.fullmatch(profile) is not None

def pack(mapping, stamp=0, actor='', policy=0):
    return json.dumps([0,[[0,json.dumps(mapping,separators=(',',':')),policy,stamp,actor]]],separators=(',',':')).encode('ascii')+b'\n'

class LocalPair:
    def __init__(self,path,active,other):
        if not valid_profile(active) or not valid_profile(other) or active==other:
            raise ValueError('invalid test pair')
        self.path=Path(path); self.active=active; self.other=other
        self.observed=False; self.served=set(); self.sent_key=None
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS pair (profile TEXT PRIMARY KEY)')
            db.execute('''CREATE TABLE IF NOT EXISTS mail (recipient TEXT, gift_key TEXT, sender TEXT, payload TEXT, created INTEGER, policy INTEGER, removed INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(recipient,gift_key))''')
            existing={r[0] for r in db.execute('SELECT profile FROM pair')}
            if existing and existing!={active,other}: raise ValueError('database belongs to another test pair')
            db.executemany('INSERT OR IGNORE INTO pair VALUES (?)',[(active,),(other,)])
    def connect(self):
        db=sqlite3.connect(self.path,timeout=5)
        try:
            db.execute('PRAGMA synchronous=FULL')
            return db
        except BaseException:
            db.close()
            raise
    def handle(self,q,method,body,form,log):
        def one(k):
            v=q.get(k,[]); return v[0] if len(v)==1 else None
        if any(one(k)!=v for k,v in {'version':'1','platform':'PC_STEAM','title':'Darksiders2','docKeys':'TomeGift'}.items()): return 503,b''
        if not ((method==b'GET' and not body) or (method==b'POST' and body and form)): return 503,b''
        op,profile,key,value=(one(k) for k in ('ops','profileNames','keys','values'))
        if not valid_profile(profile) or key is None or value is None: return 503,b''
        if op=='MAP_GET' and profile==self.active and key==value=='' and method==b'GET':
            with closing(self.connect()) as db, db:
                rows=db.execute('SELECT gift_key,payload,sender,created,policy FROM mail WHERE recipient=? AND removed=0 ORDER BY created,gift_key',(profile,)).fetchall()
            self.observed=True; self.served.update(r[0] for r in rows)
            log('LOCAL_INBOX_READ count='+str(len(rows)))
            if not rows: return 200,pack({})
            last=rows[-1]
            return 200,pack([[k,[v,s,t]] for k,v,s,t,p in rows],last[3],last[2],last[4])
        if op=='MAP_SET' and self.observed and profile==self.other:
            if not re.fullmatch(r'[\x21-\x7e]{1,256}',key) or ',' in key or len(value)>65536: return 503,b''
            try:
                raw=base64.b64decode(value,validate=True)
                policy=int(one('policy') or '0')
            except (ValueError,TypeError): return 503,b''
            if not 32<=len(raw)<=32768 or not raw.startswith(b'BOD\xfd') or not 0<=policy<=2147483647: return 503,b''
            if self.sent_key is not None and key!=self.sent_key:
                log('LOCAL_WRITE_DENIED one_distinct_gift_per_run'); return 503,b''
            with closing(self.connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT sender,payload,created,policy,removed FROM mail WHERE recipient=? AND gift_key=?',(profile,key)).fetchone()
                if row:
                    if row[:2]!=(self.active,value):
                        log('LOCAL_WRITE_DENIED conflicting_key'); return 503,b''
                    stamp,policy=row[2:4]; fresh=False
                else:
                    count,total=db.execute('SELECT COUNT(*),COALESCE(SUM(length(payload)),0) FROM mail WHERE recipient=?',(profile,)).fetchone()
                    if count>=128 or total+len(value)>524288: return 503,b''
                    stamp=int(time.time()); fresh=True
                    db.execute('INSERT INTO mail VALUES (?,?,?,?,?,?,0)',(profile,key,self.active,value,stamp,policy))
            # Context manager has committed successfully before any response.
            self.sent_key=key
            log('LOCAL_GIFT_COMMITTED new='+str(fresh)+' item_bytes='+str(len(raw)))
            return 200,pack({key:value},stamp,self.active,policy)
        if op=='MAP_REMOVE' and profile==self.active and self.observed and key in self.served and value=='':
            with closing(self.connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('UPDATE mail SET removed=1 WHERE recipient=? AND gift_key=?',(profile,key))
                remaining=db.execute('SELECT gift_key,payload FROM mail WHERE recipient=? AND removed=0',(profile,)).fetchall()
            log('LOCAL_GIFT_REMOVED_FROM_QUEUE archive_retained=True')
            return 200,pack(dict(remaining),int(time.time()),self.active)
        log('LOCAL_OPERATION_DENIED pair_or_shape_or_sequence')
        return 503,b''
