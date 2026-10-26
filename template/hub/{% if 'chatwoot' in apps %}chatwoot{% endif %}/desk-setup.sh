#!/usr/bin/env bash
# Makes or updates what the Hub needs in Chatwoot: the Chat and Phone API inboxes, the Web chat
# Website inbox (the stock widget), the agent bot, the service user in all three inboxes, the teams
# in chatwoot/desk-teams.tsv, the account feature that hides "Powered by", and the Hub's Platform
# App. Then writes their ids and tokens into secrets/<env>.env (the Desk keys in
# hub/secrets/hub.example.env).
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
# Read here, before any change: inside $(ensure_website_inbox) a missing key would not stop the
# script. brand/brand.env is never rewritten by an upgrade, so a company from before the Web chat
# inbox has no colour yet.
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
chat_inbox_name="Chat"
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
account_id="$(read_secret Chatwoot__AccountId)"
base="$(read_secret Chatwoot__BaseUrl)"
service_token="$(read_secret Chatwoot__Service__ApiAccessToken)"

: "${admin_token:?set CHATWOOT_ADMIN_TOKEN in secrets/$env.env}"
: "${account_id:?set Chatwoot__AccountId in secrets/$env.env}"
: "${base:?set Chatwoot__BaseUrl in secrets/$env.env}"
api="$base/api/v1/accounts/$account_id"

call() {
    local method="$1" path="$2" body="${3:-}"
    local args=(--silent --show-error --fail-with-body --request "$method"
        --header "api_access_token: $admin_token"
        --header "Content-Type: application/json")
    [ -n "$body" ] && args+=(--data "$body")
    curl "${args[@]}" "$api$path"
}

# Two API inboxes. Chat is the public widget's chat. Phone holds the phone calls, with their
# transcript and the call data the phone system gives. Both have no webhook: the widget hears
# Chatwoot's socket, and the AI catches up from Chatwoot on its next turn. Leave the out-of-office
# message empty on both: request_human and transfer_to_staff say what to tell a person while the
# office is closed, and Chatwoot's message would say it a second time.
#
# Auto-assignment is off on both. A handed-off conversation then stays unassigned in the inbox's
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

chat_inbox_id="$(ensure_inbox "$chat_inbox_name")"
phone_inbox_id="$(ensure_inbox "$phone_inbox_name")"

# Only the Chat inbox's public identifier is needed: the widget is addressed by it.
chat_inbox="$(call GET "/inboxes/$chat_inbox_id")"

