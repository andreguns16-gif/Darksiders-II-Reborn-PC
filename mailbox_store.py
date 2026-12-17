"""Offline storage prototype. NOT invoked by the live v0.22 server.
Only call with explicit locally authorized sender and recipient profiles.
No authentication is implemented here. No Steam API calls or network access.
"""
import sqlite3
from contextlib import closing
import base64
import time
from pathlib import Path

class MailboxStore:
    def __init__(self, path, allowed_profiles):
        self.path = Path(path)
        self.allowed = frozenset(allowed_profiles)
        if len(self.allowed) != 2 or any(not isinstance(p,str) or not p or len(p)>128 for p in self.allowed):
            raise ValueError('two distinct explicitly approved test profiles required')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS gifts (
                recipient TEXT NOT NULL, gift_key TEXT NOT NULL, sender TEXT NOT NULL,
                payload TEXT NOT NULL, created INTEGER NOT NULL,
                PRIMARY KEY(recipient,gift_key))''')
    def add(self,sender,recipient,key,payload):
        if sender not in self.allowed or recipient not in self.allowed or sender==recipient:
            raise ValueError('test profile not allowed')
        if not isinstance(key,str) or not key or len(key)>256 or ',' in key:
            raise ValueError('invalid key')
        if not isinstance(payload,str) or len(payload)>65536:
            raise ValueError('invalid payload')
        raw=base64.b64decode(payload,validate=True)
        if not 32<=len(raw)<=32768 or not raw.startswith(b'BOD\xfd'):
            raise ValueError('unsupported experimental gift format')
        with closing(sqlite3.connect(self.path,timeout=10)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            existing=db.execute('SELECT sender,payload FROM gifts WHERE recipient=? AND gift_key=?',(recipient,key)).fetchone()
            if existing:
                if existing!=(sender,payload): raise ValueError('gift overwrite refused')
                return False
            count,total=db.execute('SELECT count(*),COALESCE(sum(length(payload)),0) FROM gifts WHERE recipient=?',(recipient,)).fetchone()
            if count>=128 or total+len(payload)>512*1024: raise ValueError('mailbox quota')
            db.execute('INSERT INTO gifts VALUES (?,?,?,?,?)',(recipient,key,sender,payload,int(time.time())))
            return True
    def read(self,recipient):
        if recipient not in self.allowed: raise ValueError('test profile not allowed')
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute('SELECT gift_key,payload,sender,created FROM gifts WHERE recipient=? ORDER BY created,gift_key',(recipient,)).fetchall()
