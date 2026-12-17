import argparse
import ctypes
import hashlib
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
MARKER = b'# DS2-REBORN-V08-LOCAL-PROBE'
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
        path.write_bytes(data.replace(BLOCK,b'',1)); flush(); log('RESTORE_OK: removed exact v0.8 block')
    elif MARKER in data:
        raise RuntimeError('Edited marker: remove only the v0.8 line manually.')
    else: log('RESTORE: no v0.8 block')

def install(path):
    data = path.read_bytes()
    if b'\x00' in data: raise RuntimeError('Unsupported hosts encoding')
    if MARKER in data: raise RuntimeError('Old v0.8 block: run RESTAURAR.bat first')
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
                return '"darksiders2-reborn.exe"' in tasks.lower()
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
    logpath=ROOT/('cert-test-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    def log(msg):
        line=f'[{dt.datetime.now():%H:%M:%S}] {msg}'
        print(line,flush=True)
        with logpath.open('a',encoding='utf-8') as f: f.write(line+'\n')
    if args.restore: restore(path,log); return
    import msvcrt
    added=False
    copy_path=None
    copy_digest=None
    log('DS2 v0.8 | experimental certificate-only copy | TLS loopback only | no HTTP or auth')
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
            dest=original.with_name('Darksiders2-Reborn.exe')
            with dest.open('xb') as f: f.write(patched)
            copy_path=dest
            copy_digest=hashlib.sha256(patched).hexdigest()
            log('COPY_CREATED Darksiders2-Reborn.exe; original preserved')
            log('COPY_SHA256 '+copy_digest)
            print('Abra a copia nesta pasta quando aparecer READY:',dest,flush=True)
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
                listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                listener.bind(('127.0.0.1',443)); listener.listen(4)
                log('LISTEN 127.0.0.1:443')
                install(path); added=True; flush()
                for name in (DOMAIN,DOMAIN+'.'):
                    resolved=socket.getaddrinfo(name,443,socket.AF_INET,socket.SOCK_STREAM)
                    if {x[4][0] for x in resolved}!={'127.0.0.1'}: raise RuntimeError('GDS does not resolve exclusively to loopback')
                log('READY | Steam open; start Darksiders2-Reborn.exe directly, not Play in Steam. Close game before Q. Auto-stop 240s')
                deadline=time.monotonic()+240
                while time.monotonic()<deadline:
                    if msvcrt.kbhit() and msvcrt.getwch().lower()=='q': break
                    if not select.select([listener],[],[],0.2)[0]: continue
                    raw,peer=listener.accept()
                    with raw:
                        if not owner_is_game(peer[1],443): log('SKIP: owner not confirmed as Darksiders2-Reborn.exe'); continue
                        log('TCP_ACCEPT owner=Darksiders2-Reborn.exe')
                        serve_one(raw,ctx,log)
        except KeyboardInterrupt: log('STOP requested')
        except Exception as exc: log(f'ERROR {type(exc).__name__}: {exc}')
        finally:
            if added:
                try: restore(path,log)
                except Exception as exc: log(f'RESTORE_FAILED {exc}; run RESTAURAR.bat')
            if copy_path is not None:
                try:
                    if hashlib.sha256(copy_path.read_bytes()).hexdigest()==copy_digest:
                        copy_path.unlink(); log('COPY_REMOVED')
                    else: log('COPY_CHANGED: remove manually after closing game')
                except OSError: log('COPY_LEFT: close game and delete Darksiders2-Reborn.exe manually')
            log('END | no application data exchanged by probe')

if __name__=='__main__': main()
