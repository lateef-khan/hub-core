mod support;

use std::sync::Arc;
use std::time::Duration;

use calls::call_log::{CallLogCopier, CallLogOptions, CallLogQueue, CallLogResult};
use calls::event_queue::EventQueue;
use calls::event_reader::EventReader;
use calls::ring_alert::{CallAnswered, RingAlert};
use goto::GoToClient;
use goto::models::Notification;
use support::{
    Logs, Reply, desk, goto_replaying, ok, recording_pause, replaying, requests, staff, status,
    users,
};
use wiremock::MockServer;

const REPORTED_CALL: &str = "84dcee04-ba4d-33c5-b00b-c0e57599fa69";
const ACCOUNT: &str = "/api/v1/accounts/2";

fn event(name: &str) -> Notification {
    serde_json::from_str(&support::fixture(name)).unwrap()
}

struct Rig {
    reader: EventReader,
    call_log: Arc<CallLogQueue>,
    chatwoot: MockServer,
    goto: GoToClient,
    _goto_server: MockServer,
}

async fn rig(chatwoot: Vec<Reply>, goto: Vec<Reply>) -> Rig {
    let chatwoot = replaying(chatwoot).await;
    let (goto_server, goto) = goto_replaying(goto).await;
    let staff = staff(&goto, &chatwoot);
    let call_log = Arc::new(CallLogQueue::new());
    let reader = EventReader::new(
        Arc::new(EventQueue::new(EventQueue::CAPACITY)),
        Some(call_log.clone()),
        RingAlert::new(desk(&chatwoot), staff.clone(), None),
        CallAnswered::new(desk(&chatwoot), staff),
    );
    Rig {
        reader,
        call_log,
        chatwoot,
        goto,
        _goto_server: goto_server,
    }
}

#[tokio::test]
async fn a_report_event_goes_to_the_call_log_and_is_not_read_as_a_call() {
    let rig = rig(vec![], vec![]).await;

    rig.reader.read(&event("report_summary_event")).await;

    let call = tokio::time::timeout(Duration::from_secs(5), rig.call_log.next())
        .await
        .unwrap();
    assert_eq!(call, REPORTED_CALL);
    assert!(requests(&rig.chatwoot).await.is_empty());
}

#[tokio::test]
async fn a_handler_that_fails_is_logged_and_the_next_event_is_still_handled() {
    let (logs, _guard) = Logs::capture();
    let mut replies = vec![status(403)];
    replies.extend([
        ok("ring_contacts_found"),
        ok("ring_contact_conversations"),
        ok("agents"),
        ok("message_created"),
    ]);
    let rig = rig(replies, users()).await;

    rig.reader.read(&event("call_ringing")).await;
    rig.reader.read(&event("call_ringing")).await;

    let seen = requests(&rig.chatwoot).await;
    assert_eq!(
        seen.last().unwrap().line(),
        format!("POST {ACCOUNT}/conversations/1/messages")
    );
    assert!(logs.lines().iter().any(|line| {
        line.contains("The ring alert failed on call 8a484291-cc5e-31f1-afd2-c9f0eea271d2.")
    }));
}

#[tokio::test]
async fn the_event_log_line_names_the_kind_and_the_ids_only() {
    let (logs, _guard) = Logs::capture();
    let rig = rig(vec![ok("contacts_none")], vec![]).await;

    rig.reader.read(&event("call_ringing")).await;

    assert!(logs.lines().iter().any(|line| line.ends_with(
        "GoTo call event ACTIVE for call 8a484291-cc5e-31f1-afd2-c9f0eea271d2 with 1 staff lines."
    )));
}

/// GoTo can repeat an event, so one call can be queued twice. Chatwoot's message search can
/// lag behind a new note, so the second copy finds the note in the conversation instead.
#[tokio::test]
async fn same_event_twice_copies_once() {
    let rig = rig(
        vec![
            ok("message_search_none"),
            ok("phone_contacts_found"),
            ok("phone_contact_conversations"),
            ok("phone_conversation_messages_empty"),
            ok("message_created"),
            ok("message_search_none"),
            ok("phone_contacts_found"),
            ok("phone_contact_conversations"),
            ok("phone_conversation_messages"),
        ],
        vec![
            ok("report_answered"),
            ok("voice_extensions"),
            ok("voice_phone_numbers"),
            ok("report_answered"),
        ],
    )
    .await;
    let copier = CallLogCopier::new(
        rig.goto.clone(),
        support::company_lines(&rig.goto),
        desk(&rig.chatwoot),
        CallLogOptions::default(),
        recording_pause().0,
    );

    rig.reader.read(&event("report_summary_event")).await;
    rig.reader.read(&event("report_summary_event")).await;
    assert_eq!(rig.call_log.waiting(), 2);

    let mut results = Vec::new();
    for _ in 0..2 {
        let call = rig.call_log.next().await;
        results.push(copier.copy(&call).await.unwrap());
    }

    assert_eq!(
        results,
        [CallLogResult::Copied, CallLogResult::AlreadyCopied]
    );
    let notes = requests(&rig.chatwoot)
        .await
        .iter()
        .filter(|seen| seen.method == "POST")
        .count();
    assert_eq!(notes, 1);
}
