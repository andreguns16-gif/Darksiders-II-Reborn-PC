"""One-shot Steam launch-options test; no server, patches or account data."""
import datetime
import hashlib
from pathlib import Path
import subprocess
import sys

EXPECTED = '39fed14186c343fdf7f7d87b6fa779247a715347084d9e14a2708a0d7bf951b9'
ROOT = Path(__file__).resolve().parent


def checked_command(args, root=ROOT, expected=EXPECTED):
    if not args:
        raise ValueError('No Steam command supplied')
    game = (root.parent / 'Darksiders2.exe').resolve(strict=True)
    supplied = Path(args[0]).resolve(strict=True)
    if supplied != game or game.name.lower() != 'darksiders2.exe':
        raise ValueError('Unexpected executable')
    if hashlib.sha256(game.read_bytes()).hexdigest() != expected:
        raise ValueError('Original executable hash mismatch')
    return [str(game), *args[1:]], game.parent


def main():
    log_path = ROOT / 'steam-entry-test.txt'
    with log_path.open('w', encoding='utf-8') as out:
        def log(message):
            line = f'[{datetime.datetime.now():%H:%M:%S}] {message}'
            print(line, flush=True)
            out.write(line + '\n'); out.flush()
        log('STEAM_ENTRY_TEST read-only game files; no server')
        try:
            command, cwd = checked_command(sys.argv[1:])
            log('ORIGINAL_SHA256_OK')
            log('STEAM_COMMAND_OK argument_count=' + str(len(command)-1))
            child = subprocess.Popen(command, cwd=cwd, shell=False)
            log('GAME_PROCESS_STARTED')
            code = child.wait()
            log('GAME_EXIT code=' + str(code))
            return 0 if code == 0 else 1
        except Exception as exc:
            log('TEST_FAILED ' + type(exc).__name__)
            if isinstance(exc, ValueError): log(str(exc))
            return 1


if __name__ == '__main__':
    raise SystemExit(main())
