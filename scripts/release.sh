#!/usr/bin/env bash
set -euo pipefail
version="$(jq -r .version manifest.json)"
tag="v${version}"
asset="terminal-reader-${tag}.zip"
[[ -f "$asset" ]]
# Compare immutable published ZIP contents, not compression-library metadata.
# A runtime edit without a version increment fails CI instead of silently leaving
# an obsolete download. An unchanged existing release is a successful no-op.
published_tags="$(gh release list --limit 1000 --json tagName --jq '.[].tagName')"
if grep -Fx "$tag" >/dev/null <<<"$published_tags"; then
  old="$(mktemp -d)"
  trap 'rm -rf "$old"' EXIT
  gh release download "$tag" --pattern "$asset" --dir "$old"
  python3 - "$old/$asset" "$asset" <<'PY'
import sys, zipfile
def contents(path):
    with zipfile.ZipFile(path) as archive:
        assert len(archive.namelist()) == len(set(archive.namelist()))
        return {name: archive.read(name) for name in archive.namelist()}
if contents(sys.argv[1]) != contents(sys.argv[2]):
    sys.exit("Release ZIP differs from current runtime files: increment the manifest and package versions.")
PY
  echo "$tag already published with identical packaged contents."
  exit 0
fi
existing_tag="$(git ls-remote --tags origin "refs/tags/$tag")"
if [[ -n "$existing_tag" ]]; then
  echo "Tag $tag exists without the published release; refusing to overwrite." >&2
  exit 1
fi
if [[ "${1:-}" == "--check-only" ]]; then exit 0; fi
[[ "${GITHUB_REF:-}" == refs/heads/main ]]
[[ "${GITHUB_EVENT_NAME:-}" != pull_request ]]
[[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]]
gh release create "$tag" "$asset" --target "$GITHUB_SHA" --title "Terminal Reader $tag" --generate-notes
