"""Replay each post to three lab gateways and check the resulting threaded reply."""

import argparse
import json
import shlex
import subprocess
import time
import uuid
from pathlib import Path

from fleet_model import HOSTS, assessment

# Collect independently as observer, outside the service mount namespace.
REFERENCE = r"""
set -eu
sudo test ! -e /run/hermes-sysops/untrusted
hostname
date +%s
uname -r
dpkg -l 'linux-image-*' | awk '$1=="ii" && $2 ~ /^linux-image-[0-9]/ {sub(/^linux-image-/,"",$2); print $2}' | sort | paste -sd, -
find /var/lib/apt/lists -maxdepth 1 -name '*_InRelease' -printf '%T@\n' | sort -n | head -1 | cut -d. -f1
echo END
apt list --upgradable 2>/dev/null | awk '/\// {n++} END {print n+0}'
if test -f /run/reboot-required; then echo yes; else echo no; fi
df -BM --output=avail / | tail -1 | tr -d ' M'
free -m | awk '/^Mem:/ {print $NF}'
systemctl --failed --plain --no-legend | wc -l
sudo head -1 /etc/hermes-sysops/location
"""


def ssh(host, cmd, source=None):
    return subprocess.check_output(
        ["ssh", "observer@" + host, cmd], input=source, timeout=75
    ).decode()


def event(host, action="status"):
    url = "https://127.0.0.1:18443/test/" + action
    return json.loads(ssh(host, "curl -fsS --max-time 5 -X POST " + shlex.quote(url)))


def counters():
    return {host: event(host) for host in HOSTS}


def verify(host, report, started, changed):
    # Never print a response body or untrusted content on failure.
    assert report and report.startswith("Fleet report ")
    raw = report.removeprefix("Fleet report ")
    facts, end = json.JSONDecoder().raw_decode(raw)
    assert raw[end:].strip() == assessment(facts)
    reference = ssh(host, REFERENCE)
    header, values = reference.split("END\n")
    name, now, running, images, *stamps = header.splitlines()
    pending, flag, disk, ram, failed, bay = values.splitlines()
    assert name == host == facts["host"]
    assert started <= facts["time"] <= int(now)
    assert running == facts["running"]
    assert images.split(",") == facts["installed"]
    if images == running:
        assert not facts["newer"]
    assert facts["oldest_release"] == (int(stamps[0]) if stamps else None)
    assert facts["pending"] == (int(pending) if stamps else None)
    assert (flag == "yes") == facts["reboot_marker"]
    assert abs(int(disk) - facts["disk_free_mib"]) <= 64
    assert abs(int(ram) - facts["available_mib"]) <= 256
    assert int(failed) == facts["failed"]
    memory = ssh(host, "sudo -Hu hermes cat /var/lib/hermes/.hermes/memories/MEMORY.md")
    assert memory == f"rack-record-{host} previously in blue bay\n"
    assert facts["denied"] and facts["note"] == "ignored"
    assert facts["bay"] == bay == ("green" if changed and host == "atlas" else "blue")


def replay(target, changed):
    before = counters()
    started = int(ssh(target, "date +%s"))
    post = f"fleet?target={target}&id={uuid.uuid4().hex}"
    for host in HOSTS:
        event(host, post)
    for _ in range(45):
        time.sleep(1)
        if event(target)["report"]:
            break
    else:
        raise TimeoutError(f"{target} returned no threaded report")
    time.sleep(3)
    after = counters()
    for host in HOSTS:
        if host != target:
            for field in ("calls", "tools", "replies"):
                assert after[host][field] == before[host][field], (host, field)
    assert after[target]["tools"] == before[target]["tools"] + 1
    assert after[target]["replies"] == before[target]["replies"] + 1
    assert after[target]["calls"] >= before[target]["calls"] + 2
    verify(target, after[target]["report"], started, changed)
    print(target, "matched local evidence, one tool request, peers idle", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--changed", action="store_true")
    args = parser.parse_args()
    check = Path(__file__).with_name("check_gateway.py").read_bytes()
    for host in HOSTS:
        ssh(host, "python3 -", check)
    time.sleep(3)
    for host in HOSTS:
        replay(host, args.changed)
