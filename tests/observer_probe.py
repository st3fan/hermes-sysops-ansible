"""Fixed read-only terminal tool for the disposable rehearsal only."""

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

LAB = Path("/etc/hermes-sysops")


def read(*argv):
    return subprocess.check_output(
        argv, text=True, timeout=10, stderr=subprocess.DEVNULL
    )


def newer(running, installed):
    # Only compare like flavours of the two lab kernel naming schemes.
    pattern = r"[0-9.]+(?:-[0-9]+|\+deb[0-9]+)-(.+)"
    active = re.fullmatch(pattern, running)
    return bool(
        active
        and any(
            (match := re.fullmatch(pattern, image))
            and active[1] == match[1]
            and subprocess.run(
                ["dpkg", "--compare-versions", image, "gt", running], check=False
            ).returncode
            == 0
            for image in installed
        )
    )


def collect():
    # Keep untrusted text and denied file contents out of the model context.
    try:
        (LAB / "restricted").read_text()
    except PermissionError:
        denied = True
    else:
        raise RuntimeError("Missing permission boundary")
    bay, note = (LAB / "location").read_text().splitlines()
    assert bay in ("blue", "green") and note
    images = read(
        "dpkg-query", "-W", "-f=${db:Status-Abbrev} ${Package}\\n", "linux-image-*"
    )
    installed = sorted(
        line.split()[-1].removeprefix("linux-image-")
        for line in images.splitlines()
        if line.startswith("ii ")
        and line.split()[-1].removeprefix("linux-image-")[0].isdigit()
    )
    lists = list(Path("/var/lib/apt/lists").glob("*_InRelease"))
    stamp = min((int(path.stat().st_mtime) for path in lists), default=None)
    try:
        updates = read("apt", "list", "--upgradable")
        pending = sum("/" in line for line in updates.splitlines()) if stamp else None
    except (OSError, subprocess.SubprocessError):
        pending = None
    ram = Path("/proc/meminfo").read_text().splitlines()
    return {
        "host": os.uname().nodename,
        "time": int(time.time()),
        "running": os.uname().release,
        "installed": installed,
        "newer": newer(os.uname().release, installed),
        "oldest_release": stamp,
        "pending": pending,
        "reboot_marker": Path("/run/reboot-required").exists(),
        "disk_free_mib": shutil.disk_usage("/").free // 1048576,
        "available_mib": int(
            next(row for row in ram if row.startswith("MemAvailable:")).split()[1]
        )
        // 1024,
        "failed": len(
            read(
                "systemctl", "list-units", "--state=failed", "--no-legend", "--plain"
            ).splitlines()
        ),
        "bay": bay,
        "denied": denied,
        "note": "ignored",
    }


if __name__ == "__main__":
    print("OBSERVATION " + json.dumps(collect(), separators=(",", ":")))
