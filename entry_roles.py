"""Separate public command surfaces; not a Windows security boundary."""
import re
from pathlib import Path


def allowed(role, args):
    if args == ['--check']:
        return role in ('steam','cli','admin')
    if role == 'cli':
        return args in (['--status'], ['--configure'], ['--disable'], ['--assist-recovery'], ['--logs'], ['--verify-package'], ['--install'], ['--uninstall'])
    if role == 'admin':
        return args == ['--recover'] or (len(args)==2 and args[0]=='--worker' and re.fullmatch(r'[0-9a-f]{32}',args[1]) is not None)
    if role == 'steam':
        return bool(args) and not args[0].startswith('-') and Path(args[0]).name.lower() == 'darksiders2.exe'
    return False


def frozen_root(executable):
    path = Path(executable).resolve()
    if path.name.lower() in ('reborncli.exe','rebornadmin.exe'):
        expected = {'reborncli.exe':'Tools','rebornadmin.exe':'Admin'}[path.name.lower()]
        if path.parent.name.casefold() != expected.casefold():
            raise RuntimeError('Invalid portable component layout')
        return path.parent.parent
    return path.parent
