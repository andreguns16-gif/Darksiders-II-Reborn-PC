import argparse
import protocol
import runtime_support
import ctypes
import csv
import hashlib
import json
import datetime as dt
import os
from pathlib import Path
import select
import socket
import ssl
import sys
import subprocess
import struct
import tempfile
import time
import warnings
from contextlib import ExitStack

DOMAIN = 'ds2.gds.thqconnect.com'
PC_DOMAIN = 'thqc-darksiders2-pc.thqconnect.com'
PC_ALIAS = 'thqcapp01iadcac.thqconnect.com'
DOMAINS = (DOMAIN, PC_DOMAIN, PC_ALIAS)
MARKER = b'# DS2-REBORN-V010-LOCAL-PROBE'
LEGACY_BLOCK = b'\r\n127.0.0.1 ds2.gds.thqconnect.com ds2.gds.thqconnect.com. ' + MARKER + b'\r\n'
BLOCK = b'\r\n127.0.0.1 ' + b' '.join(n.encode('ascii') for d in DOMAINS for n in (d,d+'.')) + b' ' + MARKER + b'\r\n'
CIPHERS = 'ECDHE-RSA-AES256-SHA:ECDHE-RSA-AES128-SHA:AES256-SHA:AES128-SHA:@SECLEVEL=0'
ROOT = Path(__file__).resolve().parent
DEFAULT_EXE = Path(r'D:\SteamLibrary\steamapps\common\Darksiders 2\Darksiders2.exe')

EXPECTED = '39fed14186c343fdf7f7d87b6fa779247a715347084d9e14a2708a0d7bf951b9'
SLOTS = ((0x00F712D8,1248,'d86d20e06db3f01be90bb7743c1e799e776e12a09023ca5d327df8b94bf35029'),)

PC_SLOTS = (
    (0x00ED76B8,870,'e8861958e349d49b8c7ba34b5518abc5943e94d61377256079ee990d5498fb70'),
    (0x00ED7A20,860,'303c33068572cb621063c042b84e1a77b22afc43fb0d25fef9067d7e483c9325'),
)

def patch_slots(data, pem, slots=SLOTS):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    x509.load_pem_x509_certificate(pem)
    out=bytearray(data)
    for offset,size,fingerprint in slots:
        original=data[offset:offset+size]
        if len(original)!=size or not original.startswith(b'-----BEGIN CERTIFICATE-----') or not original.endswith(b'-----END CERTIFICATE-----'):
            raise RuntimeError('Unexpected certificate slot')
        if x509.load_pem_x509_certificate(original).fingerprint(hashes.SHA256()).hex()!=fingerprint:
            raise RuntimeError('Certificate fingerprint mismatch')
        if len(pem)>size: raise RuntimeError('Local certificate too large')
        out[offset:offset+size]=pem.ljust(size,b' ')
    return bytes(out)

def make_context(folder, dual=False):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
    now = dt.datetime.now(dt.timezone.utc)
    root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'DS2 Reborn Local Test CA')])
    def builder(subject, issuer, public_key):
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                .public_key(public_key).serial_number(x509.random_serial_number())
                .not_valid_before(now-dt.timedelta(minutes=15)).not_valid_after(now+dt.timedelta(hours=4)))
    root = (builder(root_name, root_name, root_key.public_key())
            .add_extension(x509.BasicConstraints(ca=True,path_length=0), critical=True)
            .add_extension(x509.KeyUsage(False,False,False,False,False,True,True,None,None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(root_key.public_key()), critical=False)
            .sign(root_key,hashes.SHA256()))
    rootfile=Path(folder)/'root.pem'
    rootpem=root.public_bytes(serialization.Encoding.PEM)
    if len(rootpem)>SLOTS[0][1]: raise RuntimeError('Local CA exceeds slot size')
    rootfile.write_bytes(rootpem)
    def compact_root(label):
        # Legacy trust slots cannot contain a typical RSA2048 CA PEM.
        key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,label)])
        cert=(builder(name,name,key.public_key())
              .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
              .add_extension(x509.KeyUsage(False,False,False,False,False,True,True,None,None),critical=True)
              .sign(key,hashes.SHA256()))
        path=Path(folder)/(label+'.pem')
        path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        return key,name,path
    def leaf(names, label, signer_key=root_key, signer_name=root_name):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,names[0])])
        cert=(builder(name,signer_name,key.public_key())
              .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
              .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]),critical=False)
              .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
              .add_extension(x509.KeyUsage(True,False,True,False,False,False,False,None,None),critical=True)
              .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer_key.public_key()),critical=False)
              .sign(signer_key,hashes.SHA256()))
        certfile,keyfile=(Path(folder)/(label+x) for x in ('-cert.pem','-key.pem'))
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',DeprecationWarning)
            ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1
        ctx.set_ciphers(CIPHERS)
        ctx.load_cert_chain(certfile,keyfile)
        return ctx
    gds=leaf((DOMAIN,), 'gds')
    if dual:
        pc_key,pc_name,pc_file=compact_root('DS2-PC-A')
        _,_,alternate_file=compact_root('DS2-PC-B')
        for path,slot in zip((pc_file,alternate_file),PC_SLOTS):
            if len(path.read_bytes())>slot[1]: raise RuntimeError('Compact PC CA exceeds slot size')
        return {443:gds,8443:leaf((PC_DOMAIN,PC_ALIAS),'pc',pc_key,pc_name)},(rootfile,pc_file,alternate_file)
    return gds,rootfile

