import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import probe
import release_config
import release_flow
import entry_roles


class FlowTests(unittest.TestCase):
    def test_install_remove_and_block(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); root=base/'Reborn'; root.mkdir()
            game=base/'Darksiders2.exe'; game.write_bytes(b'original')
            hosts=base/'hosts'; hosts.write_bytes(b'localhost')
            rows=[]
            for name in ('Reborn.exe','Tools/RebornCLI.exe','Admin/RebornAdmin.exe'):
                file=root/name; file.parent.mkdir(exist_ok=True); file.write_bytes(b'fixture')
                rows.append(hashlib.sha256(b'fixture').hexdigest()+'  '+name)
            (root/'SHA256SUMS.txt').write_text('\n'.join(rows)+'\n')
            data=root/'data.sqlite3'; data.write_bytes(b'private')
            log=[]; command=[str(root/'Reborn.exe')]
            with patch.object(probe,'EXPECTED',hashlib.sha256(b'original').hexdigest()):
                self.assertEqual(release_flow.install(root,game,hosts,command,ask=lambda _:'NO',emit=log.append),1)
                self.assertFalse(release_config.has_consent(root,game))
                (root/'Reborn.exe').write_bytes(b'changed')
                with self.assertRaises(RuntimeError): release_flow.install(root,game,hosts,command,ask=lambda _:'YES',emit=log.append)
                self.assertFalse(release_config.has_consent(root,game))
                (root/'Reborn.exe').write_bytes(b'fixture')
                self.assertEqual(release_flow.install(root,game,hosts,command,ask=lambda _:'YES',emit=log.append),0)
                self.assertTrue(release_config.has_consent(root,game))
                self.assertTrue(any('%command%' in line for line in log))
                hosts.write_bytes(probe.BLOCK)
                with self.assertRaises(RuntimeError): release_flow.uninstall(root,game,hosts,emit=log.append)
                self.assertTrue(release_config.has_consent(root,game))
                hosts.write_bytes(b'localhost')
                self.assertEqual(release_flow.uninstall(root,game,hosts,emit=log.append),0)
                self.assertFalse(release_config.has_consent(root,game))
                self.assertEqual(data.read_bytes(),b'private')
                self.assertEqual(game.read_bytes(),b'original')
                self.assertEqual(hosts.read_bytes(),b'localhost')
    def test_roles(self):
        for arg in ('--install','--uninstall'):
            self.assertTrue(entry_roles.allowed('cli',[arg]))
            self.assertFalse(entry_roles.allowed('admin',[arg]))
            self.assertFalse(entry_roles.allowed('steam',[arg]))

if __name__=='__main__': unittest.main()
