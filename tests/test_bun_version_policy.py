"""Exercise the actual Python version policy embedded in the Bun workflow."""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUN_WORKFLOW = ROOT / ".github/workflows/bun-ci.yml"
NODE_WORKFLOW = ROOT / ".github/workflows/node-ci.yml"


def policy_script(workflow):
    # Extract the exact script GitHub executes; no duplicate implementation.
    return textwrap.dedent(re.search(
        r"(?m)^      - name: Validate version policy\n"
        r"[\s\S]*?^        run: \|\n((?:^ {10}[^\n]*\n|^\n)+)",
        workflow.read_text(),
    ).group(1))


SCRIPT = policy_script(BUN_WORKFLOW)


class BunVersionPolicyTests(unittest.TestCase):
    def run_policy(self, bun="1.5.0", node="24.24.0", override="",
                   lock=True, lockb=False, manifest=None, pin=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if node is not None:
                (root / ".node-version").write_text(node + "\n")
            if manifest is None:
                if pin is None:
                    pin = f"bun@{bun}"
                manifest = {"packageManager": pin}
            (root / "package.json").write_text(json.dumps(manifest))
            if lock:
                (root / "bun.lock").touch()
            if lockb:
                (root / "bun.lockb").touch()
            output = root / "output"
            result = subprocess.run(
                [sys.executable, "-c", SCRIPT], cwd=root,
                env={**os.environ, "NODE_OVERRIDE": override,
                     "GITHUB_OUTPUT": str(output)},
                capture_output=True, text=True, check=False,
            )
            return result, output.read_text() if output.exists() else ""

    def test_default_pins_with_node(self):
        result, output = self.run_policy(bun="1.4.5", node="24.24.0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output, "bun=1.4.5\nnode=24.24.0\n")

    def test_node_optional(self):
        result, output = self.run_policy(bun="1.5.0", node=None)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output, "bun=1.5.0\nnode=\n")
        self.assertIn("Validated Bun 1.5.0", result.stdout)
        self.assertNotIn("Node.js", result.stdout)

    def test_supported_floor_and_future_patches(self):
        for bun in ("1.4.5", "1.4.6", "1.5.0", "1.5.1", "1.9.9"):
            with self.subTest(bun=bun):
                result, _ = self.run_policy(bun=bun)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rejects_unpatched_or_unsupported_bun(self):
        for bun in ("1.4.4", "1.3.14", "1.0.21", "0.9.0", "2.0.0", "3.1.0"):
            with self.subTest(bun=bun):
                result, output = self.run_policy(bun=bun)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(output)

    def test_rejects_ranged_or_prerelease_bun(self):
        for pin in ("bun@1", "bun@1.5", "bun@1.5.x", "bun@^1.5.0",
                    "bun@~1.5.0", "bun@latest", "bun@1.5.0-canary.1",
                    "1.5.0", "pnpm@12.30.1", "bun@1.05.0", "bun@01.5.0"):
            with self.subTest(pin=pin):
                self.assertEqual(self.run_policy(pin=pin)[0].returncode, 1)

    def test_rejects_undocumented_hash_suffix(self):
        # Bun documents no packageManager integrity suffix, unlike Corepack pnpm.
        for pin in ("bun@1.5.0+sha224.abcd", "bun@1.5.0+sha256.abcd",
                    "bun@1.5.0+sha384.abcd", "bun@1.5.0+sha512.abcd"):
            with self.subTest(pin=pin):
                self.assertEqual(self.run_policy(pin=pin)[0].returncode, 1)

    def test_missing_bun_pin(self):
        for manifest in ({}, {"packageManager": None}):
            with self.subTest(manifest=manifest):
                self.assertEqual(self.run_policy(manifest=manifest)[0].returncode, 1)

    def test_lockfile_required_and_binary_rejected(self):
        self.assertEqual(self.run_policy(lock=False)[0].returncode, 1)
        self.assertEqual(self.run_policy(lock=False, lockb=True)[0].returncode, 1)
        self.assertEqual(self.run_policy(lock=True, lockb=True)[0].returncode, 1)

    def test_node_input_fallback_and_match(self):
        result, output = self.run_policy(node=None, override="24.24.0")
        self.assertEqual(result.returncode, 0)
        self.assertIn("node=24.24.0", output)
        self.assertEqual(self.run_policy(override="24.24.0")[0].returncode, 0)
        self.assertEqual(self.run_policy(override="26.15.1")[0].returncode, 1)

    def test_invalid_or_empty_node_file(self):
        self.assertEqual(self.run_policy(node="")[0].returncode, 1)
        self.assertEqual(self.run_policy(node=None, override="24.24.0\n")[0].returncode, 1)

    def test_rejects_unpatched_or_unsupported_node(self):
        for node in ("22.23.9", "24.23.9", "26.15.0", "20.99.0", "27.0.0"):
            with self.subTest(node=node):
                result, output = self.run_policy(node=node)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(output)

    def test_rejects_ranged_or_prerelease_node(self):
        for node in ("24", "24.x", "lts/*", "24.24.0-rc.1", "24.024.0"):
            with self.subTest(node=node):
                self.assertEqual(self.run_policy(node=node)[0].returncode, 1)

    def test_supported_node_floors_shared_with_node_ci(self):
        for node in ("22.24.0", "24.24.0", "26.15.1"):
            with self.subTest(node=node):
                result, output = self.run_policy(node=node)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f"node={node}", output)

    def test_dev_engines_matching_pins(self):
        data = {
            "packageManager": "bun@1.5.0",
            "devEngines": {
                "runtime": [
                    {"name": "bun", "version": "1.5.0"},
                    {"name": "node", "version": "24.24.0"},
                ],
                "packageManager": {"name": "bun", "version": "1.5.0"},
            },
        }
        result, _ = self.run_policy(manifest=data)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dev_engines_contradictions_rejected(self):
        cases = [
            {"runtime": {"name": "bun", "version": "1.4.5"}},
            {"runtime": {"name": "bun", "version": "^1.5.0"}},
            {"runtime": {"name": "bun"}},
            {"runtime": [{"name": "bun", "version": "1.5.0"},
                         {"name": "node", "version": "26.15.1"}]},
            {"runtime": None},
            {"runtime": {"version": "1.5.0"}},
            {"packageManager": {"name": "pnpm", "version": "1.5.0"}},
            {"packageManager": {"name": "bun", "version": "1.4.5"}},
            {"packageManager": "bun"},
        ]
        for dev in cases:
            with self.subTest(dev=dev):
                data = {"packageManager": "bun@1.5.0", "devEngines": dev}
                self.assertEqual(self.run_policy(manifest=data)[0].returncode, 1)

    def test_dev_engines_node_allowed_without_node_pin(self):
        data = {
            "packageManager": "bun@1.5.0",
            "devEngines": {"runtime": {"name": "node", "version": "24.24.0"}},
        }
        result, _ = self.run_policy(node=None, manifest=data)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_dev_engines_rejected(self):
        for dev in (None, [], "bun"):
            with self.subTest(dev=dev):
                data = {"packageManager": "bun@1.5.0", "devEngines": dev}
                self.assertEqual(self.run_policy(manifest=data)[0].returncode, 1)

    def test_annotations_do_not_echo_manifest_contents(self):
        marker = "PRIVATE_MANIFEST_VALUE"
        for manifest in (
            {"packageManager": f"bun@1.5.0\n::error::{marker}"},
            {"packageManager": "bun@1.5.0",
             "devEngines": {"runtime": {"name": "bun", "version": marker}}},
        ):
            with self.subTest(manifest=manifest):
                result, _ = self.run_policy(manifest=manifest)
                self.assertEqual(result.returncode, 1)
                self.assertIn("::error::", result.stdout)
                self.assertNotIn(marker, result.stdout + result.stderr)

    def test_node_floors_match_node_ci(self):
        def floors(workflow):
            match = re.search(r"^NODE_FLOORS = (\{[^\n]+\})$",
                              policy_script(workflow), re.MULTILINE)
            self.assertIsNotNone(match, workflow)
            return ast.literal_eval(match.group(1))

        self.assertEqual(floors(BUN_WORKFLOW), floors(NODE_WORKFLOW))


if __name__ == "__main__":
    unittest.main()
