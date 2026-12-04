#!/usr/bin/env bash
# Makes or updates what the Hub needs in Chatwoot: the inboxes in chatwoot/inboxes.tsv, the teams in
# chatwoot/desk-teams.tsv, the account feature that hides "Powered by", the Hub's Platform App, and
# the agent bot when a feature that posts as the bot is on (read from secrets/<env>.env): the phone
# (OPENWEBUI_PHONE_WEBHOOK_SECRET is set), the call log (OPENWEBUI_CALLS_ENABLED is true) or the chats
# (OPENWEBUI_CHAT_BOT_URL is set). Then writes their tokens into secrets/<env>.env (the Desk keys in
# hub/secrets/hub.example.env).
# The inboxes are the company's: a file that lists none gets none. The hub program reads the same
# file and finds each inbox by its name, so no inbox id goes into any setting.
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
bot_name="$short_name AI"
platform_app_name="$short_name Hub"
teams_file="$here/../../chatwoot/desk-teams.tsv"
inboxes_file="$here/../../chatwoot/inboxes.tsv"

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

call() {
    local method="$1" path="$2" body="${3:-}"
    local args=(--silent --show-error --fail-with-body --request "$method"
        --header "api_access_token: $admin_token"
        --header "Content-Type: application/json")
    [ -n "$body" ] && args+=(--data "$body")
    curl "${args[@]}" "$api$path"
}

