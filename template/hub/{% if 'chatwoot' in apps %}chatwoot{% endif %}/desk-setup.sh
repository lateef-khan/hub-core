#!/usr/bin/env bash
# Makes or updates what the Hub needs in Chatwoot: the Chat and Phone API inboxes, the agent bot,
# the service user in both inboxes, the teams in chatwoot/desk-teams.tsv, and the Hub's Platform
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
chat_inbox_name="Chat"
phone_inbox_name="Phone"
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

bot_id="$(call GET /agent_bots | jq --arg name "$bot_name" \
    '[.[] | select(.name == $name and .system_bot == false)][0].id // empty')"

if [ -z "$bot_id" ]; then
    # No outgoing_url: the Hub never takes the bot's webhook, it only posts with its token. The bot
    # stays connected to both inboxes, so a new conversation starts pending, the AI's, and a resolved
    # one comes back pending when the visitor writes again.
    bot_id="$(call POST /agent_bots "$(jq -n --arg name "$bot_name" \
        '{name: $name, description: "Posts the \($name) answers into the Chat and Phone inboxes."}')" | jq '.id')"
    echo "Made the agent bot '$bot_name' (id $bot_id)." >&2
else
    echo "Found the agent bot '$bot_name' (id $bot_id)." >&2
fi

for inbox_id in "$chat_inbox_id" "$phone_inbox_id"; do
    call POST "/inboxes/$inbox_id/set_agent_bot" "$(jq -n --argjson bot "$bot_id" '{agent_bot: $bot}')" >/dev/null
done
echo "Connected the agent bot to both inboxes." >&2

bot="$(call GET "/agent_bots/$bot_id")"

# A plain agent only sees conversations in its own inboxes. The Hub finds a caller's conversation
# as the service user, so the service user joins both inboxes. A repeat add is harmless.
if [ -n "$service_token" ]; then
    service_id="$(curl --silent --show-error --fail-with-body \
        --header "api_access_token: $service_token" "$base/api/v1/profile" | jq '.id')"
    for inbox_id in "$chat_inbox_id" "$phone_inbox_id"; do
        call POST /inbox_members "$(jq -n --argjson inbox "$inbox_id" --argjson user "$service_id" \
            '{inbox_id: $inbox, user_ids: [$user]}')" >/dev/null
    done
    echo "Added the service user (id $service_id) to both inboxes." >&2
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
# are in the Phone inbox: Desk__PhoneInboxId.
set_secret Desk__InboxIdentifier "$(jq -r '.inbox_identifier' <<<"$chat_inbox")"
set_secret Chatwoot__Bot__ApiAccessToken "$(jq -r '.access_token' <<<"$bot")"
echo "Wrote Desk__InboxIdentifier and Chatwoot__Bot__ApiAccessToken to secrets/$env.env." >&2

# The Hub calls the Platform API to make and sign in Desk users. A Platform App has no
# REST endpoint of its own; Chatwoot only makes one, and reads its token, from the Rails console.
# Idempotent by name, the same as every other row this script keeps: a second run finds the one
# already there instead of making a second.
export HUB_ACCOUNT_ID="$account_id" HUB_PLATFORM_APP_NAME="$platform_app_name"
platform_app_output="$(bash -c "$compose exec -T -e HUB_ACCOUNT_ID -e HUB_PLATFORM_APP_NAME web bundle exec rails runner -" <<'RUBY'
account = Account.find(Integer(ENV.fetch('HUB_ACCOUNT_ID')))
app = PlatformApp.find_or_create_by!(name: ENV.fetch('HUB_PLATFORM_APP_NAME'))
PlatformAppPermissible.find_or_create_by!(platform_app: app, permissible: account)
puts "HUB_PLATFORM_TOKEN=#{app.access_token.token}"
RUBY
)"
platform_token="$(printf '%s\n' "$platform_app_output" | { grep '^HUB_PLATFORM_TOKEN=' || true; } | cut -d= -f2-)"
if [ -z "$platform_token" ]; then
    echo "rails runner did not print the Platform App token. Its output, with the token line removed:" >&2
    printf '%s\n' "$platform_app_output" | grep -v '^HUB_PLATFORM_TOKEN=' >&2
    exit 1
fi
echo "Made or found the Platform App '$platform_app_name', with the account." >&2

set_secret Chatwoot__Platform__PlatformToken "$platform_token"
set_secret Chatwoot__Admin__ApiAccessToken "$admin_token"
set_secret Desk__InboxId "$chat_inbox_id"
set_secret Desk__PhoneInboxId "$phone_inbox_id"
echo "Wrote Chatwoot__Platform__PlatformToken, Chatwoot__Admin__ApiAccessToken, Desk__InboxId, and Desk__PhoneInboxId to secrets/$env.env." >&2

if [ -z "$service_token" ]; then
    echo "Chatwoot__Service__ApiAccessToken is not set: the Hub cannot list teams or find calls." >&2
fi
