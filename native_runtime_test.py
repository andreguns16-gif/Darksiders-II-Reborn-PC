import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import native_runtime_audit as a


class NativeRuntimeTests(unittest.TestCase):
    def test_baseline_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); exe=root/'Darksiders2.exe'; hosts=root/'hosts'
            exe.write_bytes(b'original'); hosts.write_bytes(b'127.0.0.1 localhost\n')
            with patch.object(a,'EXPECTED',hashlib.sha256(b'original').hexdigest()):
                self.assertEqual(a.clean_baseline(exe,hosts),hashlib.sha256(hosts.read_bytes()).hexdigest())
                for content in (a.MARKER,b'127.0.0.1 ds2.gds.thqconnect.com. # test',b'\x00'):
                    hosts.write_bytes(content)
                    with self.assertRaises(RuntimeError): a.clean_baseline(exe,hosts)
                    self.assertEqual(hosts.read_bytes(),content)
                hosts.write_bytes(b'localhost')
                backup=exe.with_name(exe.name+'.reborn-v010-original.bak'); backup.write_bytes(b'original')
                with self.assertRaises(RuntimeError): a.clean_baseline(exe,hosts)
                backup.unlink(); exe.write_bytes(b'altered')
                with self.assertRaises(RuntimeError): a.clean_baseline(exe,hosts)
                self.assertEqual(exe.read_bytes(),b'altered')
    def test_report_redacts_other_paths(self):
        g=Path('/game'); w=Path('/windows'); o=Path('/private/user/overlay.dll')
        report=a.summarize([g/'Darksiders2.exe',g/'binkw32.dll',w/'syswow64'/'d3d9.dll',o,o],g,w,{'binkw32.dll','d3d9.dll','missing.dll'})
        self.assertEqual(report['game_modules'],['binkw32.dll','darksiders2.exe'])
        self.assertEqual(report['windows_modules'],['d3d9.dll'])
        self.assertEqual(report['other_module_count'],1)
        self.assertEqual(report['static_imports_not_seen'],['missing.dll'])
        self.assertNotIn('private',str(report)); self.assertNotIn('overlay.dll',str(report))


if __name__=='__main__': unittest.main()
