import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import probe, release_config, runtime_support

class PortableTests(unittest.TestCase):
    def test_external_path(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); bundle=base/'bundle'; other=base/'bundle2'
            original={'PATH':os.pathsep.join(map(str,[bundle,bundle/'sub',other])), 'SteamAppId':'50650'}
            clean=runtime_support.external_env(original,bundle)
            self.assertEqual(clean['PATH'],str(other))
            self.assertEqual(clean['SteamAppId'],'50650')
            self.assertNotEqual(original['PATH'],clean['PATH'])

    def test_interrupted_states(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); root=base/'Reborn'; root.mkdir(); game=base/'Darksiders2.exe'; hosts=base/'hosts'; hosts.write_bytes(b'localhost')
            data=b'original'; modified=b'modified'; expected=hashlib.sha256(data).hexdigest(); game.write_bytes(data)
            with patch.object(probe,'EXPECTED',expected):
                self.assertTrue(release_config.status(root,game,hosts)['clean'])
                # Interruption after backup creation but before journal.
                probe.backup_path(game).write_bytes(data)
                self.assertFalse(release_config.status(root,game,hosts)['clean'])
                probe.restore_exe(game,lambda _:None)
                self.assertTrue(release_config.status(root,game,hosts)['clean'])
                # Interruption after executable swap.
                probe.swap_exe(game,data,modified,lambda _:None)
                self.assertFalse(release_config.status(root,game,hosts)['clean'])
                probe.restore_exe(game,lambda _:None)
                self.assertTrue(release_config.status(root,game,hosts)['clean'])
                # Unexpected replacement must not be overwritten.
                probe.swap_exe(game,data,modified,lambda _:None); game.write_bytes(b'unknown')
                with self.assertRaises(RuntimeError): probe.restore_exe(game,lambda _:None)
                self.assertEqual(game.read_bytes(),b'unknown')
                self.assertEqual(probe.backup_path(game).read_bytes(),data)
                self.assertFalse(release_config.status(root,game,hosts)['clean'])

if __name__=='__main__': unittest.main()