# The company's inboxes: chatwoot/inboxes.tsv, one per line, the columns separated by tabs: the name,
# the channel, who answers it, and for a Website inbox the site's address. Lines that start with #
# and blank lines are skipped. The hub program reads the file the same way (rust/crates/inbox-file).
#   channel      api: an API inbox, which setup makes (the phone's is one).
#                website: a Website inbox, Chatwoot's stock widget, which setup makes.
#                existing: any other channel (WhatsApp, Facebook, email, ...). Those need a sign-in
#                with the outside service, so the company connects them once by hand in Chatwoot
#                and the file only names them; setup checks that they are there.
#   answered by  staff: only staff. phone: the phone and the call log write the calls there (one
#                inbox at most). chat <model>: the chat feature answers there with that Open WebUI
#                model.
# Prints the lines as a JSON array; a line that is not right gets an `error`.
read_inboxes() {
    if [ ! -f "$inboxes_file" ]; then
        echo '[]'
        return
    fi
    jq -R -s '
        split("\n") | to_entries
        | map({line: (.key + 1), columns: (.value | split("\t") | map(gsub("^\\s+|\\s+$"; "")))})
        | map(select((.columns | join("")) != "" and (.columns[0] | startswith("#") | not)))
        | map(. + {
            name: .columns[0],
            channel: (.columns[1] // ""),
            answered_by: ((.columns[2] // "") | gsub("\\s+"; " ")),
            website: (.columns[3] // "")
        })
        | map(
            if (.columns | length) < 3 then
                .error = "a line is the inbox'"'"'s name, its channel and who answers it, separated by tabs"
            elif .name == "" then .error = "the inbox'"'"'s name is empty"
            elif (.channel | IN("api", "website", "existing") | not) then
                .error = "the channel of '"'"'\(.name)'"'"' is api, website or existing, not `\(.channel)`"
            elif (.answered_by | test("^(staff|phone|chat [^ ]+)$") | not) then
                .error = "who answers '"'"'\(.name)'"'"' is `staff`, `phone` or `chat <model>`, not `\(.answered_by)`"
            elif .channel == "website" and .website == "" then
                .error = "the Website inbox '"'"'\(.name)'"'"' needs the site'"'"'s address in the fourth column"
            else . end)
        | . as $rows
        | [range(length) as $i | $rows[$i]
            | if .error then .
              elif any($rows[:$i][]; .name == $rows[$i].name) then
                .error = "the inbox '"'"'\(.name)'"'"' is listed twice"
              elif .answered_by == "phone" and any($rows[:$i][]; .answered_by == "phone") then
                .error = "only one inbox is answered by phone"
              else . end]
    ' "$inboxes_file"
}

inboxes="$(read_inboxes)"
inbox_errors="$(jq -r '.[] | select(.error) | "line \(.line) of chatwoot/inboxes.tsv: \(.error)"' <<<"$inboxes")"
if [ -n "$inbox_errors" ]; then
    printf '%s\n' "$inbox_errors" >&2
    exit 1
fi

# A Website inbox takes the brand colour (BRAND_COLOR, a hex like #015BB5, as Chatwoot takes it) when
# the brand has one; else it keeps Chatwoot's. Chatwoot saves the colour in the case it was given. Only
# the widget reads BRAND_COLOR: the ERP's theme is BRAND_ACCENT and BRAND_GRAY.
widget_color=""
if [ "$(jq '[.[] | select(.channel == "website")] | length' <<<"$inboxes")" != 0 ] \
    && widget_color="$("$here/../brand/value.sh" BRAND_COLOR 2>/dev/null)"; then
    if [[ ! "$widget_color" =~ ^#[0-9A-Fa-f]{6}$ ]]; then
        echo "BRAND_COLOR in brand/brand.env is not a #RRGGBB colour: $widget_color" >&2
        exit 1
    fi
fi

# Makes the inbox of one line when Chatwoot has none of that name, and keeps the settings the Hub
# relies on. Prints the inbox id, or nothing for an existing inbox that is not connected yet; the
# messages go to stderr.
#
# Auto-assignment is off on the inboxes setup makes. A handed-off conversation then stays unassigned
# in the inbox's Unassigned list, so any member can take it. With it on, Chatwoot round-robins the
# conversation to one online member, silently. A Website inbox's out-of-office message stays empty:
# request_human says what to tell a person while the office is closed, and Chatwoot's message would
# say it a second time. An existing inbox is the company's, and is left as it is.
ensure_inbox() {
    local row="$1" name channel website type found count id
    name="$(jq -r '.name' <<<"$row")"
    channel="$(jq -r '.channel' <<<"$row")"
    website="$(jq -r '.website' <<<"$row")"
    case "$channel" in
        api) type="Channel::Api" ;;
        website) type="Channel::WebWidget" ;;
        *) type="" ;;
    esac

    found="$(jq -c --arg name "$name" '[.payload[] | select(.name == $name)]' <<<"$chatwoot_inboxes")"
    count="$(jq 'length' <<<"$found")"
    if [ "$count" -gt 1 ]; then
        echo "Chatwoot has $count inboxes named '$name': rename all but one in Chatwoot, then run setup again." >&2
        exit 1
    fi
    id="$(jq -r '.[0].id // empty' <<<"$found")"
    if [ -n "$id" ] && [ -n "$type" ] && [ "$(jq -r '.[0].channel_type' <<<"$found")" != "$type" ]; then
        echo "The Chatwoot inbox '$name' is a $(jq -r '.[0].channel_type' <<<"$found"), not the $channel inbox chatwoot/inboxes.tsv says. Rename one of them." >&2
        exit 1
    fi

    case "$channel" in
        existing)
            if [ -z "$id" ]; then
                echo "Chatwoot has no inbox named '$name' yet. Connect it once by hand in Chatwoot (Settings > Inboxes), with that name, then run setup again. The hub leaves it out until then." >&2
                return
            fi
            echo "Found the inbox '$name' (id $id), which the company connected." >&2
            ;;
        api)
            if [ -z "$id" ]; then
                id="$(call POST /inboxes "$(jq -n --arg name "$name" \
                    '{name: $name, channel: {type: "api", webhook_url: ""}}')" | jq -e '.id | numbers')" || exit 1
                echo "Made the API inbox '$name' (id $id)." >&2
            else
                echo "Found the API inbox '$name' (id $id)." >&2
            fi
            call PATCH "/inboxes/$id" '{"enable_auto_assignment": false}' >/dev/null || exit 1
            echo "Turned auto-assignment off on '$name'." >&2
            ;;
        website)
            local fields
            fields="$(jq -n --arg url "$website" --arg color "$widget_color" \
                '{website_url: $url} + (if $color == "" then {} else {widget_color: $color} end)')"
            if [ -z "$id" ]; then
                id="$(call POST /inboxes "$(jq -n --arg name "$name" --argjson fields "$fields" \
                    '{name: $name, channel: ({type: "web_widget"} + $fields)}')" | jq -e '.id | numbers')" || exit 1
                echo "Made the Website inbox '$name' (id $id)." >&2
            else
                echo "Found the Website inbox '$name' (id $id)." >&2
            fi
            call PATCH "/inboxes/$id" "$(jq -n --argjson fields "$fields" \
                '{out_of_office_message: "", enable_auto_assignment: false, channel: $fields}')" >/dev/null || exit 1
            echo "Set the site and colour of '$name' and turned its auto-assignment off." >&2
            ;;
    esac

    echo "$id"
}

