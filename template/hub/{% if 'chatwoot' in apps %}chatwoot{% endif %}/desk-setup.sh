#!/usr/bin/env bash
# Makes or updates what the Hub needs in Chatwoot: the teams in chatwoot/desk-teams.tsv, the account
# feature that hides "Powered by", and the Hub's Platform App; and only for a feature that is on
# (read from secrets/<env>.env):
#   - the Phone API inbox, for the phone (OPENWEBUI_PHONE_WEBHOOK_SECRET is set) or the call log
#     (OPENWEBUI_CALLS_ENABLED is true);
#   - the Web chat Website inbox (the stock widget), for web chat (OPENWEBUI_WEBCHAT_BOT_URL is set);
#   - the agent bot, for any of the three, which all post as the bot.
# Then writes their ids and tokens into secrets/<env>.env (the Desk keys in
# hub/secrets/hub.example.env). Nothing is taken away: an inbox or bot of a feature that is off now
# stays in Chatwoot, and so does its key.
# Safe to run again: each row is found by its name before one is made.
#
# The bot is "<BRAND_SHORT_NAME> AI" and the Platform App "<BRAND_SHORT_NAME> Hub" (brand/brand.env).
# Renaming the brand later makes a second bot and app, so keep that name.
#
#   hub/chatwoot/desk-setup.sh <dev|prod> <docker compose command>

set -euo pipefail

env="${1:-dev}"
compose="${2:?usage: desk-setup.sh <dev|prod> <docker compose command>}"
here="$(cd "$(dirname "$0")" && pwd)"
secrets_file="$here/../../secrets/$env.env"
set_secret() { "$here/../secrets/set.sh" "$env" "$1" "$2"; }

short_name="$("$here/../brand/value.sh" BRAND_SHORT_NAME)"
phone_inbox_name="Phone"
website_inbox_name="Web chat"
bot_name="$short_name AI"
platform_app_name="$short_name Hub"
teams_file="$here/../../chatwoot/desk-teams.tsv"

# The secrets file is not sourced: its values are not shell-quoted.
read_secret() {
    grep -m1 "^$1=" "$secrets_file" | cut -d= -f2- || true
}

if [ ! -f "$secrets_file" ]; then
    echo "$secrets_file is missing. Run: just secrets init $env" >&2
    exit 1
fi

admin_token="$(read_secret CHATWOOT_ADMIN_TOKEN)"
account_id="$(read_secret CHATWOOT_ACCOUNT_ID)"
base="$(read_secret CHATWOOT_URL)"

: "${admin_token:?set CHATWOOT_ADMIN_TOKEN in secrets/$env.env}"
: "${account_id:?set CHATWOOT_ACCOUNT_ID in secrets/$env.env}"
: "${base:?set CHATWOOT_URL in secrets/$env.env}"
api="$base/api/v1/accounts/$account_id"

# The features that are on, by the same settings the hub program and this script go by. A stack
# without the open-webui app has none of these keys, so it gets no inbox and no bot.
webchat_url="$(read_secret OPENWEBUI_WEBCHAT_BOT_URL)"
needs_phone_inbox=false
if [ -n "$(read_secret OPENWEBUI_PHONE_WEBHOOK_SECRET)" ] || [ "$(read_secret OPENWEBUI_CALLS_ENABLED)" = true ]; then
    needs_phone_inbox=true
fi
needs_website_inbox=false
if [ -n "$webchat_url" ]; then
    needs_website_inbox=true
fi

