"""Exercise the public playbook on synthetic inventory without connecting to hosts."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "inventory.yml"


class InventoryTests(unittest.TestCase):
    def play(self, *, shared=None, host=None, limit=None, error=None):
        inventory = yaml.safe_load(EXAMPLE.read_text())
        group = inventory["hermes_observers"]
        group["vars"].update(shared or {})
        target = group["hosts"]["boreal"]
        for key, value in (host or {}).items():
            if value is None:
                target.pop(key)
            else:
                target[key] = value

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hosts.yml"
            path.write_text(yaml.safe_dump(inventory))
            args = [
                "ansible-playbook",
                "-i",
                str(path),
                "site.yml",
                "--tags",
                "hermes_sysops_validate",
                "--diff",
                "-vvv",
            ]
            if limit:
                args.extend(["--limit", limit])
            result = subprocess.run(
                args,
                cwd=ROOT,
                env={**os.environ, "ANSIBLE_NOCOLOR": "1"},
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=60,
                check=False,
            )

        output = result.stdout
        if "synthetic-" in output:
            self.fail("A synthetic credential appeared in Ansible output")
        self.assertNotIn("ESTABLISH SSH CONNECTION", output)
        if error:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(error, output)
        else:
            self.assertEqual(result.returncode, 0, output)
            unchanged = re.findall(
                r"^(\w+)\s+: ok=\d+\s+changed=0\s", output, re.MULTILINE
            )
            self.assertCountEqual(unchanged, [limit] if limit else group["hosts"])

    def test_gateway_review(self):
        review = yaml.safe_load((ROOT / "tests/gateway-lab.yml").read_text())[
            "hermes_observers"
        ]["vars"]
        self.play(shared=review)
        self.play(
            shared={"hermes_sysops_gateway_enabled": "false"}, error="YAML boolean"
        )
        self.play(
            shared={"hermes_sysops_gateway_enabled": True},
            error="Gateway activation requires",
        )
        for field, value in [
            ("evidence", ""),
            ("litellm_errors", "failed"),
            ("proxy_errors", None),
            ("model", "other-model"),
            ("commit", "other-release"),
            ("litellm_url", "https://elsewhere.invalid"),
            ("admission", "failed"),
            ("mattermost_url", "https://elsewhere.invalid"),
            ("channel_id", "anotherchannel"),
        ]:
            with self.subTest(field=field):
                override = {**review["hermes_sysops_gateway_review"], field: value}
                self.play(
                    shared={**review, "hermes_sysops_gateway_review": override},
                    error="Gateway activation requires",
                )

    def test_repeat_and_limit(self):
        self.play()
        self.play()
        # An excluded host can even have an unresolved secret reference.
        self.play(host={"vault_bot_token": None}, limit="cirrus")

    def test_shared_inputs(self):
        for key, value, message in [
            ("human_ids", [], "human user IDs"),
            ("human_ids", "*", "human user IDs"),
            ("human_ids", ["human", "*"], "human user IDs"),
            ("human_ids", [None], "human user IDs"),
            ("human_ids", {"operator": "test"}, "human user IDs"),
            ("channel_id", "", "channel ID"),
            ("channel_id", "*", "channel ID"),
            ("mattermost_url", "http://chat.example.invalid", "HTTPS"),
            ("mattermost_url", "https://chat.example.invalid:65536", "HTTPS"),
            ("mattermost_url", "https://chat.example.invalid/${HOME}", "HTTPS"),
            ("litellm_url", "https://user:synthetic-key@example.invalid", "HTTPS"),
            ("model", "  ", "model name"),
            ("model", "${SYSOPS_LITELLM_API_KEY}", "model name"),
            ("litellm_url", "https://example.invalid/${HOME}", "HTTPS"),
        ]:
            with self.subTest(key=key, value=value):
                self.play(shared={"hermes_sysops_" + key: value}, error=message)

    def test_host_inputs(self):
        for key, value, message in [
            ("hermes_sysops_identity", None, "bot identity"),
            ("hermes_sysops_channel_id", "other", "same Mattermost URL and channel"),
            ("hermes_sysops_identity", "ATLAS", "identities must be unique"),
            ("vault_bot_token", "", "nonempty bot token"),
            ("vault_bot_token", "synthetic-$HOME", "dotenv-safe"),
            ("vault_bot_token", "synthetic-token\nOTHER=bad", "dotenv-safe"),
            ("vault_bot_token", None, "nonempty bot token"),
            ("vault_litellm_key", " ", "nonempty bot token"),
            ("vault_litellm_key", "synthetic-$HOME", "dotenv-safe"),
            ("vault_litellm_key", "synthetic-key\nEXTRA=bad", "dotenv-safe"),
            ("vault_bot_token", "synthetic-atlas-token", "must be unique"),
            ("vault_litellm_key", "synthetic-atlas-key", "must be unique"),
            ("vault_litellm_key", "synthetic-boreal-token", "must be unique"),
        ]:
            with self.subTest(key=key, value=value):
                self.play(host={key: value}, error=message)


if __name__ == "__main__":
    unittest.main()
