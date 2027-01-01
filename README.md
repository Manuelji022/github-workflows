# GitHub Workflows

Centralized, reusable GitHub Actions workflows for consistent CI and pull-request standards across my projects.

This repository owns implementation. Consumers own triggers, dependencies, scripts, project configuration, secrets, and deployment configuration. Consumer workflows use `workflow_call`, run at the repository root on GitHub-hosted `ubuntu-24.04`, and require no supplied secrets. `validate.yml` checks this shared repository itself on PRs and pushes to main.

## Available workflows

### Node CI

`node-ci.yml` validates the project's exact runtime and package-manager versions first, then runs independent `lint`, `typecheck`, `test`, `build`, and `Security audit` jobs. The four code checks install locked dependencies and fail on missing scripts or command failures. Build validates compilation only. npm uses `npm ci`; pnpm uses `pnpm install --frozen-lockfile`. The audit checks the committed dependency graph for high or critical known vulnerabilities without running project install scripts.

### Bun CI

`bun-ci.yml` validates the exact Bun version and optional Node.js pin first, then runs independent `lint`, `typecheck`, `test`, `build`, and `Security audit` jobs. The four code checks install locked dependencies with `bun install --frozen-lockfile`, fail on missing or empty scripts, and run each script with `bun run <script>`. Node.js is optional and is set up only when the project pins it. The audit runs `bun audit --audit-level=high` against the committed lockfile without installing dependencies or running install scripts.

### Python CI

`python-ci.yml` runs independent Ruff, ty, and pytest jobs. uv 0.13.0 installs the requested managed Python, then runs `uv sync --locked --group dev`. Checks use `uv run --no-sync ruff check .`, `uv run --no-sync ty check`, and `uv run --no-sync pytest` so execution cannot update the lockfile or resynchronize the environment. Each enabled tool must exist in `.venv/bin`.

### PR Policy

`pr-policy.yml` validates PR metadata without checking out code. It produces a job summary and actionable error/warning annotations, without posting comments or changing labels.

Titles use `type: description` or `type(scope): description`, optionally with `!` before the colon. Fixed V1 types: `feat`, `fix`, `refactor`, `test`, `docs`, `build`, `ci`, `chore`, `perf`.

The body requires non-empty `Summary`, `Why`, `Scope`, `Out of scope`, `How to test`, and `Risk` sections. Use Markdown ATX headings (`#` through `######`); matching ignores case, repeated whitespace, and optional closing hashes. HTML comments and fenced heading examples do not satisfy section requirements. Sections end at the next heading; put explanatory text directly below each required heading. Placeholder-only content such as TODO, TBD, N/A, or comments fails. `None`, `N/A`, and `Not applicable` are accepted for Out of scope and Risk. Setext headings are outside V1.

Review size uses additions **plus** deletions from GitHub's paginated PR files API. “Source” conservatively means every changed file, including documentation/configuration/binaries, except these exact basenames at any depth: `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `uv.lock`, `bun.lock`. Excluded totals are reported separately. Renames are excluded only when both old and new names are lockfiles. No directories or other generated artifacts are excluded. Binary files count as files even when GitHub reports zero LOC.

| Size | Result |
| --- | --- |
| 0–400 LOC and ≤10 source files | NORMAL; allowed |
| 401–800 LOC or >10 source files | LARGE; visible warning, allowed |
| >800 LOC | OVERSIZED; requires a non-placeholder `## Large PR justification` section |

The policy checks presence, not explanation quality or semantic correctness. It fails if metadata changes during evaluation or the file list is incomplete, including PRs over GitHub's 3,000-file API limit. Rerun transient failures; split PRs beyond that limit. It reads current title/body so reruns can validate edits, and verifies the event's head commit still matches.

## Usage

**The `v1` tag does not exist yet.** Follow the [release procedure](RELEASE.md) to publish the first compatibility tag after the implementation is reviewed, or substitute a reviewed immutable commit SHA until then. Enable access to this reusable repository in GitHub Actions settings if it is private.

