# Tweak 2 — Root shell ("telnet") via custom firmware

Open a **root shell over TCP** on an RLC-823S2 (Novatek NT98560, HDAL) by adding a small
boot hook to the camera's **app** partition and reflashing. Everything else in the firmware
is left byte-for-byte identical to stock.

> ⚠️ **This modifies firmware and carries real brick risk. Do it only on hardware you own
> and can afford to lose, on stable power. It voids your warranty. The resulting shell is a
> passwordless root shell — keep it on a trusted LAN. Firmware is model- and version-
> specific; values here are for the RLC-823S2 on `v3.1.0.7596`. This repo does NOT and will
> not distribute Reolink's firmware — build from your own `.pak`.**

## Why it's not "just enable telnet"

Two things people assume and get wrong:

1. **`telnetd` is NOT in this BusyBox.** There is a `/usr/sbin/telnetd` symlink, but the
   `telnetd` applet is **compiled out**. Running it just prints "applet not found" and
   exits. Dump the applet table to confirm (it's a NUL-separated sorted run in the binary);
   `telnetd`, `telnet`, `nc`, `dropbear` are all absent. **`inetd` *is* present** — so serve
   a shell with inetd instead:
   ```
   23 stream tcp nowait root /bin/sh sh -i
   ```
2. **The updater skips a partition whose version string matches what's installed.** It does
   `strcasecmp(pak_version, installed_version)` and logs "is the same cur ver". If you flash
   a same-version image onto the same version, the app partition is **silently not written**
   and your changes never apply. You must **bump the version** (see below).

## The boot hook

Stock `/etc/init.d/start_app` already does `cd /mnt/app; ./vg_boot.sh`, but **`vg_boot.sh`
doesn't exist** in stock firmware. So just **add** it to the app partition and it runs as
root at every boot, before the camera app. A working hook is in
[`examples/vg_boot.sh`](../examples/vg_boot.sh). Key points learned the hard way:

- Create the state dir and **start the shell before any `>> logfile` redirect** — otherwise
  on first boot the redirect targets a non-existent dir, the whole block is skipped, and the
  shell never starts.
- Use **full binary paths** (`/usr/sbin/inetd`, `/bin/...`); init's env is minimal.
- **Observability without a shell:** bind-mount the state dir into the web root
  (`/mnt/app/www/vg`) so the boot log is fetchable at `http://<cam>/vg/boot.log`. This is how
  you debug a flash that didn't take, instead of flashing blind.
- A **boot counter** latches the mods off after repeated bad boots (self-heal).

## Building the image

Partition layout: `.pak` → section table → sections (loader, fdt, uboot, kernel, **rootfs**,
**app**, ptzmcu). `rootfs` and `app` are **UBI** volumes (PEB 128 KiB, VID hdr offset `0x800`,
data offset `0x1000`) containing a **squashfs 4.0 / xz, 256 KiB block**.

1. **Extract** the `app` section and unpack: `ubireader_extract_images` → `unsquashfs`.
   ([`pakler`](https://github.com/vmallet/pakler) handles the `.pak` section table.)
2. **Add** `vg_boot.sh` (0755) and an empty `www/vg/` directory (the log mountpoint).
3. **Bump the version** so the updater actually writes it. The version lives in
   `version_file` and `version.json` inside the app partition — e.g. change the build index
   `..._26120113` → `..._26120114`. (Downgrades are accepted, so any *different* value works.)
4. **Repack:** `mksquashfs ... -comp xz -b 262144` → `ubinize` with matching geometry
   (`-p 131072 -m 2048 -O 2048`). The rebuilt UBI image must be the same size as the
   original so the section offsets don't move.
5. **Rewrite the `.pak` header checksum.** It's a **CRC32** (zlib convention) computed over:
   `data[0x610:]` **+** `uint32le(2)` **+** `sectiontable[0xc : 0xc + 11*0x40]`, chained as
   `nc(init,b) = zlib.crc32(b, init ^ 0xffffffff) ^ 0xffffffff`. Written little-endian at
   file offset 4. (Verify your implementation by reproducing the checksum of 2–3 stock
   `.pak`s first.) There is **no RSA/signature** check — only this checksum (and optional
   AES, not used on this model).

## Verify before you flash (no camera needed)

- **Mount test under emulation:** load `nandsim` (2 KiB page, 128 KiB erase), `ubiformat`
  your image, `ubiattach`, `ubiblock`, `mount -t squashfs` — this reproduces exactly what the
  camera's kernel does. If it mounts here, the "app won't boot" failure mode is ruled out.
- **Validate the UBI headers** (EC + VID `hdr_crc` = `~crc32(header[:60])`) against a stock
  image — they must pass the same way.
- **Run the boot script offline:** execute `vg_boot.sh` with stubbed `inetd`/`mount` to
  confirm it actually invokes the shell on a *first boot* (empty state dir). The mount test
  alone does **not** catch boot-script bugs — do both.

## Flash & connect

Flash via the normal web-UI upgrade. The upgrade page checks the **filename** too — keep the
stock naming pattern (`IPC_<hw>.<ver>_<build>.<model>.8MP.PTZ.REOLINK.pak`) or you get
"failed to recognize the file format".

After it boots, read the log and connect:
```bash
curl -sk http://<cam>/vg/boot.log            # confirms vg_boot ran + inetd started
printf 'id; uname -a\n' | nc <cam> 2323       # raw shell, no telnet negotiation
```

## Reverting

- **Flash stock** (its version differs from your bumped one, so it overwrites) — full revert.
- `touch /mnt/para/vgmod/no_recovery && reboot` — disable the shell, keep the firmware.
- A **factory reset does NOT remove it** — `vg_boot.sh` lives in the app partition and
  re-seeds; only a stock reflash truly reverts.

## Adding password auth

The example serves a passwordless shell. For a login prompt, serve `/bin/login` via inetd and
bind-mount a `passwd` line (with a hash **you** generate via `openssl passwd -6`) over
`/etc/passwd`. Note `login` over a raw socket wants a pty (`devpts` is already mounted by
stock init). Treat the passwordless shell as bring-up only.

## Prior art

Earlier Reolink rooting targeted different/older SoCs and used an external flash programmer or
wrote the filesystem from inside the camera:
[hn/reolink-camera](https://github.com/hn/reolink-camera),
[thirtythreeforty: Hacking Reolink cameras](https://thirtythreeforty.net/posts/2020/05/hacking-reolink-cameras-for-fun-and-profit).
The specifics here — `telnetd` compiled out / use `inetd`, the `vg_boot.sh` hook, the
version-skip gotcha, the `.pak` checksum, and the nandsim pre-flight — are what this writeup adds.
