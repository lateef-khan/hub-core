mod support;

use goto::models::{
    CallDirection, CallStateEvent, Notification, NotificationContent, ParticipantType,
};
use support::fixture;

fn notification(name: &str) -> Notification {
    serde_json::from_str(&fixture(name)).unwrap()
}

fn call_state(name: &str) -> CallStateEvent {
    match notification(name).content {
        NotificationContent::CallState(event) => event,
        other => panic!("expected a call-state notification, got {other:?}"),
    }
}

/// Each staff line in the call: its id, extension and status.
fn lines(event: &CallStateEvent) -> Vec<(&str, &str, &str)> {
    event
        .state
        .participants
        .iter()
        .filter_map(|participant| match &participant.kind {
            ParticipantType::Line(line) => Some((
                line.line_id.as_deref()?,
                line.extension_number.as_deref()?,
                participant.status.as_ref()?.value.as_str(),
            )),
            _ => None,
        })
        .collect()
}

/// The `caller` or `callee` number of the first phone-number participant.
fn outside_number(event: &CallStateEvent, outbound: bool) -> Option<&str> {
    event
        .state
        .participants
        .iter()
        .find_map(|participant| match &participant.kind {
            ParticipantType::PhoneNumber(phone) => {
                let side = if outbound {
                    &phone.callee
                } else {
                    &phone.caller
                };
                side.as_ref()?.number.as_deref()
            }
            _ => None,
        })
}

#[test]
fn inbound_ring_reads_the_caller_and_the_ringing_line() {
    let event = call_state("call_ringing");

    assert_eq!(
        event.metadata.conversation_space_id,
        "8a484291-cc5e-31f1-afd2-c9f0eea271d2"
    );
    assert_eq!(event.state.kind, "ACTIVE");
    assert_eq!(event.metadata.direction, Some(CallDirection::Inbound));
    assert_eq!(outside_number(&event, false), Some("+12015550123"));
    assert_eq!(
        lines(&event),
        [("d3d10a08-2269-4872-a904-261c68494270", "8625", "RINGING")]
    );
}

#[test]
fn call_event_envelope_names_its_source_and_time() {
    let notification = notification("call_ringing");

    assert_eq!(notification.source.as_deref(), Some("call-events"));
    assert_eq!(
        notification.timestamp,
        Some("2026-09-25T19:34:05.124Z".parse().unwrap())
    );
}

#[test]
fn first_event_of_a_call_has_no_line_yet() {
    let event = call_state("call_starting");

    assert_eq!(event.state.kind, "STARTING");
    assert_eq!(outside_number(&event, false), Some("+12015550123"));
    assert!(lines(&event).is_empty());
}

#[test]
fn transfer_rings_only_the_line_it_goes_to() {
    let event = call_state("call_transfer_ringing");
    let lines = lines(&event);

    assert_eq!(lines.len(), 2);
    let ringing: Vec<_> = lines
        .iter()
        .filter(|(_, _, status)| *status == "RINGING")
        .collect();
    assert_eq!(ringing.len(), 1);
    assert_eq!(ringing[0].1, "8645");
}

#[test]
fn outbound_call_reads_the_callee() {
    let event = call_state("call_outbound");

    assert_eq!(event.metadata.direction, Some(CallDirection::Outbound));
    assert_eq!(outside_number(&event, true), Some("+12015550102"));
    assert_eq!(
        lines(&event)[0],
        ("ffc88d70-ab57-4b7a-84e4-00242d1334ec", "8654", "CONNECTED")
    );
}

#[test]
fn report_event_names_its_call() {
    let notification = notification("report_summary_event");

    assert_eq!(notification.source.as_deref(), Some("call-events-report"));
    match notification.content {
        NotificationContent::ReportSummary(report) => assert_eq!(
            report.conversation_space_id,
            "84dcee04-ba4d-33c5-b00b-c0e57599fa69"
        ),
        other => panic!("expected a report notification, got {other:?}"),
    }
}

#[test]
fn kind_the_sdk_does_not_read_is_other() {
    let notification: Notification = serde_json::from_str(
        r#"{"source":"presence","type":"presence-state","content":{"status":"AWAY"}}"#,
    )
    .unwrap();

    assert_eq!(notification.content, NotificationContent::Other);
}