# Each line's inbox, made or found. inbox_ids holds them as "<answered by><tab><id>".
chatwoot_inboxes='{"payload": []}'
if [ "$(jq 'length' <<<"$inboxes")" != 0 ]; then
    chatwoot_inboxes="$(call GET /inboxes)"
fi
inbox_ids=()
while IFS= read -r row; do
    id="$(ensure_inbox "$row")"
    if [ -n "$id" ]; then
        inbox_ids+=("$(jq -r '.answered_by' <<<"$row")"$'\t'"$id")
    fi
done < <(jq -c '.[]' <<<"$inboxes")
# The inboxes that were not in Chatwoot's list before this run are the new ones.
new_inbox_ids=()
for entry in "${inbox_ids[@]}"; do
    id="${entry#*$'\t'}"
    if [ -z "$(jq --argjson id "$id" '.payload[] | select(.id == $id) | .id' <<<"$chatwoot_inboxes")" ]; then
        new_inbox_ids+=("$id")
    fi
done

# Staff who signed in earlier are in the inboxes that were there then; the desk program puts only
# a new member in the listed inboxes. So an inbox that has just been made gets the members of the
# other listed inboxes, once; after that who is in it is the company's to decide. Adding a member
# who is already in is harmless.
if [ "${#new_inbox_ids[@]}" -gt 0 ]; then
    staff_ids='[]'
    for entry in "${inbox_ids[@]}"; do
        id="${entry#*$'\t'}"
        if [[ " ${new_inbox_ids[*]} " != *" $id "* ]]; then
            staff_ids="$(jq -c --argjson more "$(call GET "/inbox_members/$id" | jq -c '[.payload[].id]')" \
                '. + $more | unique' <<<"$staff_ids")"
        fi
    done
    if [ "$staff_ids" != "[]" ]; then
        for id in "${new_inbox_ids[@]}"; do
            call POST /inbox_members "$(jq -n --argjson inbox "$id" --argjson users "$staff_ids" \
                '{inbox_id: $inbox, user_ids: $users}')" >/dev/null
            echo "Put the staff of the other inboxes in the new inbox $id." >&2
        done
    fi
fi

# The features that are on, by the same settings the hub program and this script go by. A stack
# without the open-webui app has none of these keys, so it gets no bot.
chat_url="$(read_secret OPENWEBUI_CHAT_BOT_URL)"
uses_phone_inbox=false
if [ -n "$(read_secret OPENWEBUI_PHONE_WEBHOOK_SECRET)" ] || [ "$(read_secret OPENWEBUI_CALLS_ENABLED)" = true ]; then
    uses_phone_inbox=true
fi
if [ "$uses_phone_inbox" = true ] && [ "$(jq '[.[] | select(.answered_by == "phone")] | length' <<<"$inboxes")" = 0 ]; then
    echo "The phone or the call log is on, but no inbox in chatwoot/inboxes.tsv is answered by phone: add one, such as an API inbox, and run setup again." >&2
