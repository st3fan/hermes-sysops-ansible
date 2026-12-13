# Isolated gateway test

Use two disposable systemd VMs, a Debian guest named `atlas` and an Ubuntu
guest named `boreal`. Use only the [example inventory and SSH overrides](../README.md#disposable-systemd-hosts).
The commands below assume verified SSH aliases `debian-lab` and `ubuntu-lab`
and the administrative test account `observer`. Run from the repository root.
Destroy the VMs afterwards. Do not copy their review records into real inventory.

## Stage and review

1. Run the disabled smoke test twice. Check that `sudo systemctl start
   hermes-sysops` fails on each guest without the root-owned policy, then
   run `sudo systemctl reset-failed hermes-sysops`.
2. Run the [admission matrix](README.md#test-the-staged-inventory) with the
   staged profile. Check the inference, tool, download and reply counts.
   Seed a [synthetic memory](installation.md#preserve-state-across-releases)
   and record its checksum for comparison after each change.
3. Run the following helper once per fresh VM. It installs python3-aiohttp,
   trusts a temporary test certificate on the guest and starts a separate
   fixture as `observer` on loopback port 18443. A **lab-only** drop-in
   limits the gateway to localhost on guests with systemd IP filtering and
   runs the diagnostic probe inside the unit before each start. Keep the
   test network isolated independently.

```sh
sh tests/setup_gateway_lab.sh atlas observer@debian-lab
sh tests/setup_gateway_lab.sh boreal observer@ubuntu-lab
```

The helper checks invalid credentials on both model routes and synthetic
502 and 503 errors. These fixed responses exercise the test environment.
They cannot verify a deployed proxy or provider. For a real deployment,
follow the separate [error review](profile.md) and [service instructions](../README.md#gateway-service).

## Activate only the lab

After these checks pass, use the loopback overrides with the example
credentials. Limit both commands to the named guests. Never enable the
example bot on a real server.

```sh
apply_lab() {
    ansible-playbook -i examples/inventory.yml -i "$HOME/hermes-lab.yml" \
        -i tests/gateway-lab.yml site.yml --limit atlas,boreal "$@"
}
check_lab() {
    for guest in observer@debian-lab observer@ubuntu-lab; do
        ssh "$guest" 'systemctl show hermes-sysops -p MainPID -p NRestarts
            sudo journalctl -b -u hermes-sysops -o cat --no-pager | grep "SysOps sandbox checks passed"' || return 1
        ssh "$guest" 'python3 -' < tests/check_gateway.py || return 1
    done
}
apply_lab
check_lab
apply_lab
check_lab
```

- Expect enabled, active units, a passing diagnostic probe, zero TCP
  listeners owned by `hermes` and a threaded reply through the real gateway.
  The test waits for WebSocket authentication and checks that an authorized
  human's DM and a longer username cause no inference or replies.
- Expect zero changes and unchanged PIDs on the second apply. Run
  `apply_lab -e '{"hermes_sysops_human_ids":["exampleoperator","secondoperator"]}'`
  and repeat `check_lab`. Expect one restart handler, new PIDs and unchanged
  memory. Restore the original inputs with `apply_lab`.
- Reboot both VMs. Check that `/proc/sys/kernel/random/boot_id` changed,
  then repeat `check_lab` without running Ansible or logging in as the service
  account. Rerun `apply_lab` and expect zero changes.

## Refusal and shutdown

On each disposable guest, stop the service before each case. Use the
administrator account for service control. Restore the exact fixture after
each attempt and clear the failed state before continuing.

- Save a private copy of `.hermes/.env` as `hermes`, remove the
  `SYSOPS_LITELLM_API_KEY` line and try starting the unit. Repeat separately
  with an empty JSON object in a new `.hermes/pairing/mattermost-approved.json`.
  Never overwrite existing pairing data.
- Start a temporary listener as the test account with the following command.
  Confirm it is active, try starting the gateway, then stop the temporary
  unit. Repeat with `socket.socket(socket.AF_INET6)` and `::1`.

```sh
sudo systemd-run --unit=sysops-test-bind -p User=hermes /usr/bin/python3 -c \
  'import socket,time; s=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(); time.sleep(90)'
```

Each start must fail with `ExecMainStatus=78`. With all fixtures restored,
start the unit and repeat the messaging probe. Finish by running the disabled
smoke playbook twice. Check that the policy is absent, the unit stays
inactive and the second run makes no changes. Repeat the
[patch integrity checks](README.md#patch-integrity) before upgrading.
