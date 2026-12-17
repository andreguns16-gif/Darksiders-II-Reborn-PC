import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import probe
import recovery_guard as guard
import steam_entry


class SafetyTests(unittest.TestCase):
    def test_recovery_states(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); game=root/'Darksiders2.exe'; hosts=root/'hosts'
            original=b'AAorigZZ'; modified=b'AAnew!ZZ'; unknown=b'XXnew!ZZ'
            game.write_bytes(original); hosts.write_bytes(b'localhost')
            backup=probe.backup_path(game); journal=probe.journal_path(game)
            def state(): return guard.assess(game,hosts)['state']
            with patch.object(probe,'EXPECTED',hashlib.sha256(original).hexdigest()), patch.object(probe,'SLOTS',((2,4,''),)), patch.object(probe,'PC_SLOTS',()):
                self.assertEqual(state(),'clean')
                hosts.write_bytes(b'localhost'+probe.BLOCK)
                self.assertEqual(state(),'recoverable')
                hosts.write_bytes(probe.BLOCK*2); self.assertEqual(state(),'blocked')
                hosts.write_bytes(b'localhost'); backup.write_bytes(original)
                self.assertEqual(state(),'recoverable')
                game.write_bytes(modified); self.assertEqual(state(),'blocked')
                journal.write_text(json.dumps({'patched_sha256':hashlib.sha256(modified).hexdigest()}))
                self.assertEqual(state(),'recoverable')
                game.write_bytes(unknown); journal.write_text(json.dumps({'patched_sha256':hashlib.sha256(unknown).hexdigest()}))
                self.assertEqual(guard.assess(game,hosts)['reason'],'changes_outside_certificate_slots')
                with self.assertRaises(RuntimeError): guard.require_recoverable(game,hosts)
                self.assertEqual(game.read_bytes(),unknown)
                self.assertEqual(backup.read_bytes(),original)
                game.unlink(); self.assertEqual(state(),'recoverable')
                backup.write_bytes(b'bad'); self.assertEqual(state(),'blocked')
    def test_session_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'ready.json'
            self.assertIsNone(steam_entry.read_state(path))
            steam_entry.write_state(path,{'time':1,'digest':'x'})
            self.assertEqual(steam_entry.read_state(path)['time'],1)
            path.write_text('[]')
            with self.assertRaises(RuntimeError): steam_entry.read_state(path)
            path.write_text(' '*4097)
            with self.assertRaises(RuntimeError): steam_entry.read_state(path)
    def test_hardlink(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'file'; path.write_bytes(b'x'); link=path.with_name('link')
            try: link.hardlink_to(path)
            except OSError: self.skipTest('hardlinks unavailable')
            with self.assertRaises(RuntimeError): guard.ordinary_path(path)

if __name__=='__main__': unittest.main()