fi
if [ -n "$chat_url" ] && [ "$(jq '[.[] | select(.answered_by | startswith("chat "))] | length' <<<"$inboxes")" = 0 ]; then
    echo "The chats are on, but no inbox in chatwoot/inboxes.tsv is answered by chat <model>: add one and run setup again." >&2
fi

# The inboxes the bot posts in: the phone's when the phone or the call log is on, and the chats'
# when the chats are on. Setup never takes the bot out of an inbox; to stop the AI in one, remove
# the bot in Chatwoot (the inbox's Bot Configuration).
bot_inbox_ids=()
for entry in "${inbox_ids[@]}"; do
    answered_by="${entry%%$'\t'*}"
    id="${entry#*$'\t'}"
    if { [ "$answered_by" = phone ] && [ "$uses_phone_inbox" = true ]; } \
        || { [[ "$answered_by" == "chat "* ]] && [ -n "$chat_url" ]; }; then
        bot_inbox_ids+=("$id")
    fi
done

# The phone, the call log and the chats all post as the agent bot, so it is made only for them.
bot=""
if [ "$uses_phone_inbox" = true ] || [ -n "$chat_url" ]; then
    bot_id="$(call GET /agent_bots | jq --arg name "$bot_name" \
        '[.[] | select(.name == $name and .system_bot == false)][0].id // empty')"

    if [ -z "$bot_id" ]; then
        # No outgoing_url yet: the bot's webhook is set below, and only when the address of the chat
        # feature is set.
        # The bot stays connected to the inboxes, so a new conversation starts pending, the AI's, and
        # a resolved one comes back pending when the visitor writes again.
        bot_id="$(call POST /agent_bots "$(jq -n --arg name "$bot_name" \
            '{name: $name, description: "Posts the \($name) answers into the Hub inboxes."}')" | jq -e '.id | numbers')"
        echo "Made the agent bot '$bot_name' (id $bot_id)." >&2
    else
        echo "Found the agent bot '$bot_name' (id $bot_id)." >&2
    fi

    for inbox_id in "${bot_inbox_ids[@]}"; do
        call POST "/inboxes/$inbox_id/set_agent_bot" "$(jq -n --argjson bot "$bot_id" '{agent_bot: $bot}')" >/dev/null
        echo "Connected the agent bot to the inbox $inbox_id." >&2
    done

    # The chat inboxes are answered by the chat feature of the hub-agents program, which hears the
    # bot's webhook at <address>/chatwoot. It is not public: it is on the program's private port,
    # which Chatwoot's worker reaches on the shared network, so the address is the internal one,
    # http://hub-agents:8801/chat. The key is set when the chats go live (and only on a stack with
    # the open-webui app), so until then the bot keeps whatever URL it has.
    if [ -n "$chat_url" ]; then
        call PATCH "/agent_bots/$bot_id" "$(jq -n --arg url "${chat_url%/}/chatwoot" '{outgoing_url: $url}')" >/dev/null
        echo "Pointed the agent bot's webhook at the chats (OPENWEBUI_CHAT_BOT_URL)." >&2
        # Chatwoot sends the webhook through SafeFetch (lib/safe_fetch.rb, v4.18.0), which refuses a
        # private address unless this flag is on; without it the bot never reaches hub-agents.
        if [ "$(read_secret CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK)" != "true" ]; then
            echo "CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK is not true: Chatwoot will refuse the bot's webhook to hub-agents (a private address). Set it to true in secrets/$env.env and run 'just chatwoot up' again." >&2
        fi
    else
        echo "OPENWEBUI_CHAT_BOT_URL is not set: the agent bot's webhook is left as it is." >&2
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
            '{name: $name, description: $description, allow_auto_assign: false}')" | jq -e '.id | numbers')"
        echo "Made the team '$team_name'." >&2
    fi
    call PATCH "/teams/$team_id" '{"allow_auto_assign": false}' >/dev/null
    echo "Turned auto-assignment off on the team '$team_name'." >&2
done < <(if [ -f "$teams_file" ]; then grep -v -e '^#' -e '^[[:space:]]*$' "$teams_file"; fi)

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
