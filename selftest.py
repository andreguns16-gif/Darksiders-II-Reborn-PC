import hashlib, socket, ssl, tempfile, threading, warnings
from pathlib import Path
import probe

def tls_test(trusted):
    logs=[]
    with tempfile.TemporaryDirectory() as td:
        server, cert=probe.make_context(td)
        client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',DeprecationWarning)
            client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
        client.set_ciphers(probe.CIPHERS)
        if trusted: client.load_verify_locations(cafile=str(cert))
        a,b=socket.socketpair(); results=[]
        def run():
            with a: results.append(probe.serve_one(a,server,logs.append))
        thread=threading.Thread(target=run); thread.start()
        try:
            with client.wrap_socket(b,server_hostname=probe.DOMAIN) as c:
                assert trusted and c.version()=='TLSv1'
        except ssl.SSLError:
            assert not trusted
        finally:
            b.close(); thread.join(15)
        assert not thread.is_alive()
        assert results==[trusted],logs
        assert any('message=ClientHello' in x for x in logs),logs
        assert any('message=Certificate' in x for x in logs),logs
        if trusted: assert any('TLS_OK' in x for x in logs)
        else: assert any('UNKNOWN_CA' in x for x in logs),logs
        print('PASS TLS trace trusted='+str(trusted))

def recovery_test():
    old=probe.EXPECTED; running=probe.game_running
    try:
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'Darksiders2.exe'; data=b'original test'; p.write_bytes(data)
            probe.EXPECTED=hashlib.sha256(data).hexdigest(); probe.game_running=lambda:False
            probe.swap_exe(p,data,b'patched test',print)
            assert p.read_bytes()==b'patched test'
            probe.restore_with_retry(p,print)
            assert p.read_bytes()==data and not probe.backup_path(p).exists()
            print('PASS recovery')
    finally: probe.EXPECTED=old; probe.game_running=running

def http_test():
    logs=[]
    with tempfile.TemporaryDirectory() as td:
        server,cert=probe.make_context(td)
        client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',DeprecationWarning)
            client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
        client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(cert))
        a,b=socket.socketpair(); results=[]
        def run():
            with a: results.append(probe.serve_one(a,server,logs.append,http=True))
        t=threading.Thread(target=run); t.start()
        with client.wrap_socket(b,server_hostname=probe.DOMAIN) as c:
            c.sendall(b'GET /gds/secret-person?ticket=very-secret HTTP/1.1\r\nCookie: secret-cookie\r\nAuthorization: Bearer secret-token\r\n\r\n')
            assert b'503 Service Unavailable' in c.recv(4096)
        t.join(15); assert not t.is_alive() and results==[True],logs
        assert any('path=/gds/<redacted>' in x for x in logs),logs
        assert not any('secret' in x for x in logs),logs
        assert any('HTTP_RESPONSE status=503' in x for x in logs),logs
    print('PASS HTTP metadata and redaction')

def close_tests():
    logs=[]
    with tempfile.TemporaryDirectory() as td:
        server,cert=probe.make_context(td)
        client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',DeprecationWarning)
            client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
        client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(cert))
        for clean in (True,False):
            a,b=socket.socketpair(); local_logs=[]
            def run():
                with a: probe.serve_one(a,server,local_logs.append,http=True)
            t=threading.Thread(target=run); t.start()
            c=client.wrap_socket(b,server_hostname=probe.DOMAIN); c.settimeout(4)
            if clean: c.unwrap().close()
            else: c.close()
            t.join(5); assert not t.is_alive()
            expected='APP_TLS_CLOSE_NOTIFY' if clean else 'APP_TCP_EOF'
            assert any(expected in x for x in local_logs),local_logs
            assert any('decrypted_bytes=0' in x for x in local_logs),local_logs
        print('PASS clean TLS close and TCP EOF')

def remote_rows_test():
    import struct
    def row(addr,port):
        return struct.pack('<6I',3,0,0,struct.unpack('<I',socket.inet_aton(addr))[0],socket.htons(port),99)
    table=struct.pack('<I',2)+row('38.103.18.162',8443)+row('1.1.1.1',443)
    assert probe.known_remote_rows(table)==[(99,'38.103.18.162',8443,3)]
    print('PASS known remote filter')

def dual_domain_test():
    with tempfile.TemporaryDirectory() as td:
        contexts,root=probe.make_context(td,dual=True)
        for port,name in ((443,probe.DOMAIN),(8443,probe.PC_DOMAIN),(8443,probe.PC_ALIAS)):
            client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',DeprecationWarning)
                client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
            client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(root))
            a,b=socket.socketpair(); logs=[]; results=[]
            def run():
                with a: results.append(probe.serve_one(a,contexts[port],logs.append,http=True))
            t=threading.Thread(target=run); t.start()
            with client.wrap_socket(b,server_hostname=name) as c:
                c.settimeout(5)
                c.sendall(b'GET /thqconnect/login/ssoStatus?ticket=dummy-secret HTTP/1.1\r\nAuthorization: dummy-secret\r\n\r\n')
                assert b'503 Service Unavailable' in c.recv(4096)
            t.join(10); assert not t.is_alive() and results==[True],logs
            assert any('path=/thqconnect/login/ssoStatus' in x for x in logs),logs
            assert not any('dummy-secret' in x for x in logs),logs
            print('PASS certificate and redaction '+name)

def hosts_test():
    old=probe.flush; probe.flush=lambda:None
    try:
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'hosts'; original=b'# original\r\n127.0.0.1 localhost\r\n'; p.write_bytes(original)
            probe.install(p)
            for n in probe.DOMAINS:
                assert n.encode() in p.read_bytes()
            probe.restore(p,print); assert p.read_bytes()==original
            p.write_bytes(original+probe.LEGACY_BLOCK)
            probe.restore(p,print); assert p.read_bytes()==original
            conflict=original+b'192.0.2.1 '+probe.PC_DOMAIN.encode()+b'\r\n'; p.write_bytes(conflict)
            try: probe.install(p)
            except RuntimeError: pass
            else: raise AssertionError('Existing mapping accepted')
            assert p.read_bytes()==conflict
            print('PASS hosts install, legacy/new restoration and conflict rejection')
    finally: probe.flush=old

if __name__=='__main__':
    tls_test(True); tls_test(False); recovery_test(); http_test(); close_tests(); remote_rows_test(); dual_domain_test(); hosts_test()
