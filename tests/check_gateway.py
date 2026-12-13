"""Run on each disposable guest with the loopback fixture running."""

import json
import pwd
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


def unit(field):
    return subprocess.check_output(
        ["systemctl", "show", "hermes-sysops.service", "-p", field, "--value"],
        text=True,
    ).strip()


def event(name):
    url = "https://127.0.0.1:18443/test/" + name
    with urllib.request.urlopen(url, data=b"", timeout=5) as response:
        return json.load(response)


def assert_no_listener(uid):
    for family in ("tcp", "tcp6"):
        table = Path("/proc/net") / family
        if family == "tcp6" and not table.exists():
            continue
        for row in table.read_text().splitlines()[1:]:
            fields = row.split()
            assert not (fields[3] == "0A" and int(fields[7]) == uid)


assert unit("UnitFileState") == "enabled"
assert unit("ActiveState") == "active"
pid = int(unit("MainPID"))
proc = Path("/proc") / str(pid)
account = pwd.getpwnam("hermes")
assert proc.stat().st_uid == account.pw_uid
status = dict(
    line.split(":", 1)
    for line in (proc / "status").read_text().splitlines()
    if ":" in line
)
assert status["NoNewPrivs"].strip() == "1" and status["Umask"].strip() == "0077"
assert set(map(int, status["Groups"].split())) <= {account.pw_gid}
assert all(
    int(status[key], 16) == 0
    for key in ("CapInh", "CapEff", "CapPrm", "CapBnd", "CapAmb")
)
assert_no_listener(account.pw_uid)
# The adapter reports connected just before its WebSocket authenticates.
for attempt in range(30):
    try:
        before = event("status")
        break
    except urllib.error.HTTPError as error:
        if error.code != 503 or attempt == 29:
            raise
        time.sleep(1)
for name in ("dm", "prefix"):
    event(name)
    time.sleep(1)
    current = event("status")
    for counter in ("calls", "tools", "replies"):
        assert current[counter] == before[counter], (name, counter)
event("mention")
for _ in range(30):
    time.sleep(1)
    after = event("status")
    if after["replies"] > before["replies"]:
        break
assert after["replies"] == before["replies"] + 1 and after["calls"] > before["calls"]
assert pid == int(unit("MainPID"))
assert_no_listener(account.pw_uid)
print("Unprivileged gateway passed listener and threaded messaging checks.")