# The Web chat widget's colour and site. Read here, before any change: inside
# $(ensure_website_inbox) a missing key would not stop the script. brand/brand.env is never rewritten
# by an upgrade, so a company from before the Web chat inbox has no colour yet.
if [ "$needs_website_inbox" = true ]; then
    if ! primary_color="$("$here/../brand/value.sh" BRAND_PRIMARY_COLOR 2>/dev/null)"; then
        echo "BRAND_PRIMARY_COLOR is missing in brand/brand.env. It is the Web chat widget's colour; add a line such as:" >&2
        echo "  BRAND_PRIMARY_COLOR=oklch(0.48 0.16 255.5)" >&2
        exit 1
    fi
    widget_color="$("$here/oklch-hex.sh" "$primary_color")"
    if ! website_url="$("$here/../brand/value.sh" BRAND_WEBSITE_URL 2>/dev/null)"; then
        echo "BRAND_WEBSITE_URL is missing in brand/brand.env. Add the company's site, such as:" >&2
        echo "  BRAND_WEBSITE_URL=https://www.example.com" >&2
        exit 1
    fi
fi

call() {
    local method="$1" path="$2" body="${3:-}"
    local args=(--silent --show-error --fail-with-body --request "$method"
        --header "api_access_token: $admin_token"
        --header "Content-Type: application/json")
    [ -n "$body" ] && args+=(--data "$body")
    curl "${args[@]}" "$api$path"
}

# The Phone API inbox holds the phone calls, with their transcript and the call data the phone
# system gives. It has no webhook. Leave the out-of-office message empty: request_human and
# transfer_to_staff say what to tell a person while the office is closed, and Chatwoot's message
# would say it a second time.
#
# Auto-assignment is off. A handed-off conversation then stays unassigned in the inbox's
# Unassigned list, so any member can take it. With it on, Chatwoot round-robins the conversation
# to one online member, silently.
#
# Prints the inbox id. The messages go to stderr, so the caller can take the id from stdout.
ensure_inbox() {
    local name="$1" id updated
    id="$(call GET /inboxes | jq --arg name "$name" \
        '[.payload[] | select(.name == $name and .channel_type == "Channel::Api")][0].id // empty')"

    if [ -z "$id" ]; then
        id="$(call POST /inboxes "$(jq -n --arg name "$name" \
            '{name: $name, channel: {type: "api", webhook_url: ""}}')" | jq '.id')"
        echo "Made the API inbox '$name' (id $id)." >&2
    else
        echo "Found the API inbox '$name' (id $id)." >&2
    fi

    updated="$(call PATCH "/inboxes/$id" '{"enable_auto_assignment": false, "channel": {"webhook_url": ""}}')"
    if [ "$(jq '.enable_auto_assignment' <<<"$updated")" != "false" ]; then
        echo "Chatwoot did not turn off auto-assignment on the inbox '$name'." >&2
        exit 1
    fi
    echo "Cleared the webhook URL of '$name' and turned its auto-assignment off." >&2

    echo "$id"
}

phone_inbox_id=""
if [ "$needs_phone_inbox" = true ]; then
    phone_inbox_id="$(ensure_inbox "$phone_inbox_name")"
else
    echo "The phone and the call log are off: no Phone inbox." >&2
fi

# The Web chat inbox is a Website inbox: Chatwoot's stock widget, which the company's site embeds
# (just chatwoot widget-snippet). The colour is the brand's, turned from OKLCH to hex because
# Chatwoot takes only hex. The out-of-office message stays empty for the reason given above the
# Phone inbox, and so does auto-assignment. Chatwoot saves the colour in the case it was given, so
# the check below compares without case.
#
# Prints the inbox id; the messages go to stderr.
ensure_website_inbox() {
    local id color="$widget_color" updated
    id="$(call GET /inboxes | jq --arg name "$website_inbox_name" \
        '[.payload[] | select(.name == $name and .channel_type == "Channel::WebWidget")][0].id // empty')"
    if [ -z "$id" ]; then
        id="$(call POST /inboxes "$(jq -n --arg name "$website_inbox_name" --arg url "$website_url" --arg color "$color" \
            '{name: $name, channel: {type: "web_widget", website_url: $url, widget_color: $color}}')" | jq '.id')"
        echo "Made the Website inbox '$website_inbox_name' (id $id)." >&2
    else
        echo "Found the Website inbox '$website_inbox_name' (id $id)." >&2
    fi

    updated="$(call PATCH "/inboxes/$id" "$(jq -n --arg url "$website_url" --arg color "$color" \
        '{out_of_office_message: "", enable_auto_assignment: false, channel: {website_url: $url, widget_color: $color}}')")"
    if [ "$(jq '.enable_auto_assignment' <<<"$updated")" != "false" ] \
        || [ "$(jq -r '.widget_color | ascii_downcase' <<<"$updated")" != "$color" ]; then
        echo "Chatwoot did not keep the colour or turn off auto-assignment on the inbox '$website_inbox_name'." >&2
        exit 1
    fi
    echo "Set the colour of '$website_inbox_name' and turned its auto-assignment off." >&2

    echo "$id"
}

