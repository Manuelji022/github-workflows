"""Run production workflow steps on a disposable consumer with a local dependency."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import yaml

jobs = yaml.safe_load(Path(".github/workflows/node-ci.yml").read_text())["jobs"]
steps = {step["name"]: step["run"] for job in ("version-policy", "test")
         for step in jobs[job]["steps"] if "run" in step}
node = os.environ["EXPECTED_NODE"]
manager = os.environ["PACKAGE_MANAGER"]
with tempfile.TemporaryDirectory() as directory:
    os.chdir(directory)
    os.environ.update(NODE_OVERRIDE="", GITHUB_OUTPUT=str(Path("outputs").resolve()))
    Path(".node-version").write_text(node)
    Path("dep").mkdir()
    Path("dep/package.json").write_text('{"name":"fixture-dep","version":"1.0.0"}')
    manifest = {"private": True, "dependencies": {"fixture-dep": "file:./dep"},
                "scripts": {"test": "node smoke.cjs"}}
    if manager == "pnpm":
        manifest["packageManager"] = "pnpm@" + os.environ["EXPECTED_PNPM"]
    Path("package.json").write_text(json.dumps(manifest))
    Path("smoke.cjs").write_text("""
const assert = require('node:assert/strict');
assert.equal(process.versions.node, process.env.EXPECTED_NODE);
assert.equal(require('fixture-dep/package.json').version, '1.0.0');
""")
    subprocess.run([manager, "install", "--no-frozen-lockfile" if manager == "pnpm"
                    else "--no-audit", "--lockfile-only" if manager == "pnpm" else "--package-lock-only"], check=True)
    subprocess.run(["/usr/bin/python3", "-c", steps["Validate version policy"]], check=True)
    for name in ("Verify installed versions", "Install locked dependencies",
                 "Verify project Node.js after install", "Run test"):
        subprocess.run(["bash", "-eo", "pipefail", "-c", steps[name]], check=True)
