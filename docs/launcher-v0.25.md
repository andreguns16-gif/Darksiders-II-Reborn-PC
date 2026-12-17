# Reborn Launcher v0.25 alpha — private test

## PT-BR

1. Use Windows, Steam aberta, jogo fechado, Python 3.12/3.13 com Tkinter. Execute INSTALAR.bat se a pasta .venv ainda não existir.
2. Abra LAUNCHER.bat e autorize a elevação UAC. Não execute simultaneamente TESTAR.bat, RESTAURAR.bat ou outra versão.
3. Confira a instalação original detectada (Steam AppID 50650) ou selecione manualmente Darksiders2.exe.
4. No primeiro teste, mantenha Diagnóstico. Faça backup manual dos saves e confirme a autorização para alterações temporárias.
5. Clique Iniciar servidor. Aguarde "Servidor pronto" e clique Abrir jogo. A Steam deve estar aberta previamente.
6. Teste o Online Inbox. Feche o jogo e clique Parar / restaurar. Confira "Original restaurado / íntegro".
7. Se houver interrupção, feche o jogo, reabra o launcher, selecione o mesmo caminho e clique Recuperar. O backup verificado e o bloco hosts são tratados pelo motor da v0.24. Não force o encerramento durante a sessão.
8. Use Abrir relatórios para localizar send-validation-test-*.txt. Não compartilhe bancos, IDs, saves, chaves ou executáveis.

Envio local experimental é opcional e requer consentimento explícito e dois SteamID64 distintos (somente a conta do operador precisa estar ativa). O presente permanece no SQLite local, sem entrega remota. Use item descartável. Não restaure saves para duplicar itens. Não exponha portas à rede.

## Technical notes

Tkinter front end; existing v0.24 protocol and database modules unchanged. GUI adapter injects path, consent, stop and logging callbacks into the existing probe. Original SHA-256 and recovery journal checks remain. A GUI mutex prevents duplicate launchers, but does not cover older CLI versions. The inherited 600-second session limit is unchanged. No Steam identity verification, no new certificate trust in Windows, no remote delivery, no Steam achievement APIs. The backup is for the executable; save backups are manual. Windows elevation, registry discovery, Steam launch and actual in-game behavior require real Windows validation.

Portable checks: python selftest.py; python launcher_test.py (with a Tk display). Under Linux/Xvfb the three GUI smoke tests and existing core simulations passed. No public release until licensing, security and independent validation are reviewed.
