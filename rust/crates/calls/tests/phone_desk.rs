mod support;

use calls::Error;
use calls::phone_desk::PhoneContact;
use chatwoot::Error as ChatwootError;
use chrono::{DateTime, Utc};
use serde_json::json;
use support::{BOT_TOKEN, SERVICE_TOKEN, desk, desk_in_inbox, ok, replaying, requests, with};

const ACCOUNT: &str = "/api/v1/accounts/2";
const SOURCE_ID: &str = "5f0c6c2e-0000-4000-8000-000000000007";
const CALL_SOURCE: &str = "goto:84dcee04-ba4d-33c5-b00b-c0e57599fa69";
const CALL_MARKER: &str = "GoTo call 84dcee04-ba4d-33c5-b00b-c0e57599fa69";

fn long_ago() -> DateTime<Utc> {
    DateTime::UNIX_EPOCH
}

fn contact(id: u64, source_id: Option<&str>) -> PhoneContact {
    PhoneContact {
        id,
        source_id: source_id.map(str::to_owned),
    }
}

#[tokio::test]
async fn a_contact_is_found_by_its_exact_number_with_its_inbox_key() {
    let server = replaying(vec![ok("phone_contacts_found")]).await;

    let found = desk(&server).find_contact("+12015550100").await.unwrap();

    assert_eq!(found, Some(contact(7, Some(SOURCE_ID))));
    let seen = requests(&server).await;
    assert_eq!(seen.len(), 1);
    assert_eq!(
        seen[0].line(),
        format!("GET {ACCOUNT}/contacts/search?q=%2B12015550100")
    );
    assert_eq!(seen[0].token.as_deref(), Some(SERVICE_TOKEN));
}

#[tokio::test]
async fn a_contact_with_no_place_in_the_inbox_has_no_key() {
    let server = replaying(vec![ok("phone_contacts_found_no_inbox")]).await;

    let found = desk(&server).find_contact("+12015550100").await.unwrap();

    assert_eq!(found, Some(contact(7, None)));
}

#[tokio::test]
async fn a_part_of_a_number_is_not_a_contact() {
    let server = replaying(vec![ok("contacts_found")]).await;

    assert_eq!(
        desk(&server).find_contact("+1201555012").await.unwrap(),
        None
    );
}

#[tokio::test]
async fn a_contact_is_created_in_the_inbox_as_the_service_user() {
    let server = replaying(vec![ok("phone_contact_created")]).await;

    let created = desk(&server)
        .create_contact("+1 201-555-0100", "+12015550100")
        .await
        .unwrap();

    assert_eq!(created, contact(7, Some(SOURCE_ID)));
    let seen = requests(&server).await;
    assert_eq!(seen.len(), 1);
    assert_eq!(seen[0].line(), format!("POST {ACCOUNT}/contacts"));
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&seen[0].body).unwrap(),
        json!({"name": "+1 201-555-0100", "phone_number": "+12015550100", "inbox_id": 1})
    );
    assert_eq!(seen[0].token.as_deref(), Some(SERVICE_TOKEN));
}

#[tokio::test]
async fn a_number_taken_a_moment_ago_gives_the_contact_that_has_it() {
    let server = replaying(vec![
        with(422, "contact_phone_taken"),
        ok("phone_contacts_found"),
    ])
    .await;

    let found = desk(&server)
        .create_contact("+1 201-555-0100", "+12015550100")
        .await
        .unwrap();

    assert_eq!(found, contact(7, Some(SOURCE_ID)));
    let methods: Vec<String> = requests(&server)
        .await
        .into_iter()
        .map(|seen| seen.method)
        .collect();
    assert_eq!(methods, ["POST", "GET"]);
}

#[tokio::test]
async fn a_refusal_with_no_contact_behind_it_is_thrown_with_chatwoots_words() {
    let server = replaying(vec![with(422, "contact_phone_taken"), ok("contacts_none")]).await;

    let error = desk(&server)
        .create_contact("+1 201-555-0100", "+12015550100")
        .await
        .unwrap_err();

    match error {
        Error::Chatwoot(ChatwootError::Api { status, body }) => {
            assert_eq!(status, 422);
            assert!(body.contains("Phone number has already been taken"));
        }
        other => panic!("{other:?}"),
    }
}

#[tokio::test]
async fn a_contact_is_added_to_the_inbox() {
    let server = replaying(vec![ok("phone_contact_inbox_created")]).await;

    let source_id = desk(&server).add_contact_to_inbox(7).await.unwrap();

    assert_eq!(source_id, SOURCE_ID);
    let seen = requests(&server).await;
    assert_eq!(
        seen[0].line(),
        format!("POST {ACCOUNT}/contacts/7/contact_inboxes")
    );
    assert_eq!(seen[0].body, r#"{"inbox_id":1}"#);
}

#[tokio::test]
async fn the_contacts_conversation_in_the_inbox_is_found() {
    let server = replaying(vec![ok("phone_contact_conversations")]).await;

    assert_eq!(desk(&server).inbox_conversation(7).await.unwrap(), Some(31));
}

#[tokio::test]
async fn a_contact_with_no_conversation_has_none() {
    let server = replaying(vec![ok("phone_contact_conversations_none")]).await;

    assert_eq!(desk(&server).inbox_conversation(7).await.unwrap(), None);
}

#[tokio::test]
async fn a_conversation_is_created_in_the_inbox_as_the_service_user() {
    let server = replaying(vec![ok("phone_conversation_created")]).await;

    let created = desk(&server)
        .create_conversation(7, SOURCE_ID)
        .await
        .unwrap();

    assert_eq!(created, (31, true));
    let seen = requests(&server).await;
    assert_eq!(seen.len(), 1);
    assert_eq!(seen[0].line(), format!("POST {ACCOUNT}/conversations"));
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&seen[0].body).unwrap(),
        json!({"source_id": SOURCE_ID, "inbox_id": 1, "contact_id": 7})
    );
    assert_eq!(seen[0].token.as_deref(), Some(SERVICE_TOKEN));
}