website_inbox_id=""
if [ "$needs_website_inbox" = true ]; then
    # Whether the Web chat inbox is new. Only a new one needs the staff who are already in the account
    # put into it, once; after that who is in it is the company's to decide.
    website_inbox_is_new=true
    if [ -n "$(call GET /inboxes | jq --arg name "$website_inbox_name" \
        '[.payload[] | select(.name == $name and .channel_type == "Channel::WebWidget")][0].id // empty')" ]; then
        website_inbox_is_new=false
    fi
    website_inbox_id="$(ensure_website_inbox)"
    website_inbox="$(call GET "/inboxes/$website_inbox_id")"

    # The staff who sign in through the desk program are in the Phone inbox. A Web chat inbox that has
    # just been made gets them too, once, so they can take the conversations a visitor hands over.
    # Adding a member who is already in is harmless, and a later run does not add anyone back.
    if [ "$website_inbox_is_new" = true ] && [ -n "$phone_inbox_id" ]; then
        staff_ids="$(call GET "/inbox_members/$phone_inbox_id" | jq -c '[.payload[].id]')"
        if [ "$staff_ids" != "[]" ]; then
            call POST /inbox_members "$(jq -n --argjson inbox "$website_inbox_id" --argjson users "$staff_ids" \
                '{inbox_id: $inbox, user_ids: $users}')" >/dev/null
            echo "Added the staff of the Phone inbox to the new Web chat inbox." >&2
        fi
    fi
else
    echo "Web chat is off (OPENWEBUI_WEBCHAT_BOT_URL is empty): no Web chat inbox." >&2
fi

# The inboxes this run made or found, for the bot.
inbox_ids=()
[ -n "$phone_inbox_id" ] && inbox_ids+=("$phone_inbox_id")
[ -n "$website_inbox_id" ] && inbox_ids+=("$website_inbox_id")

