# Agent guide

Read README.md, NOTICE.md and PRIVACY.md before making changes.

- The repository root contains the load-unpacked MV3 extension; keep manifest identity and the root folder stable for `git pull --ff-only` followed by Chrome Reload. Keep the terminal-style selectable article, keyboard navigation, safe HTML extraction and local reading state.
- Do not add broad browser permissions, telemetry, remote extraction or login requirements without authorization. Treat article HTML as untrusted and use synthetic local test pages, not private browsing history.
- Use `npm ci --ignore-scripts` and `npm test` (Playwright Chromium is required by CI). Verify the deterministic tracked runtime ZIP with `python3 scripts/package.py` and `bash scripts/release.sh --check-only`; the latter requires the documented release context.
- Align manifest, package and lockfile versions when packaged runtime bytes change. Verify release payloads; never replace existing versioned assets or weaken npm audit, secret-scan or CodeQL checks. Preserve vendored Readability license and do not commit personal data or generated archives.
