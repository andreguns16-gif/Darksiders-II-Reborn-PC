"""Portable smoke tests, including a real Tk window under Xvfb on Linux."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import tkinter as tk
import launcher

class LauncherTest(unittest.TestCase):
    def test_detection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'Steam'; lib=Path(td)/'Other Library'
            (root/'steamapps').mkdir(parents=True)
            (root/'steamapps/libraryfolders.vdf').write_text('"libraryfolders" { "1" { "path" "'+str(lib)+'" } }')
            target=lib/'steamapps/common/Darksiders 2/Darksiders2.exe'; target.parent.mkdir(parents=True)
            (lib/'steamapps/appmanifest_50650.acf').write_text('"AppState" { "appid" "50650" "installdir" "Darksiders 2" }')
            target.touch(); self.assertEqual(list(launcher.game_candidates([root])),[target])
            target.unlink(); launcher.probe.backup_path(target).touch(); self.assertEqual(list(launcher.game_candidates([root])),[target])
            (lib/'steamapps/appmanifest_50650.acf').write_text('"appid" "50650" "installdir" "../evil"')
            self.assertEqual(list(launcher.game_candidates([root])),[])
    def test_ids(self):
        a,b='1'*17,'2'*17
        self.assertTrue(launcher.valid_ids(a,b)); self.assertFalse(launcher.valid_ids(a,a)); self.assertFalse(launcher.valid_ids(a,'x'*17))
    def test_ui(self):
        try: root=tk.Tk()
        except tk.TclError: self.skipTest('Tk display unavailable')
        try:
            with patch.object(launcher,'discover',return_value=None): app=launcher.Launcher(root)
            root.update(); self.assertEqual(str(app.play.cget('state')),'disabled')
            self.assertEqual(str(app.start.cget('state')),'disabled')
            app.consent.set(True); app.refresh(); self.assertEqual(str(app.start.cget('state')),'normal')
            app.mode.set('send'); app.refresh(); self.assertEqual(str(app.start.cget('state')),'disabled')
            app.gift_consent.set(True); app.refresh(); self.assertEqual(str(app.start.cget('state')),'normal')
            app.worker=object(); app.events.put(('log','[00:00:00] READY | test')); app.poll(); self.assertEqual(str(app.play.cget('state')),'normal')
            app.events.put(('log','[00:00:01] TLS_OK version=TLSv1')); app.events.put(('log','[00:00:02] LOCAL_GIFT_COMMITTED new=True')); app.poll(); self.assertEqual((app.tls,app.gifts),(1,1))
            app.events.put(('log','[00:00:03] PROBE_COMPLETE sessions=1')); app.poll(); self.assertEqual(str(app.play.cget('state')),'disabled')
            app.request_stop(); self.assertEqual(str(app.play.cget('state')),'disabled')
            app.events.put(('done',(True,False))); app.poll(); self.assertIsNone(app.worker)
        finally: root.destroy()
if __name__=='__main__': unittest.main()
