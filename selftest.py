import hashlib, socket, ssl, tempfile, threading, warnings
from pathlib import Path
from contextlib import closing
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
        contexts,roots=probe.make_context(td,dual=True)
        for port,name in ((443,probe.DOMAIN),(8443,probe.PC_DOMAIN),(8443,probe.PC_ALIAS)):
            client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',DeprecationWarning)
                client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
            client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(roots[0] if port==443 else roots[1]))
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

def patch_test():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    with tempfile.TemporaryDirectory() as td:
        _,roots=probe.make_context(td,dual=True)
        data=bytearray(b'Z'*6000); slots=[]
        for idx,(path,slot) in enumerate(zip(roots,probe.SLOTS+probe.PC_SLOTS)):
            cert=path.read_bytes().rstrip(); capacity=slot[1]
            assert len(cert)<=capacity
            # CRLF PEM is valid and slightly larger than the normalized replacement.
            old=cert.replace(b'\n',b'\r\n')
            capacity=len(old)
            fp=x509.load_pem_x509_certificate(old).fingerprint(hashes.SHA256()).hex()
            off=idx*1500+100; data[off:off+capacity]=old
            slots.append((off,capacity,fp))
        patched=bytes(data)
        for slot,path in zip(slots,roots):
            patched=probe.patch_slots(patched,path.read_bytes(),(slot,))
            off,size,_=slot
            assert x509.load_pem_x509_certificate(patched[off:off+size]).fingerprint(hashes.SHA256())==x509.load_pem_x509_certificate(path.read_bytes()).fingerprint(hashes.SHA256())
        restored=bytearray(patched)
        for off,size,_ in slots: restored[off:off+size]=data[off:off+size]
        assert restored==data and len(patched)==len(data)
        print('PASS three certificate slots, fixed sizes, no other changes')

if __name__=='__main__':
    tls_test(True); tls_test(False); recovery_test(); http_test(); close_tests(); remote_rows_test(); dual_domain_test(); hosts_test(); patch_test()

def api_schema_test():
    import protocol
    logs=[]
    code,body=protocol.respond(b'GET /thqconnect/cloud/execute?ops=MAP_GET&docKeys=TomeGift&profileNames=private-name&ticket=secret-token&platform=unknown-user-value HTTP/1.1',b'',False,logs.append)
    assert code==503 and not body
    assert any('ops=MAP_GET docs=TomeGift platform=<other>' in x for x in logs)
    assert not any(v in '\n'.join(logs) for v in ('private-name','secret-token','unknown-user-value'))
    assert protocol.respond(b'GET /thqconnect/news/getNews?version=1 HTTP/1.1',b'',False,logs.append)==(200,b'[0,[]]\n')
    assert protocol.respond(b'GET /thqconnect/login/platformLogin?version=1 HTTP/1.1',b'',False,logs.append)[0]==503
    with tempfile.TemporaryDirectory() as td:
        server,cert=probe.make_context(td)
        client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',DeprecationWarning)
            client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
        client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(cert))
        for news in (False,True):
            a,b=socket.socketpair(); observed=[]
            def run():
                with a: probe.serve_one(a,server,observed.append,http=True)
            thread=threading.Thread(target=run); thread.start()
            with client.wrap_socket(b,server_hostname=probe.DOMAIN) as c:
                c.settimeout(5)
                if news:
                    c.sendall(b'GET /thqconnect/news/getNews?version=1&ticket=private-ticket HTTP/1.1\r\nHost: local\r\n\r\n')
                    answer=c.recv(4096); assert b'200 OK' in answer and b'[0,[]]' in answer,answer
                else:
                    body=b'ops=MAP_SET&docKeys=TomeGift&values=private-item&profileNames=private-player'
                    c.sendall(b'POST /thqconnect/cloud/execute HTTP/1.1\r\nContent-Type: application/x-www-form-urlencoded\r\nExpect: 100-continue\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n')
                    assert b'100 Continue' in c.recv(4096)
                    c.sendall(body[:15]); c.sendall(body[15:]); assert b'503 Service Unavailable' in c.recv(4096)
                thread.join(10); assert not thread.is_alive(),observed
            assert not any('private-' in x for x in observed),observed
            if not news: assert any('ops=MAP_SET docs=TomeGift' in x for x in observed),observed
        print('PASS API metadata, fragmented POST, 100 Continue, news response, credential redaction and no mutation')

if __name__=='__main__': api_schema_test()