def flush():
    runtime_support.run_system('ipconfig.exe',['/flushdns'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)

def restore(path, log):
    data = path.read_bytes()
    if BLOCK in data:
        path.write_bytes(data.replace(BLOCK,b'',1)); flush(); log('RESTORE_OK: removed exact v0.18 block')
    elif LEGACY_BLOCK in data:
        path.write_bytes(data.replace(LEGACY_BLOCK,b'',1)); flush(); log('RESTORE_OK: removed legacy v0.10 block')
    elif MARKER in data:
        raise RuntimeError('Edited marker: remove only the v0.10 line manually.')
    else: log('RESTORE: no v0.10 block')

def install(path):
    data = path.read_bytes()
    if b'\x00' in data: raise RuntimeError('Unsupported hosts encoding')
    if MARKER in data: raise RuntimeError('Old v0.10 block: run RESTAURAR.bat first')
    for line in data.splitlines():
        words = line.split(b'#',1)[0].lower().split()
        if any(w.rstrip(b'.') in {d.encode('ascii') for d in DOMAINS} for w in words[1:]):
            raise RuntimeError('Existing THQ hosts mapping; no change made')
    path.write_bytes(data+BLOCK)

def parse_tcp_table(data, peerport, localport):
    # MIB_TCPTABLE_OWNER_PID: DWORD count then 6 DWORDs per row.
    if len(data)<4: return []
    count=struct.unpack_from('<I',data)[0]
    if count>(len(data)-4)//24: raise RuntimeError('Truncated TCP table')
    result=[]
    for i in range(count):
        state,local,lp,remote,rp,pid=struct.unpack_from('<6I',data,4+i*24)
        if (state in (3,4,5,6,7,8,9,10,11) and local==remote==0x0100007f
                and socket.ntohs(lp & 0xffff)==peerport
                and socket.ntohs(rp & 0xffff)==localport and pid):
            result.append(pid)
    return result

def tcp_table():
    from ctypes import wintypes as w
    api=ctypes.WinDLL('iphlpapi').GetExtendedTcpTable
    api.argtypes=[ctypes.c_void_p,ctypes.POINTER(w.DWORD),w.BOOL,w.ULONG,ctypes.c_int,w.ULONG]
    api.restype=w.DWORD
    size=w.DWORD(0)
    rc=api(None,ctypes.byref(size),False,2,5,0)
    if rc not in (0,122): raise OSError(rc,'GetExtendedTcpTable size')
    for _ in range(4):
        if size.value>16*1024*1024: raise RuntimeError('Unexpected TCP table size')
        buf=ctypes.create_string_buffer(max(size.value,4))
        rc=api(buf,ctypes.byref(size),False,2,5,0)
        if rc==0: return buf.raw[:size.value]
        if rc!=122: raise OSError(rc,'GetExtendedTcpTable')
    raise RuntimeError('TCP table changing too quickly')

def image_path(pid):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]; k.OpenProcess.restype=w.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)]
    k.QueryFullProcessImageNameW.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE]; k.CloseHandle.restype=w.BOOL
    h=k.OpenProcess(0x1000,False,pid)
    if not h: return None
    try:
        buf=ctypes.create_unicode_buffer(32768); n=w.DWORD(len(buf))
        if k.QueryFullProcessImageNameW(h,0,buf,ctypes.byref(n)): return Path(buf.value)
        return None
    finally: k.CloseHandle(h)

