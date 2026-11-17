#!/usr/bin/env bash
# Prints the embed code of a Website inbox's chat widget, for the company's site to paste before
# </body>.
# It is Chatwoot's stock script plus a style block that swaps the bubble's white chat icon for the
# Lucide "message-circle" icon, cut out with a CSS mask so it takes the bubble's own colour (Chatwoot
# has no setting for the icon). The open widget's close X is left alone.
# The icon is Lucide's (https://lucide.dev), ISC licence: Copyright (c) for Lucide Contributors,
# permission to use, copy, modify and distribute is granted if this notice stays.
# The base URL comes from secrets/<env>.env, and the website token from Chatwoot: it is the token of
# the Website inbox with that name. With no name, it is the one Website inbox in chatwoot/inboxes.tsv.
#
#   hub/chatwoot/widget-snippet.sh <dev|prod> [inbox name]
set -euo pipefail

env="${1:-dev}"
name="${2:-}"
here="$(cd "$(dirname "$0")" && pwd)"
secrets_file="$here/../../secrets/$env.env"
inboxes_file="$here/../../chatwoot/inboxes.tsv"

# The secrets file is not sourced: its values are not shell-quoted.
read_secret() {
    grep -m1 "^$1=" "$secrets_file" | cut -d= -f2- || true
}

if [ ! -f "$secrets_file" ]; then
    echo "$secrets_file is missing. Run: just secrets init $env" >&2
    exit 1
fi

base="$(read_secret CHATWOOT_URL)"
account_id="$(read_secret CHATWOOT_ACCOUNT_ID)"
admin_token="$(read_secret CHATWOOT_ADMIN_TOKEN)"
: "${base:?set CHATWOOT_URL in secrets/$env.env}"
: "${account_id:?set CHATWOOT_ACCOUNT_ID in secrets/$env.env}"
: "${admin_token:?set CHATWOOT_ADMIN_TOKEN in secrets/$env.env}"

# The Website inboxes of the file: the second column is the channel.
if [ -z "$name" ]; then
    websites="$(if [ -f "$inboxes_file" ]; then
        awk -F'\t' '$1 ~ /^[[:space:]]*#/ { next }
            { gsub(/^[[:space:]]+|[[:space:]]+$/, "", $1); gsub(/^[[:space:]]+|[[:space:]]+$/, "", $2) }
            $2 == "website" { print $1 }' "$inboxes_file"
    fi)"
    if [ "$(printf '%s' "$websites" | grep -c .)" != 1 ]; then
        echo "Name the Website inbox: just chatwoot widget-snippet $env '<inbox name>'. The Website inboxes in chatwoot/inboxes.tsv: ${websites:-none}." >&2
        exit 1
    fi
    name="$websites"
fi

website_token="$(curl --silent --show-error --fail-with-body --header "api_access_token: $admin_token" \
    "$base/api/v1/accounts/$account_id/inboxes" \
    | jq -r --arg name "$name" '[.payload[] | select(.name == $name)][0].website_token // empty')"
if [ -z "$website_token" ]; then
    echo "Chatwoot has no Website inbox named '$name'. Run 'just chatwoot setup' to make the inboxes in chatwoot/inboxes.tsv." >&2
    exit 1
fi

cat <<SNIPPET
<style>
  /* Lucide "message-circle" (ISC licence) as the bubble's icon. */
  .woot-widget-bubble:not(.woot--close) svg { display: none !important; }
  .woot-widget-bubble:not(.woot--close)::before {
    content: "";
    position: absolute;
    inset: 0;
    margin: auto;
    width: 28px;
    height: 28px;
    background: #fff;
    -webkit-mask: url('data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22black%22 stroke-width=%222%22 stroke-linecap=%22round%22 stroke-linejoin=%22round%22%3E%3Cpath d=%22M7.9 20A9 9 0 1 0 4 16.1L2 22Z%22/%3E%3C/svg%3E') center/contain no-repeat;
    mask: url('data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22black%22 stroke-width=%222%22 stroke-linecap=%22round%22 stroke-linejoin=%22round%22%3E%3Cpath d=%22M7.9 20A9 9 0 1 0 4 16.1L2 22Z%22/%3E%3C/svg%3E') center/contain no-repeat;
  }
</style>
<script>
  window.chatwootSettings = { position: "right", type: "standard" };
  (function (d, t) {
    var BASE_URL = "$base";
    var g = d.createElement(t), s = d.getElementsByTagName(t)[0];
    g.src = BASE_URL + "/packs/js/sdk.js";
    g.async = true;
    s.parentNode.insertBefore(g, s);
    g.onload = function () {
      window.chatwootSDK.run({ websiteToken: "$website_token", baseUrl: BASE_URL });
    };
  })(document, "script");
</script>
SNIPPET
