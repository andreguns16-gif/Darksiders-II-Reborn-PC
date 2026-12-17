"""Read-only module inventory for the user's own unmodified Darksiders II process."""
import argparse
import csv
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from native_audit import audit, EXPECTED

MARKER = b'# DS2-REBORN-V010-LOCAL-PROBE'
DOMAINS = {'ds2.gds.thqconnect.com', 'thqc-darksiders2-pc.thqconnect.com',
           'thqcapp01iadcac.thqconnect.com'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_baseline(exe, hosts):
    if exe.name.lower() != 'darksiders2.exe' or digest(exe) != EXPECTED:
        raise RuntimeError('Original executable not verified')
    for suffix in ('.reborn-v010-original.bak', '.reborn-v010.json'):
        if exe.with_name(exe.name + suffix).exists():
            raise RuntimeError('Previous Reborn session needs recovery')
    raw = hosts.read_bytes()
    if MARKER in raw or b'\x00' in raw:
        raise RuntimeError('Hosts is not an ordinary clean baseline')
    for line in raw.decode('utf-8-sig', errors='replace').splitlines():
        fields = line.split('#', 1)[0].split()
        if any(f.lower().rstrip('.') in DOMAINS for f in fields[1:]):
            raise RuntimeError('Legacy service mapping already exists in hosts')
    return hashlib.sha256(raw).hexdigest()


def under(path, directory):
    try:
        path.relative_to(directory)
        return True
    except ValueError:
        return False


def summarize(modules, game_dir, windows_dir, imports):
    roots = {'game': game_dir, 'windows': windows_dir}
    groups = {k: set() for k in roots}
    other = set()
    matches = set()
    for p in modules:
        name = p.name.lower()
        if name in imports:
            matches.add(name)
        for kind, root in roots.items():
            if under(p, root):
                groups[kind].add(name)
                break
        else:
            other.add(p)
    return {'game_modules': sorted(groups['game']),
            'windows_modules': sorted(groups['windows']),
            'other_module_count': len(other),
            'static_imports_seen': sorted(matches),
            'static_imports_not_seen': sorted(imports - matches)}


class MODULEENTRY32W(C.Structure):
    _fields_ = [('dwSize', W.DWORD), ('th32ModuleID', W.DWORD),
                ('th32ProcessID', W.DWORD), ('GlblcntUsage', W.DWORD),
                ('ProccntUsage', W.DWORD), ('modBaseAddr', C.c_void_p),
                ('modBaseSize', W.DWORD), ('hModule', W.HMODULE),
                ('szModule', W.WCHAR * 256), ('szExePath', W.WCHAR * 260)]


def windows_inventory(exe):
    if os.name != 'nt' or C.sizeof(C.c_void_p) != 8:
        raise RuntimeError('Run on Windows with 64-bit Python')
    if C.windll.shell32.IsUserAnAdmin():
        raise RuntimeError('Run as a normal user, not administrator')
    k = C.WinDLL('kernel32', use_last_error=True)
    def bind(name, args, result):
        f = getattr(k, name); f.argtypes = args; f.restype = result; return f
    get_dir = bind('GetSystemDirectoryW', [W.LPWSTR, W.UINT], W.UINT)
    get_win = bind('GetWindowsDirectoryW', [W.LPWSTR, W.UINT], W.UINT)
    def directory(fn):
        buf = C.create_unicode_buffer(32768)
        if not 0 < fn(buf, len(buf)) < len(buf): raise C.WinError(C.get_last_error())
        return Path(buf.value).resolve()
    system, windows = directory(get_dir), directory(get_win)
    hosts = system / 'drivers' / 'etc' / 'hosts'
    baseline = clean_baseline(exe, hosts)
    static = audit(exe)
    result = subprocess.run([str(system/'tasklist.exe'), '/FI', 'IMAGENAME eq Darksiders2.exe', '/FO', 'CSV', '/NH'],
                            check=True, capture_output=True, text=True, errors='replace', cwd=system, timeout=15)
    pids = [int(row[1]) for row in csv.reader(result.stdout.splitlines())
            if len(row) >= 2 and row[0].lower() == 'darksiders2.exe' and row[1].isdigit()]
    if len(pids) != 1: raise RuntimeError('Open exactly one original game process through Steam')
    pid = pids[0]
    open_process = bind('OpenProcess', [W.DWORD,W.BOOL,W.DWORD], W.HANDLE)
    query = bind('QueryFullProcessImageNameW',[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)], W.BOOL)
    close = bind('CloseHandle',[W.HANDLE],W.BOOL)
    exit_code = bind('GetExitCodeProcess',[W.HANDLE,C.POINTER(W.DWORD)],W.BOOL)
    snapshot = bind('CreateToolhelp32Snapshot',[W.DWORD,W.DWORD],W.HANDLE)
    first = bind('Module32FirstW',[W.HANDLE,C.POINTER(MODULEENTRY32W)],W.BOOL)
    nxt = bind('Module32NextW',[W.HANDLE,C.POINTER(MODULEENTRY32W)],W.BOOL)
    process = open_process(0x1000,False,pid)  # PROCESS_QUERY_LIMITED_INFORMATION only
    if not process: raise C.WinError(C.get_last_error())
    try:
        buf = C.create_unicode_buffer(32768); size = W.DWORD(len(buf))
        if not query(process,0,buf,C.byref(size)): raise C.WinError(C.get_last_error())
        if not Path(buf.value).samefile(exe): raise RuntimeError('Running image path mismatch')
        invalid = C.c_void_p(-1).value
        for _ in range(5):
            snap = snapshot(0x08 | 0x10,pid)  # module metadata; no memory writes
            if snap != invalid: break
            if C.get_last_error() != 24: raise C.WinError(C.get_last_error())
            time.sleep(.1)
        else: raise RuntimeError('Module snapshot remained unstable')
        try:
            entry = MODULEENTRY32W(); entry.dwSize = C.sizeof(entry)
            if not first(snap,C.byref(entry)): raise C.WinError(C.get_last_error())
            modules = []
            while True:
                modules.append(Path(entry.szExePath).resolve())
                if not nxt(snap,C.byref(entry)):
                    if C.get_last_error() != 18: raise C.WinError(C.get_last_error())
                    break
        finally: close(snap)
        code = W.DWORD()
        if not exit_code(process,C.byref(code)) or code.value != 259:
            raise RuntimeError('Game exited during audit')
        if clean_baseline(exe,hosts) != baseline:
            raise RuntimeError('Hosts changed during audit')
    finally: close(process)
    return {'original_sha256':EXPECTED,'hosts_unchanged':True,'static':static,
            'loaded':summarize(modules,exe.parent,windows,{s.lower() for s in static['static_imports']}),
            'limits':'Snapshot only; no proof of plugin API or TLS extension. No paths, PIDs or module addresses in report.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('exe',type=Path)
    parser.add_argument('stage',choices=('menu','tome'))
    args = parser.parse_args()
    report = windows_inventory(args.exe.resolve(strict=True))
    report['stage'] = args.stage
    # Only create an audit report in this research directory, never overwrite one.
    output = Path(__file__).resolve().parent / ('native-034-' + args.stage + '-' + time.strftime('%Y%m%d-%H%M%S') + '.json')
    with output.open('x',encoding='utf-8') as stream: json.dump(report,stream,indent=2)
    print('Audit complete:',output.name)


if __name__ == '__main__':
    try: main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        # Avoid printing system exception text that may include private paths.
        print('Audit blocked:', str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__,file=sys.stderr)
        raise SystemExit(1)
