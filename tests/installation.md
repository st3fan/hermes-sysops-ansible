# Native installation checks

Use the [disposable VM inventory](../README.md#disposable-systemd-hosts).
Only run these cases on throwaway guests. The fixture accounts and files
must be safe to discard. No Mattermost or LiteLLM access is needed.

From the repository root, define a shortcut for the lab playbook.

```sh
check_hermes_guests() {
    ansible-playbook -i examples/inventory.yml -i "$HOME/hermes-lab.yml" \
        tests/systemd.yml --limit atlas,boreal "$@"
}
```

## Reject a bad checksum

On fresh guests, copy the [release mapping](../roles/hermes_sysops/defaults/main.yml)
to a temporary file outside Git. Change one hex digit of `installer_sha256`
and run `check_hermes_guests -e @/path/to/bad-pin.yml`. Expect an integrity
failure on both hosts. The account and checkout can exist. Neither the build
tools nor a `current` link should have been created. Repeat without the
override and expect a successful installation.

## Preserve state across releases

On each fresh test installation, create two harmless fixtures as `hermes`
and record the checksums. Never use this fixture on a populated profile.

```sh
sudo -Hu hermes sh -ec '
    umask 077
    cd "$HOME/.hermes"
    mkdir -p memories skills/fixture
    set -C
    echo "observed $(hostname)" > memories/MEMORY.md
    echo "fixture $(hostname)" > skills/fixture/SKILL.md
    sha256sum memories/MEMORY.md skills/fixture/SKILL.md
'
```

Run `check_hermes_guests` again and require zero changes. To exercise an
explicit switch, save this previously tested revision outside Git as
`$HOME/hermes-previous.yml`. Use it only for this offline agent test.
Installing a missing release requires download access.

```yaml
hermes_sysops_release:
  tag: v1.0.2
  commit: "750c82d8c6ea29fe0d431cd71d4baef86692eb64"
  installer_sha256: "834210f073bf44b46d7831cb909287a5582de9dcad322c76e8fd7a70339faa39"
```

Run `check_hermes_guests -e "@$HOME/hermes-previous.yml"`, then
`check_hermes_guests` to restore the default. After each switch compare
both original checksums with the output on the same guest.

```sh
sudo -Hu hermes sh -ec '
    cd "$HOME/.hermes"
    sha256sum memories/MEMORY.md skills/fixture/SKILL.md
'
```

## Reject an unsafe account

On a disposable guest, create an empty test group with no permissions and
add the test account to it. Run the play again. It must fail before installing
software, identify the extra group membership and leave it unchanged.
Remove the test membership and confirm that the original checks pass.

## What this covers

The role checks typical privileged sockets, effective group membership,
Linux process capabilities and the system sudo policy. The smoke play checks
for gateway processes and account-owned listening sockets. A stopped gateway
does not establish message admission or service hardening. Review the
[Mattermost probe](README.md) before any activation.
