//! The model's tools: Chatwoot facts, and the hand-off to staff.

mod support;

use std::time::Duration;

use serde_json::json;
use support::{
    BOT_TOKEN, FakeAssistant, HOURS_INBOX, Reply, STAFF_TOKEN, World, fixture, message_event,
};

const SATURDAY: &str = "2026-10-24T15:00:00Z";
const MONDAY_MORNING: &str = "2026-10-26T15:00:00Z";

async fn world(now: &str) -> World {
    let fake = FakeAssistant::default().with_chat("chatwoot:24", "chat-24");
    let world = World::start(fake, now).await;
    world
        .mount(
            "GET",
            &format!("inboxes/{HOURS_INBOX}"),
            200,
            fixture("inbox_hours"),
        )
        .await;
    world
        .mount(
            "POST",
            "conversations/24/toggle_status",
            200,
            fixture("bot_handoff_opened"),
        )
        .await;
    world
        .mount("POST", "conversations/24/assignments", 200, "{}")
        .await;
    world
}

fn request_human_args() -> serde_json::Value {
    json!({
        "team_id": 2,
        "contact_fields": { "probe_serial": " SN123 ", "not_a_field": "x" },
        "summary": "What they want\n- A technician visit",
    })
}

#[tokio::test]
async fn handoff_closed_office_text() {
    // 2026-10-24 is a Saturday, and the office is closed on Saturdays.
    let world = world(SATURDAY).await;

    let result = world
        .tool("chat-24", "request_human", request_human_args())
        .await;

    assert_eq!(
        result,
        "The office is closed now. A person from our team will reply here in this chat when it opens, Monday 2026-10-26 09:00. Your code is 24."
    );
}

#[tokio::test]
async fn handoff_open_office_text() {
    let world = world(MONDAY_MORNING).await;

    let result = world
        .tool("chat-24", "request_human", request_human_args())
        .await;

    assert_eq!(
        result,
        "A person from our team will reply here in this chat. Your code is 24."
    );
}

#[tokio::test]
async fn the_handoff_sets_team_fields_status_and_note_in_order_as_the_right_identity() {
    let world = world(MONDAY_MORNING).await;
    world
        .mount(
            "GET",
            "custom_attribute_definitions",
            200,
            fixture("contact_attribute_definitions"),
        )
        .await;
    world
        .mount(
            "GET",
            "conversations/24",
            200,
            fixture("conversation_shown"),
        )
        .await;
    world
        .mount("PATCH", "contacts/20", 200, fixture("contact_updated"))
        .await;

    world
        .tool("chat-24", "request_human", request_human_args())
        .await;

    let steps: Vec<_> = world
        .calls()
        .await
        .into_iter()
        .map(|call| (call.method, call.route, call.token, call.body))
        .collect();
    assert_eq!(
        steps,
        [
            (
                "POST".into(),
                "conversations/24/assignments".into(),
                BOT_TOKEN.into(),
                json!({ "team_id": 2 })
            ),
            (
                "GET".into(),
                "custom_attribute_definitions".into(),
                STAFF_TOKEN.into(),
                serde_json::Value::Null
            ),
            (
                "GET".into(),
                "conversations/24".into(),
                BOT_TOKEN.into(),
                serde_json::Value::Null
            ),
            (
                "PATCH".into(),
                "contacts/20".into(),
                STAFF_TOKEN.into(),
                json!({ "custom_attributes": { "probe_serial": "SN123" } })
            ),
            (
                "POST".into(),
                "conversations/24/toggle_status".into(),
                BOT_TOKEN.into(),
                json!({ "status": "open" })
            ),
            (
                "POST".into(),
                "conversations/24/messages".into(),
                BOT_TOKEN.into(),
                json!({
                    "content": "Handoff — web chat\n\nWhat they want\n- A technician visit",
                    "message_type": "outgoing",
                    "private": true
                })
            ),
            (
                "GET".into(),
                format!("inboxes/{HOURS_INBOX}"),
                STAFF_TOKEN.into(),
                serde_json::Value::Null
            ),
        ]
    );
}

// A person replying matters more than a team Chatwoot refuses.
#[tokio::test]
async fn a_team_chatwoot_refuses_does_not_stop_the_handoff() {
    let fake = FakeAssistant::default().with_chat("chatwoot:24", "chat-24");
    let world = World::start(fake, MONDAY_MORNING).await;
    world
        .mount(
            "POST",
            "conversations/24/assignments",
            422,
            r#"{"error":"Team not found"}"#,
        )
        .await;
    world
        .mount(
            "POST",
            "conversations/24/toggle_status",
            200,
            fixture("bot_handoff_opened"),
        )
        .await;
    world
        .mount(
            "GET",
            &format!("inboxes/{HOURS_INBOX}"),
            200,
            fixture("inbox_hours"),
        )
        .await;

    let result = world
        .tool(
            "chat-24",
            "request_human",
            json!({ "team_id": 99, "summary": "Needs a person" }),
        )
        .await;

    assert_eq!(
        result,
        "A person from our team will reply here in this chat. Your code is 24."
    );
    let routes: Vec<_> = world
        .calls()
        .await
        .into_iter()
        .map(|call| call.route)
        .collect();
    assert_eq!(
        routes,
        [
            "conversations/24/assignments",
            "conversations/24/toggle_status",
            "conversations/24/messages",
            &format!("inboxes/{HOURS_INBOX}"),
        ]
    );
}

