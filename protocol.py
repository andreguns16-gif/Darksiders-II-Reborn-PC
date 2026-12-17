"""Bounded metadata extraction and experimental empty inbox/news responses.
No credentials, identities, raw requests or arbitrary values are logged.
"""
from urllib.parse import parse_qs
import json
import base64
import binascii
import re
import hashlib
import os

# Ephemeral keyed comparison only. Never log hashes or profile values.
_RUN_KEY = os.urandom(32)
_last_inbox = None
local_pair = None

MAX_HEADER=16384
MAX_BODY=131072
NEWS=b'/thqconnect/news/getNews'
CLOUD=b'/thqconnect/cloud/execute'
FIELDS=frozenset('version platform title language limit ops docKeys profileNames keys values policy worldPerms friendPerms sessionId token ticket authToken'.split())
OPS=frozenset('GET SET REMOVE MAP_GET MAP_SET MAP_REMOVE SET_PERM'.split())
DOCS=frozenset(('TomeGift','TomeGiftJP','GameToWeb'))
PLATFORMS=frozenset(('PC','STEAM','PC_STEAM','Windows','WIN32','PS3_PSN'))


def framing(header):
    lines=header.split(b'\r\n')
    lengths=[]; transfer=False; expect=False; form=False
    for line in lines[1:]:
        key,sep,value=line.partition(b':')
        if not sep: continue
        key=key.lower(); value=value.strip().lower()
        if key==b'content-length': lengths.append(value)
        elif key==b'transfer-encoding': transfer=True
        elif key==b'expect' and value==b'100-continue': expect=True
        elif key==b'content-type': form=value.split(b';',1)[0].strip()==b'application/x-www-form-urlencoded'
    if transfer or len(lengths)>1: raise ValueError('unsupported_framing')
    if lengths:
        n=lengths[0]
        if not n.isdigit() or len(n)>6 or int(n)>MAX_BODY: raise ValueError('body_limit')
        length=int(n)
    else: length=0
    return length,expect,form


def fields(raw):
    return parse_qs(raw.decode('ascii'),keep_blank_values=True,max_num_fields=128,encoding='utf-8',errors='strict')


def classify(values, allowed):
    # Only exact constant values are ever returned; no prefixes or user strings.
    tokens=[t for v in values for t in v.split(',')]
    return ','.join(sorted({t if t in allowed else '<other>' for t in tokens})) or '<absent>'


def _single(q, name):
    values = q.get(name, [])
    return values[0] if len(values) == 1 else None


def _tag(profile):
    return hashlib.blake2b(profile.encode('utf-8'), key=_RUN_KEY, digest_size=32).digest()


def profile_shape(profile):
    if not profile: return 'absent'
    if re.fullmatch(r'[0-9]{17}', profile): return 'decimal17'
    match = re.fullmatch(r'/([a-zA-Z0-9_-]{1,32})/([^/]{1,128})', profile)
    if not match: return 'other'
    namespace = match.group(1).lower()
    # Only known constant namespaces; never include raw user-supplied components.
    ns = namespace if namespace in ('steam','pc','pc_steam','psn','thq','xbox') else 'other'
    ident = match.group(2)
    kind = 'decimal17' if re.fullmatch(r'[0-9]{17}',ident) else 'decimal' if ident.isascii() and ident.isdecimal() else 'hex' if re.fullmatch(r'[0-9a-fA-F]+',ident) else 'other'
    return 'path_'+ns+'_'+kind


def gift_schema(q, log):
    profile,key,value = (_single(q,name) for name in ('profileNames','keys','values'))
    same = 'unknown' if not profile or _last_inbox is None else str(_tag(profile)==_last_inbox)
    decoded = None
    if value and len(value) <= 65536:
        try: decoded = base64.b64decode(value, validate=True)
        except (ValueError,binascii.Error): pass
    log('GIFT_SCHEMA version1='+str(q.get('version')==['1'])+
        ' platform_pc='+str(q.get('platform')==['PC_STEAM'])+
        ' title_ds2='+str(q.get('title')==['Darksiders2'])+
        ' profile_shape='+profile_shape(profile)+
        ' same_as_last_inbox='+same+
        ' single_key='+str(key is not None and bool(key) and ',' not in key)+
        ' key_chars='+str(len(key or ''))+
        ' value_chars='+str(len(value or ''))+
        ' base64_valid='+str(decoded is not None)+
        ' decoded_bytes='+str(len(decoded) if decoded is not None else 0)+
        ' bod_envelope='+str(decoded is not None and decoded.startswith(b'BOD\xfd')))
    log('GIFT_WRITE_BLOCKED no item stored; no success response')


def respond(line,body,form,log):
    global _last_inbox
    method,target,version=line.split(b' ')
    path,_,query=target.partition(b'?')
    try:
        q=fields(query)
        if method==b'POST' and body and form:
            for k,vs in fields(body).items(): q.setdefault(k,[]).extend(vs)
    except (ValueError,UnicodeError):
        log('API_FIELDS invalid_encoding_or_limit; no values logged')
        return 400,b''
    known=sorted(FIELDS.intersection(q))
    log('API_FIELDS known='+','.join(known)+' unknown_count='+str(len(set(q)-FIELDS)))
    if path==CLOUD:
        log('CLOUD_SCHEMA ops='+classify(q.get('ops',[]),OPS)+' docs='+classify(q.get('docKeys',[]),DOCS)+' platform='+classify(q.get('platform',[]),PLATFORMS)+' body_bytes='+str(len(body)))
        if local_pair is not None and q.get('docKeys')==['TomeGift']:
            import sqlite3
            try:
                return local_pair.handle(q,method,body,form,log)
            except (sqlite3.Error,ValueError,OSError):
                log('LOCAL_STORAGE_ERROR no success response')
                return 503,b''
        if q.get('ops')==['MAP_SET'] and q.get('docKeys')==['TomeGift']:
            gift_schema(q,log)
        if q.get('ops')==['MAP_GET'] and q.get('docKeys')==['TomeGift']:
            # PC adaptation of documented PS3 positional version-1 empty-map reply.
            # No identity is inferred from the untrusted profile parameter.
            checks = {
                'get': method==b'GET' and not body,
                'version1': q.get('version')==['1'],
                'platform_pc': q.get('platform')==['PC_STEAM'],
                'title_ds2': q.get('title')==['Darksiders2'],
                'blank_keys': q.get('keys')==[''],
                'blank_values': q.get('values')==[''],
                'single_profile': len(q.get('profileNames',[]))==1 and bool(q['profileNames'][0]) and ',' not in q['profileNames'][0],
            }
            log('INBOX_CHECK '+ ' '.join(k+'='+str(v) for k,v in checks.items()))
            if all(checks.values()):
                _last_inbox = _tag(q['profileNames'][0])
                log('INBOX_PROFILE shape='+profile_shape(q['profileNames'][0]))
                log('INBOX_EMPTY_EXPERIMENTAL no stored items; no identity validation; no writes')
                return 200,json.dumps([0,[[0,'{}',0,0,'']]],separators=(',',':')).encode('ascii')+b'\n'
    if path==NEWS and method==b'GET':
        # PS3 version-1 format, experimental on PC. Empty announcements only.
        log('NEWS_SCHEMA version1='+str(q.get('version')==['1'])+' platform='+classify(q.get('platform',[]),PLATFORMS))
        if q.get('version')==['1']:
            return 200,json.dumps([0,[]],separators=(',',':')).encode('ascii')+b'\n'
    return 503,b''


def response(status,body):
    reason={200:'OK',400:'Bad Request',503:'Service Unavailable'}[status]
    return (f'HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode('ascii')+body)
