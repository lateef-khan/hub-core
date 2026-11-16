#!/usr/bin/env bash
# Loads the server monitoring into the company's Grafana Cloud through Grafana's HTTP API, with the
# keys in secrets/prod.env:
#   - the folder Hub Core;
#   - the contact point "Hub Core <stack>": an email to MONITORING_ALERT_EMAILS, a Google Chat
#     message to MONITORING_ALERT_GOOGLE_CHAT_URL, or both; a destination whose key is empty is removed;
#   - the rule group <stack> from alerts/rules.json, each rule sent to that contact point, without a
#     rule that needs an app the stack does not run (the backup alert needs postgres);
#   - the dashboard "Hub Core server" from dashboards/server.json, one for every stack.
# Each run replaces what the last one loaded, so it is safe to run again. The rules stay editable in
# Grafana, but the next run puts this file's version back. It never prints the token or the chat URL.
#
#   hub/monitoring/grafana-load.sh "<stack_apps>"
set -euo pipefail

stack_apps="${1:?usage: grafana-load.sh <stack_apps>}"
stack="${STACK_NAME:?run it through just monitoring grafana-load}"
here="$(cd "$(dirname "$0")" && pwd)"
file="$here/../../secrets/prod.env"
folder=hub-core
receiver="Hub Core $stack"
# A Grafana uid has at most 40 characters; the longest suffix is 13.
uid="${stack:0:24}"

if [ ! -f "$file" ]; then
    echo "secrets/prod.env is missing. Run: just secrets init prod" >&2
    exit 1
fi

# The secrets file is not sourced: its values are not shell-quoted.
read_secret() {
    grep -m1 "^$1=" "$file" | cut -d= -f2- || true
}

url="$(read_secret MONITORING_GRAFANA_URL)"
url="${url%/}"
token="$(read_secret MONITORING_GRAFANA_TOKEN)"
emails="$(read_secret MONITORING_ALERT_EMAILS)"
chat="$(read_secret MONITORING_ALERT_GOOGLE_CHAT_URL)"

missing=()
[ -n "$url" ] || missing+=(MONITORING_GRAFANA_URL)
[ -n "$token" ] || missing+=(MONITORING_GRAFANA_TOKEN)
if [ "${#missing[@]}" -gt 0 ]; then
    echo "Set ${missing[*]} in secrets/prod.env (hub/README.md, \"Server monitoring\")." >&2
    exit 1
fi
if [ -z "$emails" ] && [ -z "$chat" ]; then
    echo "Nowhere to send the alerts. Set MONITORING_ALERT_EMAILS, MONITORING_ALERT_GOOGLE_CHAT_URL, or both, in secrets/prod.env." >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
umask 077

# The token goes to curl in a file, so it is never on a command line. X-Disable-Provenance keeps
# what this loads editable in Grafana's UI.
cat > "$work/headers" <<EOF
Authorization: Bearer $token
Content-Type: application/json
Accept: application/json
X-Disable-Provenance: true
EOF

# api <method> <path> [<body file>]: Grafana's answer goes to $work/answer, its HTTP status to $status.
status=""
api() {
    local data=()
    if [ -n "${3:-}" ]; then
        data=(--data-binary "@$3")
    fi

    status="$(curl -sS -X "$1" -H "@$work/headers" -o "$work/answer" -w '%{http_code}' "${data[@]}" "$url$2")"
}

# Stops on an answer that is not 2xx, with Grafana's message only: an answer could echo a setting.
must() {
    api "$@"

    if [[ "$status" != 2* ]]; then
        echo "Grafana answered $status to $1 $2: $(jq -r '.message // "no message"' "$work/answer" 2>/dev/null || echo "no message")" >&2
        exit 1
    fi
}

