#!/usr/bin/env bash
# Fails when hub/ is not exactly what Hub Core's template makes at the pinned release (_commit in
# .copier-answers.yml) with this repo's answers: a hub file edited, added, deleted or with another
# mode. hub/ is Hub Core's; change a hub file in Hub Core, then take the release that has it.
#
# Renders the template again in a temporary folder, so it needs copier and read access to the Hub
# Core repo (_src_path in .copier-answers.yml). Checks the working tree: committed files and new
# ones that git does not ignore.
#
#   hub/ci/check-drift.sh
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
command -v copier >/dev/null || { echo "copier is missing. Install it: pipx install copier" >&2; exit 1; }
ref="$(sed -n 's/^_commit: //p' .copier-answers.yml)"
[ -n "$ref" ] || { echo ".copier-answers.yml has no _commit." >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# recopy renders every file from the answers file alone, the way a first `copier copy` would.
mkdir "$work/fresh"
cp .copier-answers.yml "$work/fresh/"
git -C "$work/fresh" init --quiet
git -C "$work/fresh" add .copier-answers.yml
git -C "$work/fresh" -c user.name=check -c user.email=check@invalid commit --quiet -m answers
(cd "$work/fresh" && copier recopy --quiet --defaults --overwrite --skip-tasks --vcs-ref "$ref")

(cd "$work/fresh" && find hub -type f | LC_ALL=C sort) > "$work/want"
git ls-files --cached --others --exclude-standard -- hub | LC_ALL=C sort -u > "$work/have"

failed=0
while IFS= read -r file; do
    echo "drift: $file is missing; Hub Core's template at $ref has it." >&2
    failed=1
done < <(LC_ALL=C comm -23 "$work/want" "$work/have")
while IFS= read -r file; do
    echo "drift: $file is not in Hub Core's template at $ref." >&2
    failed=1
done < <(LC_ALL=C comm -13 "$work/want" "$work/have")
while IFS= read -r file; do
    if [ ! -e "$file" ]; then
        echo "drift: $file is deleted." >&2
        failed=1
    elif ! cmp -s "$work/fresh/$file" "$file"; then
        echo "drift: $file differs from Hub Core's template at $ref:" >&2
        diff -u "$work/fresh/$file" "$file" | sed 's/^/    /' >&2 || true
        failed=1
    elif [ "$(test -x "$work/fresh/$file" && echo executable)" != "$(test -x "$file" && echo executable)" ]; then
        echo "drift: $file has another mode than in Hub Core's template at $ref." >&2
        failed=1
    fi
done < <(LC_ALL=C comm -12 "$work/want" "$work/have")

if [ "$failed" -ne 0 ]; then
    echo "hub/ is Hub Core's, and it drifted. Put it back with \`copier recopy --defaults --overwrite --vcs-ref $ref\`," >&2
    echo "or change the file in Hub Core and take that release (\`just hub-core-bump <version>\`)." >&2
    exit 1
fi
echo "hub/ is Hub Core's template at $ref."
