#!/usr/bin/env bash
# Publish the viewer to GitHub Pages: write the site files from main (index.html, .nojekyll,
# web/, data/, and .github/ for the deploy workflow) to the gh-pages branch as one new commit
# and push it. .github/workflows/pages.yml then deploys gh-pages, adding web/cesium-token.js
# from the CESIUM_ION_TOKEN secret.
#
#   sync/publish_pages.sh            # from the repo root, after pushing main
set -euo pipefail
src=${1:-main}
idx=$(mktemp); trap 'rm -f "$idx"' EXIT
export GIT_INDEX_FILE=$idx
git read-tree --empty
for p in index.html .nojekyll web data .github; do
  git ls-tree -r "$src" -- "$p" | git update-index --index-info
done
tree=$(git write-tree)
parent=$(git rev-parse -q --verify refs/heads/gh-pages || true)
msg="Publish $(git rev-parse --short "$src") from $src"
commit=$(git commit-tree "$tree" ${parent:+-p "$parent"} -m "$msg")
git update-ref refs/heads/gh-pages "$commit"
git push origin gh-pages
