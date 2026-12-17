import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
import entry_roles
import session_logs
import steam_entry
import probe
import hashlib
import package_verify

class RolesTests(unittest.TestCase):
    def test_allowlists(self):
        token='a'*32
        self.assertTrue(entry_roles.allowed('admin',['--worker',token]))
        self.assertTrue(entry_roles.allowed('admin',['--recover']))
        for args in (['--worker','../escape'],['--recover','other'],['--configure'],['Darksiders2.exe'],['--worker',token,'extra']):
            self.assertFalse(entry_roles.allowed('admin',args))
        self.assertFalse(entry_roles.allowed('steam',['--recover']))
        self.assertFalse(entry_roles.allowed('cli',['--worker',token]))
        self.assertTrue(entry_roles.allowed('steam',['Darksiders2.exe','-arg']))
        self.assertTrue(entry_roles.allowed('cli',['--logs']))
        with self.assertRaises(ValueError): steam_entry.admin_invocation(['--configure'])
    def test_layout(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()/'Reborn'
            self.assertEqual(entry_roles.frozen_root(root/'Reborn.exe'),root)
            self.assertEqual(entry_roles.frozen_root(root/'Tools'/'RebornCLI.exe'),root)
            self.assertEqual(entry_roles.frozen_root(root/'Admin'/'RebornAdmin.exe'),root)
            with self.assertRaises(RuntimeError): entry_roles.frozen_root(root/'RebornAdmin.exe')
    def test_log_files(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); token='a'*32
            with session_logs.open_log(root,'steam-reborn-test',token) as log:
                log('fixture'); self.assertFalse(log.failed)
            with session_logs.open_log(root,'send-validation-test',token) as log:
                log('fixture')
            paths=list((root/'logs').glob('*.txt'))
            self.assertEqual(len(paths),2)
            self.assertTrue(all(token in p.name and 'fixture' in p.read_text() for p in paths))
            with self.assertRaises(ValueError):
                with session_logs.open_log(root,'../../unsafe',token): pass
            with self.assertRaises(ValueError):
                with session_logs.open_log(root,'steam-reborn-test','../escape'): pass
    def test_package_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); paths=['Reborn.exe','Tools/RebornCLI.exe','Admin/RebornAdmin.exe']
            rows=[]
            for name in paths:
                p=root/name; p.parent.mkdir(exist_ok=True); p.write_bytes(b'fixture')
                rows.append(hashlib.sha256(b'fixture').hexdigest()+'  '+name)
            manifest=root/'SHA256SUMS.txt'; manifest.write_text('\n'.join(rows)+'\n')
            self.assertTrue(package_verify.verify(root)['verified'])
            (root/paths[0]).write_bytes(b'changed')
            self.assertFalse(package_verify.verify(root)['verified'])
            manifest.write_text('\n'.join(rows+[rows[0].split('  ')[0]+'  ../escape']))
            with self.assertRaises(RuntimeError): package_verify.verify(root)
    def test_disk_failure(self):
        class Broken:
            def write(self,_): raise OSError('disk full')
        log=session_logs.Writer(Broken()); log('fixture')
        self.assertTrue(log.failed)
    def test_entry_rejects_before_main(self):
        with tempfile.TemporaryDirectory() as td, patch.object(steam_entry,'ROOT',Path(td)), patch.object(steam_entry.sys,'argv',['Reborn','--recover']), patch.object(steam_entry,'main') as main, patch.object(steam_entry,'show_error'):
            self.assertEqual(steam_entry.run_entry('steam'),1)
            main.assert_not_called()

if __name__=='__main__': unittest.main()
