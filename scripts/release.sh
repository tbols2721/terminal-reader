#!/usr/bin/env bash
# Read-only compatibility checks on PRs; exact draft-first publication only on eligible main.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
[[ $# -eq 0 || ( $# -eq 1 && "$1" == --check-only ) ]]
check_only=false
[[ "${1:-}" != --check-only ]] || check_only=true
: "${GITHUB_REPOSITORY:?}" "${GITHUB_REPOSITORY_ID:?}" "${GITHUB_SHA:?}"
[[ "$GITHUB_REPOSITORY_ID" == 1451799068 && "$GITHUB_REPOSITORY" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]]
head="$(git rev-parse HEAD)"
[[ "$head" == "$GITHUB_SHA" ]]
version="$(jq -er .version manifest.json)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
asset="terminal-reader-v$version.zip"
tag="v$version"
python3 -B scripts/package.py --verify "$asset"
size="$(stat -c %s "$asset")"
digest="$(sha256sum -- "$asset" | cut -d' ' -f1)"
[[ "$digest" =~ ^[0-9a-f]{64}$ ]]
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
python3 -B scripts/changelog.py --notes "$digest" > "$scratch/notes"
current_main() { local actual; actual="$(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/main" --jq .object.sha)" || return 1; [[ "$actual" == "$GITHUB_SHA" ]]; }
tag_commit() { gh api "repos/$GITHUB_REPOSITORY/commits/$tag" --jq .sha; }
assert_tag() { local actual; actual="$(tag_commit)" || return 1; [[ "$actual" == "$1" ]]; }
select_release() {
  gh api --paginate "repos/$GITHUB_REPOSITORY/releases?per_page=100" | jq -ser --arg tag "$tag" '[.[][] | select(.tag_name==$tag)] | if length==0 then "absent" elif length==1 and (.[0].id|type)=="number" and .[0].id>0 and (.[0].id|floor)==.[0].id then .[0].id|tostring else error("ambiguous release identity") end'
}
release_metadata() { gh api "repos/$GITHUB_REPOSITORY/releases/$release_id" > "$scratch/state.json"; }
assert_release() { local selected; selected="$(select_release)" || return 1; [[ "$selected" == "$release_id" ]]; }
verify_remote() {
  local state="$1" target="$2" asset_id after pinned
  assert_release
  release_metadata
  asset_id="$(python3 -B scripts/changelog.py --verify-release "$scratch/state.json" "$scratch/notes" "$target" "$state" "$release_id" "$size" "$digest")"
  [[ "$asset_id" =~ ^[1-9][0-9]{0,19}$ ]]
  if [[ -e "$scratch/asset-id" ]]; then
    pinned="$(cat "$scratch/asset-id")"
    [[ "$pinned" == "$asset_id" ]]
  else
    printf '%s' "$asset_id" > "$scratch/asset-id"
  fi
  assert_tag "$target"
  gh api "repos/$GITHUB_REPOSITORY/releases/assets/$asset_id" -H 'Accept: application/octet-stream' | head -c "$((size+1))" > "$scratch/$asset"
  cmp "$scratch/$asset" "$asset"
  python3 -B scripts/package.py --verify "$scratch/$asset"
  assert_release
  release_metadata
  after="$(python3 -B scripts/changelog.py --verify-release "$scratch/state.json" "$scratch/notes" "$target" "$state" "$release_id" "$size" "$digest")"
  [[ "$after" == "$asset_id" ]]
  assert_tag "$target"
}
if [[ "$check_only" == false ]]; then
  [[ "${GITHUB_REF:-}" == refs/heads/main && "${GITHUB_EVENT_NAME:-}" == push ]]
  current_main || { echo 'Tested SHA is no longer main.'; exit 1; }
fi
release_id="$(select_release)"
if [[ "$release_id" != absent ]]; then
  [[ "$release_id" =~ ^[1-9][0-9]{0,19}$ ]]
  release_metadata
  target="$(tag_commit)"
  [[ "$target" =~ ^[0-9a-f]{40}$ ]]
  is_draft="$(jq -er '.draft|if type=="boolean" then tostring else error("invalid draft status") end' "$scratch/state.json")"
  if [[ "$is_draft" == false ]]; then
    # A documentation-only change can reuse an ancestral byte-identical release.
    git merge-base --is-ancestor "$target" "$GITHUB_SHA"
    verify_remote public "$target"
    echo "$tag already published with identical packaged bytes and canonical notes."
    exit 0
  fi
  # Only a complete draft reserved for this very commit is recoverable.
  [[ "$target" == "$GITHUB_SHA" ]]
else
  if git ls-remote --exit-code --tags origin "refs/tags/$tag" >/dev/null; then
    echo "Tag $tag exists without the published release; refusing to overwrite." >&2; exit 1
  else
    code=$?; [[ "$code" == 2 ]] || { echo 'Unable to verify tag state.'; exit 1; }
  fi
  [[ "$check_only" != true ]] || exit 0
  current_main || exit 1
  gh api --method POST "repos/$GITHUB_REPOSITORY/git/refs" -f "ref=refs/tags/$tag" -f "sha=$GITHUB_SHA" --silent
  reserved="$(gh api "repos/$GITHUB_REPOSITORY/git/ref/tags/$tag" --jq .object.sha)"
  [[ "$reserved" == "$GITHUB_SHA" ]]
  current_main || exit 1
  gh release create "$tag" --draft --verify-tag "$asset" --target "$GITHUB_SHA" --title "Terminal Reader $tag" --notes-file "$scratch/notes"
  release_id="$(select_release)"
  [[ "$release_id" =~ ^[1-9][0-9]{0,19}$ ]]
fi
verify_remote draft "$GITHUB_SHA"
[[ "$check_only" != true ]] || exit 0
current_main || exit 1
assert_tag "$GITHUB_SHA"
assert_release
gh api --method PATCH "repos/$GITHUB_REPOSITORY/releases/$release_id" -F draft=false --silent
verify_remote public "$GITHUB_SHA"
echo "Published and verified $tag."
