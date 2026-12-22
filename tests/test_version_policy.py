"""Exercise the actual Python policy embedded in the reusable workflow."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/node-ci.yml"
# Extract the exact script GitHub executes; no duplicate implementation.
SCRIPT = textwrap.dedent(re.search(
    r"(?m)^      - name: Validate version policy\n"
    r"[\s\S]*?^        run: \|\n((?:^ {10}[^\n]*\n|^\n)+)",
    WORKFLOW.read_text(),
).group(1))


class VersionPolicyTests(unittest.TestCase):
    def run_policy(self, node="24.24.0", pnpm="12.30.1", manager="pnpm",
                   override="", lock=True, manifest=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if node is not None:
                (root / ".node-version").write_text(node + "\n")
            if manifest is None:
                manifest = {"packageManager": f"pnpm@{pnpm}"} if manager == "pnpm" else {}
            (root / "package.json").write_text(json.dumps(manifest))
            if lock:
                name = "pnpm-lock.yaml" if manager == "pnpm" else "package-lock.json"
                (root / name).touch()
            output = root / "output"
            result = subprocess.run(
                [sys.executable, "-c", SCRIPT], cwd=root,
                env={**os.environ, "NODE_OVERRIDE": override,
                     "PACKAGE_MANAGER": manager, "GITHUB_OUTPUT": str(output)},
                capture_output=True, text=True, check=False,
            )
            return result, output.read_text() if output.exists() else ""

    def test_default_pins(self):
        result, output = self.run_policy()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output, "node=24.24.0\npnpm=12.30.1\n")

    def test_supported_majors_and_future_patches(self):
        for node, pnpm in [("22.24.0", "11.29.1"), ("26.15.1", "12.30.1"),
                           ("24.24.1", "12.30.2")]:
            with self.subTest(node=node, pnpm=pnpm):
                result, _ = self.run_policy(node=node, pnpm=pnpm)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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

    def test_rejects_unpatched_or_ranged_pnpm(self):
        for pnpm in ("11.29.0", "12.30.0", "10.99.0", "12", "^12.30.1", "13.0.0"):
            with self.subTest(pnpm=pnpm):
                self.assertEqual(self.run_policy(pnpm=pnpm)[0].returncode, 1)

    def test_exact_input_fallback(self):
        result, output = self.run_policy(node=None, override="24.24.0")
        self.assertEqual(result.returncode, 0)
        self.assertIn("node=24.24.0", output)

    def test_matching_input_allowed(self):
        self.assertEqual(self.run_policy(override="24.24.0")[0].returncode, 0)

    def test_missing_node_pin(self):
        self.assertEqual(self.run_policy(node=None)[0].returncode, 1)

    def test_conflicting_node_input(self):
        self.assertEqual(self.run_policy(override="26.15.1")[0].returncode, 1)

    def test_missing_lock(self):
        self.assertEqual(self.run_policy(lock=False)[0].returncode, 1)

    def test_pnpm_integrity_suffix(self):
        result, output = self.run_policy(manifest={"packageManager": "pnpm@12.30.1+sha512.abcd"})
        self.assertEqual(result.returncode, 0)
        self.assertIn("pnpm=12.30.1", output)

    def test_conflicting_dev_engines_pin(self):
        data = {"packageManager": "pnpm@12.30.1",
                "devEngines": {"packageManager": {"name": "pnpm", "version": "11.29.1"}}}
        self.assertEqual(self.run_policy(manifest=data)[0].returncode, 1)

    def test_npm(self):
        result, output = self.run_policy(manager="npm")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(output, "node=24.24.0\npnpm=\n")

    def test_invalid_manager(self):
        self.assertEqual(self.run_policy(manager="yarn")[0].returncode, 1)

    def test_missing_pnpm_pin(self):
        self.assertEqual(self.run_policy(manifest={})[0].returncode, 1)

    def test_npm_with_pnpm_pin(self):
        result, _ = self.run_policy(manager="npm", manifest={"packageManager": "pnpm@12.30.1"})
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