#[tokio::test]
async fn a_conversation_that_cannot_be_opened_tells_the_model_the_tool_failed() {
    let fake = FakeAssistant::default().with_chat("chatwoot:24", "chat-24");
    let world = World::start(fake, MONDAY_MORNING).await;
    world
        .mount("POST", "conversations/24/toggle_status", 500, "{}")
        .await;

    let result = world
        .tool(
            "chat-24",
            "request_human",
            json!({ "summary": "Needs a person" }),
        )
        .await;

    assert_eq!(result, "The tool failed.");
}

#[tokio::test]
async fn hours_the_inbox_cannot_give_leave_the_promise_without_them() {
    let fake = FakeAssistant::default().with_chat("chatwoot:24", "chat-24");
    let world = World::start(fake, SATURDAY).await;
    world
        .mount(
            "POST",
            "conversations/24/toggle_status",
            200,
            fixture("bot_handoff_opened"),
        )
        .await;
    world
        .mount("GET", &format!("inboxes/{HOURS_INBOX}"), 404, "{}")
        .await;

    let result = world
        .tool(
            "chat-24",
            "request_human",
            json!({ "summary": "Needs a person" }),
        )
        .await;

    assert_eq!(
        result,
        "A person from our team will reply here in this chat. Your code is 24."
    );
}

#[tokio::test]
async fn business_hours_answers_the_office_hours_and_reads_the_inbox_once_in_five_minutes() {
    let world = world(SATURDAY).await;

    let first = world.tool("chat-24", "business_hours", json!({})).await;
    world.tool("chat-24", "business_hours", json!({})).await;

    assert_eq!(
        first,
        json!({
            "open": false,
            "time_zone": "America/Chicago",
            "now": "Saturday 10:00",
            "today": "closed",
            "next_opening": "Monday 2026-10-26 09:00",
        })
    );
    let reads = world
        .calls()
        .await
        .into_iter()
        .filter(|call| call.route == format!("inboxes/{HOURS_INBOX}"))
        .count();
    assert_eq!(reads, 1);
}

#[tokio::test]
async fn list_teams_and_list_contact_fields_give_what_the_model_picks_by() {
    let world = world(SATURDAY).await;
    world.mount("GET", "teams", 200, fixture("teams")).await;
    world
        .mount(
            "GET",
            "custom_attribute_definitions",
            200,
            fixture("contact_attribute_definitions"),
        )
        .await;

    let teams = world.tool("chat-24", "list_teams", json!({})).await;
    let fields = world
        .tool("chat-24", "list_contact_fields", json!({}))
        .await;

    assert_eq!(
        teams,
        json!([{ "id": 2, "name": "probe repairs", "description": "Broken machines and parts" }])
    );
    assert_eq!(
        fields,
        json!([{
            "key": "probe_serial",
            "type": "text",
            "description": "The serial number on the frame",
        }])
    );
}

#[tokio::test]
async fn an_unknown_tool_is_named_back_and_a_foreign_chat_is_refused() {
    let fake = FakeAssistant::default()
        .with_chat("chatwoot:24", "chat-24")
        .with_chat("some staff chat", "chat-staff");
    let world = World::start(fake, SATURDAY).await;

    let unknown = world.tool("chat-24", "launch_rocket", json!({})).await;
    let foreign = world.tool("chat-staff", "list_teams", json!({})).await;
    let missing = world.tool("no-such-chat", "list_teams", json!({})).await;

    assert_eq!(unknown, "Unknown tool launch_rocket.");
    assert_eq!(foreign, "The tool failed.");
    assert_eq!(missing, "The tool failed.");
}

// The visitor writes again while the first answer is still being made, and that answer hands the
// conversation to staff: the second message is for the person now, not for the bot.
#[tokio::test]
async fn a_message_queued_before_the_handoff_gets_no_bot_answer() {
    let fake = FakeAssistant::default()
        .with_chat("chatwoot:24", "chat-24")
        .script(vec![Reply::slow(
            "A person will reply here.",
            Duration::from_millis(300),
        )]);
    let world = World::start(fake, MONDAY_MORNING).await;
    for (verb, route, body) in [
        (
            "GET",
            format!("inboxes/{HOURS_INBOX}"),
            fixture("inbox_hours"),
        ),
        (
            "POST",
            "conversations/24/toggle_status".to_owned(),
            fixture("bot_handoff_opened"),
        ),
    ] {
        world.mount(verb, &route, 200, body).await;
    }

    world
        .webhook(message_event(
            24,
            "pending",
            101,
            "incoming",
            "I want a person",
        ))
        .await;
    world
        .webhook(message_event(
            24,
            "pending",
            102,
            "incoming",
            "Please hurry",
        ))
        .await;
    while world.fake.asked().is_empty() {
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
    world
        .tool(
            "chat-24",
            "request_human",
            json!({ "summary": "Needs a person" }),
        )
        .await;
    let mut opened: serde_json::Value =
        serde_json::from_str(&fixture("conversation_shown")).unwrap();
    opened["status"] = json!("open");
    world
        .mount("GET", "conversations/24", 200, opened.to_string())
        .await;

    let posted = world.wait_for_messages(24, 2).await;
    tokio::time::sleep(Duration::from_millis(100)).await;

    assert_eq!(
        world.fake.asked(),
        [("chat-24".to_owned(), "I want a person".to_owned())]
    );
    assert_eq!(world.posted_messages(24).await, posted);
    assert_eq!(posted[0].1["private"], true);
    assert_eq!(
        posted[1].1,
        json!({ "content": "A person will reply here.", "message_type": "outgoing", "private": false })
    );
}