# Grafana Cloud's own data sources are grafanacloud-<stack>-prom and grafanacloud-<stack>-logs. Other
# Prometheus and Loki sources (usage, alert state history) are not the server's.
must GET /api/datasources
metrics="$(jq -r 'first(.[] | select(.type == "prometheus" and (.name | test("^grafanacloud-.+-prom$"))) | .uid) // empty' "$work/answer")"
logs="$(jq -r 'first(.[] | select(.type == "loki" and (.name | test("^grafanacloud-.+-logs$"))) | .uid) // empty' "$work/answer")"
if [ -z "$metrics" ] || [ -z "$logs" ]; then
    echo "This Grafana has no grafanacloud-<stack>-prom and grafanacloud-<stack>-logs data sources. Is MONITORING_GRAFANA_URL a Grafana Cloud stack?" >&2
    exit 1
fi

api GET "/api/folders/$folder"
if [ "$status" = 404 ]; then
    jq -n --arg uid "$folder" '{uid: $uid, title: "Hub Core"}' > "$work/folder.json"
    must POST /api/folders "$work/folder.json"
elif [[ "$status" != 2* ]]; then
    echo "Grafana answered $status to GET /api/folders/$folder." >&2
    exit 1
fi

# One contact point, one integration per destination, each with a uid of its own.
must GET /api/v1/provisioning/contact-points
cp "$work/answer" "$work/contact-points.json"
# contact <uid> <type> <settings JSON, or empty to remove it>
contact() {
    local exists
    exists="$(jq --arg uid "$1" 'any(.[]; .uid == $uid)' "$work/contact-points.json")"

    if [ -z "$3" ]; then
        if [ "$exists" = true ]; then
            must DELETE "/api/v1/provisioning/contact-points/$1"
        fi
        return
    fi

    jq -n --arg uid "$1" --arg name "$receiver" --arg type "$2" --argjson settings "$3" \
        '{uid: $uid, name: $name, type: $type, settings: $settings, disableResolveMessage: false}' > "$work/contact.json"
    if [ "$exists" = true ]; then
        must PUT "/api/v1/provisioning/contact-points/$1" "$work/contact.json"
    else
        must POST /api/v1/provisioning/contact-points "$work/contact.json"
    fi
}
# The destinations that are set come first: Grafana does not remove the last integration of a contact
# point that rules still send to.
[ -z "$emails" ] || contact "$uid-email" email "$(jq -n --arg a "$emails" '{addresses: $a}')"
[ -z "$chat" ] || contact "$uid-chat" googlechat "$(jq -n --arg u "$chat" '{url: $u}')"
[ -n "$emails" ] || contact "$uid-email" email ""
[ -n "$chat" ] || contact "$uid-chat" googlechat ""

# The rules of this stack, with the placeholders filled. A rule that needs an app the stack does not
# run is left out.
apps_json="$(jq -cn --arg apps "$stack_apps" '$apps | split(" ") | map(select(. != ""))')"
jq --arg stack "$stack" --arg uid "$uid" --arg metrics "$metrics" --arg logs "$logs" --arg receiver "$receiver" \
    --arg folder "$folder" --argjson apps "$apps_json" '
    def fill: walk(if type == "string" then
        gsub("__STACK__"; $stack) | gsub("__UID__"; $uid) | gsub("__METRICS__"; $metrics)
        | gsub("__LOGS__"; $logs) | gsub("__RECEIVER__"; $receiver)
        else . end);
    {
        title: $stack,
        folderUid: $folder,
        interval: 60,
        rules: [.rules[] | select(.needs_app == null or (.needs_app as $app | $apps | index($app)))
            | del(.needs_app) | fill | .folderUID = $folder | .ruleGroup = $stack]
    }' "$here/alerts/rules.json" > "$work/rules.json"
must PUT "/api/v1/provisioning/folder/$folder/rule-groups/$stack" "$work/rules.json"

jq --arg folder "$folder" '{dashboard: (. + {id: null}), folderUid: $folder, overwrite: true}' \
    "$here/dashboards/server.json" > "$work/dashboard.json"
must POST /api/dashboards/db "$work/dashboard.json"

echo "Loaded into $url: the dashboard \"Hub Core server\", $(jq '.rules | length' "$work/rules.json") alert rules in Hub Core > $stack, and the contact point \"$receiver\"."
