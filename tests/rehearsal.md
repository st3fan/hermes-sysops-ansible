# Three-guest observer rehearsal

Use only fresh disposable guests, verified SSH keys and the built-in dummy
credentials. The test installs a local certificate authority on each VM and
adds a test-only systemd drop-in. It reboots the guests, creates a deliberate
failed unit and removes a dummy credential. Destroy the guests afterwards.

## What this exercises

Each guest runs the pinned Hermes process as `hermes` under the role's unit.
An independent fixture on each guest simulates Mattermost over HTTPS/WSS and
a Chat Completions endpoint on loopback. The controller delivers the same
private-channel post with the same ID to all three adapters. Each fixture
checks its own bot token and model key. The controller counts inference
requests, tool requests and threaded replies. Peers must stay idle.

The scripted provider checks the host's memory marker in the request and
rejects the other two markers. It requests **one fixed terminal command**.
Hermes actually executes the lab probe in its service environment. Only its
structured output goes into the scripted reply. Neither the post nor the
returned data can choose a command. No diagnostic helper is installed by the
role. This comparison exercises message delivery and evidence collection.
It cannot establish that a model will select appropriate tools, interpret
untrusted content safely or answer well.

## Reproduce

Use the [disposable host instructions](../README.md#disposable-systemd-hosts).
Add a third SSH destination for `cirrus` to the external connection inventory.
Create matching SSH aliases `atlas`, `boreal`, `cirrus` for the verified
guests. Each guest must have the corresponding short hostname and an
administrative test account named `observer` with noninteractive sudo.
Use normal Python with assertions enabled. Keep all output private.

```sh
lab() {
    ansible-playbook -i examples/inventory.yml -i "$HOME/hermes-lab.yml" "$@"
}
active_lab() {
    lab -i tests/gateway-lab.yml site.yml "$@"
}
lab site.yml --syntax-check
lab site.yml --tags hermes_sysops_validate
ansible-lint --offline
python3 tests/test_inventory.py
lab tests/systemd.yml
lab tests/systemd.yml
sh tests/prepare_rehearsal.sh
active_lab
python3 -B tests/rehearse.py
```

Check every recap for the expected hosts. The second smoke run must show
zero changes. The preparation script runs the [admission matrix](README.md)
on each disabled profile, sets up the [loopback services](service.md), checks
dummy error handling and tests synthetic kernel cases. It seeds one
host-specific memory per machine. Stop if any step fails. The lab review
values cannot be reused outside this environment.

### Change one observation and test persistence

Record each unit's `MainPID`, the guest boot ID from
`/proc/sys/kernel/random/boot_id` and the memory digests printed at preparation.
Change the current location for one host without changing memory. Create one
temporary failed service on another guest to check a nonzero result.

```sh
ssh observer@atlas "sudo sed -i '1s/^blue$/green/' /etc/hermes-sysops/location"
ssh observer@cirrus 'sudo systemd-run --unit=rehearsal-failure /usr/bin/false'
active_lab
python3 -B tests/rehearse.py --changed
```

Require zero changes, stable PIDs, one failed test unit on `cirrus`, and the
green observation on `atlas` despite its old blue memory. Reboot the three
guests from the VM console or administrative session. Confirm new boot IDs
and active units before any Ansible run. Check the current boot's service
journal for `SysOps sandbox checks passed`. Run
`python3 -B tests/rehearse.py --changed` again. The transient failed unit
should be gone.

### Rehearse a targeted stop and recovery

Only on the disposable `atlas` profile, simulate missing credentials after
stopping the service. Keep the other guests running.

```sh
ssh observer@atlas 'sudo systemctl disable --now hermes-sysops'
ssh observer@atlas 'sudo -Hu hermes sed -i "/^SYSOPS_LITELLM_API_KEY=/d" /var/lib/hermes/.hermes/.env'
ssh observer@atlas 'sudo systemctl start hermes-sysops'
```

The start must fail with `ExecMainStatus=78`. If it starts, stop immediately
and investigate. Restore the reviewed dummy profile while disabled.

```sh
ssh observer@atlas 'sudo systemctl reset-failed hermes-sysops'
active_lab --limit atlas -e '{"hermes_sysops_gateway_enabled":false}'
ssh observer@atlas 'sudo test ! -e /etc/hermes-sysops/policy.json && systemctl show hermes-sysops -p ActiveState -p UnitFileState'
```

Confirm inactive, disabled and unchanged memory checksums. Restore the
approved fixture settings and verify that peer PIDs stayed the same.

```sh
active_lab --limit atlas
python3 -B tests/rehearse.py --changed
```

## Recorded results

Disposable ARM64 guests ran Hermes v1.0.3 with both repository patches and
Ansible Core 2.22.1. The cold installs ran in two groups by distribution.
All subsequent fleet checks used all three guests. Counts below are from
these disposable images and their cached package lists.

| Guest | OS | First install changes | Repeat changes | Running image also installed | Cached upgrades | Reboot marker |
| --- | --- | ---: | ---: | --- | ---: | --- |
| atlas | Debian 13 | 16 | 0 | 6.12.121+deb13-arm64 | 0 | absent |
| boreal | Ubuntu 24.04 | 16 | 0 | 6.8.0-147-generic | 139 | absent |
| cirrus | Debian 13 | 16 | 0 | 6.12.121+deb13-arm64 | 0 | absent |

The oldest available InRelease file on each guest was over 24 hours old.
This is a conservative **test heuristic**. Repository timestamps do not
establish a successful local refresh. Neither zero cached upgrades nor a
missing reboot marker establishes that a machine is current. Separate
synthetic inputs covered a newer same-flavour installed image, a different
flavour, missing or future timestamps, unavailable update evidence and an
empty installed set. No real kernel or package change was needed.

- Playbook syntax, offline lint, Ruff and all four inventory tests passed.
  Verbose Ansible output and diffs contained no dummy credential strings.
- All 30 isolated admission cases per host passed. Each of three positive
  cases produced one inference, tool call and threaded reply. The other
  27 produced none, including authorized-user DMs. These counts come from
  the instrumented adapter test. The running gateway also rejected a DM
  and a prefix collision before inference.
- Each addressed gateway requested the terminal once and returned a report
  in the expected thread. Peer counters stayed unchanged. Kernel inventory,
  cached upgrades, reboot marker and failed-unit count matched independent
  readings. Disk and available memory matched within 64 and 256 MiB
  respectively to allow for sampling at different times.
- The test's restricted file was unreadable. The probe reported the denial
  and discarded the untrusted instruction. Neither canary appeared in the
  successful model requests, the marker file was absent and the service
  ran without additional groups, privileges or capabilities. No TCP
  listener under the gateway account was observed.
- After the location changed, the report reflected the new value even
  though memory still contained the old one. The temporary failed unit
  appeared in the count. An unchanged enabled apply retained all three
  PIDs. Each guest started its gateway on a new boot and the temporary
  failure cleared.
- Removing the dummy inference key blocked startup with status 78.
  The disabled repair restored the profile and withdrew the policy.
  Re-enabling only `atlas` restored threaded answers. The other two
  processes retained their PIDs and all three memory digests matched.
  The comparison passed on all three guests at baseline, after the change,
  after reboot and after recovery.

The first repeat exposed a test error. Clearing the fixture's previous
report changed its status object even when no requests occurred. Comparing
the three activity counters directly fixed the assertion. Repeated
negative events then passed.

**Untested** — a shared Mattermost server, actual channel permissions,
real LiteLLM and proxy errors, independent model judgment, live key rotation,
production hosts and x86-64. Keep the separate [operator checks](../OPERATIONS.md)
and live pilot approval in place.
