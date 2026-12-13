"""Read-only service account checks for Debian and Ubuntu. Run as root."""

import grp
import os
import pwd
import stat
import subprocess
import sys
from pathlib import Path

HOME = Path("/var/lib/hermes")


def refuse(reason):
    sys.exit(f"Unsafe Hermes account: {reason}. Review the account and data manually.")


def check():
    try:
        user = pwd.getpwnam("hermes")
    except KeyError:
        user = None
    try:
        group = grp.getgrnam("hermes")
    except KeyError:
        group = None
    if not user and not group and not os.path.lexists(HOME):
        return
    if not user or not group or user.pw_dir != str(HOME):
        refuse("conflicting user, group or home")
    if not (0 < user.pw_uid < 1000 and 0 < user.pw_gid == group.gr_gid < 1000):
        refuse("expected a dedicated system UID and GID")
    if user.pw_shell != "/usr/sbin/nologin":
        refuse("expected a non-login shell")
    password = subprocess.run(
        ["/usr/bin/passwd", "-S", "hermes"],
        env={"LC_ALL": "C", "PATH": os.defpath},
        capture_output=True,
        text=True,
        check=True,
    )
    if password.stdout.split()[:2] != ["hermes", "L"]:
        refuse("expected a locked password")
    if set(os.getgrouplist(user.pw_name, user.pw_gid)) != {user.pw_gid}:
        refuse("supplementary group membership")
    if group.gr_mem or any(
        u.pw_name != "hermes" and (u.pw_uid == user.pw_uid or u.pw_gid == user.pw_gid)
        for u in pwd.getpwall()
    ):
        refuse("shared UID or group")
    if not HOME.exists():
        refuse("missing home")
    info = HOME.lstat()
    if (info.st_uid, info.st_gid, info.st_mode) != (
        user.pw_uid,
        user.pw_gid,
        stat.S_IFDIR | 0o700,
    ):
        refuse("expected a real directory owned by hermes:hermes with mode 0700")
    for name in (".hermes", "releases"):
        path = HOME / name
        if os.path.lexists(path) and (path.is_symlink() or not path.is_dir()):
            refuse(f"unexpected {name} path")
    current = HOME / "current"
    if os.path.lexists(current) and not current.is_symlink():
        refuse("current is not a release link")
    if Path("/usr/bin/sudo").exists():
        # Some sudo versions exit successfully even when listing a denied user.
        result = subprocess.run(
            ["/usr/bin/sudo", "-n", "-l", "-U", "hermes"],
            env={"LC_ALL": "C", "PATH": os.defpath},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        if not result.stdout.strip().startswith(
            "User hermes is not allowed to run sudo on "
        ):
            refuse("sudo privileges or indeterminate sudo policy")


if __name__ == "__main__":
    check()
