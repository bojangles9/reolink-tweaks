#!/usr/bin/env python3
"""
Place the camera NAME directly below the TIMESTAMP (both top-right), using the Reolink
native/Baichuan protocol (OSD set = command 45). This CANNOT be done over the HTTP API,
which only offers the six fixed positions and rejects two items in one corner.

Requires: reolink_aio >= 0.24  (pip install reolink_aio) which speaks Baichuan (port 9000).

NOTE: reolink_aio's exact OSD/Baichuan method name has changed across versions. The piece
that matters and is stable is the *coordinate encoding* and the cmd-45 XML below — adapt the
final send call to whatever your installed reolink_aio exposes (grep its source for "Osd"
and "baichuan"). Treat this as a documented template, not a turnkey script.
"""

import asyncio
from osd_coords import pack, coord_for_fraction, unpack

HOST = "CAMERA_IP"          # e.g. 192.168.1.50
USER = "admin"
PASSWORD = "CHANGEME"       # do not commit real credentials
CHANNEL = 0

# --- choose positions -------------------------------------------------------------
CLOCK_X, CLOCK_Y = pack(1, 0), pack(0, 1)     # 65536, 1  -> top-right  (Upper Right)
NAME_X = pack(1, 0)                           # 65536     -> right edge, same as clock
NAME_Y = coord_for_fraction(0.064)            # ~6.4% down -> just under the clock
#   push the name lower by raising the fraction, e.g. coord_for_fraction(0.12)

# The cmd-45 payload (what the camera's native SetOsd expects):
OSD_XML = f"""<Osd>
  <OsdChannelName enable="1" topLeftX="{NAME_X}" topLeftY="{NAME_Y}"/>
  <OsdDatetime    enable="1" topLeftX="{CLOCK_X}" topLeftY="{CLOCK_Y}"/>
</Osd>"""


async def main():
    print("clock  :", CLOCK_X, CLOCK_Y)
    print("name   :", NAME_X, NAME_Y, "(hi,lo =", unpack(NAME_Y), ")")
    print("cmd-45 XML:\n" + OSD_XML)

    from reolink_aio.api import Host
    host = Host(HOST, USER, PASSWORD)
    await host.get_host_data()
    try:
        # --- SEND over Baichuan (cmd 45). Adapt to your reolink_aio version, e.g. one of:
        #   await host.baichuan.set_osd(CHANNEL, name_pos=(NAME_X, NAME_Y), ...)
        #   await host.baichuan.send(cmd_id=45, channel=CHANNEL, body=OSD_XML)
        # The library may also expose a higher-level set_osd(); check its source.
        raise NotImplementedError(
            "Wire up the Baichuan cmd-45 send for your reolink_aio version (see note above)."
        )
    finally:
        await host.logout()

    # Gotchas after this succeeds:
    #  - HTTP GetOsd will report the name pos as "" (no preset name). That's expected.
    #  - Do NOT send an HTTP SetOsd afterward: it snaps the name back to a preset.
    #    Any text updater (e.g. a weather line) must keep using cmd 45 with these coords.
    #  - Saving the OSD page in the Reolink app also resets it.


if __name__ == "__main__":
    asyncio.run(main())
