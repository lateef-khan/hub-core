#!/usr/bin/env bash
# Runs the monitoring app's error filter, loki.process "errors" from hub/monitoring/config.alloy, in
# the Alloy image that compose.yaml pins, on the real log lines of tests/ops-kit/alloy-errors-lines.txt.
# Each line must leave the server (`keep`) or stay (`drop`) as the file says. Needs docker and jq.
#
#   tests/ops-kit/alloy-errors-test.sh
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
monitoring="$(printf '%s\n' "$here"/../../template/hub/*monitoring*)"
image="$(sed -n 's/^ *image: *\(grafana\/alloy:.*\)$/\1/p' "$monitoring/compose.yaml" | head -n 1)"
work="$(mktemp -d)"
name="alloy-errors-test-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

[ -n "$image" ] || fail "no grafana/alloy image in $monitoring/compose.yaml"

# The filter as config.alloy has it, sending what it keeps to loki.echo, which prints each line.
filter="$(awk '/^loki\.process "errors" \{/,/^\}/' "$monitoring/config.alloy")"
[ -n "$filter" ] || fail 'no loki.process "errors" block in config.alloy'
cat > "$work/test.alloy" <<EOF
logging {
  format = "json"
}

loki.source.file "lines" {
  targets    = [{__path__ = "/work/lines.log", container = "test"}]
  forward_to = [loki.process.errors.receiver]
}

${filter/otelcol.receiver.loki.logs.receiver/loki.echo.out.receiver}

loki.echo "out" {}
EOF

# The last line is an error, so Alloy has read every line once it prints it.
last='level=error msg="the last test line"'
grep -v -e '^#' -e '^$' "$here/alloy-errors-lines.txt" | sed 's/^[a-z]* //' > "$work/lines.log"
echo "$last" >> "$work/lines.log"
grep '^keep ' "$here/alloy-errors-lines.txt" | sed 's/^keep //' | sort > "$work/expected"
chmod -R a+rX "$work"

docker run --detach --name "$name" --volume "$work:/work:ro" "$image" \
    run --storage.path=/tmp/alloy --disable-reporting /work/test.alloy >/dev/null
kept() {
    docker logs "$name" 2>&1 | jq -Rr 'fromjson? | select(.component_id == "loki.echo.out") | .entry'
}
for _ in $(seq 1 60); do
    if kept | grep -qxF "$last"; then
        break
    fi
    sleep 1
done
kept | grep -qxF "$last" || fail "Alloy did not read the lines: $(docker logs "$name" 2>&1 | tail -5)"
kept | grep -vxF "$last" | sort > "$work/kept"

if ! diff "$work/expected" "$work/kept" > "$work/diff"; then
    sed -n 's/^< /should leave the server but stays: /p; s/^> /should stay but leaves the server: /p' "$work/diff" >&2
    fail "the error filter keeps the wrong lines"
fi
echo "ok: the error filter keeps $(wc -l < "$work/kept") of $(($(wc -l < "$work/lines.log") - 1)) lines, as alloy-errors-lines.txt says"
