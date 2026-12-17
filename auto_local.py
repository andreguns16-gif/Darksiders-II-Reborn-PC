"""Local-only outgoing test. No fake Steam users or remote delivery."""
import base64
import hashlib
from pathlib import Path
import re
from local_pair import LocalPair, pack, valid_profile

STEAM_BASE = 76561197960265728


def profile_from_account(account):
    if type(account) is not int or not 0 < account <= 0xffffffff:
        raise ValueError('No active Steam account')
    return '/steam/' + str(STEAM_BASE + account)


def active_profile():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam\ActiveProcess') as key:
        account, kind = winreg.QueryValueEx(key, 'ActiveUser')
    if kind != winreg.REG_DWORD:
        raise ValueError('Unexpected Steam registry type')
    return profile_from_account(account)


class AutoLocalOutbox:
    def __init__(self, directory, active, read_active=active_profile):
        if not valid_profile(active):
            raise ValueError('Invalid active profile')
        self.directory = Path(directory)
        self.active = active
        self.read_active = read_active
        self.observed = False
        self.pair = None

    def handle(self, q, method, body, form, log):
        def one(k):
            v = q.get(k, [])
            return v[0] if len(v) == 1 else None
        if self.read_active() != self.active:
            log('LOCAL_OPERATION_DENIED active_account_changed')
            return 503, b''
        if any(one(k) != v for k, v in {'version':'1','platform':'PC_STEAM','title':'Darksiders2','docKeys':'TomeGift'}.items()):
            return 503, b''
        op, profile, key, value = (one(k) for k in ('ops','profileNames','keys','values'))
        if op == 'MAP_GET' and method == b'GET' and not body and profile == self.active and key == value == '':
            self.observed = True
            log('LOCAL_INBOX_READ count=0 active_profile_matched')
            return 200, pack({})
        if op != 'MAP_SET' or not self.observed or not valid_profile(profile) or profile == self.active:
            return 503, b''
        if not ((method == b'GET' and not body) or (method == b'POST' and body and form)):
            return 503, b''
        if self.pair is not None and profile != self.pair.other:
            log('LOCAL_WRITE_DENIED one_recipient_per_run')
            return 503, b''
        if not isinstance(key,str) or not re.fullmatch(r'[\x21-\x7e]{1,256}', key) or ',' in key or not isinstance(value,str) or len(value)>65536:
            return 503, b''
        try:
            raw = base64.b64decode(value, validate=True)
            policy = int(one('policy') or '0')
        except (ValueError, TypeError):
            return 503, b''
        if not 32 <= len(raw) <= 32768 or not raw.startswith(b'BOD\xfd') or not 0 <= policy <= 2147483647:
            return 503, b''
        if self.pair is None:
            self.directory.mkdir(parents=True, exist_ok=True)
            token = hashlib.sha256((self.active+'|'+profile).encode('ascii')).hexdigest()
            self.pair = LocalPair(self.directory/(token+'.sqlite3'), self.active, profile)
            self.pair.observed = True
        return self.pair.handle(q, method, body, form, log)
