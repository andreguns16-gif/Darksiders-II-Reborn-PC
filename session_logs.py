"""Per-session diagnostic files. No automated deletion or raw protocol data."""
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import re
import sys
import recovery_guard

KINDS = ('steam-reborn-test', 'send-validation-test', 'recovery-test', 'startup-error')


def directory(root):
    path = Path(root) / 'logs'
    # Inspect the directory itself as an ancestor of a nonexistent filename.
    recovery_guard.ordinary_path(path / '.path-check')
    path.mkdir(exist_ok=True)
    recovery_guard.ordinary_path(path / '.path-check')
    if not path.is_dir():
        raise RuntimeError('Invalid log directory')
    return path


class Writer:
    def __init__(self, stream):
        self.stream = stream
        self.failed = False

    def __call__(self, message):
        line = f'[{datetime.now():%H:%M:%S}] {message}'
        try:
            self.stream.write(line+'\n'); self.stream.flush()
        except OSError:
            # Logging failure must never stop the restoration finally block.
            self.failed = True
        if sys.stdout is not None:
            try: print(line, flush=True)
            except (OSError, ValueError): pass


@contextmanager
def open_log(root, kind, token):
    if kind not in KINDS or not re.fullmatch(r'[0-9a-f]{32}', token):
        raise ValueError('Invalid log name')
    path = directory(root) / f'{kind}-{datetime.now():%Y%m%d-%H%M%S}-{token}.txt'
    recovery_guard.ordinary_path(path)
    with path.open('x', encoding='utf-8') as stream:
        yield Writer(stream)
