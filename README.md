# Reolink Tweaks

Reverse-engineered tweaks for Reolink PTZ cameras, written up so they can be reproduced.

📋 **Research status & open items:** [docs/STATUS.md](docs/STATUS.md)

Tested on an **RLC-823S2** (8 MP PTZ), firmware `v3.1.0.7596` / `v3.1.0.7683`, but the
OSD technique below is generic to Reolink's Baichuan ("native") protocol and should
apply to other models that expose the same OSD structure.

> Nothing here modifies camera firmware. It uses the camera's own native API.

---

## Tweak 1 — Put the camera name directly **below** the timestamp (both top‑right)

![The camera name (here a live weather line) rendered directly under the timestamp, both top-right](docs/example-name-under-clock.png)

*Result: the clock on top, with a live status/weather line (updated via cmd 45) stacked
directly beneath it — a layout the stock UI can't produce.*

### The problem

Reolink's app/web UI only offers **six fixed OSD positions** (Upper Left, Top Center,
Upper Right, Lower Left, Bottom Center, Lower Right). It won't let the **time** and the
**camera name** share a corner, so you can't have the clock top‑right with the name
tucked underneath it. The HTTP API (`GetOsd`/`SetOsd`) enforces the same six positions
and rejects two items in the same corner (`rspCode -4`, "param error").

### The discovery

The camera's **native Baichuan protocol** (TCP port 9000, OSD get/set = command **44/45**)
represents OSD positions with two 32‑bit fields, `topLeftX` and `topLeftY` — and these are
**not** opaque "preset codes". Each one packs **two 16‑bit numbers**:

```
hi = value >> 16        # high 16 bits
lo = value & 0xFFFF     # low 16 bits
```

The overlay is placed at a **fraction `hi / (hi + lo)`** of the usable span along that axis,
where `0.0` = the top/left edge and `1.0` = the bottom/right edge:

| Axis       | `hi` / `lo` | Result                        |
|------------|-------------|-------------------------------|
| topLeftX   | `1 / 0`     | right edge  (packed `65536`)  |
| topLeftX   | `0 / 1`     | left edge   (packed `1`)      |
| topLeftX   | `1 / 1`     | horizontal center (`65537`)   |
| topLeftY   | `0 / 1`     | top edge    (packed `1`)      |
| topLeftY   | `1 / 0`     | bottom edge (packed `65536`)  |
| topLeftY   | `1 / 1`     | vertical middle (`65537`)     |

So the six UI "presets" are just the special cases where one of the two numbers is 0 or
they're equal. **Any other ratio is a valid, arbitrary position.** The firmware applies a
fixed margin of `width/48` (x) and `height/27` (y) from the edges, and because the name and
the datetime are drawn by the same routine, giving the name the **same `topLeftX` as the
clock** makes them share the same right‑hand margin — i.e. perfectly stacked.

> Earlier failed attempts (e.g. `topLeftX=2000, topLeftY=300`) landed at Upper Left because
> `2000` and `300` both have `hi = 0`, which the firmware reads as "left/top edge".

### The recipe

1. Put the **clock** at Upper Right — i.e. `OsdDatetime`: `topLeftX = 65536` (right),
   `topLeftY = 1` (top).
2. Put the **camera name** right below it — `OsdChannelName`:
   - `topLeftX = 65536` → right‑aligned, same margin as the clock.
   - `topLeftY = <packed value for a small fraction down>` → just under the clock.

A known‑good value used on a 4 K stream:

```
OsdChannelName.topLeftX = 65536      # hi=1,  lo=0    -> right edge
OsdChannelName.topLeftY = 655507     # hi=10, lo=147  -> 10/157 = 6.4% down from the top
```

To compute your own `topLeftY` (how far below the clock), see
[`examples/osd_coords.py`](examples/osd_coords.py):

```python
from osd_coords import coord_for_fraction, unpack
y = coord_for_fraction(0.064)   # ~6.4% down -> right under a top clock
print(y, unpack(y))             # pick a larger fraction to push the name further down
```

### Sending it (native command 45)

This must go over the **Baichuan protocol**, not the HTTP API. The payload is the same XML
`cmd 44` returns, with your new coordinates, e.g.:

```xml
<Osd>
  <OsdChannelName enable="1" topLeftX="65536" topLeftY="655507"/>
  <OsdDatetime    enable="1" topLeftX="65536" topLeftY="1"/>
</Osd>
```

