mod support;

use std::time::Duration;

use calls::call_log::{CallLogCopier, CallLogOptions, CallLogResult};
use chrono_tz::America::Chicago;
use goto::GoToClient;
use serde_json::{Value, json};
use support::{
    Logs, Reply, desk, goto_replaying, lines, ok, recording_pause, replaying, requests, status,
    with,
};
use wiremock::MockServer;

const CALL: &str = "84dcee04-ba4d-33c5-b00b-c0e57599fa69";
const MENU_HANGUP: &str = "229bdd49-32b1-3180-8e2e-6ccf051f388d";
const ACCOUNT: &str = "/api/v1/accounts/2";

const ANSWERED_NOTE: &str = "📞 Inbound call · Answered by Test Person 8625 (8625)\n\
    Line: First +1 202-555-0101 → Service - Premium\n\
    Caller ID: PROBE CALLER, +1 201-555-0100\n\
    Thu Sep 24, 2026, 12:47 PM CDT · waited 0:44 · talked 6:14\n\
    GoTo call 84dcee04-ba4d-33c5-b00b-c0e57599fa69";

fn quick_options() -> CallLogOptions {
    CallLogOptions {
        report_waits: vec![Duration::ZERO],
        resolve_waits: vec![Duration::ZERO, Duration::ZERO],
        time_zone: Chicago,
        ..CallLogOptions::default()
    }
}

fn copier(chatwoot: &MockServer, goto: &GoToClient, options: CallLogOptions) -> CallLogCopier {
    CallLogCopier::new(
        goto.clone(),
        support::company_lines(goto),
        desk(chatwoot),
        options,
        recording_pause().0,
    )
}

/// GoTo's recorded report of the answered call and the lines that give it its brand.
fn answered_replies() -> Vec<Reply> {
    vec![
        ok("report_answered"),
        ok("voice_extensions"),
        ok("voice_phone_numbers"),
    ]
}

async fn assert_goto_was_read(goto: &MockServer) {
    assert_eq!(
        lines(goto).await,
        [
            format!("GET /call-events-report/v1/reports/{CALL}"),
            "GET /voice-admin/v1/extensions?accountKey=1234567890123456789&pageSize=100".to_owned(),
            "GET /voice-admin/v1/phone-numbers?accountKey=1234567890123456789&pageSize=100"
                .to_owned(),
        ]
    );
}

fn logged(logs: &Logs, text: &str) -> bool {
    logs.lines().iter().any(|line| line.contains(text))
}

#[tokio::test]
async fn a_new_number_gets_a_contact_a_resolved_conversation_and_the_note() {
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("contacts_none"),
        ok("phone_contact_created"),
        ok("phone_contact_conversations_none"),
        ok("phone_conversation_created"),
        ok("phone_conversation_resolved"),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    assert_goto_was_read(&goto_server).await;
    let seen = requests(&chatwoot).await;
    assert_eq!(
        seen.iter().map(support::Seen::line).collect::<Vec<_>>(),
        [
            format!("GET {ACCOUNT}/search/messages?q=GoTo+call+{CALL}&page=1"),
            format!("GET {ACCOUNT}/contacts/search?q=%2B12015550100"),
            format!("POST {ACCOUNT}/contacts"),
            format!("GET {ACCOUNT}/contacts/7/conversations"),
            format!("POST {ACCOUNT}/conversations"),
            format!("POST {ACCOUNT}/conversations/31/toggle_status"),
            format!("GET {ACCOUNT}/conversations/31/messages"),
            format!("POST {ACCOUNT}/conversations/31/messages"),
        ]
    );
    assert_eq!(
        serde_json::from_str::<Value>(&seen[2].body).unwrap(),
        json!({"name": "+1 201-555-0100", "phone_number": "+12015550100", "inbox_id": 1})
    );
    let note: Value = serde_json::from_str(&seen[7].body).unwrap();
    assert_eq!(note["content"], ANSWERED_NOTE);
    assert_eq!(note["source_id"], format!("goto:{CALL}"));
    assert_eq!(note["private"], true);
}

fn new_number_replies(resolves: Vec<Reply>) -> Vec<Reply> {
    let mut replies = vec![
        ok("message_search_none"),
        ok("contacts_none"),
        ok("phone_contact_created"),
        ok("phone_contact_conversations_none"),
        ok("phone_conversation_created"),
    ];
    replies.extend(resolves);
    replies.extend([
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ]);
    replies
}

fn toggles(seen: &[support::Seen]) -> usize {
    seen.iter()
        .filter(|seen| seen.url == format!("{ACCOUNT}/conversations/31/toggle_status"))
        .count()
}

