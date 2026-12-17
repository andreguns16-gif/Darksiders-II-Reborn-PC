# PC protocol observations (experimental)

- AppID 50650, original 2012 Steam release.
- GDS: TLS on port 443; PC service: TLS on port 8443. Both tested on loopback only.
- Confirmed HTTP paths include `/thqconnect/cloud/execute`, `/thqconnect/news/getNews`, `/thqconnect/login/platformLogin` and `/thqconnect/login/ssoStatus`.
- `PC_STEAM`, `TomeGift`, `MAP_GET` and `MAP_SET` observed. Empty inbox response accepted by the game in v0.21.
- A gift write in v0.24 recorded a local commit before HTTP 200. The screenshot supplied by the operator shows Pay It Forward unlocked on 16 December 2026 at 23:10. The operator reported possible previous SAM use; independent clean-account replication is pending.
- No remote delivery, identity verification, BFA validation or full service restoration established.

References (PS3, not PC):
- https://github.com/frrstgvmp/darksiders2-ps3-mail-server
- https://github.com/adamstark1/Darksiders2-Reborn-PS3
