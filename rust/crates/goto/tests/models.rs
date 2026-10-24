mod support;

use chrono::{DateTime, Utc};
use goto::models::{Call, CallLine, CallReport, OutsideParty, ReportStaff};
use goto::{Error, report_event_call_id};
use serde_json::{Value, json};
use support::fixture_json;

fn at(utc: &str) -> DateTime<Utc> {
    utc.parse().unwrap()
}

fn staff(
    name: &str,
    extension: &str,
    ringing: Option<&str>,
    connected: Option<&str>,
) -> ReportStaff {
    ReportStaff {
        name: name.into(),
        extension: extension.into(),
        first_ringing: ringing.map(at),
        first_connected: connected.map(at),
    }
}

fn report(name: &str) -> CallReport {
    CallReport::read(&fixture_json(name)).unwrap()
}

#[test]
fn transfer_lists_every_staff_phone_with_when_it_rang_and_answered() {
    let report = report("report_transfer");

    assert_eq!(report.id, "d51fe878-4589-3812-b625-6895cdbd83be");
    assert!(!report.outbound);
    assert_eq!(report.created, at("2026-09-30T18:38:14.189Z"));
    assert_eq!(report.ended, at("2026-09-30T18:44:34.805Z"));
    assert_eq!(
        report.outside,
        Some(OutsideParty {
            number: "+12015550100".into(),
            caller_id_name: Some("PLACEHOLDER  ST".into()),
            first_connected: Some(at("2026-09-30T18:38:43.969Z")),
        })
    );
    assert_eq!(report.company_line.as_deref(), Some("+12025550100"));
    assert_eq!(report.queue_name.as_deref(), Some("Service - Problems"));
    assert!(!report.queue_abandoned);
    assert!(!report.voicemail);
    assert_eq!(
        report.staff,
        [
            staff(
                "Test Person 8648",
                "8648",
                Some("2026-09-30T18:38:36.213Z"),
                Some("2026-09-30T18:38:43.969Z")
            ),
            staff(
                "Test Person 8621",
                "8621",
                Some("2026-09-30T18:38:36.217Z"),
                None
            ),
            staff(
                "Test Person 8614",
                "8614",
                Some("2026-09-30T18:39:25.665Z"),
                Some("2026-09-30T18:39:28.780Z")
            ),
        ]
    );
}

#[test]
fn one_phone_that_shows_up_twice_is_one_person_with_the_earliest_ring() {
    let report = report("report_missed");

    assert_eq!(
        report.staff,
        [staff(
            "Test Person 8615",
            "8615",
            Some("2026-09-28T16:29:29.642Z"),
            None
        )]
    );
}

#[test]
fn failed_voicemail_is_not_a_voicemail() {
    assert!(!report("report_missed").voicemail);
}

#[test]
fn voicemail_that_took_a_message_is_a_voicemail() {
    assert!(report("report_answered_then_voicemail").voicemail);
}

#[test]
fn caller_who_hung_up_in_the_queue_is_marked() {
    let report = report("report_queue_abandon");

    assert!(report.queue_abandoned);
    assert_eq!(report.queue_name.as_deref(), Some("Sales"));
}

#[test]
fn outbound_calls_outside_party_is_the_number_dialed() {
    let report = report("report_outbound_answered");

    assert!(report.outbound);
    assert_eq!(
        report.outside,
        Some(OutsideParty {
            number: "+12015550100".into(),
            caller_id_name: None,
            first_connected: Some(at("2026-09-30T18:07:59.311Z")),
        })
    );
    assert_eq!(report.company_line.as_deref(), Some("+12025550132"));
}

#[test]
fn staff_to_staff_call_has_no_outside_party() {
    assert_eq!(report("report_staff_to_staff").outside, None);
}

#[test]
fn hidden_caller_has_no_outside_party_but_keeps_the_company_line() {
    let report = report("report_anonymous");

    assert_eq!(report.outside, None);
    assert_eq!(report.company_line.as_deref(), Some("+12025550100"));
}

