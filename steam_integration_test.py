import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import probe
from steam_entry import ready_command, write_state
from steam_entry_test import checked_command

class SteamIntegrationTests(unittest.TestCase):
    def test_readiness(self):
        with tempfile.TemporaryDirectory() as td:
            cwd = Path(td); root = cwd/'Reborn'; root.mkdir(); game = cwd/'Darksiders2.exe'
            original = b'original'; patched = b'patched'; game.write_bytes(original)
            expected = hashlib.sha256(original).hexdigest(); digest = hashlib.sha256(patched).hexdigest()
            command, where = checked_command([str(game), 'a b'], root, expected)
            session = root/'session'; session.mkdir()
            with patch.object(probe, 'EXPECTED', expected):
                self.assertFalse(ready_command(command,where,session,10))
                write_state(session/'ready.json', {'digest':digest,'time':10})
                probe.backup_path(game).write_bytes(original)
                write_state(probe.journal_path(game), {'patched_sha256':digest})
                with self.assertRaises(RuntimeError): ready_command(command,where,session,11)
                game.write_bytes(patched)
                self.assertTrue(ready_command(command,where,session,11))
                with self.assertRaises(RuntimeError): ready_command(command,where,session,31)
                write_state(session/'done.json', {'clean':True})
                with self.assertRaises(RuntimeError): ready_command(command,where,session,12)
            self.assertEqual(command[1:],['a b'])

if __name__=='__main__': unittest.main()
