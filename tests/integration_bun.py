"""Run production Bun workflow steps on a disposable consumer with a local dependency."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import yaml

jobs = yaml.safe_load(Path(".github/workflows/bun-ci.yml").read_text())["jobs"]
steps = {step["name"]: step["run"] for job in ("version-policy", "test", "audit")
         for step in jobs[job]["steps"] if "run" in step}
bun = os.environ["EXPECTED_BUN"]
node = os.environ["EXPECTED_NODE"]
with tempfile.TemporaryDirectory() as directory:
    os.chdir(directory)
    os.environ.update(NODE_OVERRIDE="", GITHUB_OUTPUT=str(Path("outputs").resolve()))
    if node:
        Path(".node-version").write_text(node + "\n")
    Path("dep").mkdir()
    Path("dep/package.json").write_text('{"name":"fixture-dep","version":"1.0.0"}')
    script = "bun smoke.mjs"
    if node:
        script += " && node node-smoke.cjs"
    manifest = {"private": True, "packageManager": "bun@" + bun,
                "dependencies": {"fixture-dep": "file:./dep"},
                "scripts": {"test": script}}
    Path("package.json").write_text(json.dumps(manifest))
    Path("smoke.mjs").write_text("""
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
assert.equal(Bun.version, process.env.EXPECTED_BUN);
const dep = JSON.parse(readFileSync('node_modules/fixture-dep/package.json', 'utf8'));
assert.equal(dep.version, '1.0.0');
""")
    if node:
        Path("node-smoke.cjs").write_text("""
const assert = require('node:assert/strict');
assert.equal(process.versions.node, process.env.EXPECTED_NODE);
""")
    subprocess.run(["bun", "install", "--lockfile-only"], check=True)
    subprocess.run(["/usr/bin/python3", "-c", steps["Validate version policy"]], check=True)
    outputs = Path("outputs").read_text()
    assert f"bun={bun}\n" in outputs, outputs
    assert f"node={node}\n" in outputs, outputs
    names = ["Verify installed versions", "Install locked dependencies"]
    if node:
        names.append("Verify project Node.js after install")
    names.extend(["Run test", "Audit locked dependencies"])
    for name in names:
        subprocess.run(["bash", "-eo", "pipefail", "-c", steps[name]], check=True)
