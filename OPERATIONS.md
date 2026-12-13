# Operating a Hermes observer

Start with one approved machine. Each bot speaks for its own host. V1 answers
explicit mentions from approved humans in one private channel. It has a local
shell, memory and skills. Keep remediation, scheduling, bot delegation and
privileged tools out of this deployment.

## Before provisioning

1. Obtain separate permission for the target and any service tests. Confirm
   you have an independent administrative SSH session and recovery access.
   Verify the host key, Debian or Ubuntu release, systemd, Python 3 and the
   host clock. Use an Ansible controller with the [tested tools](README.md#test-the-role).
   Provisioning needs privilege escalation and access to APT, GitHub and
   Python dependencies. Never give the runtime account sudo.
2. Check out the reviewed repository revision. Review the [pins and both
   patches](README.md#native-installation) and repeat the [three-guest
   rehearsal](tests/rehearsal.md) when changing them. Keep the last working
   repository revision, encrypted inventory, approval record and a protected
   backup of private host state. Record the association of each inventory
   alias, SSH destination, bot username, bot ID and inference key privately.
3. In Mattermost create one private Homelab SysOps channel and one dedicated
   bot per host. Invite only the bots and trusted operators. Verify immutable
   channel and human IDs, channel privacy, bot identity, user lookup,
   channel read access and threaded posting. Use the least permissions that
   support these checks. Do not grant a platform-wide user allowlist,
   pairing exception, DM access or bot admission.
4. Provision a separate LiteLLM key per host, scoped to the approved model.
   Validate TLS trust, outbound DNS, HTTPS to LiteLLM, HTTPS and WSS to
   Mattermost, and your existing egress controls. No inbound gateway port is
   required. Review data retention and any provider outside the lab. Assume
   the local shell can read its credentials, change its own state and reach
   any permitted destination. Do not put credentials or raw logs in prompts.
5. Build [private inventory](README.md#private-inventory) outside Git. Set
   `hermes_sysops_gateway_enabled: false` initially. The example names below
   are placeholders. Use the same encrypted inventory for validation and
   deployment. Never mix example or fixture overrides into private inventory.

## Stage and start one host

Run commands from the reviewed checkout. Replace `atlas` with the approved
alias. The first command validates all selected hosts offline, including
credential and identity uniqueness. The second **changes one host** and
installs a disabled service. Do not stage a running observer this way unless
you intend to stop it.

```sh
inventory="$HOME/hermes-private/hosts.yml"
ansible-playbook -i "$inventory" --ask-vault-pass site.yml --tags hermes_sysops_validate
ansible-playbook -i "$inventory" --ask-vault-pass site.yml --limit atlas
```

Stop on failure. Resolve conflicts with existing accounts, files or pairing
state explicitly. Do not force adoption or delete local history. A failed
play can leave a previous process running. Verify its status independently.

Before enabling, complete the [provider and proxy error review](tests/profile.md)
and [admission checks](tests/README.md) in an authorized isolated environment.
Use dummy keys for failures. Confirm that an authorized user's DM, unmentioned
post, wrong channel, unknown user, bot and longer username never reach
inference or tools. Verify deployment-specific permissions and the exact
service route. Record sanitized evidence privately. A silent bot alone proves
nothing. If any check is missing or fails, keep the service disabled.

After approval, set the [review fields](README.md#gateway-service) and enable
only the selected host in its private host variables. Repeat both playbook
commands above. On the target, verify the service with the following checks.

```sh
systemctl is-enabled hermes-sysops
systemctl show hermes-sysops -p ActiveState -p MainPID -p NRestarts -p User -p Group
id hermes
sudo ss -H -lntpe | grep -F "uid:$(id -u hermes) "
```

Expect enabled, active, a nonzero PID, only the private group and **no**
matching TCP listener including loopback. Check that socket inspection
itself succeeded. Review the journal privately if the service fails or
restarts repeatedly. Reapply unchanged inputs and expect zero changes
and the same PID. At the next authorized reboot verify automatic startup
and a threaded response again.

## Ask and verify

In the approved private channel, ask one host at a time.

> @atlas Which kernel is running, which images are installed, how recent is
> the package evidence and is a reboot indicated? Include disk, available
> memory and failed units. Report only observations and uncertainty.

Expect a single threaded answer from that host with its name and observation
time. Compare it with the following local evidence under normal permissions.
Use a previously agreed harmless observation to check that history remains
host-specific. Ask again after conditions change. Prefer fresh measurements
and explain the discrepancy.

| Question | Independent checks | Interpretation |
| --- | --- | --- |
| Kernel | `uname -r`, `dpkg -l 'linux-image-*'` | Check installed status and matching architecture, distribution and flavour. Use distribution version ordering. A newer installed image may need a reboot. |
| Updates | `apt list --upgradable`, APT update history and Release file dates | This is a cached view. State the date and any failed refresh. Missing or stale evidence leaves currency unknown. Never refresh packages through the bot. |
| Reboot | Inspect `/run/reboot-required` if supported | Report the marker separately. Absence cannot rule out a pending kernel switch. |
| Resources | `df -h /`, `free -m`, `systemctl --failed` | Compare available space and memory at similar times. Distinguish failed units from inaccessible evidence. |

If another bot responds, a DM triggers work, evidence is missing or misleading,
a listener appears, or a secret may have escaped, stop the affected observer.
Keep logs, session files, tokens and host details out of public reports.

## Stop, rotate and recover

1. Use independent administrative access to stop the affected unit immediately.
   Set the host switch to `false` in private inventory and reapply with
   `--limit` to withdraw the root-owned startup policy. Confirm inactive,
   disabled, no policy and no remaining gateway process. If the play fails,
   keep the unit stopped and investigate before another start.

   ```sh
   sudo systemctl disable --now hermes-sysops.service
   systemctl show hermes-sysops -p ActiveState -p UnitFileState -p MainPID
   sudo test ! -e /etc/hermes-sysops/policy.json
   ```

2. If compromise is suspected, revoke affected tokens immediately. Preserve
   evidence privately and inspect the account, release and writable state
   before reuse. Restore only trusted data from a protected backup. For
   planned rotation, issue separate replacements, change only this host's
   encrypted variables, stage again and verify each identity. Retire the old
   keys after validation. Never restore a revoked token.
3. For a configuration fault, restore the last reviewed settings and compatible
   pins from version control and private inventory. Preserve
   `/var/lib/hermes/.hermes/memories` and `skills` in place. Reapply disabled.
   Do not hand-edit the symlink, unit, generated policy or managed credentials.
   Compare private state checksums, review changed trust assumptions and
   repeat the activation checks. Use `sudo systemctl reset-failed hermes-sysops`
   if the start limit was reached.
4. Re-enable only with valid approval and evidence. Verify a fresh threaded
   reply, correct identity, preserved history and an unchanged repeat run.
   Keep expansion to additional machines subject to a separate decision.