# The phone, the call log and web chat all post as the agent bot, so it is made only for them.
bot=""
if [ "${#inbox_ids[@]}" -gt 0 ]; then
    bot_id="$(call GET /agent_bots | jq --arg name "$bot_name" \
        '[.[] | select(.name == $name and .system_bot == false)][0].id // empty')"

    if [ -z "$bot_id" ]; then
        # No outgoing_url yet: the bot's webhook is set below, and only when the address of the web
        # chat feature is set.
        # The bot stays connected to the inboxes, so a new conversation starts pending, the AI's, and
        # a resolved one comes back pending when the visitor writes again.
        bot_id="$(call POST /agent_bots "$(jq -n --arg name "$bot_name" \
            '{name: $name, description: "Posts the \($name) answers into the Hub inboxes."}')" | jq '.id')"
        echo "Made the agent bot '$bot_name' (id $bot_id)." >&2
    else
        echo "Found the agent bot '$bot_name' (id $bot_id)." >&2
    fi

    for inbox_id in "${inbox_ids[@]}"; do
        call POST "/inboxes/$inbox_id/set_agent_bot" "$(jq -n --argjson bot "$bot_id" '{agent_bot: $bot}')" >/dev/null
    done
    echo "Connected the agent bot to the inboxes above." >&2

    # The Web chat inbox is answered by the web chat feature of the hub-agents program, which hears
    # the bot's webhook at <address>/chatwoot. It is not public: it is on the program's private port,
    # which Chatwoot's worker reaches on the shared network, so the address is the internal one,
    # http://hub-agents:8801/webchat. The key is set when the web chat goes live (and only on a stack
    # with the open-webui app), so until then the bot keeps whatever URL it has.
    if [ -n "$webchat_url" ]; then
        call PATCH "/agent_bots/$bot_id" "$(jq -n --arg url "${webchat_url%/}/chatwoot" '{outgoing_url: $url}')" >/dev/null
        echo "Pointed the agent bot's webhook at the web chat (OPENWEBUI_WEBCHAT_BOT_URL)." >&2
        # Chatwoot sends the webhook through SafeFetch (lib/safe_fetch.rb, v4.18.0), which refuses a
        # private address unless this flag is on; without it the bot never reaches hub-agents.
        if [ "$(read_secret CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK)" != "true" ]; then
            echo "CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK is not true: Chatwoot will refuse the bot's webhook to hub-agents (a private address). Set it to true in secrets/$env.env and run 'just chatwoot up' again." >&2
        fi
    else
        echo "OPENWEBUI_WEBCHAT_BOT_URL is not set: the agent bot's webhook is left as it is." >&2
    fi

    # The bot's picture is the brand logo, the same file the Open WebUI agents use. Chatwoot takes it
    # as a multipart `avatar` on the agent bot (Api::V1::Accounts::AgentBotsController, v4.18.0).
    # Chatwoot does not show a checksum of the stored picture, so the logo's sha256 is kept in the
    # bot's own bot_config and the upload is repeated only when it changed. A brand with no logo file
    # leaves the picture as it is (a missing key is "not set" here only; value.sh stays strict for the
    # other callers).
    logo_name="$("$here/../brand/value.sh" BRAND_LOGO_FILE 2>/dev/null || true)"
    logo_file=""
    if [ -n "$logo_name" ]; then
        for folder in logos .; do
            if [ -f "$here/../../brand/$folder/$logo_name" ]; then
                logo_file="$here/../../brand/$folder/$logo_name"
                break
            fi
        done
    fi
    if [ -n "$logo_file" ]; then
        logo_sum="$(sha256sum "$logo_file" | cut -d' ' -f1)"
        current_bot="$(call GET "/agent_bots/$bot_id")"
        if [ "$(jq -r '.bot_config.logo_sha256 // empty' <<<"$current_bot")" = "$logo_sum" ] \
            && [ -n "$(jq -r '.thumbnail // empty' <<<"$current_bot")" ]; then
            echo "The agent bot's picture is already the brand logo." >&2
        else
            curl --silent --show-error --fail-with-body --request PATCH \
                --header "api_access_token: $admin_token" \
                --form "avatar=@$logo_file" --form "bot_config[logo_sha256]=$logo_sum" \
                "$api/agent_bots/$bot_id" >/dev/null
            echo "Uploaded the brand logo as the agent bot's picture." >&2
        fi
    else
        echo "The brand has no logo file: the agent bot's picture is left as it is." >&2
    fi

    bot="$(call GET "/agent_bots/$bot_id")"
else
    echo "No feature that posts into Chatwoot is on: no agent bot." >&2
fi

# The teams are the company's: chatwoot/desk-teams.tsv, one per line, a name and a description
# separated by a tab. The AI picks the team of a chat handoff by its description (list_teams). A
# phone transfer sets the team that the model names in transfer_to_staff, when one has that name.
# Chatwoot saves a team name in lowercase. A team that exists is left as staff have it, except
# auto-assignment: it is off on every run. With it on, setting the team on a conversation picks
# one online member of the team, silently, and nobody is told.
teams="$(call GET /teams)"
while IFS=$'\t' read -r team_name team_description; do
    team_id="$(jq -r --arg name "$team_name" '[.[] | select(.name == $name)][0].id // empty' <<<"$teams")"
    if [ -n "$team_id" ]; then
        echo "Found the team '$team_name'." >&2
    else
        team_id="$(call POST /teams "$(jq -n --arg name "$team_name" --arg description "$team_description" \
            '{name: $name, description: $description, allow_auto_assign: false}')" | jq '.id')"
        echo "Made the team '$team_name'." >&2
    fi
    call PATCH "/teams/$team_id" '{"allow_auto_assign": false}' >/dev/null
    echo "Turned auto-assignment off on the team '$team_name'." >&2
