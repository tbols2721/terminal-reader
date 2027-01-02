# Terminal Reader: pipeline and maintenance runbook

This is the repository-specific build, test, security, release and deployment contract. User-facing installation and operation remain in [README.md](README.md); maintenance behavior is governed by [AGENTS.md](AGENTS.md).

**Verified configuration snapshot:** January 1, 2027; default branch main; source commit [40cbfec07126](https://github.com/tbols2721/terminal-reader/tree/40cbfec07126d51d48542ab07b948a220e813d6b). These instructions describe the checked workflow and scripts, not a claim that every platform, extension interaction or external service was tested by this documentation change. If the workflow differs after this snapshot, the current committed workflow takes precedence and this runbook must be reviewed.

## Architecture and trust boundaries

- The root directory is already a complete MV3 extension. [manifest.json](manifest.json) declares Chrome 120 minimum, activeTab, scripting and storage, and a module service worker background.js. There are no persistent host permissions. The toolbar action or Alt+Shift+R grants temporary access to the invoked article.
- background.js and extract.js use the bundled Mozilla Readability to process a document clone (selected text is an alternate route). sanitize.js enforces safe reader HTML; reader.html/reader.js/reader.css implement the dedicated selectable terminal-style reader; search.js and heading/link navigation operate on local text. The source page remains available.
- Appearance settings are local, articles are session memory and removed when no reader tab remains; private Incognito reading is refused. The CSP forbids outbound connects and frames/images. Untrusted publisher scripts, forms and embeds are not part of the prepared reader. No backend, AI service, account or analytics is a runtime dependency.
- vendor/Readability.js is locked @mozilla/readability 0.6.0, with its original notice. Keep [NOTICE.md](NOTICE.md), [PRIVACY.md](PRIVACY.md) and license requirements intact.

## Pipeline entry points

[Tests and release](.github/workflows/tests.yml) runs on pull requests, pushes to main and manual workflow dispatch. It has three jobs; tests and static analysis can run independently; release depends on both and requires a push to the repository's current main. Manual workflow dispatch tests but does not publish.

| Job | Runner / timeout | Required operations |
| --- | --- | --- |
| tests | ubuntu-24.04 / 10 min | Node 22 npm install with lifecycle scripts disabled, full locked advisory audit, redacted source secret scan, static threshold self-test, exact bundled Readability code/license comparison, Playwright Chromium installation and reader tests. Package the committed runtime, run deployment assertions and immutable-release check-only, calculate ZIP hash and upload the versioned package. |
| CodeQL source analysis | ubuntu-24.04 / 30 min | JavaScript/TypeScript none build, security-extended, full configured first-party source, SARIF gate. |
| release | ubuntu-24.04 / 5 min | Only exact owner repository main push, both jobs successful, serialized non-cancelled release concurrency, contents:write, verify current main SHA, download tested artifact, verify captured hash and publish or verify identical existing release. |

## Local development and test sequence

Node.js 22 matches CI (README documents 20+), Python 3 and Git for deterministic packaging, jq and gh CLI for release check-only. npm's first install and Playwright install need network access. Run from a disposable branch/check-out, not the user's live Chrome profile.

~~~sh
npm ci --ignore-scripts
npm audit --audit-level=high --registry=https://registry.npmjs.org
npx playwright install chromium
npm test
python3 scripts/package.py
node --test tests/deployment.test.mjs
~~~

npm test is tests/reader.test.mjs in an isolated headless Chromium profile. It exercises extraction, selected text, palette, navigation, search/link hints, headings, progress, appearance persistence, restricted pages and safe rendering with local synthetic fixtures. The temporary harness modifies only its disposable copy to exercise a localhost fixture and simulate the toolbar action; it is not the delivered manifest. The actual physical toolbar click and shortcut still need a manual smoke test. CHROMIUM_EXECUTABLE may select a compatible testing browser. A normal Chrome build can restrict command-line extension loading.

## Build outputs, version and release contract

No compilation or npm install is needed for the runtime folder. [scripts/package.py](scripts/package.py) reads only allowlisted files from Git HEAD, validates manifest/package/lockfile versions and creates terminal-reader-vX.Y.Z.zip with stable file order, timestamps and modes. From v1.0.2, the archive uses ZIP_STORED with canonical bytes; v1.0.1 remains untouched. Uncommitted runtime files are not included. The package includes only runtime files, icons, original Readability license, privacy and license notices; PIPELINE.md is outside that allowlist.

The tests job passes the exact version and SHA-256 from its package step; the release job consumes the same named artifact and verifies digest. [scripts/release.sh](scripts/release.sh) --check-only reads release and asset identities, canonical body bytes and ZIP bytes; it refuses an existing tag without release. A byte-identical published version whose tag is ancestral is a successful no-op. A new version reserves the exact tested current main tag, uploads a draft, checks numeric release and asset IDs, size, digest, downloaded bytes, exact body and tag before publication, then checks again after publication. An exact complete draft for the same SHA can resume; incomplete or conflicting state stops for manual inspection. No existing tag or asset is rewritten. Increment aligned manifest/package/package-lock versions for runtime changes. Preserve prior assets and notes.

The canonical history is [changelog.json](changelog.json). Add one newer version/date row with concise plain-text changes (UTC source date, not a publication claim), retain earlier rows and run `python3 -B scripts/changelog.py --write`. This generates [CHANGELOG.md](CHANGELOG.md) and the static offline extension page `changelog.html`. CI rejects stale output, version divergence, noncanonical ZIP bytes/paths and malformed history/prose. Release notes use the same current history text and exact ZIP checksum. The page has no scripts, storage access or network links.

Synthetic offline guards: `python3 -B tests/changelog_test.py` and `python3 -B tests/release_test.py` (actual release shell, disposable local Git and mock GitHub CLI). Browser and deployment tests cover the separate offline history tab, narrow/large text, local settings preservation and both clean source/ZIP loading without build.

Do not execute release.sh in publishing mode from a laptop. The documented check-only mode expects the packaged filename and authenticated read access to this repository's release metadata; it does not create a tag or release. On PRs the release job is skipped but release compatibility is checked in tests. If remote tag or release state is uncertain, stop and inspect rather than assuming absence.
## Security gates and scope

- The workflow has read-only repository contents permission by default. Checkout does not retain credentials in Git configuration. External Actions are pinned to complete commit SHAs, not floating tags. Only explicitly scoped publisher jobs receive write permission when publication is required.
- The tracked snapshot scanner is [secret-scan.sh](.github/ci/secret-scan.sh). It builds a clean Git archive of HEAD and downloads Gitleaks 8.30.1 over HTTPS, validates the pinned SHA-256 checksum before running the binary, uses built-in rules and an empty ignore file, ignores inline allow comments, and fully redacts findings. It scans the checked-in snapshot, not Git history, a developer's untracked files, the installed extension/manual or browser storage. Treat a scanner error as a failed check, not a clean bill of health.
- npm audit --audit-level=high audits the complete locked development and runtime dependency graph. CI compares the vendored Readability script and original license byte-for-byte with the installed locked package. High/critical advisories block.
- The static job runs CodeQL security-extended on first-party JavaScript/TypeScript, excluding vendor, tests, fixtures, downloads and node_modules, with diff-informed queries disabled so the configured scope is analyzed, not merely the pull-request diff. SARIF stays local to the runner; normal CodeQL publication/database upload is disabled. A checked parser rejects security severity of at least 7, error-level findings or invalid/incomplete analysis. A synthetic policy self-test guards that parser. This is source-analysis evidence, not proof of absence of vulnerabilities.

No custom repository secret is referenced by these jobs; release and check-only read the built-in github.token. Dependency audit and scanner provisioning contact public registries/download sources; reading an article during normal extension operation does not.

### Secrets and least privilege

Use GitHub's short-lived Actions token only in the workflow steps which need it. A shell's GH_TOKEN variable names that token; never print it, copy it to a log, pass it as a URL credential, or commit it. Do not add PATs or broad secrets as a workaround. Never query secret values in diagnostics. Rotate/revoke a credential if it was exposed; deleting a tracked file is not enough to remove its history. Report security findings privately using safe redacted evidence.

For local use, keep credentials and personal content out of Git and disposable test profiles. PRs, source scans and browser/manual tests must not need live production accounts or private files. Repository rules and secret availability can be checked by authorized maintainers without disclosing secret values.
## Main branch and change control

The effective GitHub branch rules queried on January 1, 2027 require the following GitHub Actions contexts on main, with strict up-to-date status checking: **tests**, **CodeQL source analysis**. The rules also block branch deletion and non-fast-forward changes. The rules require a pull request and resolved review threads; the required approval count reported by the rules is zero. An independent maintainer review is still the project practice, not a claim of a platform-enforced human approval count.

- Begin from the latest main in a separate branch. Read the relevant source and existing documentation before changing anything.
- Open a pull request to main. Verify the candidate head SHA, changed paths and exact Actions results. Do not use a successful run from a different SHA. If main advances, bring the PR up to date and validate again. A skipped release job on a pull request is expected; a skipped or missing required test or security job is not.
- Correct the underlying failure rather than disabling checks, suppressing new findings, using administrative override, or force-pushing. Merge only after the actual required checks and independent review. Check the resulting main build separately.
- GitHub rules may evolve. The workflow and current effective rules are the source of truth; do not assume an old check is still required or add bypass rules because a release is blocked.
## End-user deployment and verification

The stable unpacked extension location is the same checkout folder containing the root manifest.json. Keep the absolute path and Chrome profile unchanged so the extension ID and local settings stay associated with the installation.

1. Clone once or extract an official ZIP into a permanent location. Open chrome://extensions, enable Developer mode and choose Load unpacked (or drag the folder where the browser supports it).
2. For an existing checkout, inspect git status, run git pull --ff-only in that folder and click Reload on the existing extension card. Do not move the directory, remove the extension, copy over its state or install a second folder to update it.
3. Refresh or reopen the target pages/reader tabs as appropriate. Exercise the main entry point on a harmless local/synthetic example, then confirm saved settings persist.
4. Open a local HTML article, invoke the extension toolbar or Alt+Shift+R, verify safe readable text, keyboard navigation and settings. Restricted Google/browser pages or PDFs may not be extractable. Use only a benign fixture.
5. [GitHub releases](https://github.com/tbols2721/terminal-reader/releases) contain versioned downloadable assets. A GitHub release is not a Chrome Web Store deployment; no such store publication occurs in this pipeline. 

If a manual test uses a real account or private file, obtain separate permission. Do not use a user's browser profile for CI. The tested clean checkout is the supported update artifact, not an arbitrary partially rebuilt developer tree.
## Failure handling and operational evidence

- If package contents differ at an existing version, align the manifest, package and lockfile versions and reverify; do not overwrite the asset/tag.
- If Chromium cannot load the fixture extension, confirm the testing browser and CHROMIUM_EXECUTABLE, and use isolated profiles.
- If a user's setting or extension ID differs after update, verify that the same loaded folder/profile was retained and do not delete the old installation until settings are accounted for.
- If Readability comparison or audit fails, review the exact dependency update, preserve its notice and test the complete runtime package.
- Record the source and candidate SHA, workflow/run URL, job and failing step, relevant redacted logs, actual tool versions and whether the result was a source, packaged, installer or external-account check. Do not record keys or private content. An unrelated passing test is not a substitute for the failed check.
- A docs-only change must not alter runtime assets, manifests, lockfiles, versions or existing release bytes merely to make a check pass. Rebuild in a disposable branch/worktree, inspect the actual diff, and correct the cause. Keep this document outside the install artifact unless deliberately included in a later release with appropriate version review.
