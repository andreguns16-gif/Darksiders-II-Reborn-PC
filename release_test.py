import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import probe, release_config, steam_entry

class ReleaseTests(unittest.TestCase):
    def test_consent_and_recovery_gate(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); root=base/'Reborn'; root.mkdir(); game=base/'Darksiders2.exe'; game.write_bytes(b'original'); hosts=base/'hosts'; hosts.write_bytes(b'localhost')
            expected=hashlib.sha256(b'original').hexdigest()
            with patch.object(probe,'EXPECTED',expected):
                self.assertFalse(release_config.has_consent(root,game))
                self.assertFalse(release_config.enable(root,game,hosts,lambda _: 'NAO'))
                self.assertTrue(release_config.enable(root,game,hosts,lambda _: 'SIM'))
                self.assertTrue(release_config.has_consent(root,game))
                hosts.write_bytes(probe.MARKER)
                with self.assertRaises(RuntimeError): release_config.disable(root,game,hosts)
                hosts.write_bytes(b'localhost'); game.write_bytes(b'other')
                with self.assertRaises(RuntimeError): release_config.disable(root,game,hosts)
                game.write_bytes(b'original'); release_config.disable(root,game,hosts)
                self.assertFalse(release_config.has_consent(root,game))
    def test_invocation(self):
        with patch.object(steam_entry.sys,'frozen',True,create=True):
            self.assertEqual(steam_entry.invocation(['--worker','x']),[steam_entry.sys.executable,'--worker','x'])
        self.assertEqual(steam_entry.invocation(['--worker','x'])[-3:], [str(Path(steam_entry.__file__).resolve()),'--worker','x'])

if __name__=='__main__': unittest.main()
