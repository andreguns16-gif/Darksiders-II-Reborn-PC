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

if __name__=='__main__':
    tls_test(True); tls_test(False); recovery_test(); http_test()
