"""Read-only public certificate discovery for the original Darksiders II executable."""
import argparse, hashlib, re, sys
from pathlib import Path
from datetime import datetime, timezone
from cryptography import x509
from cryptography.hazmat.primitives import hashes

MARKERS = [b'-----BEGIN CERTIFICATE-----', b'-----END CERTIFICATE-----', b'cacert.pem', b'curl-ca-bundle.crt', b'ca-bundle.crt', b'SSL_CERT_FILE', b'SSL_CERT_DIR', b'CURLOPT_CAINFO', b'SSL_CTX_load_verify_locations', b'X509_STORE_add_cert', b'SSL_CTX_set_cert_store', b'd2i_X509', b'SSLCerts', b'GlobalSign', b'VeriSign', b'DigiCert', b'Thawte', b'Entrust', b'GeoTrust']
EXPECTED = '39fed14186c343fdf7f7d87b6fa779247a715347084d9e14a2708a0d7bf951b9'
PEM = re.compile(rb'-----BEGIN CERTIFICATE-----[\r\n\t A-Za-z0-9+/=]+-----END CERTIFICATE-----')
DER = re.compile(rb'\x30\x82(..)\x30\x82', re.DOTALL)

def scan_data(data, label, emit):
    found = 0
    for m in PEM.finditer(data):
        try: c = x509.load_pem_x509_certificate(m.group())
        except ValueError: continue
        describe(c, label, 'PEM', m.start(), len(m.group()), emit); found += 1
    for m in DER.finditer(data):
        size = 4 + int.from_bytes(m.group(1), 'big')
        if not 256 <= size <= 32768 or m.start()+size > len(data): continue
        try: c = x509.load_der_x509_certificate(data[m.start():m.start()+size])
        except ValueError: continue
        describe(c, label, 'DER', m.start(), size, emit); found += 1
    emit(f'CERT_COUNT file={label} count={found}')
    return found

def describe(c, label, fmt, offset, size, emit):
    try: ca = c.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    except x509.ExtensionNotFound: ca = 'absent'
    emit(f'CERT file={label} format={fmt} offset=0x{offset:08X} bytes={size} ca={ca}')
    emit(f'  SUBJECT {c.subject.rfc4514_string()}')
    emit(f'  ISSUER {c.issuer.rfc4514_string()}')
    emit(f'  VALID {c.not_valid_before_utc.isoformat()} .. {c.not_valid_after_utc.isoformat()}')
    emit(f'  SHA256 {c.fingerprint(hashes.SHA256()).hex()}')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('exe', nargs='?'); args=ap.parse_args()
    raw=args.exe or input('Cole o caminho completo do Darksiders2.exe: ')
    p=Path(raw.strip().strip('"')).expanduser()
    if not p.is_file() or p.name.lower() != 'darksiders2.exe':
        print('Arquivo invalido. Selecione Darksiders2.exe original.'); return 1
    out=Path(__file__).resolve().parent / ('certificados-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    with out.open('w',encoding='utf-8') as f:
        def emit(s):
            print(s); f.write(s+'\n'); f.flush()
        emit('DS2 Reborn PC v0.7 | read-only | no network, trust changes or game writes')
        data=p.read_bytes(); digest=hashlib.sha256(data).hexdigest()
        emit(f'EXE bytes={len(data)} sha256={digest} matches_v02={digest==EXPECTED}')
        scan_data(data,p.name,emit)
        for token in MARKERS:
            for enc, needle in [('ASCII',token),('UTF16LE',token.decode('ascii').encode('utf-16le'))]:
                hits=[m.start() for m in re.finditer(re.escape(needle),data,re.IGNORECASE if enc=='ASCII' else 0)]
                if hits: emit(f'MARKER {enc} {token.decode()} count={len(hits)} offsets='+','.join(f'0x{x:08X}' for x in hits[:32]))
        count=0
        for q in p.parent.rglob('*'):
            if not q.is_file() or q.is_symlink(): continue
            rel=q.relative_to(p.parent)
            if q.suffix.lower() in {'.pem','.crt','.cer','.der','.cert','.ca-bundle'} or 'cacert' in q.name.lower() or 'ca-bundle' in q.name.lower():
                count+=1; emit(f'CERT_FILE {rel}')
                try:
                    if q.stat().st_size<=16*1024*1024: scan_data(q.read_bytes(),str(rel),emit)
                    else: emit('  SKIP size limit')
                except OSError: emit('  SKIP read error')
        emit(f'CERT_FILES_FOUND {count}')
        emit('END | certificate presence does not prove runtime use; offsets are file offsets')
    print('Relatorio salvo:',out.name); return 0

if __name__=='__main__': sys.exit(main())
