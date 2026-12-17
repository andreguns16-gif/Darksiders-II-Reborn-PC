"""Explicit recovery assistance; never starts the game or changes files itself."""
import ctypes
import os

MESSAGES = {
    'pt': {
        'clean': 'Os arquivos originais estao integros. Nenhuma recuperacao necessaria.',
        'blocked': 'Recuperacao bloqueada. Preserve o backup e consulte DIAGNOSTICO.bat.',
        'recoverable': 'Uma sessao anterior foi interrompida. Restaurar os arquivos originais agora? O Windows pode solicitar UAC. O jogo nao sera aberto.',
        'requested': 'Recuperacao solicitada. Aguarde a janela de resultado e execute DIAGNOSTICO.bat antes de jogar.',
        'verified': 'Recuperacao concluida e integridade verificada. Abra o jogo novamente pela Steam.',
        'running': 'Feche o Darksiders II e todas as outras sessoes do Reborn primeiro.',
        'error': 'Nao foi possivel concluir a operacao. Consulte os logs e DIAGNOSTICO.bat.'},
    'en': {
        'clean': 'Original files are intact. No recovery needed.',
        'blocked': 'Recovery blocked. Keep the backup and consult DIAGNOSTICO.bat.',
        'recoverable': 'A previous session was interrupted. Restore the original files now? Windows may request UAC. The game will not start.',
        'requested': 'Recovery requested. Wait for the result and run DIAGNOSTICO.bat before playing.',
        'verified': 'Recovery complete and integrity verified. Launch the game again through Steam.',
        'running': 'Close Darksiders II and all other Reborn sessions first.',
        'error': 'The operation could not be completed. Check the logs and DIAGNOSTICO.bat.'}}


def language():
    if os.name == 'nt':
        return 'pt' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 0x16 else 'en'
    return 'en'


def message(key, lang=None):
    return MESSAGES[lang or language()][key]


def dialog(key, detail='', confirm=False):
    text = message(key) + ('\n\n' + detail if detail else '')
    if os.name != 'nt':
        print(text); return False
    flags = 0x124 if confirm else (0x10 if key in ('blocked','error','running') else 0x40)
    return ctypes.windll.user32.MessageBoxW(None, text, 'Darksiders II Reborn PC', flags) == 6


def assist(game, hosts, assess, running, elevate, notify=dialog):
    if running():
        notify('running'); return 1
    status = assess(game, hosts)
    state = status['state']
    if state == 'clean':
        notify('clean'); return 0
    if state != 'recoverable':
        notify('blocked', status['reason']); return 1
    if not notify('recoverable', status['reason'], confirm=True):
        return 1
    elevate()
    notify('requested')
    return 0
