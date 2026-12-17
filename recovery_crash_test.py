"""Controlled process exit: operates only on synthetic files in a temporary directory."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import probe
import recovery_guard
import recovery_assist

ORIGINAL=b'AAoriginalZZ'
PATCHED=b'AAmodifiedZZ'
EXPECTED=hashlib.sha256(ORIGINAL).hexdigest()
SLOTS=((2,8,''),)


def interrupted_fixture(folder):
    game=folder/'Darksiders2.exe'; hosts=folder/'hosts'
    game.write_bytes(ORIGINAL); hosts.write_bytes(b'# fixture\r\n')
    probe.EXPECTED=EXPECTED
    probe.swap_exe(game,ORIGINAL,PATCHED,lambda _:None)
    probe.install(hosts)
    os._exit(77)


class RecoveryCrashTests(unittest.TestCase):
    def test_interrupted_child_and_restore(self):
        with tempfile.TemporaryDirectory(prefix='reborn-fixture-') as td:
            folder=Path(td); game=folder/'Darksiders2.exe'; hosts=folder/'hosts'
            child=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--fixture',td],check=False)
            self.assertEqual(child.returncode,77)
            with patch.object(probe,'EXPECTED',EXPECTED), patch.object(probe,'SLOTS',SLOTS), patch.object(probe,'PC_SLOTS',()), patch.object(probe,'flush',lambda:None), patch.object(probe,'game_running',lambda:False):
                self.assertEqual(recovery_guard.assess(game,hosts)['state'],'recoverable')
                recovery_guard.require_recoverable(game,hosts)
                probe.restore_with_retry(game,lambda _:None)
                probe.restore(hosts,lambda _:None)
                self.assertEqual(game.read_bytes(),ORIGINAL)
                self.assertEqual(hosts.read_bytes(),b'# fixture\r\n')
                self.assertEqual(recovery_guard.assess(game,hosts)['state'],'clean')
    def test_assist_requires_consent(self):
        calls=[]
        def assess(*_): return {'state':'recoverable','reason':'fixture'}
        def decline(*args,**kwargs): calls.append(args[0]); return False
        self.assertEqual(recovery_assist.assist(None,None,assess,lambda:False,lambda:calls.append('UAC'),decline),1)
        self.assertEqual(calls,['recoverable'])
        calls.clear()
        def accept(*args,**kwargs): calls.append(args[0]); return True
        self.assertEqual(recovery_assist.assist(None,None,assess,lambda:False,lambda:calls.append('UAC'),accept),0)
        self.assertEqual(calls,['recoverable','UAC','requested'])
        self.assertIn('Restaurar',recovery_assist.message('recoverable','pt'))
        self.assertIn('Restore',recovery_assist.message('recoverable','en'))

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--fixture':
        folder=Path(sys.argv[2]).resolve()
        # Never accept an existing installation or arbitrary nonempty directory.
        if not folder.name.startswith('reborn-fixture-') or not folder.is_dir() or any(folder.iterdir()):
            raise SystemExit('Fixture requires a new empty test directory')
        interrupted_fixture(folder)
    unittest.main()
