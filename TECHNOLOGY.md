# Technology

## Ansible delivery

Distribute a reusable role and a minimal example playbook in this Git repository. Use Ansible Core, YAML and Jinja templates. Run the playbook from an operator-controlled machine over SSH to Debian and Ubuntu hosts running systemd. Keep real inventory and credentials outside this public repository.

Prefer built-in modules, explicit file ownership and modes, and handlers that restart services only when needed. Use a reviewed, pinned upstream Hermes revision and verify the installation source. Avoid running a moving installer from the network. Keep upgrades explicit and preserve host history across repeated runs.

## Native service

Use the local terminal backend so diagnostics see the host's processes, packages and services without exposing host resources to a container.

- Ansible may escalate for provisioning. A root-owned systemd unit runs the gateway as the dedicated, unprivileged `hermes` user and group. Keep the unit and its policy outside the agent's writable paths.
- Give the account a private home at `/var/lib/hermes` with mode `0700`. Keep memory and skills local to that host. Render a shared `SOUL.md` with its identity, responsibilities and reporting conventions.
- Grant no sudo, extra capabilities, privileged MCP tools or supplementary groups such as `docker`, `lxd`, `disk`, `adm` or `systemd-journal`. Test systemd restrictions alongside the diagnostics they affect.
- Treat the persona as guidance. An unprivileged shell can still write to paths it owns, read accessible data and initiate network connections. Review actual permissions and data flows before enabling new tools.

## Messaging and inference

Use existing Mattermost and LiteLLM services. Give every host a distinct bot token and inference key through private inventory at runtime. Restrict credential files to the service account and suppress sensitive task output and diffs. Keep secrets out of memory, diagnostic reports and model prompts.

Initiate Mattermost connections from the gateway without adding an inbound listener. Only accept explicit mentions from authorized humans in the designated private operations channel. Reply in threads. Reject bots, other channels and direct messages, including DMs from authorized humans.

The [Hermes Mattermost guide](https://hermesagent.com/docs/user-guide/messaging/mattermost) exempts DMs from channel and mention filters. Require an independent way to block DMs before they trigger agent work. **Keep rollout blocked until this is verified** against the pinned version.

## Validation

Run `ansible-playbook --syntax-check` against the example playbook and `ansible-lint` locally. Use synthetic inventory and disposable systemd hosts to verify installation, service startup after reboot, effective permissions and a second run with no changes. Confirm that configuration updates preserve local memory.

In an isolated integration test, verify that an authorized mention produces a threaded reply. Check that an unauthorized user, an unmentioned message, a bot, another channel and a DM cannot trigger inference or tool use. Silence alone does not prove rejection.

Exact platform and dependency versions, the DM enforcement mechanism and CI hosting remain open.