done < <(if [ -f "$teams_file" ]; then grep -v -e '^#' -e '^[[:space:]]*$' "$teams_file"; fi)

# The phone calls are in the Phone inbox: OPENWEBUI_DESK_PHONE_INBOX. The stock widget is on the Web
# chat inbox (OPENWEBUI_DESK_WEBSITE_INBOX), addressed by its website token: CHATWOOT_WEBSITE_TOKEN.
# Only what this run made or found is written; the key of a feature that is off is left as it is.
if [ -n "$phone_inbox_id" ]; then
    set_secret OPENWEBUI_DESK_PHONE_INBOX "$phone_inbox_id"
    echo "Wrote OPENWEBUI_DESK_PHONE_INBOX to secrets/$env.env. Copy it to chatwoot.phone_inbox in open-webui/voice/phone.yaml too." >&2
fi
if [ -n "$website_inbox_id" ]; then
    set_secret OPENWEBUI_DESK_WEBSITE_INBOX "$website_inbox_id"
    set_secret CHATWOOT_WEBSITE_TOKEN "$(jq -r '.website_token' <<<"$website_inbox")"
    echo "Wrote OPENWEBUI_DESK_WEBSITE_INBOX and CHATWOOT_WEBSITE_TOKEN to secrets/$env.env." >&2
fi
if [ -n "$bot" ]; then
    set_secret CHATWOOT_BOT_TOKEN "$(jq -r '.access_token' <<<"$bot")"
    echo "Wrote CHATWOOT_BOT_TOKEN to secrets/$env.env." >&2
fi

# The Hub calls the Platform API to make and sign in Desk users. A Platform App has no
# REST endpoint of its own; Chatwoot only makes one, and reads its token, from the Rails console.
# Idempotent by name, the same as every other row this script keeps: a second run finds the one
# already there instead of making a second.
# The same run turns on the account feature disable_branding, which hides "Powered by" in the
# widget. Chatwoot lists it as a paid feature but v4.18.0-ce honours it, and the Features list has
# no REST route to turn it on.
export HUB_ACCOUNT_ID="$account_id" HUB_PLATFORM_APP_NAME="$platform_app_name"
platform_app_output="$(bash -c "$compose exec -T -e HUB_ACCOUNT_ID -e HUB_PLATFORM_APP_NAME web bundle exec rails runner -" <<'RUBY'
account = Account.find(Integer(ENV.fetch('HUB_ACCOUNT_ID')))
app = PlatformApp.find_or_create_by!(name: ENV.fetch('HUB_PLATFORM_APP_NAME'))
PlatformAppPermissible.find_or_create_by!(platform_app: app, permissible: account)
account.enable_features!('disable_branding')
puts "HUB_PLATFORM_TOKEN=#{app.access_token.token}"
RUBY
)"
platform_token="$(printf '%s\n' "$platform_app_output" | { grep '^HUB_PLATFORM_TOKEN=' || true; } | cut -d= -f2-)"
if [ -z "$platform_token" ]; then
    echo "rails runner did not print the Platform App token. Its output, with the token line removed:" >&2
    printf '%s\n' "$platform_app_output" | grep -v '^HUB_PLATFORM_TOKEN=' >&2
    exit 1
fi
echo "Made or found the Platform App '$platform_app_name', with the account, and turned on disable_branding." >&2

set_secret CHATWOOT_PLATFORM_TOKEN "$platform_token"
echo "Wrote CHATWOOT_PLATFORM_TOKEN to secrets/$env.env." >&2