#[tokio::test]
async fn a_resolve_that_fails_once_is_tried_again_and_the_note_is_posted() {
    let chatwoot = replaying(new_number_replies(vec![
        status(500),
        ok("phone_conversation_resolved"),
    ]))
    .await;
    let (_goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    let seen = requests(&chatwoot).await;
    assert_eq!(toggles(&seen), 2);
    assert_eq!(
        seen.last().unwrap().line(),
        format!("POST {ACCOUNT}/conversations/31/messages")
    );
}

#[tokio::test]
async fn a_resolve_that_never_works_still_posts_the_note_and_warns_with_the_ids_only() {
    let (logs, _guard) = Logs::capture();
    let chatwoot = replaying(new_number_replies(vec![
        status(500),
        status(500),
        status(500),
    ]))
    .await;
    let (_goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    let seen = requests(&chatwoot).await;
    assert_eq!(toggles(&seen), 3);
    assert_eq!(
        seen.last().unwrap().line(),
        format!("POST {ACCOUNT}/conversations/31/messages")
    );
    assert!(logged(
        &logs,
        &format!(
            "Call log could not resolve conversation 31 for call {CALL}; its note is posted anyway."
        )
    ));
}

#[tokio::test]
async fn a_resolve_that_fails_twice_waits_the_configured_times() {
    let chatwoot = replaying(new_number_replies(vec![
        status(500),
        status(500),
        ok("phone_conversation_resolved"),
    ]))
    .await;
    let (_goto_server, goto) = goto_replaying(answered_replies()).await;
    let (pause, waits) = recording_pause();
    let copier = CallLogCopier::new(
        goto.clone(),
        support::company_lines(&goto),
        desk(&chatwoot),
        CallLogOptions {
            time_zone: Chicago,
            ..CallLogOptions::default()
        },
        pause,
    );

    assert_eq!(copier.copy(CALL).await.unwrap(), CallLogResult::Copied);

    assert_eq!(toggles(&requests(&chatwoot).await), 3);
    assert_eq!(
        *waits.lock().unwrap(),
        [Duration::from_secs(1), Duration::from_secs(5)]
    );
}

#[tokio::test]
async fn an_existing_conversation_chatwoot_hands_back_from_the_create_is_not_resolved_but_gets_the_note()
 {
    let (logs, _guard) = Logs::capture();
    let mut created: Value =
        serde_json::from_str(&support::fixture("phone_conversation_created")).unwrap();
    created["messages"] = json!([{
        "id": 1,
        "content": "an earlier message",
        "conversation_id": 31,
        "message_type": 0,
        "created_at": 1790836303
    }]);
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("contacts_none"),
        ok("phone_contact_created"),
        ok("phone_contact_conversations_none"),
        support::text(&created.to_string()),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (_goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    let seen = requests(&chatwoot).await;
    assert_eq!(toggles(&seen), 0);
    assert_eq!(
        seen.last().unwrap().line(),
        format!("POST {ACCOUNT}/conversations/31/messages")
    );
    assert!(logged(
        &logs,
        &format!(
            "Chatwoot answered the create with an existing conversation; not resolving it. Conversation 31, call {CALL}."
        )
    ));
}

#[tokio::test]
async fn a_conversation_it_found_is_never_resolved() {
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("phone_contacts_found"),
        ok("phone_contact_conversations"),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    assert_goto_was_read(&goto_server).await;
    assert_eq!(toggles(&requests(&chatwoot).await), 0);
}

#[tokio::test]
async fn a_call_already_in_the_conversation_is_not_copied_again() {
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("phone_contacts_found"),
        ok("phone_contact_conversations"),
        ok("phone_conversation_messages"),
    ])
    .await;
    let (goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::AlreadyCopied);
    assert_eq!(
        lines(&goto_server).await,
        [format!("GET /call-events-report/v1/reports/{CALL}")]
    );
    assert!(
        requests(&chatwoot)
            .await
            .iter()
            .all(|seen| seen.method == "GET")
    );
}

#[tokio::test]
async fn a_call_whose_note_search_finds_it_is_not_read_from_goto() {
    let chatwoot = replaying(vec![ok("message_search_found")]).await;
    let (goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::AlreadyCopied);
    assert!(requests(&goto_server).await.is_empty());
    assert_eq!(requests(&chatwoot).await.len(), 1);
}

#[tokio::test]
async fn a_search_that_fails_never_stops_the_copy_and_warns_with_the_call_id_only() {
    let (logs, _guard) = Logs::capture();
    let chatwoot = replaying(vec![
        status(403),
        ok("phone_contacts_found"),
        ok("phone_contact_conversations"),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (_goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    assert_eq!(
        requests(&chatwoot).await.last().unwrap().line(),
        format!("POST {ACCOUNT}/conversations/31/messages")
    );
    assert!(logged(
        &logs,
        &format!(
            "Call log could not search for call {CALL}'s note; the conversation is checked instead."
        )
    ));
}

#[tokio::test]
async fn a_known_contact_with_no_place_in_the_inbox_is_added_before_its_conversation() {
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("phone_contacts_found_no_inbox"),
        ok("phone_contact_conversations_none"),
        ok("phone_contact_inbox_created"),
        ok("phone_conversation_created"),
        ok("phone_conversation_resolved"),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    assert_goto_was_read(&goto_server).await;
    let seen = requests(&chatwoot).await;
    assert_eq!(
        seen.iter()
            .map(|seen| seen.method.as_str())
            .collect::<Vec<_>>(),
        ["GET", "GET", "GET", "POST", "POST", "POST", "GET", "POST"]
    );
    assert_eq!(seen[3].url, format!("{ACCOUNT}/contacts/7/contact_inboxes"));
}

#[tokio::test]
async fn a_number_taken_a_moment_ago_copies_into_the_contact_that_has_it() {
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("contacts_none"),
        with(422, "contact_phone_taken"),
        ok("phone_contacts_found"),
        ok("phone_contact_conversations"),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (goto_server, goto) = goto_replaying(answered_replies()).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    assert_goto_was_read(&goto_server).await;
    assert_eq!(
        lines(&chatwoot).await,
        [
            format!("GET {ACCOUNT}/search/messages?q=GoTo+call+{CALL}&page=1"),
            format!("GET {ACCOUNT}/contacts/search?q=%2B12015550100"),
            format!("POST {ACCOUNT}/contacts"),
            format!("GET {ACCOUNT}/contacts/search?q=%2B12015550100"),
            format!("GET {ACCOUNT}/contacts/7/conversations"),
            format!("GET {ACCOUNT}/conversations/31/messages"),
            format!("POST {ACCOUNT}/conversations/31/messages"),
        ]
    );
}

#[tokio::test]
async fn a_menu_hang_up_only_asks_chatwoot_whether_it_is_copied() {
    let chatwoot = replaying(vec![ok("message_search_none")]).await;
    let (_goto_server, goto) = goto_replaying(vec![ok("report_menu_hangup")]).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(MENU_HANGUP)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Skipped);
    assert_eq!(
        lines(&chatwoot).await,
        [format!(
            "GET {ACCOUNT}/search/messages?q=GoTo+call+{MENU_HANGUP}&page=1"
        )]
    );
}

#[tokio::test]
async fn a_report_that_never_arrives_gives_up_after_every_wait() {
    let chatwoot = replaying(vec![ok("message_search_none")]).await;
    let (goto_server, goto) = goto_replaying(vec![status(404), status(404), status(404)]).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy("not-ended-yet")
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::NotReady);
    assert_eq!(requests(&goto_server).await.len(), 2);
    assert_eq!(requests(&chatwoot).await.len(), 1);
}

#[tokio::test]
async fn the_report_is_asked_for_again_after_each_configured_wait() {
    let chatwoot = replaying(vec![ok("message_search_none")]).await;
    let (goto_server, goto) =
        goto_replaying(vec![status(404), status(404), status(404), status(404)]).await;
    let (pause, waits) = recording_pause();
    let copier = CallLogCopier::new(
        goto.clone(),
        support::company_lines(&goto),
        desk(&chatwoot),
        CallLogOptions::default(),
        pause,
    );

    assert_eq!(
        copier.copy("not-ended-yet").await.unwrap(),
        CallLogResult::NotReady
    );

    assert_eq!(requests(&goto_server).await.len(), 4);
    assert_eq!(
        *waits.lock().unwrap(),
        [30, 60, 60].map(Duration::from_secs)
    );
}

#[tokio::test]
async fn a_note_is_still_posted_without_the_brand_when_goto_cannot_list_the_lines() {
    let chatwoot = replaying(vec![
        ok("message_search_none"),
        ok("phone_contacts_found"),
        ok("phone_contact_conversations"),
        ok("phone_conversation_messages_empty"),
        ok("message_created"),
    ])
    .await;
    let (_goto_server, goto) = goto_replaying(vec![ok("report_answered"), status(403)]).await;

    let result = copier(&chatwoot, &goto, quick_options())
        .copy(CALL)
        .await
        .unwrap();

    assert_eq!(result, CallLogResult::Copied);
    let seen = requests(&chatwoot).await;
    let note: Value = serde_json::from_str(&seen.last().unwrap().body).unwrap();
    assert!(
        note["content"]
            .as_str()
            .unwrap()
            .contains("\nLine: +1 202-555-0101 → Service - Premium\n")
    );
}