# The Web chat inbox is a Website inbox: Chatwoot's stock widget, which the company's site embeds
# (just chatwoot widget-snippet). The colour is the brand's, turned from OKLCH to hex because
# Chatwoot takes only hex. The office hours are copied from the Chat inbox, so staff keep them in
# one place. The out-of-office message stays empty for the reason given above the API inboxes, and
# so does auto-assignment. Chatwoot saves the colour in the case it was given, so the check below
# compares without case.
#
# Prints the inbox id; the messages go to stderr.
ensure_website_inbox() {
    local id color="$widget_color" hours updated
    hours="$(jq -c '{
        working_hours_enabled: (.working_hours_enabled // false),
        timezone: (.timezone // "UTC"),
        out_of_office_message: "",
        working_hours: [(.working_hours // [])[] | {day_of_week, closed_all_day, open_all_day,
            open_hour, open_minutes, close_hour, close_minutes}]
    }' <<<"$chat_inbox")"

    id="$(call GET /inboxes | jq --arg name "$website_inbox_name" \
        '[.payload[] | select(.name == $name and .channel_type == "Channel::WebWidget")][0].id // empty')"
    if [ -z "$id" ]; then
        id="$(call POST /inboxes "$(jq -n --arg name "$website_inbox_name" --arg url "$website_url" --arg color "$color" \
            '{name: $name, channel: {type: "web_widget", website_url: $url, widget_color: $color}}')" | jq '.id')"
        echo "Made the Website inbox '$website_inbox_name' (id $id)." >&2
    else
        echo "Found the Website inbox '$website_inbox_name' (id $id)." >&2
    fi

    updated="$(call PATCH "/inboxes/$id" "$(jq -n --argjson hours "$hours" --arg url "$website_url" --arg color "$color" \
        '$hours + {enable_auto_assignment: false, channel: {website_url: $url, widget_color: $color}}')")"
    if [ "$(jq '.enable_auto_assignment' <<<"$updated")" != "false" ] \
        || [ "$(jq -r '.widget_color | ascii_downcase' <<<"$updated")" != "$color" ]; then
        echo "Chatwoot did not keep the colour or turn off auto-assignment on the inbox '$website_inbox_name'." >&2
        exit 1
    fi
    echo "Set the colour and the office hours of '$website_inbox_name' and turned its auto-assignment off." >&2

    echo "$id"
}

# Whether the Web chat inbox is new. Only a new one needs the staff who are already in the account
# put into it, once; after that who is in it is the company's to decide.
website_inbox_is_new=true
if [ -n "$(call GET /inboxes | jq --arg name "$website_inbox_name" \
    '[.payload[] | select(.name == $name and .channel_type == "Channel::WebWidget")][0].id // empty')" ]; then
    website_inbox_is_new=false
fi
website_inbox_id="$(ensure_website_inbox)"
website_inbox="$(call GET "/inboxes/$website_inbox_id")"

# The staff who sign in through the desk program are in the Chat inbox. A Web chat inbox that has just
# been made gets them too, once, so they can take the conversations a visitor hands over. Adding a
# member who is already in is harmless, and a later run does not add anyone back.
if [ "$website_inbox_is_new" = true ]; then
    staff_ids="$(call GET "/inbox_members/$chat_inbox_id" | jq -c '[.payload[].id]')"
    if [ "$staff_ids" != "[]" ]; then
        call POST /inbox_members "$(jq -n --argjson inbox "$website_inbox_id" --argjson users "$staff_ids" \
            '{inbox_id: $inbox, user_ids: $users}')" >/dev/null
        echo "Added the staff of the Chat inbox to the new Web chat inbox." >&2
    fi
fi

bot_id="$(call GET /agent_bots | jq --arg name "$bot_name" \
    '[.[] | select(.name == $name and .system_bot == false)][0].id // empty')"

if [ -z "$bot_id" ]; then
    # No outgoing_url yet: the bot's webhook is set below, and only when the address of the web chat
    # feature is set.
    # The bot stays connected to the inboxes, so a new conversation starts pending, the AI's, and a
    # resolved one comes back pending when the visitor writes again.
    bot_id="$(call POST /agent_bots "$(jq -n --arg name "$bot_name" \
        '{name: $name, description: "Posts the \($name) answers into the Chat, Phone and Web chat inboxes."}')" | jq '.id')"
    echo "Made the agent bot '$bot_name' (id $bot_id)." >&2
else
    echo "Found the agent bot '$bot_name' (id $bot_id)." >&2
fi

for inbox_id in "$chat_inbox_id" "$phone_inbox_id" "$website_inbox_id"; do
    call POST "/inboxes/$inbox_id/set_agent_bot" "$(jq -n --argjson bot "$bot_id" '{agent_bot: $bot}')" >/dev/null
done
echo "Connected the agent bot to the Chat, Phone and Web chat inboxes." >&2

# The Web chat inbox is answered by the web chat feature of the hub-agents program, which hears
# the bot's webhook at <address>/chatwoot. It is not public: it is on the program's private port, which
# Chatwoot's worker reaches on the shared network, so the address is the internal one,
# http://hub-agents:8801/webchat. The key is set when the web chat goes live (and only on a stack with the
# open-webui app), so until then the bot keeps whatever URL it has.
webchat_url="$(read_secret OPENWEBUI_WEBCHAT_BOT_URL)"
if [ -n "$webchat_url" ]; then
    call PATCH "/agent_bots/$bot_id" "$(jq -n --arg url "${webchat_url%/}/chatwoot" '{outgoing_url: $url}')" >/dev/null
    echo "Pointed the agent bot's webhook at the web chat (OPENWEBUI_WEBCHAT_BOT_URL)." >&2
    # Chatwoot sends the webhook through SafeFetch (lib/safe_fetch.rb, v4.18.0), which refuses a private
    # address unless this flag is on; without it the bot never reaches hub-agents.
    if [ "$(read_secret CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK)" != "true" ]; then
        echo "CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK is not true: Chatwoot will refuse the bot's webhook to hub-agents (a private address). Set it to true in secrets/$env.env and run 'just chatwoot up' again." >&2
    fi
else
    echo "OPENWEBUI_WEBCHAT_BOT_URL is not set: the agent bot's webhook is left as it is." >&2
fi

# The bot's picture is the brand logo, the same file the Open WebUI agents use. Chatwoot takes it as a
# multipart `avatar` on the agent bot (Api::V1::Accounts::AgentBotsController, v4.18.0). Chatwoot does
# not show a checksum of the stored picture, so the logo's sha256 is kept in the bot's own bot_config
# and the upload is repeated only when it changed. A brand with no logo file leaves the picture as it is
# (a missing key is "not set" here only; value.sh stays strict for the other callers).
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

# A plain agent only sees conversations in its own inboxes. The Hub finds a caller's conversation
# as the service user, so the service user joins all three inboxes. A repeat add is harmless.
if [ -n "$service_token" ]; then
    service_id="$(curl --silent --show-error --fail-with-body \
        --header "api_access_token: $service_token" "$base/api/v1/profile" | jq '.id')"
    for inbox_id in "$chat_inbox_id" "$phone_inbox_id" "$website_inbox_id"; do
        call POST /inbox_members "$(jq -n --argjson inbox "$inbox_id" --argjson user "$service_id" \
            '{inbox_id: $inbox, user_ids: [$user]}')" >/dev/null
    done
    echo "Added the service user (id $service_id) to all three inboxes." >&2
fi

# The teams are the company's: chatwoot/desk-teams.tsv, one per line, a name and a description
# separated by a tab. The AI picks the team of a chat handoff by its description (list_teams). A
# phone transfer sets the team whose name is the department's (PhoneTransfer:Departments).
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

# The widget is on the Chat inbox: Desk__InboxIdentifier and Desk__InboxId are its. The phone calls
# are in the Phone inbox: Desk__PhoneInboxId. The stock widget is on the Web chat inbox, addressed by
# its website token: Desk__WebsiteToken.
set_secret Desk__InboxIdentifier "$(jq -r '.inbox_identifier' <<<"$chat_inbox")"
set_secret Desk__WebsiteToken "$(jq -r '.website_token' <<<"$website_inbox")"
set_secret Chatwoot__Bot__ApiAccessToken "$(jq -r '.access_token' <<<"$bot")"
echo "Wrote Desk__InboxIdentifier, Desk__WebsiteToken and Chatwoot__Bot__ApiAccessToken to secrets/$env.env." >&2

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

set_secret Chatwoot__Platform__PlatformToken "$platform_token"
set_secret Chatwoot__Admin__ApiAccessToken "$admin_token"
set_secret Desk__InboxId "$chat_inbox_id"
set_secret Desk__PhoneInboxId "$phone_inbox_id"
set_secret Desk__WebsiteInboxId "$website_inbox_id"
echo "Wrote Chatwoot__Platform__PlatformToken, Chatwoot__Admin__ApiAccessToken, Desk__InboxId, Desk__PhoneInboxId, and Desk__WebsiteInboxId to secrets/$env.env." >&2

if [ -z "$service_token" ]; then
    echo "Chatwoot__Service__ApiAccessToken is not set: the Hub cannot list teams or find calls." >&2
fi
