"""Steam entry experiment: elevate only the existing local server, not the game."""
import ctypes
from contextlib import contextmanager, closing
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import probe
from steam_entry_test import checked_command
import release_config
import runtime_support
import tempfile

ROOT = Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent

def invocation(args):
    return [sys.executable, *([] if getattr(sys,'frozen',False) else [str(Path(__file__).resolve())]), *args]


def write_state(path, state):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(state), encoding='utf-8')
    os.replace(temporary, path)


def read_state(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


def ready_command(command, cwd, session, now=None):
    ready = read_state(session / 'ready.json')
    if ready is None:
        return False
    if (session / 'done.json').exists():
        raise RuntimeError('Server already stopped')
    age = (time.monotonic() if now is None else now) - ready['time']
    if not 0 <= age <= 20:
        raise RuntimeError('Server readiness expired')
    game = Path(command[0])
    digest = ready['digest']
    if not re.fullmatch(r'[0-9a-f]{64}', digest) or digest == probe.EXPECTED:
        raise RuntimeError('Unexpected temporary digest')
    journal = read_state(probe.journal_path(game))
    if (game.parent != cwd or not journal or journal.get('patched_sha256') != digest
            or probe.digest_file(game) != digest
            or probe.digest_file(probe.backup_path(game)) != probe.EXPECTED):
        raise RuntimeError('Temporary executable or backup not verified')
    return True


@contextmanager
def mutex(name):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateMutexW(None, False, name)
    error = ctypes.get_last_error()
    if not handle:
        raise RuntimeError('Cannot create session guard')
    try:
        if error == 183:
            raise RuntimeError('Another Reborn session is open')
        yield
    finally:
        kernel.CloseHandle(handle)


def elevate(session):
    shell = ctypes.windll.shell32.ShellExecuteW
    shell.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                      ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int]
    shell.restype = ctypes.c_void_p
    params = subprocess.list2cmdline(invocation(['--worker', session.name])[1:])
    result = shell(None, 'runas', sys.executable, params, str(ROOT), 1)
    if not result or result <= 32:
        raise RuntimeError('UAC denied or server could not start')


def worker(name):
    if not re.fullmatch(r'[0-9a-f]{32}', name):
        raise ValueError('Invalid session')
    session = ROOT / 'steam-sessions' / name
    if not session.is_dir() or session.is_symlink() or (session / 'ready.json').exists() or (session / 'done.json').exists():
        raise ValueError('Invalid session directory')
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError('Server must run elevated')
    game = (ROOT.parent / 'Darksiders2.exe').resolve(strict=True)
    hosts = runtime_support.hosts_path()
    def announce(original, digest):
        if original != game:
            raise RuntimeError('Unexpected executable')
        write_state(session / 'ready.json', {'digest': digest, 'time': time.monotonic()})
    try:
        with mutex(r'Local\DS2-Reborn-Portable'):
            if not release_config.has_consent(ROOT,game):
                raise RuntimeError('Configure consent before starting the server')
            sys.argv = [sys.argv[0], '--auto-local', '--exe', str(game)]
            probe.main(on_ready=announce, confirm_auto=lambda:release_config.has_consent(ROOT,game))
    finally:
        clean = False
        try:
            clean = (probe.digest_file(game) == probe.EXPECTED
                     and not probe.backup_path(game).exists()
                     and not probe.journal_path(game).exists()
                     and probe.MARKER not in hosts.read_bytes())
        except OSError:
            pass
        write_state(session / 'done.json', {'clean': clean})
    return 0 if clean and (session / 'ready.json').exists() else 1


