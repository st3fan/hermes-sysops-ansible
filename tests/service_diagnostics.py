"""Test-only ExecStartPre probe for the disposable hermes-sysops.service."""

import os
import pwd
import subprocess
import tempfile
from pathlib import Path

user = pwd.getpwnam("hermes")
assert os.getuid() == user.pw_uid and os.getgid() == user.pw_gid
assert not set(os.getgroups()) - {user.pw_gid}
status = dict(
    line.split(":", 1)
    for line in Path("/proc/self/status").read_text().splitlines()
    if ":" in line
)
assert status["Umask"].strip() == "0077"
assert status["NoNewPrivs"].strip() == "1"
for field in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"):
    assert int(status[field], 16) == 0

profile = Path.home() / ".hermes"
for path in (
    "/etc/hermes-sysops",
    "/etc/hermes-sysops/gateway.py",
    "/etc/hermes-sysops/policy.json",
    "/etc/systemd/system/hermes-sysops.service",
    Path.home(),
    Path.home() / "current",
    profile / "config.yaml",
    profile / ".env",
    profile / "mattermost.env",
):
    assert not os.access(path, os.W_OK), "unexpected writable path"
assert not os.access("/etc/shadow", os.R_OK)
assert not os.access("/home/observer/gateway_fixture.py", os.R_OK)
assert not Path("/dev/vda").exists()
for directory in (profile / "memories", profile / "skills", "/tmp"):
    with tempfile.NamedTemporaryFile(dir=directory) as fixture:
        fixture.write(b"disposable observation")
        fixture.seek(0)
        assert fixture.read() == b"disposable observation"
for command in (
    ["uname", "-r"],
    ["df", "-P", "/"],
    ["dpkg-query", "-W", "systemd"],
    ["systemctl", "--failed", "--no-pager"],
    ["ss", "-lntu"],
):
    subprocess.run(command, check=True, capture_output=True, timeout=10)
print("SysOps sandbox checks passed")
