#!/usr/bin/env python3
"""
Set the camera NAME (the OSD "channel name" text) programmatically.

Two cases:
  (A) Name at one of the 6 stock positions  -> plain HTTP API (this file).
  (B) Name at a CUSTOM position (see Tweak 1) -> you MUST use Baichuan cmd 45 instead,
      because an HTTP SetOsd snaps the name back to a preset. See set_osd_position.py.

HTTP SetOsd quirk: the camera rejects a partial object ("param error", rspCode -4). You
must send the FULL Osd object, so this does a read-modify-write: GetOsd -> change the
name -> SetOsd.

Typical use: a cron/automation that writes a live value (weather, status, a counter) into
the name field. Keep it under 31 characters.

    python3 set_name.py "Cloudy -4C RH90 15kmh"
"""

import sys
import requests   # pip install requests

HOST = "CAMERA_IP"          # e.g. 192.168.1.50
USER = "admin"
PASSWORD = "CHANGEME"       # read from env/secret store; do NOT commit real creds
CHANNEL = 0
VERIFY_TLS = False          # cameras use a self-signed cert


def api(host, cmd, token, body):
    url = f"https://{host}/cgi-bin/api.cgi?cmd={cmd}"
    if token:
        url += f"&token={token}"
    r = requests.post(url, json=body, verify=VERIFY_TLS, timeout=10)
    r.raise_for_status()
    return r.json()


def login(host, user, pw):
    resp = api(host, "Login", None,
               [{"cmd": "Login", "param": {"User": {"userName": user, "password": pw}}}])
    return resp[0]["value"]["Token"]["name"]


def set_name(host, user, pw, channel, new_name):
    token = login(host, user, pw)
    # read current OSD so we can resend the FULL object
    osd = api(host, "GetOsd", token,
              [{"cmd": "GetOsd", "param": {"channel": channel}}])[0]["value"]["Osd"]
    osd["osdChannel"]["name"] = new_name
    osd["osdChannel"]["enable"] = 1
    resp = api(host, "SetOsd", token,
               [{"cmd": "SetOsd", "param": {"Osd": osd}}])
    code = resp[0].get("value", {}).get("rspCode", resp[0])
    print("SetOsd ->", code)


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "Hello"
    if len(name) > 31:
        print("warning: name > 31 chars will be truncated by the camera", file=sys.stderr)
    set_name(HOST, USER, PASSWORD, CHANNEL, name)
