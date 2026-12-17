"""Windows runtime boundaries for the portable alpha."""
import ctypes
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys


def system_dir():
    fn=ctypes.windll.kernel32.GetSystemDirectoryW
    fn.argtypes=[ctypes.c_wchar_p,ctypes.c_uint]
    fn.restype=ctypes.c_uint
    buf=ctypes.create_unicode_buffer(32768)
    n=fn(buf,len(buf))
    if not 0<n<len(buf): raise OSError('GetSystemDirectoryW failed')
    return Path(buf.value)


def hosts_path():
    return system_dir()/'drivers'/'etc'/'hosts'


def external_env(env, bundle):
    """Remove bundled directories from PATH; do not alter the parent environment."""
    result=dict(env)
    root=os.path.normcase(os.path.abspath(bundle))
    def bundled(part):
        candidate=os.path.normcase(os.path.abspath(part.strip('"')))
        try: return os.path.commonpath([root,candidate])==root
        except ValueError: return False
    for key in list(result):
        if key.upper()=='PATH':
            result[key]=os.pathsep.join(p for p in result[key].split(os.pathsep) if p and not bundled(p))
    return result


@contextmanager
def external_context():
    if os.name!='nt' or not getattr(sys,'frozen',False):
        yield None; return
    bundle=Path(sys._MEIPASS)
    fn=ctypes.windll.kernel32.SetDllDirectoryW
    fn.argtypes=[ctypes.c_wchar_p]; fn.restype=ctypes.c_int
    if not fn(None): raise OSError('Cannot reset bundled DLL search path')
    try: yield external_env(os.environ,bundle)
    finally:
        if not fn(str(bundle)): raise OSError('Cannot restore bundled DLL search path')


def launch_game(command,cwd):
    with external_context() as env:
        return subprocess.Popen(command,cwd=cwd,shell=False,env=env)


def run_system(name,args,**kwargs):
    if name not in ('tasklist.exe','ipconfig.exe'): raise ValueError('Unexpected system tool')
    executable=system_dir()/name
    if os.name=='nt': kwargs.setdefault('creationflags',subprocess.CREATE_NO_WINDOW)
    with external_context() as env:
        return subprocess.run([str(executable),*args],cwd=system_dir(),shell=False,env=env,**kwargs)
