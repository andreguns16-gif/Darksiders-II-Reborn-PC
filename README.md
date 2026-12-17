# Darksiders II Reborn — PC

Experimental community preservation research for the original 2012 Steam release (AppID 50650). **Private archive / not ready for public distribution.**

## Status

The v0.24 experiment restored local inbox access and recorded a game-originated gift in a local SQLite database, returning HTTP 200. The operator reported the Pay It Forward achievement and supplied a screenshot showing the unlock at 23:10 on 16 December 2026. Prior possible use of SAM was disclosed; independent clean-account replication remains pending. No direct achievement modification is performed by Reborn. Remote delivery, Steam authentication and BFA have not been validated.

## History

Tags `v0.1` through `v0.24` preserve exact source snapshots reconstructed from original ZIP packages. They are not original historical Git commits. `v0.24.0-alpha` marks the experimental milestone. The main branch adds archive documentation. See [archive manifest](docs/research/archive-manifest.md), [protocol notes](docs/protocol/observations.md) and [validation](docs/validation/v0.24.md).

## Safety

Do not expose any listener to the network. Historical scripts are experimental and can temporarily modify the local game executable and hosts file. Use only an authorized installation; close the game first, back up saves and use disposable items. TLS 1.0 and compact RSA certificates are legacy compatibility experiments, not production security. See [SECURITY.md](SECURITY.md). Original scripts assume the original test installation path; portability is not implemented.

## Credits

Project organization: Ghost / G-Sea. Protocol research references: [PS3 mail server](https://github.com/frrstgvmp/darksiders2-ps3-mail-server) and [Darksiders2 Reborn PS3](https://github.com/adamstark1/Darksiders2-Reborn-PS3). Not affiliated with the game publishers, Steam, or those projects. Licensing review is pending; no blanket public redistribution license is asserted.

[Português](README.pt-BR.md)
