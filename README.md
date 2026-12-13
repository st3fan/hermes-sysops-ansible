# Hermes SysOps with Ansible

Prepare a Linux host to answer operational questions in a private Mattermost
channel through its own unprivileged Hermes agent. See the [objective](OBJECTIVE.md)
and [technology policy](TECHNOLOGY.md).

**Current scope** — `site.yml` provisions a dedicated system account and installs
the native Hermes CLI. It writes a host persona, LiteLLM configuration and
private inference key. It stages the bot token separately and leaves the
gateway stopped. The role includes a [pinned adapter patch](tests/README.md).
Activation still requires the [provider error checks](tests/profile.md) and
separate approval.

## Try the example

Run from the repository root with Ansible Core. The example contains three
fictional hosts, reserved domain names and dummy secrets. Use the validation tag
to stay offline. Without it, the playbook installs software and writes both credentials.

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

## Native installation

Use an SSH account with Ansible privilege escalation on a Debian or Ubuntu
systemd host. The role supports the upstream Linux x86-64 and ARM64 toolchain
layouts. The installation needs APT, GitHub and Python package downloads.
Only use approved targets. After validation, install on one disposable guest
with the following command.

```sh
ansible-playbook -i "$HOME/hermes-private/hosts.yml" site.yml --limit atlas
```

Check mode skips the unprivileged installation and profile tasks. Use a disposable VM
for a full installation test.

Ansible uses root for OS packages and account provisioning. It checks existing
identities and paths before adopting them. The `hermes` account has a locked
password, `/usr/sbin/nologin`, a private primary group, no supplementary groups
and a `0700` home. The checks assume the usual Debian and Ubuntu system UID/GID
range below 1000. If a check fails, inspect the conflict before retrying. Do not
remove existing user data to force a match.

The unprivileged account fetches the selected tag and checks the commit,
tracked files and installer digest before building the CLI. It applies a
[reviewed patch](roles/hermes_sysops/files/mattermost.patch) to the
Mattermost adapter as `hermes`. This is the only permitted change to tracked
source. The role verifies SHA-256 digests of the upstream adapter, patch and
result and accepts an already patched file on subsequent runs. The build uses
the upstream installer’s Python bootstrap stage and the frozen core dependency
set. A temporary profile and disabled lazy plugin installs keep the CLI check
away from persistent memory. Only a verified release becomes `current`.

| Path under `/var/lib/hermes` | Contents |
| --- | --- |
| `.hermes/` | Persistent host profile, memory and skills |
| `releases/<commit>/` | Git checkout, build tools and Python environment |
| `current/.venv/bin/hermes` | Selected CLI, to be run only as `hermes` |

To change versions, review the tag, commit, installer and all three adapter
digests in the [role defaults](roles/hermes_sysops/defaults/main.yml).
Check that the bootstrap still supplies the expected uv version. Compare the
upstream admission logic with the patch and repeat the complete event matrix
before deploying. Retire the patch only after verifying equivalent behavior.
Reapply the playbook with the reviewed pins. Prior releases are retained for
explicit rollback. The agent can write its own files, so never invoke the
installed CLI as root. Source checks do not attest to the entire virtual
environment or prevent later changes by the account.

## Private observer profile

The inventory alias names the machine in `SOUL.md`. Use a simple hostname
such as `atlas`, with letters, digits, dots, underscores or hyphens and an
alphanumeric first character. The bot identity may differ. The persona asks
for dated local observations and forbids intervention. It cannot constrain
the account's permissions.

Ansible writes four files as `hermes` in `/var/lib/hermes/.hermes`, mode
`0600`. The role refuses links and existing files without its management
header. Inspect conflicts manually before adopting an existing profile.
Reapplying replaces managed files, including manual edits, and preserves
the contents of `memories/` and `skills/`. Both directories are private
(`0700`). Use a dedicated, clean profile to avoid inherited credentials,
plugins and account state.

- `SOUL.md` identifies the host and gives reporting instructions.
- `config.yaml` selects the local terminal and one named Chat Completions
  provider with no fallback. Use an HTTPS LiteLLM API base such as
  `https://models.example.invalid/v1` and a model with at least 64,000
  tokens of context for this pin. Avoid dollar signs in the model and URL
  because Hermes expands environment references. Built-in operational
  memory is enabled. User profiling and automatic background review are off.
- `.env` holds `SYSOPS_LITELLM_API_KEY` and disables lazy installs. Use a
  bearer key made of letters, digits, `.`, `_`, `~`, `+`, `/` or `-` with
  optional trailing `=` padding. Rotate it by changing private inventory
  and reapplying. Ansible suppresses template output and diffs.
- `mattermost.env` holds the bot token and server URL separately from the
  environment loaded by the CLI. The file is inert until explicitly loaded.
  The token follows the same format as the inference key. Use an HTTPS
  server name with an optional port and simple base path.

The local shell runs as the same user and can read both credentials. Local memory
and skill descriptions may enter model requests. Store only sanitized
observations. Verify that LiteLLM and any proxy keep credentials out of
error responses before enabling any agent. Never use a live key for testing.

## Mattermost staging

Use one private channel ID, explicit human user IDs and a distinct bot for
each host. The role renders group-only authorization, disabled DMs, mandatory
mentions, no bot admission and threaded replies. It omits the home channel
because a rejected DM can otherwise trigger a warning post there.

The patched adapter accepts only private channel events with the configured
ID. Its authenticated username must match the inventory identity. Address it
as `@atlas status` or `Hi @atlas, status`. The name is case insensitive.
Start the mention at the beginning of the message or after whitespace.
Follow it with whitespace, the end of the message or one of `, : ! ? ;`.
A period, hyphen or underscore can be part of a longer username. An ID,
email address or partial name cannot activate the bot.

An otherwise eligible mention requires one Mattermost user lookup. The
adapter drops the post before attachment downloads or dispatch if the
sender ID is outside the explicit human list, the lookup fails, the
returned ID differs or the account is marked as a bot. Confirm the bot
can read these account records during the isolated integration test.

The offline check loads the rendered settings as `hermes` and rejects
competing authorization, unexpected configuration and existing Mattermost
pairing files. Review conflicts manually. Never delete pairing state to
force a successful run. Never source an account-writable file as root.

Provisioning does not establish messaging safety. The [admission tests](tests/README.md)
include an explicit pre-activation check. Keep the gateway stopped until it
passes, the full event matrix passes, and the deployed permissions, bot
identities, channel privacy and LiteLLM error handling have been verified.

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

Run the following twice. The second inventory overrides connection details
while keeping the example's synthetic inputs. This test **installs Hermes**
and needs an administrative SSH account on both disposable guests.

```sh
ansible-playbook -i examples/inventory.yml -i "$HOME/hermes-lab.yml" \
  tests/systemd.yml --limit atlas,boreal
```

Expect changes on the first run and zero on the second. The test checks home
permissions, the selected revision, background processes and listening sockets.
Reboot the guests from their VM consoles and repeat the test. No gateway
should start. See [installation checks](tests/installation.md) for failure and
state preservation cases. Run the [two-host profile tests](tests/profile.md)
on fresh guests with synthetic inventory.