fn malformed(error: Error) -> String {
    match error {
        Error::Malformed(message) => message,
        other => panic!("expected Error::Malformed, got {other:?}"),
    }
}

#[test]
fn report_without_a_call_time_names_the_field_and_the_call() {
    for field in ["callCreated", "callEnded"] {
        let mut value = fixture_json("report_answered");
        value.as_object_mut().unwrap().remove(field);

        let message = malformed(CallReport::read(&value).unwrap_err());

        assert!(message.contains(field), "{message}");
        assert!(
            message.contains("84dcee04-ba4d-33c5-b00b-c0e57599fa69"),
            "{message}"
        );
    }
}

#[test]
fn report_without_a_call_id_names_the_field() {
    let mut value = fixture_json("report_answered");
    value.as_object_mut().unwrap().remove("conversationSpaceId");

    let message = malformed(CallReport::read(&value).unwrap_err());

    assert!(message.contains("conversationSpaceId"), "{message}");
}

#[test]
fn call_state_without_a_timestamp_names_the_field_and_the_call() {
    let mut value = fixture_json("report_answered");
    value["callStates"][1]
        .as_object_mut()
        .unwrap()
        .remove("timestamp");

    let message = malformed(CallReport::read(&value).unwrap_err());

    assert!(message.contains("timestamp"), "{message}");
    assert!(
        message.contains("84dcee04-ba4d-33c5-b00b-c0e57599fa69"),
        "{message}"
    );
}

fn call(name: &str) -> Call {
    Call::read(&fixture_json(name)).unwrap()
}

#[test]
fn inbound_ring_reads_the_caller_and_the_ringing_line() {
    let call = call("call_ringing");

    assert_eq!(call.id, "8a484291-cc5e-31f1-afd2-c9f0eea271d2");
    assert_eq!(call.state, "ACTIVE");
    assert!(!call.outbound);
    assert_eq!(call.outside_number.as_deref(), Some("+12015550123"));
    assert_eq!(
        call.lines,
        [CallLine {
            line_id: "d3d10a08-2269-4872-a904-261c68494270".into(),
            extension: "8625".into(),
            status: "RINGING".into(),
        }]
    );
    assert!(call.lines[0].ringing());
}

#[test]
fn first_event_of_a_call_has_no_line_yet() {
    let call = call("call_starting");

    assert_eq!(call.state, "STARTING");
    assert_eq!(call.outside_number.as_deref(), Some("+12015550123"));
    assert!(call.lines.is_empty());
}

#[test]
fn transfer_rings_only_the_line_it_goes_to() {
    let call = call("call_transfer_ringing");

    assert_eq!(call.lines.len(), 2);
    let ringing: Vec<_> = call.lines.iter().filter(|line| line.ringing()).collect();
    assert_eq!(ringing.len(), 1);
    assert_eq!(ringing[0].extension, "8645");
}

#[test]
fn outbound_call_reads_the_callee() {
    let call = call("call_outbound");

    assert!(call.outbound);
    assert_eq!(call.outside_number.as_deref(), Some("+12015550102"));
    assert_eq!(
        call.lines[0].line_id,
        "ffc88d70-ab57-4b7a-84e4-00242d1334ec"
    );
    assert_eq!(call.lines[0].status, "CONNECTED");
}

#[test]
fn event_without_a_call_is_not_read() {
    assert_eq!(Call::read(&json!({ "type": "call-state" })), None);
}

#[test]
fn report_event_names_its_call() {
    assert_eq!(
        report_event_call_id(&fixture_json("report_summary_event")),
        Some("84dcee04-ba4d-33c5-b00b-c0e57599fa69")
    );
}

#[test]
fn call_event_is_not_a_report_event() {
    let event: Value = fixture_json("call_ringing");

    assert_eq!(report_event_call_id(&event), None);
}
