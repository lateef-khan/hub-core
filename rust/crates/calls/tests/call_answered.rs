mod support;

use calls::ring_alert::CallAnswered;
use goto::models::Call;
use serde_json::Value;
use support::{
    BOT_TOKEN, Reply, SERVICE_TOKEN, desk, desk_in_inbox, goto_replaying, ok, replaying, requests,
    ringing_call, staff, text, users,
};
use wiremock::MockServer;

const ACCOUNT: &str = "/api/v1/accounts/2";

/// The member of staff who answers a call gets the caller's conversation. The number
/// +1 201-555-0123 is contact 1's, whose open conversation 1 is in the Phone inbox, and Dana,
/// who owns the line that rang, is Chatwoot user 3.
async fn handler(chatwoot: Vec<Reply>) -> (CallAnswered, MockServer, MockServer) {
    let chatwoot = replaying(chatwoot).await;
    let (goto_server, goto) = goto_replaying(users()).await;
    let handler = CallAnswered::new(desk(&chatwoot), staff(&goto, &chatwoot));
    (handler, chatwoot, goto_server)
}

fn answered() -> Call {
    let mut call = ringing_call();
    call.lines[0].status = "CONNECTED".into();
    call
}

fn assignment() -> Vec<Reply> {
    vec![
        ok("ring_contacts_found"),
        ok("ring_contact_conversations"),
        ok("agents"),
        text("{}"),
    ]
}

#[tokio::test]
async fn the_staff_member_whose_line_answers_is_given_the_open_conversation_as_the_bot() {
    let (handler, chatwoot, _goto) = handler(assignment()).await;

    handler.on_call(&answered()).await.unwrap();

    let seen = requests(&chatwoot).await;
    assert_eq!(
        seen.iter()
            .map(|seen| format!(
                "{} {} {}",
                seen.method,
                seen.url,
                seen.token.as_deref().unwrap()
            ))
            .collect::<Vec<_>>(),
        [
            format!("GET {ACCOUNT}/contacts/search?q=%2B12015550123 {SERVICE_TOKEN}"),
            format!("GET {ACCOUNT}/contacts/1/conversations {SERVICE_TOKEN}"),
            format!("GET {ACCOUNT}/agents {SERVICE_TOKEN}"),
            format!("POST {ACCOUNT}/conversations/1/assignments {BOT_TOKEN}"),
        ]
    );
    assert_eq!(
        serde_json::from_str::<Value>(&seen[3].body).unwrap(),
        serde_json::json!({"assignee_id": 3})
    );
}

#[tokio::test]
async fn the_same_line_on_later_events_of_the_call_is_given_only_once() {
    let (handler, chatwoot, _goto) = handler(assignment()).await;

    handler.on_call(&answered()).await.unwrap();
    handler.on_call(&answered()).await.unwrap();

    let seen = requests(&chatwoot).await;
    assert_eq!(seen.len(), 4);
    assert_eq!(seen.iter().filter(|seen| seen.method == "POST").count(), 1);
}

// The ring is not an answer: the member may let it ring out, and the next one answers.
#[tokio::test]
async fn a_line_that_did_not_answer_gets_nothing() {
    for status in ["RINGING", "DISCONNECTING", "ANYTHING_ELSE"] {
        let (handler, chatwoot, _goto) = handler(vec![ok("ring_contacts_found")]).await;
        let mut call = answered();
        call.lines[0].status = status.into();

        handler.on_call(&call).await.unwrap();

        assert!(requests(&chatwoot).await.is_empty(), "{status}");
    }
}

// Staff who place a call answer nothing: the caller's own line goes straight to answered.
#[tokio::test]
async fn a_call_staff_placed_assigns_nothing() {
    let (handler, chatwoot, _goto) = handler(vec![ok("ring_contacts_found")]).await;
    let mut call = answered();
    call.outbound = true;

    handler.on_call(&call).await.unwrap();

    assert!(requests(&chatwoot).await.is_empty());
}

// The handoff opens the conversation before the transfer, but a slow Chatwoot can show it
// pending when the first event comes: the next event of the call looks again.
#[tokio::test]
async fn with_no_open_conversation_yet_the_next_event_looks_again() {
    let mut replies = vec![ok("contacts_none")];
    replies.extend(assignment());
    let (handler, chatwoot, _goto) = handler(replies).await;

    handler.on_call(&answered()).await.unwrap();
    assert_eq!(requests(&chatwoot).await.len(), 1);

    handler.on_call(&answered()).await.unwrap();
    let seen = requests(&chatwoot).await;
    assert_eq!(seen.iter().filter(|seen| seen.method == "POST").count(), 1);
}

#[tokio::test]
async fn a_line_no_member_owns_gives_the_conversation_to_nobody_and_is_not_looked_up_again() {
    let (handler, chatwoot, _goto) = handler(vec![
        ok("ring_contacts_found"),
        ok("ring_contact_conversations"),
    ])
    .await;
    let mut call = answered();
    call.lines[0].line_id = "not-a-line".into();

    handler.on_call(&call).await.unwrap();
    handler.on_call(&call).await.unwrap();

    let methods: Vec<String> = requests(&chatwoot)
        .await
        .into_iter()
        .map(|seen| seen.method)
        .collect();
    assert_eq!(methods, ["GET", "GET"]);
}

#[tokio::test]
async fn an_open_conversation_in_another_inbox_is_not_given() {
    let chatwoot = replaying(vec![
        ok("ring_contacts_found"),
        ok("ring_contact_conversations"),
    ])
    .await;
    let (_goto_server, goto) = goto_replaying(users()).await;
    let handler = CallAnswered::new(desk_in_inbox(&chatwoot, 5), staff(&goto, &chatwoot));

    handler.on_call(&answered()).await.unwrap();

    let methods: Vec<String> = requests(&chatwoot)
        .await
        .into_iter()
        .map(|seen| seen.method)
        .collect();
    assert_eq!(methods, ["GET", "GET"]);
}

#[tokio::test]
async fn a_call_with_no_caller_number_assigns_nothing() {
    let (handler, chatwoot, _goto) = handler(vec![ok("ring_contacts_found")]).await;
    let mut call = answered();
    call.outside_number = None;

    handler.on_call(&call).await.unwrap();

    assert!(requests(&chatwoot).await.is_empty());
}
