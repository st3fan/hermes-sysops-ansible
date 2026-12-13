# Mattermost admission probe

[Hermes v1.0.3](https://github.com/NousResearch/hermes-agent/releases/tag/v1.0.3) can keep an authorized channel user out of DMs with a group-only grant. **Keep deployment blocked.** The same build treats a longer username beginning with the bot's name as an explicit mention. A passing probe reproduces both behaviors.

## Reproduce

Run from this repository with curl, tar, shasum, uv and CPython 3.14. Use a fresh source tree and a separate process for each policy so cached configuration, pairing and sessions cannot leak between cases. The download and installation need network access. The probe uses synthetic events and local test doubles.

```sh
set -eu
pin=0d1146454c1f98757ec420f14ab480c29dc8367e
scratch=$(mktemp -d)
curl -fsSL "https://codeload.github.com/NousResearch/hermes-agent/tar.gz/$pin" -o "$scratch/source.tgz"
(cd "$scratch" && echo "af15062fb9c3293e88c627da76b5e621ded98c222b14d462450c0246f9f1eb13  source.tgz" | shasum -a 256 -c -)
tar -xzf "$scratch/source.tgz" -C "$scratch"
src="$scratch/hermes-agent-$pin"
(cd "$src" && uv sync --frozen --no-dev --python 3.14)
for mode in baseline disabled mixed group; do
    "$src/.venv/bin/python" -I tests/mattermost_admission.py "$mode"
done
```

Remove the temporary directory when done. If GitHub regenerates the archive with different bytes, verify its contents against the pinned Git tree before changing the digest. The probe loads `config.yaml` and gateway environment settings in a temporary home. Following the [upstream admission test](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/tests/gateway/test_mattermost_native_admission.py), it injects WebSocket posts into the real adapter and runs the gateway's authorization and session admission. Each admitted agent turn makes one in-memory HTTP inference request and calls a stub tool. The test captures outgoing Mattermost posts and checks the positive reply's thread root. It waits for adapter tasks to finish before reading counters.

## Results at this revision

Each cell shows **inference requests / tool calls / reply posts** per event. The same results were observed in disposable Debian 13 and Ubuntu 24.04 ARM64 containers as a non-root user (CPython 3.14.9, uv 0.13.5) and on macOS ARM64 (CPython 3.14.10, uv 0.13.7). Containers provide test environments only. No live gateway connection, real provider, shell tool, service installation or systemd boot was tested.

| Event | baseline | disabled | mixed | group |
| --- | --- | --- | --- | --- |
| Authorized private-channel mention | 1/1/1 | 1/1/1 | 1/1/1 | 1/1/1 |
| Same human in a DM, plain, mentioned or with a file | 1/1/1 | 1/1/1 | 1/1/1 | **0/0/0** |
| Other channel, bot, unknown user or unknown DM | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| No mention, unmentioned thread reply or unrelated bot name | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| Longer username sharing the bot's prefix | 1/1/1 | 1/1/1 | 1/1/1 | **1/1/1** |

- `baseline` sets `MATTERMOST_ALLOWED_USERS=human`.
- `disabled` adds `mattermost.dm_policy: disabled` to the baseline.
- `mixed` also sets `mattermost.group_allow_from: [human]`.
- `group` removes `MATTERMOST_ALLOWED_USERS` from the mixed case. The DM with a file also produces zero attachment fetches in this mode.

## Why the group grant works

The [adapter](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/plugins/platforms/mattermost/adapter.py#L607-L663) skips mention and channel checks for DMs. The [gateway](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/gateway/authz_mixin.py#L895-L963) accepts platform-wide user grants and prior pairing approvals independently. With no broader grant, it checks [group and DM senders separately](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/gateway/authz_mixin.py#L677-L719). The [DM policy](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/gateway/authz_mixin.py#L989-L1002) suppresses pairing for unauthorized DMs. It cannot revoke an existing authorization.

For a clean profile, use this candidate in `config.yaml` alongside the channel and mention settings in the probe. Substitute approved human IDs.

```yaml
mattermost:
  group_allow_from: [human]
  dm_policy: disabled
```

Before activation, check the effective configuration, including inherited environment, `.env` and existing pairing state. Reject broader platform or gateway grants, allow-all flags, wildcards, DM grants, free-response channels and missing IDs. Never silently discard pairing data. The group key is a [shared loader setting](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/gateway/config_loader.py#L219-L232). Retest this behavior on every pin change.

## Remaining decision

The [mention check](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/plugins/platforms/mattermost/adapter.py#L550-L570) uses substring matching. In the fixture, `@resident-two` wakes `@resident`. Require a regression test with zero calls for this case before activation. Prefer a verified upstream fix. Choosing distinct bot names reduces accidental overlaps but cannot guarantee exact mentions.

A server-side policy would require administrative control and separate end-to-end evidence. A filtering service would add another credential holder and operational dependency. A custom [pre-dispatch hook](https://github.com/NousResearch/hermes-agent/blob/0d1146454c1f98757ec420f14ab480c29dc8367e/gateway/run_inbound_hooks.py#L127-L160) can skip a turn, but exceptions allow processing to continue. Do not use it as the sole enforcement mechanism. Seek approval before adding a service or maintaining a patched build.

## Native installation

The [role](../roles/hermes_sysops/tasks/install.yml) verifies the pinned
installer in the checkout and runs its `venv` stage as `hermes`. It builds
the same frozen core environment as this probe, without the full installer's
application builds or profile setup. See the [installation checks](installation.md).

## Test the staged inventory

Run the [systemd smoke test](../README.md#disposable-systemd-hosts) on
fresh guests with only example credentials. Use the lab SSH destinations
below as placeholders. Run each check from the repository root. The first
command reads the effective policy and exercises the installed adapter's
mention filter offline. The second uses the staged configuration in a fresh
temporary profile. Run both independently even when the first fails.

```sh
verify_policy() {
    ssh "$1" "sudo -Hu hermes sh -ec 'cd /var/lib/hermes &&
      export HERMES_HOME=/var/lib/hermes/.hermes HERMES_DISABLE_LAZY_INSTALLS=1 &&
      exec current/.venv/bin/python -I - verify $2 exampleprivatechannel \
      exampleoperator https://chat.example.invalid'" \
      < roles/hermes_sysops/files/check_mattermost.py
}
verify_events() {
    ssh "$1" "sudo -Hu hermes sh -ec 'cd /var/lib/hermes &&
      exec current/.venv/bin/python -I - $2'" < tests/mattermost_admission.py
}

verify_policy observer@debian-lab atlas
verify_events observer@debian-lab atlas
verify_policy observer@ubuntu-lab boreal
verify_events observer@ubuntu-lab boreal
```

The staged tests simulate an outbound WebSocket, verify the authentication
challenge and inject synthetic events. HTTP calls, model turns and tools
are test doubles. Both a top-level mention and a mentioned thread reply must
produce one turn and one post in the correct thread. The other events must
produce zero calls and posts. Rejected files must cause zero downloads.
The original four modes above characterize the unmodified source. The
inventory modes **require** the longer username to be rejected.

The role runs the checker in `stage` mode. It verifies the strict effective
policy without authorizing startup. The `verify` mode additionally checks
exact mentions. Do not enable the gateway if either check fails. Repeat
against the same effective environment before startup and after upgrades.

For negative tests on disposable profiles, repeat the verifier with
`MATTERMOST_ALLOWED_USERS`, `GATEWAY_ALLOWED_USERS`, either allow-all flag or
`MATTERMOST_FREE_RESPONSE_CHANNELS` set. Each must fail in stage mode too.
Repeat with a fixture `mattermost-approved.json` in each of `pairing/` and
`platforms/pairing/`. Provisioning must stop and preserve each file. The
gateway does not need a home channel for event replies. Setting one caused
a warning post on a rejected DM in this test.
