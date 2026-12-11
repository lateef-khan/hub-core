#!/usr/bin/env bash
set -euo pipefail

usage="usage: tests/framework-packages/bench-env.sh <empty folder>"
work="${1:?$usage}"
repo="$(cd "$(dirname "$0")/../.." && pwd)"
kit=("$repo"/template/hub/*erpnext*)
company=("$repo"/template/*erpnext*)

frappe_branch="$(grep -oP '^FRAPPE_BRANCH="\K[^"]+' "${kit[0]}/build.sh")"
s3_commit="$(grep -oP '^ARG ERPNEXT_S3_COMMIT=\K\w+' "${company[0]}/image/Dockerfile")"

fetch() {
    mkdir -p "$work/apps/$1"
    curl -fsSL "$2" | tar -xz --strip-components=1 -C "$work/apps/$1"
}

fetch frappe "https://github.com/frappe/frappe/archive/$frappe_branch.tar.gz"
while read -r url branch; do
    fetch "${url##*/}" "$url/archive/$branch.tar.gz"
done < <(jq -r '.[] | "\(.url) \(.branch)"' "${company[0]}/apps.json")
fetch erpnext_s3_integration "https://github.com/Solufy-ERPNext-Apps/erpnext_s3_integration/archive/$s3_commit.tar.gz"

uv venv --python 3.14 "$work/env"
printf 'mysqlclient; sys_platform == "never"\n' > "$work/no-mysqlclient.txt"
uv pip install --python "$work/env/bin/python" --override "$work/no-mysqlclient.txt" pytest==8.4.2 "$work/apps/frappe"
while read -r url _; do
    uv pip install --python "$work/env/bin/python" "$work/apps/${url##*/}"
done < <(jq -r '.[] | "\(.url) \(.branch)"' "${company[0]}/apps.json")

"$work/env/bin/python" "${kit[0]}/install_apps.py" --fail-unneeded "$work/apps/erpnext_s3_integration" "$repo/erp-app/hub_erp"
