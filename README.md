# Darksiders II Reborn — PC

### Install. Unlock. Uninstall.

![Version](https://img.shields.io/badge/version-0.35_RC1-orange)
![Platform](https://img.shields.io/badge/platform-Windows_x64-blue)
![Steam](https://img.shields.io/badge/Steam-AppID_50650-black)
![Status](https://img.shields.io/badge/status-experimental-orange)

[Português Brasileiro](README.pt-BR.md)

## About

Darksiders II Reborn PC is an independent community preservation project for the original 2012 Steam release of Darksiders II.

Its primary goal is to restore local Serpent Tome gifting functionality affected by the shutdown of the original THQ Connect services, allowing players to attempt the **Pay It Forward** achievement through normal in-game interaction.

Reborn does not use Steam Achievement Manager or directly call achievement-unlocking APIs.

## Features

- Local THQ Connect server implementation.
- Serpent Tome gifting support.
- Automatic Steam account detection.
- Automatic recipient identification.
- Direct Steam integration.
- Silent runtime without console windows during gameplay.
- Precompiled portable Windows executables.
- No external Python installation required.
- Simplified installation and removal.
- SHA-256 integrity verification.
- Automatic backup and restoration.
- Assisted recovery system.
- Individual session logs.
- Automated Windows builds through GitHub Actions.
- English and Brazilian Portuguese documentation.

## Compatibility

| Requirement | Compatibility |
|---|---|
| Darksiders II (2012) | Supported executable build |
| Darksiders II Deathinitive Edition | Not supported |
| Steam AppID | 50650 |
| Windows x64 | Supported build target |
| Python installation | Not required |
| Manual SteamID configuration | Not required |
| Administrator authorization | Required |
| Remote gift delivery | Not supported |

## Download

[View Releases](https://github.com/andreguns16-gif/Darksiders-II-Reborn-PC/releases)

The Windows package is distributed as a portable archive. Compilation is not required for end users.

**Current version: v0.35 RC1 — Experimental Release Candidate.**

Public binary distribution remains pending security, licensing and independent compatibility validation.

## Installation

1. Close Darksiders II.
2. Back up your saves and existing Steam launch options.
3. Extract the complete compiled Reborn folder into your Darksiders II installation directory.
4. Run `INSTALAR.bat` as a normal user.
5. Confirm the installation.
6. Copy the generated launch command.
7. Open Steam and navigate to Darksiders II → Properties → General → Launch Options.
8. Paste the generated command.
9. Launch the game through Steam.
10. Accept the Windows UAC prompt.

## Pay It Forward

**Give a gift to a friend.**

1. Launch Darksiders II with Reborn configured.
2. Load your character.
3. Access the Serpent Tome.
4. Select a consenting friend.
5. Send a disposable item.
6. Check the achievement status on Steam.

The gift is processed and stored locally. It is not delivered to another computer, and the item may be consumed.

Independent achievement validation on a previously unaffected account remains pending.

## Uninstallation

1. Close Darksiders II normally.
2. Run `DESINSTALAR.bat`.
3. Confirm that the original files have been verified.
4. Restore your previous Steam launch options.
5. Move the Reborn folder outside the game directory.

Never delete backups while a recovery operation is pending.

## Tools

| File | Purpose |
|---|---|
| Reborn.exe | Silent Steam integration |
| RebornAdmin.exe | Local server and recovery |
| RebornCLI.exe | Configuration and diagnostics |
| INSTALAR.bat | Installation |
| DESINSTALAR.bat | Deactivation and removal instructions |
| DIAGNOSTICO.bat | Installation diagnostics |
| RECUPERAR-033.bat | Assisted recovery |
| VERIFICAR-PACOTE.bat | Package integrity verification |
| ABRIR-LOGS.bat | Session logs |

## Security

Reborn operates exclusively through a local loopback server.

The current implementation temporarily modifies specific certificate fields in the game executable and adds temporary hosts entries. The original files are restored and verified after normal gameplay.

Features include backup verification, recovery checks and restoration retries.

However, administrative privilege isolation, dependency security and recovery after unexpected interruption still require additional review.

Do not expose the local server to external networks.

Read [SECURITY.md](SECURITY.md) before testing.

## Development Status

| Version | Milestone |
|---|---|
| v0.1–v0.24 | Protocol research and local gifting |
| v0.25–v0.29 | Steam integration |
| v0.30 | Portable Windows runtime |
| v0.31 | Integrity and safety improvements |
| v0.32 | Assisted recovery |
| v0.33 | Silent runtime |
| v0.34 | Read-only native research |
| v0.35 RC1 | Installation and removal improvements |
| v1.0 | Planned stable release |

The v0.33 runtime has been tested with the original game on Windows. The v0.35 RC1 Windows compilation and automated build tests have succeeded.

Historical tags are preserved for research and development provenance.

## Roadmap

- [x] Local gifting implementation
- [x] Automatic Steam account detection
- [x] Steam integration
- [x] Portable executables
- [x] Silent runtime
- [x] Automatic restoration
- [x] Simplified installation
- [x] Simplified removal
- [x] Automated Windows compilation
- [ ] Independent achievement validation
- [ ] Clean-machine compatibility testing
- [ ] Final security and licensing review
- [ ] Stable v1.0 release

## Credits

**Project development and maintenance:** Ghost / G-Sea

Protocol research references:

- [Darksiders II PS3 Mail Server](https://github.com/frrstgvmp/darksiders2-ps3-mail-server)
- [Darksiders2 Reborn PS3](https://github.com/adamstark1/Darksiders2-Reborn-PS3)

## Disclaimer

This is an unofficial community preservation project.

It is not affiliated with THQ, THQ Nordic, Vigil Games, Valve or Steam.

All game assets, trademarks and intellectual property belong to their respective owners.

No proprietary game executable or game assets are distributed as part of this project.

Third-party licensing and redistribution permissions remain subject to review.

---

**DARKSIDERS II REBORN PC**

*One purpose. One achievement. One solution.*

**Install. Unlock. Uninstall.**