def same_path(a,b):
    return os.path.normcase(os.path.realpath(a))==os.path.normcase(os.path.realpath(b))

def digest_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def backup_path(original):
    return original.with_name(original.name + '.reborn-v010-original.bak')

def journal_path(original):
    return original.with_name(original.name + '.reborn-v010.json')

def atomic_write(path,data):
    fd,tmp=tempfile.mkstemp(prefix='.ds2-reborn-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def swap_exe(original,data,patched,log):
    backup,journal=backup_path(original),journal_path(original)
    if backup.exists() or journal.exists(): raise RuntimeError('Backup or journal exists: use RESTAURAR.bat first')
    if digest_file(original)!=EXPECTED: raise RuntimeError('Original changed; swap refused')
    patched_hash=hashlib.sha256(patched).hexdigest()
    with backup.open('xb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    if digest_file(backup)!=EXPECTED: raise RuntimeError('Backup verification failed; original untouched')
    with journal.open('x',encoding='utf-8') as f:
        json.dump({'patched_sha256':patched_hash},f); f.flush(); os.fsync(f.fileno())
    log('BACKUP_VERIFIED '+EXPECTED)
    atomic_write(original,patched)
    if digest_file(original)!=patched_hash: raise RuntimeError('Swap verification failed')
    log('SWAP_OK '+patched_hash)
    return patched_hash

def restore_exe(original,log):
    backup,journal=backup_path(original),journal_path(original)
    if not backup.exists():
        if journal.exists(): raise RuntimeError('Journal exists but backup is missing; use Steam Verify Integrity')
        log('EXE_RESTORE: no v0.10 backup'); return
    if digest_file(backup)!=EXPECTED: raise RuntimeError('Backup hash mismatch; files preserved')
    current=digest_file(original) if original.exists() else None
    if current!=EXPECTED:
        if current is not None:
            if not journal.exists(): raise RuntimeError('No journal; refusing to overwrite unknown executable')
            if current!=json.loads(journal.read_text(encoding='utf-8'))['patched_sha256']:
                raise RuntimeError('Executable changed independently; refusing to overwrite; backup preserved')
        atomic_write(original,backup.read_bytes())
    if digest_file(original)!=EXPECTED: raise RuntimeError('Restoration verification failed')
    if journal.exists(): journal.unlink()
    backup.unlink()
    log('EXE_RESTORE_OK '+EXPECTED)

def owner_is_game(peerport,localport,original,digest,log):
    for _ in range(5):
        try: pids=parse_tcp_table(tcp_table(),peerport,localport)
        except (OSError,RuntimeError) as exc:
            log(f'OWNER_QUERY_ERROR {type(exc).__name__}: {exc}'); return False
        if len(set(pids))>1:
            log('OWNER_AMBIGUOUS'); return False
        if pids:
            pid=pids[0]; path=image_path(pid)
            if path is None:
                log(f'OWNER_PATH_UNAVAILABLE pid={pid}'); return False
            if not same_path(path,original):
                log(f'OWNER_OTHER pid={pid}; TLS not attempted'); return False
            actual=digest_file(original)
            if actual!=digest:
                log('OWNER_ORIGINAL_OR_CHANGED; TLS not attempted'); return False
            log(f'OWNER_PATCHED_VERIFIED pid={pid} name=Darksiders2.exe'); return True
        time.sleep(.05)
    log('OWNER_TCP_ROW_NOT_FOUND'); return False

def game_running():
    result=runtime_support.run_system('tasklist.exe',['/FI','IMAGENAME eq Darksiders2.exe','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',timeout=10)
    if result.returncode: raise RuntimeError('tasklist failed; refusing executable changes')
    return any(row and row[0].lower()=='darksiders2.exe' for row in csv.reader(result.stdout.splitlines()))

def wait_for_exit(log, seconds=90):
    deadline=time.monotonic()+seconds
    announced=False
    while game_running():
        if not announced:
            log('WAIT_GAME_EXIT: feche o Darksiders II para restaurar o executavel; mantenha o Reborn ativo')
            announced=True
        if time.monotonic()>=deadline: raise RuntimeError('Game still running; backup preserved; run RESTAURAR.bat after closing')
        time.sleep(2)

def restore_with_retry(original,log):
    wait_for_exit(log)
    for attempt in range(6):
        try: return restore_exe(original,log)
        except OSError as exc:
            if attempt==5: raise
            log(f'EXE_RESTORE_RETRY attempt={attempt+1} winerror={getattr(exc,"winerror",None)}')
            time.sleep(2)

def select_exe():
    if DEFAULT_EXE.is_file() or backup_path(DEFAULT_EXE).exists() or journal_path(DEFAULT_EXE).exists(): return DEFAULT_EXE
    return Path(input('Executavel nao localizado. Cole o caminho completo: ').strip().strip(chr(34)))

class RecordTrace:
    # Only record metadata; never log packet bodies, random values, certificates or auth data.
    def __init__(self, direction, log):
        self.direction=direction; self.log=log; self.buf=bytearray(); self.hs=bytearray(); self.encrypted=False
    def feed(self,data):
        self.buf.extend(data)
        while len(self.buf)>=5:
            kind,major,minor,n=struct.unpack_from('!BBBH',self.buf)
            if n>18432:
                self.log(f'TLS_TRACE_INVALID dir={self.direction} record_length={n}'); self.buf.clear(); return
            if len(self.buf)<5+n: return
            body=bytes(self.buf[5:5+n]); del self.buf[:5+n]
            label={20:'CHANGE_CIPHER_SPEC',21:'ALERT',22:'HANDSHAKE',23:'APPLICATION_DATA'}.get(kind,str(kind))
            self.log(f'TLS_RECORD dir={self.direction} type={label} version=0x{major:02x}{minor:02x} length={n}')
            if kind==20: self.encrypted=True; self.hs.clear()
            elif kind==21 and not self.encrypted and n==2:
                self.log(f'TLS_ALERT dir={self.direction} level={body[0]} description={body[1]}')
            elif kind==22 and not self.encrypted:
                self.hs.extend(body)
                while len(self.hs)>=4:
                    h=self.hs[0]; size=int.from_bytes(self.hs[1:4],'big')
                    if size>1024*1024: self.hs.clear(); break
                    if len(self.hs)<size+4: break
                    del self.hs[:size+4]
                    name={1:'ClientHello',2:'ServerHello',11:'Certificate',12:'ServerKeyExchange',13:'CertificateRequest',14:'ServerHelloDone',15:'CertificateVerify',16:'ClientKeyExchange',20:'Finished'}.get(h,str(h))
                    self.log(f'TLS_HANDSHAKE dir={self.direction} message={name} length={size}')

def request_metadata(line):
    # Only known route words are emitted. No query values, headers, bodies or unknown segments.
    parts=line.split(b' ')
    if len(parts)!=3 or parts[0] not in (b'GET',b'POST',b'HEAD',b'PUT',b'DELETE',b'OPTIONS') or parts[2] not in (b'HTTP/1.0',b'HTTP/1.1'):
        return None
    method,target,version=parts
    path,sep,query=target.partition(b'?')
    if not path.startswith(b'/') or path.startswith(b'//'):
        safe_path='<non-origin-form>'
    else:
        known={b'gds',b'ds2',b'discovery',b'discover',b'service',b'services',b'getservice',b'getserver',b'getservers',b'getserviceurl',b'getserviceurls',b'getendpoint',b'getendpoints',b'lookup',b'get',b'api',b'v1',b'v2',b'thqconnect',b'thqc-gds',b'thqc-darksiders2-pc',b'login',b'initSession',b'readsession',b'ssoStatus',b'platformLogin',b'cloud',b'execute',b'getKeys',b'url',b'getURL',b'news',b'getNews',b'tunnel',b'index',b'index.php',b'index.html',b'getService',b'getServiceUrl',b'getServiceURL',b'getServiceInfo',b'getServer',b'getServerInfo',b'getEndpoint',b'getEndpoints',b'getConfig',b'config',b'ping',b'status'}
        safe_path='/'.join(x.decode('ascii') if x in known or not x else '<redacted>' for x in path.split(b'/')[:16])
    return f'HTTP_REQUEST method={method.decode()} path={safe_path} version={version.decode()} query_present={bool(sep)}'

def probe_http(raw,tls,incoming,outgoing,log):
    deadline=time.monotonic()+15
    buf=bytearray(); clear_count=0; wire_count=0
    header=None; line=None; length=0; form=False
    def drain():
        while outgoing.pending: raw.sendall(outgoing.read())
    def close_reply():
        try: tls.unwrap()
        except (ssl.SSLWantReadError,ssl.SSLWantWriteError,ssl.SSLZeroReturnError): pass
        drain()
    def reply(status,body):
        tls.write(protocol.response(status,body)); drain()
        log(f'HTTP_RESPONSE status={status} '+(('local_pair_reply' if protocol.local_pair is not None and b'/thqconnect/cloud/execute' in (line or b'') else 'inbox_empty_experimental' if b'/thqconnect/cloud/execute' in (line or b'') else 'news_empty_experimental') if status==200 else 'diagnostic_only'))
    try:
        while time.monotonic()<deadline:
            raw.settimeout(max(.1,deadline-time.monotonic()))
            try:
                data=tls.read(4096)
                if not data:
                    log('APP_TLS_CLOSE_NOTIFY'); close_reply(); return False
                clear_count+=len(data); buf.extend(data)
                if header is None:
                    end=buf.find(b'\r\n\r\n')
                    if end<0:
                        if len(buf)>protocol.MAX_HEADER: log('APP_HEADER_LIMIT'); return False
                        continue
                    if end>protocol.MAX_HEADER: log('APP_HEADER_LIMIT'); return False
                    header=bytes(buf[:end]); del buf[:end+4]
                    line=header.split(b'\r\n',1)[0]
                    info=request_metadata(line)
                    if info is None: log('APP_UNRECOGNIZED_LINE (content not logged)'); return False
                    log(info)
                    try: length,expect,form=protocol.framing(header)
                    except ValueError: log('APP_UNSUPPORTED_FRAMING'); reply(400,b''); return False
                    header=b''
                    log(f'HTTP_FRAMING body_length={length} form={form} expect_continue={expect}')
                    if expect and length and len(buf)<length:
                        tls.write(b'HTTP/1.1 100 Continue\r\n\r\n'); drain()
                if len(buf)<length: continue
                status,body=protocol.respond(line,bytes(buf[:length]),form,log)
                buf.clear(); reply(status,body); return True
            except ssl.SSLWantReadError:
                drain(); encrypted=raw.recv(16384)
                if not encrypted: log('APP_TCP_EOF'); return False
                wire_count+=len(encrypted); incoming.write(encrypted)
            except ssl.SSLWantWriteError: drain()
            except ssl.SSLZeroReturnError:
                log('APP_TLS_CLOSE_NOTIFY'); close_reply(); return False
        log('APP_DEADLINE')
    except socket.timeout: log('APP_WAIT_TIMEOUT 15s')
    except (OSError,ssl.SSLError) as exc:
        log(f'APP_IO_ERROR type={type(exc).__name__} errno={exc.errno} reason={getattr(exc,"reason",None)}')
    finally:
        log(f'APP_SUMMARY decrypted_bytes={clear_count} post_handshake_wire_bytes={wire_count} content_not_logged')
        buf.clear()
    return False

def known_remote_rows(data):
    # Only the exact endpoints found in v0.3; no unrelated traffic is reported.
    if len(data)<4: return []
    count=struct.unpack_from('<I',data)[0]
    if count>(len(data)-4)//24: raise RuntimeError('Truncated TCP table')
    result=[]
    for i in range(count):
        state,local,lp,remote,rp,pid=struct.unpack_from('<6I',data,4+i*24)
        addr=socket.inet_ntoa(struct.pack('<I',remote)); port=socket.ntohs(rp & 0xffff)
        if pid and (addr,port) in {('38.103.18.186',443),('38.103.18.162',8443)}:
            result.append((pid,addr,port,state))
    return result

def serve_one(raw,ctx,log,http=False):
    incoming,outgoing=ssl.MemoryBIO(),ssl.MemoryBIO()
    tls=ctx.wrap_bio(incoming,outgoing,server_side=True)
    traces={d:RecordTrace(d,log) for d in ('RX','TX')}
    deadline=time.monotonic()+12
    received=sent=0
    stage='before_client_hello'
    def drain():
        nonlocal sent,stage
        while outgoing.pending:
            data=outgoing.read(); traces['TX'].feed(data)
            raw.sendall(data); sent+=len(data); stage='server_tls_bytes_sent'
            log(f'TLS_TX_OK bytes={len(data)}')
    try:
        while time.monotonic()<deadline:
            raw.settimeout(max(.1,deadline-time.monotonic()))
            try:
                tls.do_handshake(); drain()
                log(f'TLS_OK version={tls.version()} cipher={tls.cipher()[0]}')
                if http: probe_http(raw,tls,incoming,outgoing,log)
                return True
            except ssl.SSLWantReadError:
                drain()
                data=raw.recv(16384)
                if not data:
                    log(f'TLS_PEER_EOF stage={stage}'); return False
                received+=len(data)
                if received>256*1024: raise RuntimeError('TLS receive limit')
                if stage=='before_client_hello': stage='client_tls_bytes_received'
                traces['RX'].feed(data); incoming.write(data)
            except ssl.SSLWantWriteError:
                drain()
        log(f'TLS_TIMEOUT stage={stage}')
    except ssl.SSLError as exc:
        log(f'TLS_ERROR stage={stage} library={exc.library} reason={exc.reason} errno={exc.errno}')
        try: drain()
        except OSError: pass
    except OSError as exc:
        log(f'TLS_IO_ERROR stage={stage} type={type(exc).__name__} errno={exc.errno} winerror={getattr(exc,"winerror",None)}')
    finally:
        log(f'TLS_SUMMARY rx_bytes={received} tx_bytes={sent} handshake_wire_counts_only')
    return False

def main(on_ready=None, confirm_auto=None, log_sink=None, interactive_console=True, before_restore=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--restore',action='store_true'); ap.add_argument('--exe',type=Path); ap.add_argument('--auto-local',action='store_true'); ap.add_argument('--start-game',action='store_true'); args=ap.parse_args()
    if (args.start_game and not args.auto_local) or (args.auto_local and (args.restore or args.exe is None)):
        ap.error('Auto local requires --exe; --start-game requires --auto-local; restore is separate')
    if os.name!='nt': raise SystemExit('Windows only (except module-level self-test)')
    if not ctypes.windll.shell32.IsUserAnAdmin(): raise SystemExit('Run TESTAR.bat or RESTAURAR.bat as administrator.')
    path=runtime_support.hosts_path()
    logpath=ROOT/('send-validation-test-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    def log(msg):
        line=f'[{dt.datetime.now():%H:%M:%S}] {msg}'
        if log_sink is not None:
            log_sink(msg); return
        if sys.stdout is not None: print(line,flush=True)
        with logpath.open('a',encoding='utf-8') as f: f.write(line+'\n')
    if args.restore:
        original=args.exe or select_exe()
        if original.name.lower()!='darksiders2.exe': raise SystemExit('Nome invalido')
        try:
            if before_restore is not None: before_restore()
            restore_with_retry(original,log)
            if not original.is_file() or digest_file(original)!=EXPECTED: raise RuntimeError('Original hash not verified; hosts retained')
            restore(path,log)
        except Exception as exc:
            log(f'RECOVERY_FAILED {exc}; preserve backup and hosts until recovery'); return 1
        return 0
    import msvcrt
    protocol.local_pair=None
    added=False
    original=None
    swap_started=False
    copy_digest=None
    succeeded=False
    log('DS2 v0.33-runtime-alpha | loopback | no auth or credential logging')
    log('OPENSSL '+ssl.OPENSSL_VERSION)
    with tempfile.TemporaryDirectory(prefix='ds2-local-tls-') as folder:
        try:
            contexts,certfiles=make_context(folder,dual=True)
            log('CERT_CREATED GDS root RSA2048; two distinct compact PC CAs RSA1024; leaves RSA2048; no Windows trust changes')
            original=args.exe or select_exe()
            log('EXE_PATH '+str(original))
            if original.name.lower()!='darksiders2.exe' or not original.is_file(): raise RuntimeError('Original invalido')
            if game_running(): raise RuntimeError('Feche o jogo antes de iniciar')
            if backup_path(original).exists() or journal_path(original).exists() or MARKER in path.read_bytes():
                log('PREVIOUS_RECOVERY_FOUND: execute RESTAURAR.bat primeiro')
                raise RuntimeError('Recovery pending; no swap attempted')
            data=original.read_bytes()
            log('EXE_SHA256 '+hashlib.sha256(data).hexdigest())
            if hashlib.sha256(data).hexdigest()!=EXPECTED: raise RuntimeError('SHA256 diferente da v0.7; nenhuma copia criada')
            patched=data
            for slot,certfile in zip(SLOTS+PC_SLOTS,certfiles):
                patched=patch_slots(patched,certfile.read_bytes(),(slot,))
                log(f'CERT_SLOT offset=0x{slot[0]:08X} capacity={slot[1]} pem_bytes={len(certfile.read_bytes())}')
            if len(patched)!=len(data): raise RuntimeError('Unexpected binary size')
            reverted=bytearray(patched)
            for offset,size,_ in SLOTS+PC_SLOTS:
                reverted[offset:offset+size]=data[offset:offset+size]
            if reverted!=data: raise RuntimeError('Unexpected binary changes')
            log('PATCH_SCOPE_OK: only three server trust PEM slots changed; DS2 client certificate and binary size unchanged')
            if backup_path(original).exists() or journal_path(original).exists(): raise RuntimeError('Backup or journal exists; run RESTAURAR.bat')
            if args.auto_local:
                from auto_local import AutoLocalOutbox, active_profile
                active=active_profile()
                if sys.stdout is not None: print('Teste local: sem entrega remota. Use item descartavel e um amigo que consentiu. Feche o jogo e faca backup do save.')
                if not (confirm_auto() if confirm_auto is not None else input('Autoriza a troca temporaria e o armazenamento local? Digite SIM: ').strip().upper()=='SIM'): raise RuntimeError('Cancelled')
                protocol.local_pair=AutoLocalOutbox(ROOT/'outbox-local',active)
                log('AUTO_LOCAL_ENABLED active Steam registry account; inbox profile must match; recipient selected in game; no remote delivery')
                mode='AUTO'
            else:
                if input('Jogo fechado? Digite SIM para autorizar a troca temporaria: ').strip().upper()!='SIM': raise RuntimeError('Cancelled')
                mode=input('Modo: ENTER = diagnostico; ENVIO = validar gravacao local do presente: ').strip().upper()
            if mode=='ENVIO':
                from local_pair import LocalPair
                print('Somente sua conta precisa entrar no jogo. O presente fica no banco local, sem entrega ao amigo. Use um amigo que autorizou o teste e um item descartavel. Faca backup do save. Nao exponha portas.')
                if input('Voce aceita o teste local sem entrega remota, com destinatario consentindo? Digite ACEITO: ').strip().upper()!='ACEITO': raise RuntimeError('Local pair cancelled')
                active=input('Seu SteamID64 (17 digitos): ').strip()
                other=input('SteamID64 do amigo autorizado (17 digitos; nao precisa entrar neste PC): ').strip()
                protocol.local_pair=LocalPair(ROOT/'mailbox-local.sqlite3','/steam/'+active,'/steam/'+other)
                log('LOCAL_OUTBOX_ENABLED operator authorization only; no Steam identity verification or remote delivery; private database')
            elif mode=='AUTO':
                pass
            elif mode=='':
                log('DIAGNOSTIC_MODE no writes')
            else: raise RuntimeError('Unknown mode; cancelled')
            if game_running(): raise RuntimeError('Game started before swap; cancelled')
            swap_started=True
            copy_digest=swap_exe(original,data,patched,log)
            with ExitStack() as stack:
                listeners=[]
                for port in (443,8443):
                    listener=stack.enter_context(socket.socket(socket.AF_INET,socket.SOCK_STREAM))
                    listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                    listener.bind(('127.0.0.1',port)); listener.listen(8); listeners.append(listener)
                    log(f'LISTEN 127.0.0.1:{port}')
                install(path); added=True; flush()
                for domain in DOMAINS:
                    for name in (domain,domain+'.'):
                        port=443 if domain==DOMAIN else 8443
                        resolved=socket.getaddrinfo(name,port,socket.AF_UNSPEC,socket.SOCK_STREAM)
                        if {x[4][0] for x in resolved}!={'127.0.0.1'}: raise RuntimeError('THQ name does not resolve exclusively to loopback: '+name)
                        log(f'RESOLVE {name} => 127.0.0.1')
                log('READY | local server prepared; visit Serpent Tome')
                if on_ready is not None:
                    on_ready(original,copy_digest)
                if args.start_game:
                    os.startfile('steam://rungameid/50650')
                    log('STEAM_LAUNCH_REQUESTED')
                deadline=time.monotonic()+(120 if args.auto_local else 600)
                game_seen=False; game_absent_since=None; next_game_check=0
                seen=set(); next_poll=0; sessions=0; poll_error=False
                while args.auto_local or time.monotonic()<deadline:
                    now=time.monotonic()
                    if args.auto_local and now>=next_game_check:
                        next_game_check=now+1
                        if game_running():
                            if not game_seen: log('GAME_STARTED')
                            game_seen=True; game_absent_since=None
                        elif game_seen:
                            if game_absent_since is None: game_absent_since=now
                            if now-game_absent_since>=3:
                                log('GAME_EXITED_AUTO_RESTORE'); break
                        elif now>=deadline:
                            log('GAME_START_TIMEOUT'); break
                    if interactive_console and msvcrt.kbhit() and msvcrt.getwch().lower()=='q':
                        if game_running(): log('STOP_DEFERRED: feche o jogo para restaurar')
                        else: break
                    if time.monotonic()>=next_poll:
                        next_poll=time.monotonic()+.5
                        try:
                            for row in known_remote_rows(tcp_table()):
                                if row in seen: continue
                                pid,addr,port,state=row; proc=image_path(pid)
                                if proc is not None and same_path(proc,original):
                                    seen.add(row); log(f'KNOWN_REMOTE_GAME pid={pid} endpoint={addr}:{port} tcp_state={state}')
                        except (OSError,RuntimeError):
                            if not poll_error: log('REMOTE_POLL_ERROR'); poll_error=True
                    ready=select.select(listeners,[],[],.2)[0]
                    for listener in ready:
                        raw,peer=listener.accept(); port=listener.getsockname()[1]
                        with raw:
                            log(f'TCP_INCOMING local={port} peerPort={peer[1]}')
                            if not owner_is_game(peer[1],port,original,copy_digest,log): continue
                            sessions+=1; log(f'SESSION_BEGIN id={sessions} port={port}')
                            serve_one(raw,contexts[port],log,http=True)
                            log(f'SESSION_END id={sessions} | listening continues')
                log(f'PROBE_COMPLETE sessions={sessions}')
                succeeded=game_seen if args.auto_local else True
        except KeyboardInterrupt: log('STOP requested')
        except Exception as exc: log(f'ERROR {type(exc).__name__}: {exc}')
        finally:
            original_verified=not swap_started
            if swap_started:
                try:
                    if before_restore is not None: before_restore()
                    restore_with_retry(original,log)
                    original_verified=original.is_file() and digest_file(original)==EXPECTED
                except Exception as exc:
                    succeeded=False; log(f'EXE_RESTORE_FAILED {exc}; close game and run recovery; backup preserved')
            if added and original_verified:
                try: restore(path,log)
                except Exception as exc:
                    succeeded=False; log(f'RESTORE_FAILED {exc}; run recovery')
            elif added:
                log('HOSTS_RETAINED until original executable is verified; close game and run recovery')
            protocol.local_pair=None
            log('END | local send validation; no Steam authentication or remote delivery; database retained if enabled')
    return 0 if succeeded else 1

if __name__=='__main__': main()
