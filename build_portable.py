"""Windows-only private build. Independent bundles prevent conflicting bootloader modes."""
import hashlib
import importlib.metadata as metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parent
SCRIPTS=('RUN-REBORN.bat','CONFIGURAR.bat','DESATIVAR.bat','RECUPERAR-033.bat','DIAGNOSTICO.bat','ABRIR-LOGS.bat','VERIFICAR-PACOTE.bat','LEIA-ME-035.txt','LICENSE-REVIEW.txt','INSTALAR.bat','DESINSTALAR.bat','TESTE-INDEPENDENTE.txt')
TESTS=('selftest.py','auto_test.py','audit_test.py','steam_integration_test.py','release_test.py','portable_test.py','safety_test.py','recovery_crash_test.py','runtime_roles_test.py','release_flow_test.py')
COMPONENTS=(('Reborn','gui_entry.py','--windowed','.'),('RebornCLI','cli_entry.py','--console','Tools'),('RebornAdmin','admin_entry.py','--windowed','Admin'))


def run(args):
    subprocess.run(args,cwd=ROOT,check=True)


def collect_licenses(folder):
    """Collect distribution-provided license files, not a legal completeness assertion."""
    target=folder/'licenses'; target.mkdir()
    rows=[]
    for d in sorted(metadata.distributions(),key=lambda d:(d.metadata.get('Name') or '').lower()):
        name=d.metadata.get('Name') or 'unknown'; version=d.version
        safe=''.join(c if c.isascii() and (c.isalnum() or c in '-_.') else '_' for c in name+'-'+version)
        if safe in ('.','..'): continue
        count=0
        for item in d.files or ():
            parts=Path(str(item)).parts
            if not any(x.endswith('.dist-info') for x in parts): continue
            if not any('license' in x.lower() or x.lower().startswith(('notice','copying','copyright')) for x in parts): continue
            if any(x in ('..','.') for x in parts): continue
            source=Path(d.locate_file(item)); dest=target/safe/Path(*parts).name
            if source.is_file():
                dest.parent.mkdir(exist_ok=True)
                if dest.exists(): dest=dest.with_name(str(count)+'-'+dest.name)
                shutil.copyfile(source,dest); count+=1
        rows.append(f'{name} {version}: {count} license/notice files; metadata={d.metadata.get("License-Expression") or (d.metadata.get("License") or "not declared").splitlines()[0][:160]}')
    (target/'INVENTORY.txt').write_text('Build-environment inventory, may include build-only packages. Not a license clearance.\n'+'\n'.join(rows)+'\n',encoding='utf-8')


def main():
    if os.name!='nt': raise SystemExit('Compile on Windows, not Linux')
    if sys.version_info[:2]!=(3,13): raise SystemExit('Use Python 3.13 for this build')
    import ctypes
    if ctypes.windll.shell32.IsUserAnAdmin(): raise SystemExit('Compile as normal user, not administrator')
    dist=ROOT/'dist035'; work=ROOT/'build035'
    if dist.exists() or work.exists(): raise SystemExit('Move previous dist035/build035 aside before rebuilding')
    for name in TESTS: run([sys.executable,name])
    work.mkdir()
    # Build separately: each component has its own pinned bootloader and dependencies.
    for name,entry,mode,_ in COMPONENTS:
        run([sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--noupx',mode,'--name',name,'--distpath',str(dist),'--workpath',str(work/name),'--specpath',str(work),str(ROOT/entry)])
    folder=dist/'Reborn'
    for name,_,_,subdir in COMPONENTS:
        if subdir!='.': shutil.move(str(dist/name),str(folder/subdir))
        exe=folder/subdir/(name+'.exe')
        run([str(exe),'--check'])
    for name in SCRIPTS: shutil.copyfile(ROOT/name,folder/name)
    with (folder/'BUILD-DEPENDENCIES.txt').open('w',encoding='utf-8') as f:
        subprocess.run([sys.executable,'-m','pip','freeze'],stdout=f,check=True)
    collect_licenses(folder)
    payload=sorted(p for p in folder.rglob('*') if p.is_file())
    manifest=folder/'SHA256SUMS.txt'
    manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(folder).as_posix()+'\n' for p in payload),encoding='utf-8')
    run([str(folder/'Tools'/'RebornCLI.exe'),'--verify-package'])
    archive=dist/'Reborn-v0.35-RC1-Windows-private.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in [*payload,manifest]: z.write(p,'Reborn/'+p.relative_to(folder).as_posix())
    print('PRIVATE BUILD:',archive)
    print('SHA256:',hashlib.sha256(archive.read_bytes()).hexdigest())

if __name__=='__main__': main()
