"""One-shot private RC setup/removal; never edits Steam options or deletes user data."""
from pathlib import Path
import subprocess
import package_verify
import recovery_guard
import release_config


def install(root, game, hosts, command, *, ask=input, emit=print):
    root = Path(root)
    if root.name.casefold() != 'reborn' or Path(game).parent != root.parent:
        raise RuntimeError('Extract the entire Reborn folder beside Darksiders2.exe')
    recovery_guard.require_clean(game, hosts)
    report = package_verify.verify(root)
    if not report['verified']:
        raise RuntimeError('Package integrity check failed; extract a fresh trusted ZIP')
    emit('Pacote verificado / Package verified: ' + str(report['files']) + ' files')
    emit('Guarde as opcoes atuais de inicializacao da Steam / Save existing Steam launch options.')
    if not release_config.enable(root, game, hosts, ask=ask):
        emit('Instalacao cancelada / Installation cancelled.'); return 1
    emit('Steam > Darksiders II > Properties > General > Launch Options:')
    emit(subprocess.list2cmdline(command) + ' %command%')
    emit('Jogue pela Steam / Play through Steam. Accept UAC; use a disposable item.')
    return 0


def uninstall(root, game, hosts, *, emit=print):
    recovery_guard.require_clean(game, hosts)
    release_config.disable(root, game, hosts)
    recovery_guard.require_clean(game, hosts)
    emit('Arquivos originais verificados / Original files verified.')
    emit('1. Restaure as opcoes anteriores da Steam / Restore previous Steam launch options.')
    emit('2. Feche esta janela e mova Reborn para fora do jogo / Close this window and move Reborn out of the game folder.')
    emit('Saves, logs e dados locais preservados / Saves, logs and local data preserved.')
    return 0
