import argparse
import ctypes
import hashlib
import json
import datetime as dt
import os
from pathlib import Path
import select
import socket
import ssl
import subprocess
import struct
import tempfile
import time
import warnings

DOMAIN = 'ds2.gds.thqconnect.com'
MARKER = b'# DS2-REBORN-V010-LOCAL-PROBE'
BLOCK = b'\r\n127.0.0.1 ds2.gds.thqconnect.com ds2.gds.thqconnect.com. ' + MARKER + b'\r\n'
CIPHERS = 'ECDHE-RSA-AES256-SHA:ECDHE-RSA-AES128-SHA:AES256-SHA:AES128-SHA:@SECLEVEL=0'
ROOT = Path(__file__).resolve().parent

EXPECTED = '39fed14186c343fdf7f7d87b6fa779247a715347084d9e14a2708a0d7bf951b9'
SLOTS = ((0x00ED76B8,870,'e8861958e349d49b8c7ba34b5518abc5943e94d61377256079ee990d5498fb70'),(0x00ED7A20,860,'303c33068572cb621063c042b84e1a77b22afc43fb0d25fef9067d7e483c9325'))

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

def make_context(folder):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    now = dt.datetime.now(dt.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, DOMAIN)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(hours=4))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(DOMAIN)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True,path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    certfile, keyfile = Path(folder)/'cert.pem', Path(folder)/'key.pem'
    certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1
    ctx.set_ciphers(CIPHERS)
    ctx.load_cert_chain(certfile, keyfile)
    return ctx, certfile

def flush():
    subprocess.run(['ipconfig','/flushdns'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)

def restore(path, log):
    data = path.read_bytes()
    if BLOCK in data:
        path.write_bytes(data.replace(BLOCK,b'',1)); flush(); log('RESTORE_OK: removed exact v0.10 block')
    elif MARKER in data:
        raise RuntimeError('Edited marker: remove only the v0.10 line manually.')
    else: log('RESTORE: no v0.10 block')

def install(path):
    data = path.read_bytes()
    if b'\x00' in data: raise RuntimeError('Unsupported hosts encoding')
    if MARKER in data: raise RuntimeError('Old v0.10 block: run RESTAURAR.bat first')
    for line in data.splitlines():
        words = line.split(b'#',1)[0].lower().split()
        if any(w.rstrip(b'.') == DOMAIN.encode() for w in words[1:]):
            raise RuntimeError('Existing GDS hosts mapping; no change made')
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

def serve_one(raw,ctx,log):
    raw.settimeout(8)
    try:
        with ctx.wrap_socket(raw,server_side=True) as tls:
            log(f'TLS_OK version={tls.version()} cipher={tls.cipher()[0]}')
            # No application data read, written or logged. Close immediately.
    except ssl.SSLError as exc:
        log(f'TLS_ERROR library={exc.library} reason={exc.reason} errno={exc.errno}')
    except OSError as exc:
        log(f'TLS_IO_ERROR type={type(exc).__name__} errno={exc.errno}')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--restore',action='store_true'); args=ap.parse_args()
    if os.name!='nt': raise SystemExit('Windows only (except module-level self-test)')
    if not ctypes.windll.shell32.IsUserAnAdmin(): raise SystemExit('Run TESTAR.bat or RESTAURAR.bat as administrator.')
    path=Path(os.environ['SystemRoot'])/'System32/drivers/etc/hosts'
    logpath=ROOT/('swap-test-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    def log(msg):
        line=f'[{dt.datetime.now():%H:%M:%S}] {msg}'
        print(line,flush=True)
        with logpath.open('a',encoding='utf-8') as f: f.write(line+'\n')
    if args.restore:
        try: restore(path,log)
        except Exception as exc: log(f'HOSTS_RESTORE_FAILED {exc}')
        original=Path(input('Cole o caminho completo de Darksiders2.exe: ').strip().strip(chr(34)))
        if original.name.lower()!='darksiders2.exe': raise SystemExit('Nome invalido')
        try: restore_exe(original,log)
        except Exception as exc: log(f'EXE_RESTORE_FAILED {exc}; backup preservado')
        return
    import msvcrt
    added=False
    original=None
    swap_started=False
    copy_digest=None
    log('DS2 v0.10 | temporary executable swap + native TCP owner diagnostic | TLS loopback only | no HTTP or auth')
    log('OPENSSL '+ssl.OPENSSL_VERSION)
    with tempfile.TemporaryDirectory(prefix='ds2-local-tls-') as folder:
        try:
            ctx,certfile=make_context(folder)
            log('CERT_CREATED temporary self-signed RSA1024 for fixed slots; not installed in Windows')
            original=Path(input('Cole o caminho completo do Darksiders2.exe original: ').strip().strip(chr(34)))
            if original.name.lower()!='darksiders2.exe' or not original.is_file(): raise RuntimeError('Original invalido')
            data=original.read_bytes()
            if hashlib.sha256(data).hexdigest()!=EXPECTED: raise RuntimeError('SHA256 diferente da v0.7; nenhuma copia criada')
            patched=patch_slots(data,certfile.read_bytes())
            if backup_path(original).exists() or journal_path(original).exists(): raise RuntimeError('Backup or journal exists; run RESTAURAR.bat')
            if input('Jogo fechado? Digite SIM para autorizar a troca temporaria: ').strip().upper()!='SIM': raise RuntimeError('Cancelled')
            swap_started=True
            copy_digest=swap_exe(original,data,patched,log)
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
                listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                listener.bind(('127.0.0.1',443)); listener.listen(4)
                log('LISTEN 127.0.0.1:443')
                install(path); added=True; flush()
                for name in (DOMAIN,DOMAIN+'.'):
                    resolved=socket.getaddrinfo(name,443,socket.AF_INET,socket.SOCK_STREAM)
                    if {x[4][0] for x in resolved}!={'127.0.0.1'}: raise RuntimeError('GDS does not resolve exclusively to loopback')
                log('READY | start via Steam normally. Close game before Q. Auto-stop 600s')
                deadline=time.monotonic()+600
                while time.monotonic()<deadline:
                    if msvcrt.kbhit() and msvcrt.getwch().lower()=='q': break
                    if not select.select([listener],[],[],0.2)[0]: continue
                    raw,peer=listener.accept()
                    with raw:
                        log(f'TCP_INCOMING peerPort={peer[1]}')
                        if not owner_is_game(peer[1],443,original,copy_digest,log): continue
                        log('TCP_ACCEPT owner=Darksiders2.exe (patched)')
                        serve_one(raw,ctx,log)
        except KeyboardInterrupt: log('STOP requested')
        except Exception as exc: log(f'ERROR {type(exc).__name__}: {exc}')
        finally:
            if added:
                try: restore(path,log)
                except Exception as exc: log(f'RESTORE_FAILED {exc}; run RESTAURAR.bat')
            if swap_started:
                try: restore_exe(original,log)
                except Exception as exc: log(f'EXE_RESTORE_FAILED {exc}; close game and run RESTAURAR.bat; backup preserved')
            log('END | no application data exchanged by probe')

if __name__=='__main__': main()
