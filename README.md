# Hermes SysOps with Ansible

Prepare a Linux host to answer operational questions in a private Mattermost
channel through its own unprivileged Hermes agent. See the [objective](OBJECTIVE.md)
and [technology policy](TECHNOLOGY.md).

**Current scope** — the `hermes_sysops` role validates inventory on the controller.
It makes no remote changes, installs no software and starts no services. Keep
messaging disabled until the [mention check](tests/README.md) is resolved.

## Try the example

Run from the repository root with Ansible Core. The example contains three
fictional hosts, reserved domain names and dummy secrets. These checks work offline.

```sh
ansible-playbook -i examples/inventory.yml site.yml --syntax-check
ansible-playbook -i examples/inventory.yml site.yml --tags hermes_sysops_validate
ansible-playbook -i examples/inventory.yml site.yml --tags hermes_sysops_validate --limit atlas
```

Check the recap for the expected hosts and `changed=0`. A limit that matches no
hosts validates nothing. Run the full inventory check first to catch duplicates
across machines. A limited run compares only the selected hosts.

## Private inventory

Keep a separate inventory directory outside this repository. Use the
[example](examples/inventory.yml) as a guide. Put SSH connection settings in
that inventory and target the `hermes_observers` group. The role expects these
inventory variables.

| Variable | Value |
| --- | --- |
| `hermes_sysops_mattermost_url` | HTTPS server URL |
| `hermes_sysops_channel_id` | One private channel ID |
| `hermes_sysops_human_ids` | Nonempty list of allowed human IDs, without wildcards |
| `hermes_sysops_litellm_url` | HTTPS inference endpoint, including the API base path |
| `hermes_sysops_model` | Model name configured in LiteLLM |
| `hermes_sysops_identity` | Per-host bot username without `@`, unique ignoring case |
| `hermes_sysops_bot_token` | Per-host Mattermost bot token |
| `hermes_sysops_litellm_key` | Per-host LiteLLM key |

Keep shared settings in group variables. Supply separate secret values for
every host and service. For example, keep the two references in the example's
`vars` section, remove the inline dummy secrets and define `vault_bot_token`
and `vault_litellm_key` in each host's encrypted `host_vars/<host>.yml`.
Use `ansible-vault create` and pass `--ask-vault-pass` to the playbook.
The `vault_` prefix alone provides no encryption. Avoid printing inventory or
passing secrets on the command line.

The role compares the resolved inventory values under the playbook's default
linear execution. It cannot check account ownership, channel privacy, token
validity or model availability offline.

## Test the role

Use an isolated Python environment with Ansible Core, ansible-lint and PyYAML.
For example, create it outside the repository with `python3 -m venv`, activate it
and run `python -m pip install ansible-core ansible-lint PyYAML`.

```sh
ansible-lint --offline
python tests/test_inventory.py
```

The tests use synthetic inventory, exercise valid and invalid selections, and
check verbose diff output for exposed dummy secrets. The separate
[Mattermost probe](tests/README.md) requires a pinned Hermes checkout.

### Disposable systemd hosts

Boot fresh Debian 13 and Ubuntu 24.04 VMs with systemd, Python 3 and SSH.
Verify their SSH host keys. Create an external inventory such as
`$HOME/hermes-lab.yml` with just the connection overrides for the two guests.
Replace the reserved example addresses with their private lab addresses.

```yaml
hermes_observers:
  vars:
    ansible_user: observer
  hosts:
    atlas:
      ansible_host: 192.0.2.10
    boreal:
      ansible_host: 192.0.2.11
```

Run the following twice. The second inventory overrides the connection details
while keeping the example's synthetic inputs. The test play reads distribution
and service manager facts over SSH after validation.

```sh
ansible-playbook -i examples/inventory.yml -i "$HOME/hermes-lab.yml" \
  tests/systemd.yml --limit atlas,boreal
```

Expect both distributions, systemd, and zero changes or failures on each run.
Reboot only the disposable guests from their VM consoles, wait for SSH and
repeat the command. This checks connectivity and repeatability. Agent startup
and memory persistence will require an installed service.
