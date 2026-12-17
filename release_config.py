"""Explicit installation consent; not an authentication or security boundary."""
import json
import os
from pathlib import Path
import tempfile
import probe

VERSION = '0.35-rc1'
NAME = 'reborn-consent.json'

def consent_record(game):
    return {'version':VERSION,'game':str(Path(game).resolve()),'original_sha256':probe.EXPECTED,'local_only':True,'disposable_item':True,'save_backup_acknowledged':True,'temporary_changes_acknowledged':True}

def has_consent(root, game):
    try:
        from recovery_guard import ordinary_path
        ordinary_path(root/NAME)
        if (root/NAME).stat().st_size > 4096: return False
        return json.loads((root/NAME).read_text(encoding='utf-8')) == consent_record(game)
    except (OSError, ValueError, RuntimeError):
        return False

def require_clean(game, hosts):
    if not game.is_file() or probe.digest_file(game)!=probe.EXPECTED:
        raise RuntimeError('Original executable not verified; recover first')
    if probe.backup_path(game).exists() or probe.journal_path(game).exists() or probe.MARKER in hosts.read_bytes():
        raise RuntimeError('Previous Reborn session needs recovery')

def enable(root, game, hosts, ask=input):
    require_clean(game,hosts)
    print('Reborn v0.35 RC1 (runtime v0.33): modifies three certificate slots and hosts temporarily. No remote delivery. The game can consume the item. Use a consenting friend and disposable item; back up your save. UAC remains required each session.')
    print('PT-BR: altera certificados do EXE e hosts temporariamente; sem entrega remota. Use item descartavel, amigo que consentiu e backup do save. UAC a cada sessao.')
    if ask('Para autorizar / To authorize, type SIM or YES: ').strip().upper() not in ('SIM','YES'):
        return False
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=root,delete=False) as f:
        tmp=Path(f.name)
        try:
            json.dump(consent_record(game),f); f.flush(); os.fsync(f.fileno())
        except BaseException:
            f.close(); tmp.unlink(missing_ok=True); raise
    try: os.replace(tmp,root/NAME)
    finally: tmp.unlink(missing_ok=True)
    return True

def disable(root,game,hosts):
    require_clean(game,hosts)
    (root/NAME).unlink(missing_ok=True)


def status(root,game,hosts):
    """Read-only diagnostic; no user identifiers or game paths in the result."""
    def state(path):
        if not path.is_file(): return 'missing'
        return 'original' if probe.digest_file(path)==probe.EXPECTED else 'different'
    try:
        result={'version':VERSION,'executable':state(game),'backup':state(probe.backup_path(game)),
                'journal_present':probe.journal_path(game).exists(),'hosts_marker':probe.MARKER in hosts.read_bytes(),
                'consent':has_consent(root,game)}
        result['clean']=result['executable']=='original' and result['backup']=='missing' and not result['journal_present'] and not result['hosts_marker']
        return result
    except OSError as exc:
        return {'version':VERSION,'clean':False,'error':type(exc).__name__}
