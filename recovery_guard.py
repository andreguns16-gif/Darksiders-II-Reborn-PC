"""Read-only preflight for recovery of our own temporary files."""
import json
import stat
from pathlib import Path
import probe


def ordinary_path(path):
    """Reject links/reparse points and multiply linked regular files at inspection time."""
    path = Path(path).absolute()
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise RuntimeError('Link or reparse point detected; manual review required')
        if part == path and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise RuntimeError('Unexpected file type or hard link; manual review required')


def scope_matches(original, current, slots):
    if len(original) != len(current):
        return False
    pos = 0
    for offset, size, _ in sorted(slots):
        if offset < pos or size <= 0 or offset + size > len(original):
            return False
        if original[pos:offset] != current[pos:offset]:
            return False
        pos = offset + size
    return original[pos:] == current[pos:]


def assess(game, hosts):
    """Return clean, recoverable or blocked. No file is modified."""
    game, hosts = Path(game), Path(hosts)
    backup, journal = probe.backup_path(game), probe.journal_path(game)
    def result(state, reason):
        return {'state': state, 'reason': reason}
    try:
        for path in (game, backup, journal, hosts):
            ordinary_path(path)
        host_data = hosts.read_bytes()
        markers = host_data.count(probe.MARKER)
        exact = host_data.count(probe.BLOCK) + host_data.count(probe.LEGACY_BLOCK)
        if b'\x00' in host_data or markers != exact or markers > 1:
            return result('blocked', 'hosts_modified_or_duplicate')
        current = probe.digest_file(game) if game.is_file() else None
        if not backup.exists():
            if journal.exists() or current != probe.EXPECTED:
                return result('blocked', 'original_or_backup_not_verified')
            return result('recoverable' if markers else 'clean', 'hosts_only' if markers else 'original_verified')
        if probe.digest_file(backup) != probe.EXPECTED:
            return result('blocked', 'backup_hash_mismatch')
        if current == probe.EXPECTED or current is None:
            return result('recoverable', 'verified_backup')
        if not journal.is_file() or journal.stat().st_size > 4096:
            return result('blocked', 'journal_missing_or_invalid')
        record = json.loads(journal.read_text(encoding='utf-8'))
        if not isinstance(record, dict) or record.get('patched_sha256') != current:
            return result('blocked', 'journal_digest_mismatch')
        if not scope_matches(backup.read_bytes(), game.read_bytes(), probe.SLOTS + probe.PC_SLOTS):
            return result('blocked', 'changes_outside_certificate_slots')
        return result('recoverable', 'verified_temporary_patch')
    except (OSError, ValueError, RuntimeError, TypeError):
        return result('blocked', 'file_or_metadata_not_verified')


def require_clean(game, hosts):
    status = assess(game, hosts)
    if status['state'] == 'recoverable':
        raise RuntimeError('Sessao interrompida. Feche o jogo e execute RECUPERAR-033.bat normalmente (confirme o UAC se solicitado).')
    if status['state'] != 'clean':
        raise RuntimeError('Integridade nao confirmada. Preserve o backup e execute DIAGNOSTICO.bat. Motivo: ' + status['reason'])


def require_recoverable(game, hosts):
    status = assess(game, hosts)
    if status['state'] == 'blocked':
        raise RuntimeError('Recuperacao bloqueada. Nenhum arquivo sera sobrescrito. Motivo: ' + status['reason'])
    return status