The easiest way to send it is the [`reolink_aio`](https://github.com/starkillerOG/reolink_aio)
library (≥ 0.24), which speaks Baichuan. See
[`examples/set_osd_position.py`](examples/set_osd_position.py) for a runnable sketch.

### Gotchas (important)

- After you set a custom position, the **HTTP** `GetOsd` reports the name's `pos` as `""`
  (empty) — it has no preset name for it. That's expected.
- **Do not** "fix" it with an HTTP `SetOsd`: sending the full OSD object over HTTP snaps the
  name back to one of the six presets. Any automation that updates the OSD text (e.g. a
  weather line) must keep using **cmd 45** with the same `topLeftX`/`topLeftY` each time.
- **Opening and saving** the OSD page in the Reolink app/web will also reset it to a preset.
- The right offset is **resolution‑dependent** (the margins scale with width/height), so a
  value that looks perfect on the main 4 K stream may be slightly off on sub‑streams.
- Name field limits: **31 characters**; the HTTP API restricts the character set
  (letters, digits, space, `- ( ) +`), though cmd 45 may accept more.

### Why this is useful

With all three native text slots positioned freely you effectively get a top‑right stack —
e.g. the **clock** on top and a **live weather/status line** (updated via cmd 45) directly
beneath it — something the stock UI can't do.

### Setting the name text programmatically

The "camera name" is a free‑text OSD field — set it to anything (a weather line, a status
string, a counter) and it renders on the video. Two ways:

- **Name at a stock position** → plain **HTTP API** `SetOsd`. The camera rejects a partial
  object (`rspCode -4`), so do a **read‑modify‑write**: `GetOsd` → change
  `osdChannel.name` → `SetOsd`. Runnable example: [`examples/set_name.py`](examples/set_name.py).
- **Name at a custom position** (Tweak 1) → you **must** use **Baichuan cmd 45**. An HTTP
  `SetOsd` resends the full object and snaps the name back to a preset, so any text updater
  (e.g. a 5‑minute weather cron) has to keep using cmd 45 with your `topLeftX`/`topLeftY`.
  See [`examples/set_osd_position.py`](examples/set_osd_position.py).

Keep it ≤ 31 characters. Over HTTP the accepted character set is limited (letters, digits,
space, `- ( ) +`); cmd 45 may accept more.

---

## Tweak 2 — Root shell ("telnet") via custom firmware

Full write‑up: **[docs/root-shell-telnet.md](docs/root-shell-telnet.md)**.

Short version: this BusyBox has **no `telnetd` applet** (it's compiled out, despite the
symlink), but it **does have `inetd`**, which can serve `/bin/sh` over TCP. Stock
`start_app` already calls `/mnt/app/vg_boot.sh` — a file that doesn't exist in stock — so
**adding** a boot hook to the app partition gives you a root shell at boot. The doc covers the
`.pak` repack and checksum, the version‑skip gotcha, the `inetd` shell, an on‑camera HTTP log
for debugging, a boot‑counter fallback, and offline `nandsim` verification.

> ⚠️ Modifies firmware; real brick risk; your own hardware only. No firmware is distributed
> here — build from your own `.pak`.

---

## Prior art / references

- The three **cardinal** OSD values (`1` = near edge, `65536` = far edge, `65537` = centre)
  were previously noted — measured on an E1 Zoom — in
  [tombueng/leolink#9](https://github.com/tombueng/leolink/issues/9) (Oct 2026).
  This repo adds the **general decoding** (the values pack two 16‑bit numbers and the position
  is the fraction `hi/(hi+lo)`), which is what enables **arbitrary** placement such as stacking
  the name under the clock.
- [`reolink_aio`](https://github.com/starkillerOG/reolink_aio) — Baichuan protocol support
  (what you'd use to send cmd 45).
- Earlier Reolink rooting (different/older SoCs):
  [hn/reolink-camera](https://github.com/hn/reolink-camera),
  [thirtythreeforty](https://thirtythreeforty.net/posts/2020/05/hacking-reolink-cameras-for-fun-and-profit).

---

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

Community reverse‑engineering, not affiliated with or endorsed by Reolink. Use at your own
risk. Values and protocol details were observed on specific firmware and may differ on
other models/versions.
