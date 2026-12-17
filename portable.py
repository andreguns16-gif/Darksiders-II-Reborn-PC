"""Portable entry for the validated v0.26 engine; no native injection."""
import ctypes
from pathlib import Path
import os
import sys
import probe
import native_audit

def base_dir():
    return Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent

def main():
    root=base_dir(); game=root.parent/'Darksiders2.exe'
    args=sys.argv[1:]
    if args==['--audit']:
        native_audit.main([str(game)]); return
    if args==['--check']:
        import cryptography, ssl, sqlite3
        print('Portable runtime OK:',cryptography.__version__,ssl.OPENSSL_VERSION,sqlite3.sqlite_version)
        return
    if args not in ([],['--recover']): raise SystemExit('Use --audit, --check or --recover')
    if os.name!='nt': raise SystemExit('Windows only')
    if not ctypes.windll.shell32.IsUserAnAdmin(): raise SystemExit('Run as administrator')
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
    kernel.CreateMutexW.restype=ctypes.c_void_p
    kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.CreateMutexW(None,False,r'Local\DS2-Reborn-Portable')
    error=ctypes.get_last_error()
    if not handle: raise SystemExit('Cannot acquire session guard')
    try:
        if error==183: raise SystemExit('Reborn already open')
        if not (game.is_file() or probe.backup_path(game).is_file()): raise SystemExit('Place Reborn folder beside original Darksiders2.exe')
        probe.ROOT=root
        sys.argv=[sys.argv[0],'--exe',str(game)]+(['--restore'] if args else ['--auto-local','--start-game'])
        probe.main()
    finally: kernel.CloseHandle(handle)

if __name__=='__main__': main()