def inbox_read_test():
    import protocol
    logs=[]
    target=b'/thqconnect/cloud/execute?version=1&platform=PC_STEAM&title=Darksiders2&ops=MAP_GET&docKeys=TomeGift&keys=&values=&profileNames=private-player&ticket=private-secret'
    good=b'GET '+target+b' HTTP/1.1'
    assert protocol.respond(good,b'',False,logs.append)==(200,b'[0,[[0,"{}",0,0,""]]]\n')
    for bad in (good.replace(b'MAP_GET',b'MAP_SET'),good.replace(b'MAP_GET',b'SET'),good.replace(b'keys=&',b'keys=item&'),good.replace(b'version=1',b'version=2'),good.replace(b'PC_STEAM',b'PS3_PSN'),good.replace(b'private-player',b'a,b'),good.replace(b'GET ',b'POST ',1)):
        assert protocol.respond(bad,b'',False,logs.append)[0]==503
    assert not any('private-' in x for x in logs)
    with tempfile.TemporaryDirectory() as td:
        server,cert=probe.make_context(td)
        client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',DeprecationWarning)
            client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
        client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(cert))
        a,b=socket.socketpair(); observed=[]
        def run():
            with a: probe.serve_one(a,server,observed.append,http=True)
        thread=threading.Thread(target=run); thread.start()
        with client.wrap_socket(b,server_hostname=probe.DOMAIN) as c:
            c.settimeout(5); c.sendall(good+b'\r\nHost: local\r\n\r\n')
            answer=c.recv(4096); assert b'200 OK' in answer and b'[0,[[0,"{}",0,0,""]]]' in answer,answer
        thread.join(10); assert not thread.is_alive()
        assert any('HTTP_RESPONSE status=200 inbox_empty_experimental' in x for x in observed),observed
        assert not any('private-' in x for x in observed)
    print('PASS empty inbox over TLS, rejection of writes, non-empty keys and malformed profile, credential redaction')

if __name__=='__main__': inbox_read_test()


def gift_schema_test():
    import base64
    from urllib.parse import urlencode
    from mailbox_store import MailboxStore
    import protocol
    logs=[]
    common={'version':'1','platform':'PC_STEAM','title':'Darksiders2','docKeys':'TomeGift'}
    def call(**kw):
        target=b'GET /thqconnect/cloud/execute?'+urlencode(common|kw).encode('ascii')+b' HTTP/1.1'
        return protocol.respond(target,b'',False,logs.append)
    profile1='/steam/76561198000000001'; profile2='/steam/76561198000000002'
    secret='private-test-token'
    payload=base64.b64encode(b'BOD\xfd'+b'private-fake-payload'*3).decode('ascii')
    assert call(ops='MAP_GET',profileNames=profile1,keys='',values='',ticket=secret)[0]==200
    assert call(ops='MAP_SET',profileNames=profile2,keys='private-item-key',values=payload,ticket=secret)[0]==503
    assert any('same_as_last_inbox=False' in x and 'base64_valid=True' in x and 'bod_envelope=True' in x for x in logs),logs
    assert call(ops='MAP_SET',profileNames=profile1,keys='private-item-key',values='not base64',ticket=secret)[0]==503
    assert any('same_as_last_inbox=True' in x and 'base64_valid=False' in x for x in logs)
    assert all(x not in '\n'.join(logs) for x in (profile1,profile2,secret,payload,'private-item-key'))
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'prototype.sqlite3'
        store=MailboxStore(path,{profile1,profile2})
        assert store.add(profile1,profile2,'gift1',payload)
        assert not store.add(profile1,profile2,'gift1',payload)
        reopened=MailboxStore(path,{profile1,profile2})
        assert len(reopened.read(profile2))==1 and not reopened.read(profile1)
        assert reopened.read(profile2)[0][:3]==('gift1',payload,profile1)
        for args in ((profile1,profile1,'gift2',payload),(profile1,'unapproved','gift2',payload),(profile1,profile2,'gift1',base64.b64encode(b'BOD\xfd'+b'x'*40).decode()),(profile1,profile2,'gift2','invalid')):
            try: reopened.add(*args)
            except ValueError: pass
            else: raise AssertionError('invalid mutation accepted')
        assert len(reopened.read(profile2))==1
        # Windows cannot remove a database while a connection still owns it.
        path.unlink()
    print('PASS gift shape, privacy, blocked live write, offline SQLite persistence, duplicate and overwrite protection')

if __name__=='__main__': gift_schema_test()