### Node caller

```yaml
name: Node CI
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
jobs:
  node-ci:
    uses: Manuelji022/github-workflows/.github/workflows/node-ci.yml@v1
    with:
      package-manager: pnpm
```

### Bun caller

Until `v1` exists, pin a reviewed full commit SHA in the `uses:` line instead of `@v1`.

```yaml
name: Bun CI
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
jobs:
  bun-ci:
    uses: Manuelji022/github-workflows/.github/workflows/bun-ci.yml@v1
    with:
      node-version: "24.24.0" # optional; omit when Node.js is not needed
```

### Python caller

```yaml
name: Python CI
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
jobs:
  python-ci:
    uses: Manuelji022/github-workflows/.github/workflows/python-ci.yml@v1
    with:
      python-version: "3.13"
```

### PR policy caller

```yaml
name: PR Policy
on:
  pull_request:
    types: [opened, edited, synchronize, reopened]
permissions:
  pull-requests: read
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
jobs:
  policy:
    uses: Manuelji022/github-workflows/.github/workflows/pr-policy.yml@v1
```

`edited` covers title/body edits, `synchronize` new commits, and `opened`/`reopened` the PR lifecycle. Draft PRs are checked too, so `ready_for_review` is unnecessary. See [GitHub PR events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request).

### Concurrency and merge gates

Concurrency belongs **only in callers**. Give each caller workflow a distinct name. The group above isolates PR numbers and branch refs, cancels obsolete runs of the same workflow, and lets different PRs run independently. If combining CI and policy in one caller, enable `edited` there too.

