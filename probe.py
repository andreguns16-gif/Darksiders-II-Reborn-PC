import argparse
import ctypes
import datetime as dt
import os
from pathlib import Path
import select
import socket
import ssl
import subprocess
import tempfile
import time
import warnings

DOMAIN = 'ds2.gds.thqconnect.com'
MARKER = b'# DS2-REBORN-V06-LOCAL-PROBE'
BLOCK = b'\r\n127.0.0.1 ds2.gds.thqconnect.com ds2.gds.thqconnect.com. ' + MARKER + b'\r\n'
CIPHERS = 'ECDHE-RSA-AES256-SHA:ECDHE-RSA-AES128-SHA:AES256-SHA:AES128-SHA:@SECLEVEL=0'
ROOT = Path(__file__).resolve().parent

def make_context(folder):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = dt.datetime.now(dt.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, DOMAIN)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(hours=4))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(DOMAIN)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False,path_length=None), critical=True)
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
        path.write_bytes(data.replace(BLOCK,b'',1)); flush(); log('RESTORE_OK: removed exact v0.6 block')
    elif MARKER in data:
        raise RuntimeError('Edited marker: remove only the v0.6 line manually.')
    else: log('RESTORE: no v0.6 block')

def install(path):
    data = path.read_bytes()
    if b'\x00' in data: raise RuntimeError('Unsupported hosts encoding')
    if MARKER in data: raise RuntimeError('Old v0.6 block: run RESTAURAR.bat first')
    for line in data.splitlines():
        words = line.split(b'#',1)[0].lower().split()
        if any(w.rstrip(b'.') == DOMAIN.encode() for w in words[1:]):
            raise RuntimeError('Existing GDS hosts mapping; no change made')
    path.write_bytes(data+BLOCK)

def owner_is_game(peerport, localport):
    # Only handle connections whose Windows TCP owner is the expected game.
    try:
        out = subprocess.check_output(['netstat','-ano','-p','tcp'],timeout=5, text=True,errors='replace')
        for line in out.splitlines():
            cols=line.split()
            if len(cols)>=5 and cols[0].upper()=='TCP' and cols[1]==f'127.0.0.1:{peerport}' and cols[2]==f'127.0.0.1:{localport}' and cols[-1].isdigit():
                tasks=subprocess.check_output(['tasklist','/FI',f'PID eq {cols[-1]}','/FO','CSV','/NH'],timeout=5,text=True,errors='replace')
                return '"darksiders2.exe"' in tasks.lower()
    except (OSError,subprocess.SubprocessError): pass
    return False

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
    logpath=ROOT/('legacy-tls-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    def log(msg):
        line=f'[{dt.datetime.now():%H:%M:%S}] {msg}'
        print(line,flush=True)
        with logpath.open('a',encoding='utf-8') as f: f.write(line+'\n')
    if args.restore: restore(path,log); return
    import msvcrt
    added=False
    log('DS2 v0.6 | TLS 1.0 loopback only | no HTTP, auth, trust-store or global TLS changes')
    log('OPENSSL '+ssl.OPENSSL_VERSION)
    with tempfile.TemporaryDirectory(prefix='ds2-local-tls-') as folder:
        try:
            ctx,_=make_context(folder)
            log('CERT_CREATED temporary self-signed files; not trusted or installed')
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
                listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                listener.bind(('127.0.0.1',443)); listener.listen(4)
                log('LISTEN 127.0.0.1:443')
                install(path); added=True; flush()
                for name in (DOMAIN,DOMAIN+'.'):
                    resolved=socket.getaddrinfo(name,443,socket.AF_INET,socket.SOCK_STREAM)
                    if {x[4][0] for x in resolved}!={'127.0.0.1'}: raise RuntimeError('GDS does not resolve exclusively to loopback')
                log('READY | open game via Steam, try Serpent Tome; Q stops; auto-stop 240s')
                deadline=time.monotonic()+240
                while time.monotonic()<deadline:
                    if msvcrt.kbhit() and msvcrt.getwch().lower()=='q': break
                    if not select.select([listener],[],[],0.2)[0]: continue
                    raw,peer=listener.accept()
                    with raw:
                        if not owner_is_game(peer[1],443): log('SKIP: owner not confirmed as Darksiders2.exe'); continue
                        log('TCP_ACCEPT owner=Darksiders2.exe')
                        serve_one(raw,ctx,log)
        except KeyboardInterrupt: log('STOP requested')
        except Exception as exc: log(f'ERROR {type(exc).__name__}: {exc}')
        finally:
            if added:
                try: restore(path,log)
                except Exception as exc: log(f'RESTORE_FAILED {exc}; run RESTAURAR.bat')
            log('END | no application data exchanged by probe')

if __name__=='__main__': main()