def wrapper(args):
    with mutex(r'Local\DS2-Reborn-SteamEntry'):
        with (ROOT / 'steam-reborn-test.txt').open('w', encoding='utf-8') as out:
            def log(message):
                line = f'[{datetime.datetime.now():%H:%M:%S}] {message}'
                print(line, flush=True)
                out.write(line + '\n'); out.flush()
            try:
                log('STEAM_REBORN v0.30 experimental')
                command, cwd = checked_command(args, ROOT)
                log('ORIGINAL_SHA256_OK; STEAM_COMMAND_OK')
                if not release_config.has_consent(ROOT,Path(command[0])):
                    raise RuntimeError('Run CONFIGURAR.bat once before Steam launch')
                if probe.game_running():
                    raise RuntimeError('Close game before starting')
                release_config.require_clean(Path(command[0]),runtime_support.hosts_path())
                session = ROOT / 'steam-sessions' / uuid.uuid4().hex
                session.mkdir(parents=True, exist_ok=False)
                elevate(session)
                log('SERVER_UAC_REQUESTED; installation consent recorded')
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    if (session / 'done.json').exists():
                        raise RuntimeError('Server stopped before game launch; check server log')
                    if ready_command(command, cwd, session):
                        break
                    time.sleep(.2)
                else:
                    raise RuntimeError('Server readiness timeout; close server or let it restore')
                log('SERVER_READY; TEMPORARY_EXE_AND_BACKUP_VERIFIED')
                child = runtime_support.launch_game(command,cwd)
                log('GAME_PROCESS_STARTED')
                code = child.wait()
                log('GAME_EXIT code=' + str(code))
                deadline = time.monotonic() + 150
                while time.monotonic() < deadline:
                    done = read_state(session / 'done.json')
                    if done is not None:
                        if not done.get('clean') or probe.digest_file(Path(command[0])) != probe.EXPECTED:
                            raise RuntimeError('Restoration not verified; run recovery after server closes')
                        log('RESTORE_VERIFIED original SHA-256; hosts marker absent')
                        return 0 if code == 0 else 1
                    time.sleep(.5)
                raise RuntimeError('Restore status timeout; inspect server log')
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                log('TEST_FAILED ' + type(exc).__name__ + ': ' + str(exc))
                return 1


def main():
    if os.name != 'nt': raise SystemExit('Windows only')
    probe.ROOT = ROOT
    if sys.argv[1:] == ['--check']:
        import ssl, sqlite3, cryptography
        with tempfile.TemporaryDirectory(prefix='reborn-check-') as folder:
            probe.make_context(folder,dual=True)
        with closing(sqlite3.connect(':memory:')) as db, db:
            assert db.execute('SELECT 1').fetchone()==(1,)
        print('Runtime OK', ssl.OPENSSL_VERSION, sqlite3.sqlite_version, cryptography.__version__)
        return 0
    if sys.argv[1:] == ['--status']:
        game=ROOT.parent/'Darksiders2.exe'
        print(json.dumps(release_config.status(ROOT,game,runtime_support.hosts_path()),indent=2))
        return 0
    if sys.argv[1:] in (['--configure'],['--disable'],['--recover']):
        game=(ROOT.parent/'Darksiders2.exe').resolve()
        hosts=runtime_support.hosts_path()
        with mutex(r'Local\DS2-Reborn-SteamEntry'), mutex(r'Local\DS2-Reborn-Portable'):
            if probe.game_running(): raise RuntimeError('Close Darksiders II first')
            if sys.argv[1]=='--recover':
                if not ctypes.windll.shell32.IsUserAnAdmin(): raise RuntimeError('Run recovery as administrator')
                sys.argv=[sys.argv[0],'--restore','--exe',str(game)]
                probe.main()
                release_config.require_clean(game,hosts)
                print('Recovery verified'); return 0
            if sys.argv[1]=='--disable':
                release_config.disable(ROOT,game,hosts)
                print('Consent removed. Restore Steam launch options, then move Reborn out of game folder. Keep saves and local data.'); return 0
            if not release_config.enable(ROOT,game,hosts): return 1
            print('Steam launch options:')
            print(subprocess.list2cmdline(invocation([]))+' %command%')
            return 0
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        return worker(sys.argv[2])
    return wrapper(sys.argv[1:])


if __name__ == '__main__':
    raise SystemExit(main())
