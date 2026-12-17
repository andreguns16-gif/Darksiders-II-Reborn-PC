"""Bounded metadata extraction and experimental read-only news response.
No credentials, identities, raw requests or arbitrary values are logged.
"""
from urllib.parse import parse_qs
import json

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


def respond(line,body,form,log):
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
    if path==NEWS and method==b'GET':
        # PS3 version-1 format, experimental on PC. Empty announcements only.
        log('NEWS_SCHEMA version1='+str(q.get('version')==['1'])+' platform='+classify(q.get('platform',[]),PLATFORMS))
        if q.get('version')==['1']:
            return 200,json.dumps([0,[]],separators=(',',':')).encode('ascii')+b'\n'
    return 503,b''


def response(status,body):
    reason={200:'OK',400:'Bad Request',503:'Service Unavailable'}[status]
    return (f'HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode('ascii')+body)
