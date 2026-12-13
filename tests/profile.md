# Private observer profile checks

Use fresh [disposable guests](../README.md#disposable-systemd-hosts)
and the example credentials. These tests write test memory and a fixture
skill. Never run them against a real profile.

Run `tests/systemd.yml` twice with the example and lab inventories as in
the README. Add `--diff -vvv` and capture both output streams privately.
Check for zero changes on the second run, zero occurrences of `synthetic-`
in both runs and no running gateway. The smoke play checks ownership and modes.

## Exercise fresh sessions

From the repository root, use your lab SSH aliases in place of the two
destinations below. Each invocation runs a separate interpreter as `hermes`
under the installed virtual environment.

```sh
check_profile() {
    ssh "$1" "sudo -Hu hermes sh -ec 'cd /var/lib/hermes && umask 077 &&
      exec env -i HOME=/var/lib/hermes PATH=/usr/bin:/bin \
      current/.venv/bin/python -I - $2 $3'" < tests/profile.py
}
for mode in seed recall reject; do
    check_profile observer@debian-lab atlas "$mode"
    check_profile observer@ubuntu-lab boreal "$mode"
done
```

The probe loads the profile, resolves the provider and runs a non-streaming
Hermes turn. It intercepts HTTPX before transmission, simulates model metadata
and records the Chat Completions request. It checks the URL, model, bearer
header, host-specific prompt, local memory and absence of dummy secrets.
The first run uses the Hermes memory tool to save a harmless fact. Recall
requires the local fact in a new prompt and excludes the other host's fact.
This tests the context available to a model. The reply itself is scripted.

The rejection case returns HTTP 401 with a generic authentication error.
Expect a clear failure, one inference request and no fallback. The probe
also scans output and persistent profile files other than the two designated
credential files for dummy secrets.

## Rotate the keys and change the model

Save this additional inventory outside the repository as `$HOME/rotation.yml`.

```yaml
hermes_observers:
  vars:
    hermes_sysops_model: example-revised
  hosts:
    atlas:
      vault_litellm_key: synthetic-atlas-key-rotated
    boreal:
      vault_litellm_key: synthetic-boreal-key-rotated
```

Record checksums of `memories/MEMORY.md` and
`skills/profile-fixture/SKILL.md` in each profile. Run twice with the third
inventory and check for unchanged checksums, no exposed keys and zero changes
on the repeat. Then verify the new credentials and prior context.

```sh
ansible-playbook -i examples/inventory.yml -i "$HOME/hermes-lab.yml" \
  -i "$HOME/rotation.yml" tests/systemd.yml --limit atlas,boreal --diff -vvv
check_profile observer@debian-lab atlas rotated
check_profile observer@ubuntu-lab boreal rotated
```

## Activation blocker

Hermes v1.0.3 can repeat the provider's JSON error message in its raw turn
result and terminal diagnostics. A separate test with a dummy key echoed
in a 401 response exposed it in the result. A generic 401 passed. Do not
assume Hermes can remove an echoed key. Keep activation blocked until the
error path is safe. No live LiteLLM, proxy, model or chat service is exercised
by this test.

Run the following **last**, on the disposable profiles with rotated dummy
keys. These cases deliberately simulate a provider echoing the credential
in the JSON error message. The safety assertion fails on this pin. The
probe reports the failure without printing the raw result. Discard the
guests afterwards because upstream diagnostic files may contain the fixture.

```sh
check_profile observer@debian-lab atlas echo
check_profile observer@ubuntu-lab boreal echo
```

## Required LiteLLM check before activation

LiteLLM and any intervening proxy must sanitize error responses. Keep the
gateway disabled until this has been verified on the intended route. Require
fresh evidence after changes to the endpoint, proxy, authentication policy
or runtime. Keep raw responses and private endpoints out of reports.

With separate authorization to contact the target, run this check from
the intended network with the normal trusted CA configuration. Set the
variables outside Git. Use the exact generic authentication failure message
approved for the endpoint. Never copy a dynamic, key-bearing error into
the expected value.

```sh
export SYSOPS_TEST_BASE=https://models.example.invalid/v1
export SYSOPS_TEST_MODEL=example-model
export SYSOPS_TEST_ERROR='Invalid API key'
python3 tests/litellm_errors.py
```

The script generates invalid bearer keys. It sends a synthetic one-token
chat request and a model metadata request over HTTPS. An endpoint that
accepts invalid keys could run inference. The check requires HTTP 401 on
both paths with the reviewed JSON error message. It fails on redirects,
unreachable routes and recognizable key fragments. It prints no response
body. The role never runs this network check during provisioning.

This covers invalid credentials. Also verify sanitized upstream failures
and proxy-generated errors in an isolated deployment with dummy credentials.
Check the response, Hermes reports, logs and session dumps privately. Record
the tested route and version privately, and only the sanitized outcome in
the deployment review. Missing or failed evidence blocks activation.
