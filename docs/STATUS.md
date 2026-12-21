# Project status / research notes

Running tracker of what's understood on the **RLC-823S2** (Novatek NT98560, ARMv7,
kernel 4.19.91, BusyBox, HDAL) and what's still open. Firmware studied: `v3.1.0.7596` and
`v3.1.0.7683`.

## Done & documented

- **OSD arbitrary positioning** — the native `cmd 45` `topLeftX`/`topLeftY` pack two 16-bit
  numbers; position = `hi/(hi+lo)` of the span. Enables stacking the name under the clock.
  → [README, Tweak 1](../README.md).
- **Root shell via custom firmware** — `telnetd` is compiled out of this BusyBox; `inetd`
  serves `/bin/sh` instead. Stock `start_app` runs `/mnt/app/vg_boot.sh` (absent in stock),
  so adding it = root at boot. → [docs/root-shell-telnet.md](root-shell-telnet.md).
- **Setting OSD text programmatically** — HTTP `GetOsd`→`SetOsd` (read-modify-write), or
  `cmd 45` when a custom position is in play. → [examples/](../examples).

## Firmware facts worth knowing

- **`.pak`**: section table at `0x0c` (11×`0x40`: name/version/offset/length); sections from
  `0x610`; `rootfs`/`app` are **UBI** (PEB 128 KiB, VID `0x800`, data `0x1000`) wrapping
  **squashfs 4.0/xz, 256 KiB**. Header checksum at offset 4 = chained zlib **CRC32** over
  `data[0x610:] + u32le(2) + table[0xc:0xc+0x2c0]`. **No RSA/signature** on this model.
- **Updater gotcha**: it `strcasecmp`s the version string and **skips a partition whose version
  matches what's installed** — flash a same-version image and it's a silent no-op. Bump
  `version_file` + `version.json`.
- **Encoder config** is plain-text XML (`/mnt/para/0_*_enc.cfg`): `size` (resolution code),
  `framerate`, `bitrate` (the 8 Mbit cap's ceiling is in the `device` binary), `gop_tm`.
- **PTZ**: cruise speed is a discrete *level* to the GD32 motor MCU; the physical speed per
  level lives in the MCU firmware (`sd12_gd32.bin`), not Linux config. Slowest smooth level
  ≈ 1.4°/s pan — too fast at high zoom, and the API floors at speed 1. Below that needs
  pulsing (jarring) or MCU-firmware work.
- **Internal bus**: `rpctool` speaks it; PTZ module `PTZ_`(106), directional control
  `MSG_PTZ_COMM_CTRL`(7004).
- **Toolset**: has `inetd`, `crontab`, `wget`, `tftp`, `awk`, `vi`, `xxd`, `dd`, Novatek AI
  sample binaries. Missing: `telnetd`, `telnet`, `nc`, `python`, `base64`, `strings`; `grep`
  has no `-a`.

## OSD text slots

Three native elements: `OsdDatetime` (clock; fixed format with **two** trailing suffix slots),
`OsdChannelName` (the one free-text slot), `OsdFlowData` (bound to AI people/vehicle counting;
only renders when a counting rule is active). So natively there is **one** free-text line.

## Open / in progress

- **A third free text line.** Natively not available. Options under investigation:
  1. *Clock-line append (lowest risk)* — poke the datetime second-suffix buffer in `device`'s
     RAM (reboot-reversible, no firmware change). Appends to the clock line rather than a
     separate line.
  2. *Separate line via a `device` binary patch* deployed as a runtime overlay — redirect an
     OSD slot's text source to a file, or make the name field multi-line. Recoverable
     (overlay + boot-counter fallback), but a PIE code-cave / layout patch.
- **Block cloud phone-home** via an `/etc/hosts` overlay (no `iptables` on board).
- **Raise the main-stream bitrate** past 8 Mbit (edit `enc.cfg`; if the device re-clamps,
  patch the cap in the `device` binary).

## Prior art

The three cardinal OSD values (near/far/center) were noted in
[tombueng/leolink#9](https://github.com/tombueng/leolink/issues/9); the general `hi/lo`
fraction decoding and the rooting write-up are new here.