The called workflow inherits the caller's `github` context: `github.event` is the caller event, `github.event.pull_request` is its PR payload, `github.workflow` is the caller's name, `github.head_ref` is the PR source branch, and `github.ref` is normally `refs/pull/<number>/merge` for these PR events (or the pushed branch ref). GitHub warns that identical caller/callee concurrency groups can cancel the caller itself. See [reusable workflow semantics](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations) and [context definitions](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#github-context).

Require the resulting enabled CI checks and PR policy check in branch protection or a repository ruleset: PR → CI and policy → required status checks → merge. Select the actual check names after the first run. Disabled jobs are skipped and are not evidence of validation. Repository settings are not configured here. V1 does not implement merge-queue integration.

## Inputs

All inputs are optional. Runtime versions are strings; run switches are booleans; thresholds are non-negative integer-valued numbers.

| Workflow | Input | Default |
| --- | --- | --- |
| Node | `node-version` | Empty; read `.node-version`, or supply an exact fallback |
| Node | `package-manager` | `npm` (only npm/pnpm supported) |
| Node | `run-lint`, `run-typecheck`, `run-tests`, `run-build`, `run-audit` | `true` each |
| Bun | `node-version` | Empty; read `.node-version`; no Node.js when neither is set |
| Bun | `run-lint`, `run-typecheck`, `run-tests`, `run-build`, `run-audit` | `true` each |
| Python | `python-version` | `"3.13"` |
| Python | `run-lint`, `run-typecheck`, `run-tests` | `true` each |
| Policy | `large-loc-threshold` | `400` |
| Policy | `oversized-loc-threshold` | `800` |
| Policy | `large-files-threshold` | `10` |

Oversized LOC must exceed large LOC. Comparisons are strictly greater-than. Disable checks explicitly with e.g. `run-build: false`. Node always runs version policy even if all five optional checks are disabled. Bun also always runs version policy and has no package-manager input. Python keeps its existing behavior.

## Required project configuration

### Node

Commit root `package.json` and `package-lock.json` for npm, or `pnpm-lock.yaml` for pnpm. Declare real commands for every enabled script:

```json
{
  "scripts": {
    "lint": "...",
    "typecheck": "...",
    "test": "...",
    "build": "..."
  }
}
```

Replace the ellipses with project commands; tests must terminate rather than watch. pnpm additionally requires an exact stable `packageManager` pin in the root manifest. No global pnpm version is selected by this repository.

### Bun

Commit root `package.json` and the text-based `bun.lock`. Declare an exact stable `packageManager` pin and real commands for every enabled script:

```json
{
  "packageManager": "bun@1.5.0",
  "scripts": {
    "lint": "...",
    "typecheck": "...",
    "test": "...",
    "build": "..."
  }
}
```

Bun documents no `packageManager` integrity or hash suffix, so `bun@X.Y.Z+sha...` is rejected. A binary `bun.lockb` is rejected; commit `bun.lock` instead. To migrate a binary lockfile, run `bun install --save-text-lockfile --frozen-lockfile --lockfile-only` and delete `bun.lockb` ([lockfile docs](https://bun.com/docs/pm/lockfile)).

Node.js is optional. Add a root `.node-version` with one exact `X.Y.Z` version when the project needs Node.js next to Bun, or pass the exact `node-version` input when the file is absent; if both exist they must match. Node.js uses the same supported majors and patch floors as Node CI. When neither is present, no Node.js is installed. `devEngines.runtime` and `devEngines.packageManager` must not contradict the exact Bun or Node.js pins.

Local equivalents:

```bash
bun install --frozen-lockfile
bun run lint
bun run typecheck
bun run test
bun run build
bun audit --audit-level=high
```

Use `bun run test` rather than `bun test`, so the workflow runs the project's script instead of bypassing it. An enabled script that is missing or empty fails before execution. `bun audit --audit-level=high` reads `bun.lock` without requiring `node_modules` or running install scripts; it exits 1 for findings at or above high and for audit errors ([audit docs](https://bun.com/docs/pm/cli/audit)).

### Runtime and security policy

As of 2027-01-01, the accepted minimums are:

| Tool | Supported major | Minimum |
| --- | --- | --- |
| Node.js | 22 (legacy) | 22.24.0 |
| Node.js | 24 (recommended) | 24.24.0 |
| Node.js | 26 | 26.15.1 |
| pnpm | 11 | 11.29.1 |
| pnpm | 12 (recommended for new projects) | 12.30.1 |
| Bun | 1 | 1.4.5 |

These are conservative patch floors, not a guarantee of immunity from new vulnerabilities. See the [December Node security releases](https://nodejs.org/en/blog/vulnerability/december-2026-security-releases), [Node 26 JSON parsing advisory](https://nodejs.org/en/blog/vulnerability/december-2026-json-parse-vulnerability), [pnpm security advisories](https://github.com/pnpm/pnpm/security/advisories), [pnpm releases](https://github.com/pnpm/pnpm/releases), the [Bun v1.4.5 security release](https://bun.com/blog/bun-v1.4.5), and [Bun security advisories](https://github.com/oven-sh/bun/security/advisories). Bun 1.4.5 is the floor because it fixes [GHSA-p268-p2w7-qr8x](https://github.com/oven-sh/bun/security/advisories/GHSA-p268-p2w7-qr8x); the bundled brotli, TLS trust store and HTTP/3 advisories fixed in 1.4.4 also require at least that major patch line. Review the per-major floors in the version-policy job whenever upstream issues a relevant patch; do not lower them for convenience.

Commit `.node-version` (one exact X.Y.Z version, for example `24.24.0`) and, for pnpm, use:

```json
{
  "engines": { "node": "24.x" },
  "packageManager": "pnpm@12.30.1"
}
```

The version file is authoritative. The optional exact `node-version` input is a fallback for projects without the file; if both exist, they must match. Floating versions, prereleases, unsupported majors, below-floor versions and missing lockfiles fail before install. npm uses the version bundled with the selected Node release. pnpm uses [pnpm/setup v3.2.0](https://github.com/pnpm/setup/releases/tag/v3.2.0), which downloads the signed native executable directly and installs the requested Node runtime, without Corepack. Bun uses [oven-sh/setup-bun v2.2.0](https://github.com/oven-sh/setup-bun/releases/tag/v2.2.0) to install the exact pinned Bun executable. Installed versions are verified before project commands: Bun always, and Node.js whenever it is pinned. Existing pnpm pins with Corepack integrity suffixes remain accepted; pnpm/setup verifies the registry signature rather than enforcing that suffix.

**Migration:** replace caller inputs like `node-version: "22"` with an exact patched version file (remove the input), or supply an exact input if the file is absent. Upgrade pnpm 10 or older projects separately; for pnpm 11, update within the major first. Keep the existing lint/typecheck/test/build inputs and names. Do not silently roll this out to consumers using old configuration.

Recommended pnpm 11/12 project hardening in `pnpm-workspace.yaml`:

```yaml
engineStrict: true
minimumReleaseAge: 4320
minimumReleaseAgeStrict: true
blockExoticSubdeps: true
strictDepBuilds: true
```

This is project-owned configuration, not injected by CI. Review dependency build scripts with the project's `allowBuilds` allowlist. For urgent security patches, approve a narrow, temporary release-age exception and remove it when no longer needed. Test pnpm major changes and lockfile updates in their own PR.

The audit is enabled by default and fails for high/critical findings or audit errors. It cannot detect every compromised package or vulnerability in Node, pnpm or container images. Keep the production Docker image's exact Node version and digest aligned with CI and rebuild/redeploy patched containers. Verify the deployment platform honors the pins.

For continuous audit, add a separate scheduled caller, with the same reviewed workflow ref as regular CI:

```yaml
name: Dependency audit
on:
  schedule:
    - cron: "17 5 * * *"
  workflow_dispatch:
permissions:
  contents: read
jobs:
  audit:
    uses: Manuelji022/github-workflows/.github/workflows/node-ci.yml@v1
    with:
      package-manager: pnpm
      run-lint: false
      run-typecheck: false
      run-tests: false
      run-build: false
```

Change `package-manager` to npm where applicable. Require Version policy and Security audit as PR checks in addition to the enabled code checks.

### Dependency updates with Renovate

Install the [Mend Renovate GitHub App](https://github.com/apps/renovate) for this repository and the consumer repositories you want to maintain. Enable GitHub vulnerability alerts and the app's required repository permissions. No self-hosted runner or token is needed for the hosted app.

In each consumer, commit a root `renovate.json`:

```json
{
  "$schema": "https://docs.renovatebot.com/renovate-schema.json",
  "extends": ["github>Manuelji022/github-workflows"]
}
```

The preset is `default.json` on this repository's default branch. The repository's own `renovate.json` uses that same preset. Regular updates are proposed on Monday; Node/pnpm updates are eligible whenever Renovate runs; vulnerability alerts bypass the ordinary schedule when supported by GitHub. Major upgrades require approval via the dependency dashboard; no updates are automatically merged. GitHub Actions and Dockerfile/Compose image references are pinned by digest where supported. Renovate groups Node runtime updates when possible; verify version-file, container and deployment pins remain aligned. Renovate cannot guarantee detection of every runtime CVE, so monitor upstream advisories and manually update the patch floors.

Renovate's built-in `bun` manager covers `bun.lock`, `packageManager`, and `devEngines.runtime`; its `nodenv` manager covers `.node-version`. No Bun-specific rule is needed in `default.json`, and Bun runtime updates follow the regular Monday schedule.

Renovate includes the six required PR sections and conventional commit prefixes. The PR policy still applies; an oversized change or a bot PR with unexpected format needs human review. Never exempt bots from branch checks.

`validate.yml` runs regression tests against the actual inline version policy and checks both Renovate JSON files with a pinned official validator. It does not exercise consumer installs or deployment; test a real consumer before publishing or advancing a compatibility tag.

### Python

Commit root `pyproject.toml` and `uv.lock`. Declare `ruff`, `ty`, and `pytest` in `[dependency-groups].dev`, then lock them with uv. The project owns tool versions and configuration; CI never separately installs tools. The Python input overrides `.python-version` and must satisfy the project's Python constraint. Pin a full Python patch version for tighter runtime reproducibility.

Local equivalents:

```bash
uv python install 3.13
uv sync --locked --group dev
uv run --no-sync ruff check .
uv run --no-sync ty check
uv run --no-sync pytest
```

`--locked` validates that the committed lock is up to date with project metadata and fails if it would need updating. Update and commit the lock locally when changing project metadata. The explicit dev group prevents custom default groups from omitting CI tools. uv caches downloads through setup-uv; virtual environments are not shared across jobs. See [Astral's CI guide](https://docs.astral.sh/uv/guides/integration/github/), [sync semantics](https://docs.astral.sh/uv/concepts/projects/sync/), and [ty CLI](https://docs.astral.sh/ty/reference/cli/).

## Security

CI grants only `contents: read`; checkout disables credential persistence. Policy grants only `pull-requests: read`, needed for the files API. Callers must permit these scopes: reusable workflows can reduce but cannot elevate caller permissions. No workflow requires custom secrets or `secrets: inherit`; do not supply secrets to untrusted fork code or run these CI workflows from privileged events. CI intentionally executes project dependencies/scripts with read-only access.

PR metadata is parsed as JSON in a Python script, never interpolated into executable shell source. Policy does not print raw PR text/filenames into annotations or summaries and never executes project code. It uses the automatic scoped GitHub token only for API reads. See [GitHub reuse and secrets documentation](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows).

External Actions are pinned to full commit SHAs with version comments. The pnpm setup release/tag was verified on 2026-12-22 and the Bun setup release/tag on 2027-01-01; the original checkout, setup-node and setup-uv pins are retained:

| Action | Release |
| --- | --- |
| GitHub checkout | [v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1) |
| GitHub setup-node | [v7.0.0](https://github.com/actions/setup-node/releases/tag/v7.0.0) |
| pnpm setup | [v3.2.0](https://github.com/pnpm/setup/releases/tag/v3.2.0) |
| Bun setup | [v2.2.0](https://github.com/oven-sh/setup-bun/releases/tag/v2.2.0) |
| Astral setup-uv | [v10.0.1](https://github.com/astral-sh/setup-uv/releases/tag/v10.0.1) |

These Actions use Node 24 internally, independently of the project's Node version; current hosted runners meet the minimum runner requirement (v2.327.1). Hosted images and runtime minor-version selectors still evolve, so lockfiles and Action pins are not a hermetic build guarantee.

## Versioning

Future `@v1` tags provide a stable compatibility line that may advance to compatible fixes. Consumers needing immutable behavior should reference a reviewed full commit SHA. No tag or release automation is created in V1.

Treat Action updates as dependency updates: verify the official stable release, resolve its commit, check runtime compatibility, and update both SHA and version comment. Standard `uses:` entries allow later automated updates.

The workflows deliberately repeat setup for parallel, independent feedback. They do not implement framework detection, subdirectory/monorepo orchestration, formatting, deployment, container scanning, release automation or E2E testing. Those remain consumer responsibilities or separate changes.

### Runtime and integration checks

Node entries in devEngines.runtime (object or array) must match the exact Node pin.
Bun entries and devEngines.packageManager must match the exact Bun pin; Node entries must
also match when a Node.js pin is present.
After installation, each code job checks Bun and the optional Node.js on PATH, and checks
Node.js in the project command environment when it is pinned.
The five recommended workspace settings above are checked as explicit root YAML values.
Missing or weaker values, unreadable YAML or unavailable PyYAML produce warnings only.
These checks do not resolve inherited settings or audit exceptions.

Validation uses system Python with PyYAML on Ubuntu. The integration matrix runs the
policy, installation, test and audit shell steps against a temporary local dependency
with npm, pnpm 11/12 and Bun with and without Node.js. The unit suite covers rejected
versions including Node 26.15.0 and Bun 1.4.4, and fails if the Node.js floors in
`bun-ci.yml` differ from `node-ci.yml`.
