import base64, json, sqlite3, tempfile, unittest
from pathlib import Path
from contextlib import closing
from urllib.parse import urlencode
import protocol
from auto_local import AutoLocalOutbox, profile_from_account

class AutoTests(unittest.TestCase):
    def test_account(self):
        self.assertEqual(profile_from_account(1), '/steam/76561197960265729')
        for x in (0, -1, 2**32, '1', True):
            with self.assertRaises(ValueError): profile_from_account(x)

    def test_outbox(self):
        a,b,c = map(profile_from_account,(1,2,3))
        active=[a]; logs=[]; payload=base64.b64encode(b'BOD\xfd'+b'x'*908).decode('ascii')
        def call(op, profile, key='', value='', post=False):
            query=urlencode(dict(version='1',platform='PC_STEAM',title='Darksiders2',docKeys='TomeGift',ops=op,profileNames=profile,keys=key,values=value,policy='1',ticket='private-test-ticket')).encode('ascii')
            line=(b'POST /thqconnect/cloud/execute' if post else b'GET /thqconnect/cloud/execute?'+query)+b' HTTP/1.1'
            return protocol.respond(line,query if post else b'',post,logs.append)
        with tempfile.TemporaryDirectory() as td:
            try:
                protocol.local_pair=AutoLocalOutbox(td,a,lambda:active[0])
                self.assertEqual(call('MAP_SET',b,'gift',payload,True)[0],503)
                self.assertEqual(call('MAP_GET',b)[0],503)
                self.assertEqual(call('MAP_GET',a)[0],200)
                self.assertEqual(call('MAP_SET',a,'gift',payload,True)[0],503)
                self.assertEqual(call('MAP_SET',b,'gift','bad',True)[0],503)
                self.assertEqual(list(Path(td).glob('*.sqlite3')),[])
                active[0]=c
                self.assertEqual(call('MAP_SET',b,'gift',payload,True)[0],503)
                active[0]=a
                r=call('MAP_SET',b,'gift',payload,True)
                self.assertEqual(r[0],200)
                self.assertEqual(json.loads(json.loads(r[1])[1][0][1]),{'gift':payload})
                self.assertEqual(call('MAP_SET',b,'gift',payload,True)[0],200)
                self.assertEqual(call('MAP_SET',b,'other',payload,True)[0],503)
                self.assertEqual(call('MAP_SET',c,'gift',payload,True)[0],503)
                self.assertEqual(call('MAP_GET',b)[0],503)
                self.assertEqual(call('MAP_REMOVE',b,'gift')[0],503)
                with closing(sqlite3.connect(next(Path(td).glob('*.sqlite3')))) as db, db:
                    self.assertEqual(db.execute('SELECT recipient,sender,payload FROM mail').fetchall(),[(b,a,payload)])
                protocol.local_pair=AutoLocalOutbox(td,a,lambda:active[0])
                self.assertEqual(call('MAP_GET',a)[0],200)
                self.assertEqual(call('MAP_SET',b,'gift',payload,True)[0],200)
                self.assertEqual(call('MAP_SET',b,'gift',base64.b64encode(b'BOD\xfd'+b'y'*908).decode(),True)[0],503)
                self.assertTrue(all(x not in '\n'.join(logs) for x in (a,b,c,payload,'private-test-ticket')))
                for database in Path(td).glob('*.sqlite3'):
                    database.unlink()
            finally: protocol.local_pair=None

if __name__=='__main__': unittest.main()