def local_pair_test():
    import base64, json, protocol, sqlite3
    from local_pair import LocalPair
    from urllib.parse import urlencode
    a='/steam/76561198000000001'; b='/steam/76561198000000002'; c='/steam/76561198000000003'
    payload=base64.b64encode(b'BOD\xfd'+b'x'*907).decode('ascii'); key='test-gift-key-000001'; logs=[]
    common={'version':'1','platform':'PC_STEAM','title':'Darksiders2','docKeys':'TomeGift','ticket':'private-test-ticket','policy':'1'}
    def call(op,profile,k='',v='',post=False):
        query=urlencode(common|{'ops':op,'profileNames':profile,'keys':k,'values':v}).encode('ascii')
        line=(b'POST /thqconnect/cloud/execute' if post else b'GET /thqconnect/cloud/execute?'+query)+b' HTTP/1.1'
        return protocol.respond(line,query if post else b'',post,logs.append)
    def inside(reply):
        assert reply[0]==200
        return json.loads(json.loads(reply[1])[1][0][1])
    try:
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'mailbox.sqlite3'
            protocol.local_pair=LocalPair(path,a,b)
            assert call('MAP_SET',b,key,payload,True)[0]==503
            assert inside(call('MAP_GET',a))=={}
            assert call('MAP_GET',b)[0]==503 and call('MAP_SET',c,key,payload,True)[0]==503
            assert call('MAP_SET',b,key,'bad',True)[0]==503
            assert inside(call('MAP_SET',b,key,payload,True))=={key:payload}
            assert inside(call('MAP_SET',b,key,payload,True))=={key:payload}
            assert call('MAP_SET',b,key+'2',payload,True)[0]==503
            assert call('MAP_SET',b,key,base64.b64encode(b'BOD\xfd'+b'y'*907).decode(),True)[0]==503
            assert inside(call('MAP_GET',a))=={}
            assert call('MAP_REMOVE',b,key)[0]==503
            with closing(sqlite3.connect(path)) as db, db:
                assert db.execute('SELECT count(*) FROM mail').fetchone()==(1,)
            protocol.local_pair=LocalPair(path,b,a)
            assert call('MAP_REMOVE',b,key)[0]==503
            result=inside(call('MAP_GET',b)); assert result[0][0]==key and result[0][1][:2]==[payload,a]
            assert inside(call('MAP_REMOVE',b,key))=={}
            assert inside(call('MAP_GET',b))=={}
            protocol.local_pair=LocalPair(path,a,b)
            assert inside(call('MAP_GET',a))=={}
            assert inside(call('MAP_SET',b,key,payload,True))=={key:payload}
            protocol.local_pair=LocalPair(path,b,a)
            assert inside(call('MAP_GET',b))=={}
            try: LocalPair(path,a,c)
            except ValueError: pass
            else: raise AssertionError('wrong pair accepted')
            with closing(sqlite3.connect(path)) as db, db:
                assert db.execute('SELECT count(*),sum(removed) FROM mail').fetchone()==(1,1)
                db.execute('DROP TABLE mail')
            assert call('MAP_GET',b)[0]==503
            assert any('LOCAL_STORAGE_ERROR' in s for s in logs)
            assert all(x not in '\n'.join(logs) for x in (a,b,c,payload,key,'private-test-ticket'))
            # Test actual TLS POST through inherited HTTP implementation with database commit.
            protocol.local_pair=LocalPair(Path(td)/'tls.sqlite3',a,b)
            assert inside(call('MAP_GET',a))=={}
            server,cert=probe.make_context(td)
            client=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',DeprecationWarning)
                client.minimum_version=client.maximum_version=ssl.TLSVersion.TLSv1
            client.set_ciphers(probe.CIPHERS); client.load_verify_locations(cafile=str(cert))
            left,right=socket.socketpair(); observed=[]
            def run():
                with left: probe.serve_one(left,server,observed.append,http=True)
            thread=threading.Thread(target=run); thread.start()
            with client.wrap_socket(right,server_hostname=probe.DOMAIN) as sock:
                sock.settimeout(5)
                body=urlencode(common|{'ops':'MAP_SET','profileNames':b,'keys':key,'values':payload}).encode('ascii')
                sock.sendall(b'POST /thqconnect/cloud/execute HTTP/1.1\r\nContent-Type: application/x-www-form-urlencoded\r\nExpect: 100-continue\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n')
                assert b'100 Continue' in sock.recv(4096)
                sock.sendall(body[:20]); sock.sendall(body[20:]); answer=sock.recv(8192)
                assert b'200 OK' in answer and payload.encode() in answer
            thread.join(10); assert not thread.is_alive()
            assert any('LOCAL_GIFT_COMMITTED' in s for s in observed)
            assert all(x not in '\n'.join(observed) for x in (a,b,c,payload,key,'private-test-ticket'))
            for database in Path(td).glob('*.sqlite3'):
                database.unlink()
    finally: protocol.local_pair=None
    print('PASS local pair: durable commit, recipient read, archived removal, retries, permission checks, storage failure, TLS POST and log redaction')

if __name__=='__main__': local_pair_test()
