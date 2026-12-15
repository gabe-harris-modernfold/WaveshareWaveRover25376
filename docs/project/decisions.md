# Project decisions

Newest first. Superseded rows stay for history.

| Date | Decision | Rationale | Implications |
|---|---|---|---|
| 2026-12-15 | **KEY ARCHITECTURE: On-robot host = Raspberry Pi Zero 2 W as a thin node. All deep processing (SLAM, Nav2, vision, planning, ML) runs on an off-robot server over Wi-Fi.** Supersedes the Pi 5 row below | Power: Zero 2 W ≈ 0.6 W idle / ~3 W max vs ≈ 3 W / 8–9 W for a Pi 5. Biggest runtime gain is when parked or sensing (~15 h vs ~6 h host-on idle); ~+1 h when driving continuously. Lighter. The server has no power or thermal limit | See [architecture](architecture.md). Robot software must fit in 512 MB and stay simple. The robot depends on Wi-Fi for anything autonomous, so a local link-loss watchdog is mandatory. 2.4 GHz Wi-Fi only. One USB OTG port. Server hardware/OS: **TBD** |
| 2026-12-15 | ~~Pi model: Raspberry Pi 5 (4 GB+)~~ (superseded the same day) | Headroom for on-robot SLAM | Pi 5 notes kept in the [Pi guide](../guides/raspberry-pi-setup.md) appendix |
| 2026-12-15 | **Host computer: Raspberry Pi family only (no Jetson for now).** | Driver board's 5 V/5 A buck can power a Pi; low mass for the weak N20 drivetrain; vendor-tested | Jetson notes are reference only |