#[tokio::test]
async fn a_create_answer_holding_a_message_is_an_existing_conversation() {
    let mut answer: serde_json::Value =
        serde_json::from_str(&support::fixture("phone_conversation_created")).unwrap();
    answer["messages"] = json!([{
        "id": 1,
        "content": "an earlier message",
        "conversation_id": 31,
        "message_type": 0,
        "created_at": 1790836303
    }]);
    let server = replaying(vec![support::text(&answer.to_string())]).await;

    let created = desk(&server)
        .create_conversation(7, SOURCE_ID)
        .await
        .unwrap();

    assert_eq!(created, (31, false));
}

#[tokio::test]
async fn a_conversation_is_resolved_as_the_service_user() {
    let server = replaying(vec![ok("phone_conversation_resolved")]).await;

    desk(&server).resolve_conversation(31).await.unwrap();

    let seen = requests(&server).await;
    assert_eq!(
        seen[0].line(),
        format!("POST {ACCOUNT}/conversations/31/toggle_status")
    );
    assert_eq!(seen[0].body, r#"{"status":"resolved"}"#);
    assert_eq!(seen[0].token.as_deref(), Some(SERVICE_TOKEN));
}

#[tokio::test]
async fn a_note_is_found_by_its_source_id() {
    let server = replaying(vec![ok("phone_conversation_messages")]).await;

    let found = desk(&server)
        .has_note(31, CALL_SOURCE, CALL_MARKER, long_ago())
        .await
        .unwrap();

    assert!(found);
}

#[tokio::test]
async fn a_note_is_found_by_its_last_line_when_chatwoot_dropped_the_source_id() {
    let server = replaying(vec![ok("phone_conversation_messages_marker_only")]).await;

    let found = desk(&server)
        .has_note(31, CALL_SOURCE, CALL_MARKER, long_ago())
        .await
        .unwrap();

    assert!(found);
}

#[tokio::test]
async fn an_empty_conversation_has_no_note() {
    let server = replaying(vec![ok("phone_conversation_messages_empty")]).await;

    let found = desk(&server)
        .has_note(31, CALL_SOURCE, CALL_MARKER, long_ago())
        .await
        .unwrap();

    assert!(!found);
    let seen = requests(&server).await;
    assert_eq!(seen.len(), 1);
    assert_eq!(seen[0].url, format!("{ACCOUNT}/conversations/31/messages"));
}

#[tokio::test]
async fn a_note_on_an_older_page_is_found() {
    let server = replaying(vec![
        ok("phone_conversation_messages_full"),
        ok("phone_conversation_messages_older"),
    ])
    .await;

    let found = desk(&server)
        .has_note(31, CALL_SOURCE, CALL_MARKER, long_ago())
        .await
        .unwrap();

    assert!(found);
    // 2 is the smallest message id in phone_conversation_messages_full.json.
    assert_eq!(
        requests(&server).await[1].url,
        format!("{ACCOUNT}/conversations/31/messages?before=2")
    );
}

#[tokio::test]
async fn pages_older_than_the_call_are_not_read() {
    let server = replaying(vec![
        ok("phone_conversation_messages_full"),
        ok("phone_conversation_messages_older"),
    ])
    .await;
    // phone_conversation_messages_full.json reaches back to 1790836360, one second before the call.
    let call = DateTime::from_timestamp(1_790_836_361, 0).unwrap();

    let found = desk(&server)
        .has_note(31, CALL_SOURCE, CALL_MARKER, call)
        .await
        .unwrap();

    assert!(!found);
    assert_eq!(requests(&server).await.len(), 1);
}

#[tokio::test]
async fn a_call_note_the_search_finds_in_the_inbox_is_there() {
    let server = replaying(vec![ok("message_search_found")]).await;

    assert!(desk(&server).has_call_note(CALL_MARKER).await.unwrap());

    let seen = requests(&server).await;
    assert_eq!(
        seen[0].line(),
        format!(
            "GET {ACCOUNT}/search/messages?q=GoTo+call+84dcee04-ba4d-33c5-b00b-c0e57599fa69&page=1"
        )
    );
    assert_eq!(seen[0].token.as_deref(), Some(SERVICE_TOKEN));
}

#[tokio::test]
async fn a_call_the_search_does_not_find_has_no_note() {
    let server = replaying(vec![ok("message_search_none")]).await;

    let found = desk(&server)
        .has_call_note("GoTo call 00000000-0000-0000-0000-000000000000")
        .await
        .unwrap();

    assert!(!found);
}

#[tokio::test]
async fn a_note_in_another_inbox_is_not_the_calls_note() {
    let server = replaying(vec![ok("message_search_found")]).await;

    assert!(
        !desk_in_inbox(&server, 2)
            .has_call_note(CALL_MARKER)
            .await
            .unwrap()
    );
}

#[tokio::test]
async fn a_note_is_posted_privately_as_the_bot_with_its_source_id() {
    let server = replaying(vec![ok("message_created")]).await;

    desk(&server)
        .post_note(31, "probe note", Some(CALL_SOURCE))
        .await
        .unwrap();

    let seen = requests(&server).await;
    assert_eq!(
        seen[0].line(),
        format!("POST {ACCOUNT}/conversations/31/messages")
    );
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&seen[0].body).unwrap(),
        json!({"content": "probe note", "message_type": "outgoing", "private": true, "source_id": CALL_SOURCE})
    );
    assert_eq!(seen[0].token.as_deref(), Some(BOT_TOKEN));
}
