"""Windows-only private build; never packages game files or local data."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parent
SCRIPTS=('RUN-REBORN.bat','CONFIGURAR.bat','DESATIVAR.bat','RECUPERAR-032.bat','DIAGNOSTICO.bat','LEIA-ME-032.txt')
TESTS=('selftest.py','auto_test.py','audit_test.py','steam_integration_test.py','release_test.py','portable_test.py','safety_test.py','recovery_crash_test.py')

def run(args):
    subprocess.run(args,cwd=ROOT,check=True)

def main():
    if os.name!='nt': raise SystemExit('Compile on Windows, not Linux')
    if sys.version_info[:2]!=(3,13): raise SystemExit('Use Python 3.13 for this build')
    import ctypes
    if ctypes.windll.shell32.IsUserAnAdmin(): raise SystemExit('Compile as normal user, not administrator')
    dist=ROOT/'dist032'; work=ROOT/'build032'
    if dist.exists() or work.exists(): raise SystemExit('Move previous dist032/build032 aside before rebuilding')
    for name in TESTS: run([sys.executable,name])
    run([sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--noupx','--name','Reborn','--distpath',str(dist),'--workpath',str(work),str(ROOT/'steam_entry.py')])
    folder=dist/'Reborn'; exe=folder/'Reborn.exe'
    run([str(exe),'--check'])
    for name in SCRIPTS: shutil.copyfile(ROOT/name,folder/name)
    with (folder/'BUILD-DEPENDENCIES.txt').open('w',encoding='utf-8') as f:
        subprocess.run([sys.executable,'-m','pip','freeze'],stdout=f,check=True)
    payload=sorted(p for p in folder.rglob('*') if p.is_file())
    manifest=folder/'SHA256SUMS.txt'
    manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(folder).as_posix()+'\n' for p in payload),encoding='utf-8')
    archive=dist/'Reborn-v0.32-Windows-private-alpha.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in [*payload,manifest]: z.write(p,'Reborn/'+p.relative_to(folder).as_posix())
    print('PRIVATE BUILD:',archive)
    print('SHA256:',hashlib.sha256(archive.read_bytes()).hexdigest())

if __name__=='__main__': main()
