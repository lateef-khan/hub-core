mod support;

use chrono::{DateTime, Utc};
use goto::Error;
use goto::models::{CallReport, OutsideParty, ReportStaff};
use serde_json::Value;
use support::{fixture, fixture_json};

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
    CallReport::from_json(&fixture(name)).unwrap()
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

fn malformed(report: &Value) -> String {
    match CallReport::from_json(&report.to_string()).unwrap_err() {
        Error::Malformed(message) => message,
        other => panic!("expected Error::Malformed, got {other:?}"),
    }
}

#[test]
fn report_without_a_call_time_names_the_field_and_the_call() {
    for field in ["callCreated", "callEnded"] {
        let mut value = fixture_json("report_answered");
        value.as_object_mut().unwrap().remove(field);

        let message = malformed(&value);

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

    let message = malformed(&value);

    assert!(message.contains("conversationSpaceId"), "{message}");
}

#[test]
fn call_state_without_a_timestamp_names_the_field_and_the_call() {
    let mut value = fixture_json("report_answered");
    value["callStates"][1]
        .as_object_mut()
        .unwrap()
        .remove("timestamp");

    let message = malformed(&value);

    assert!(message.contains("timestamp"), "{message}");
    assert!(
        message.contains("84dcee04-ba4d-33c5-b00b-c0e57599fa69"),
        "{message}"
    );
}

// One odd entry in a report's lists must not lose the whole report.
#[test]
fn null_entries_in_a_report_are_skipped() {
    let mut value = fixture_json("report_answered");
    for list in [
        "participants",
        "callStates",
        "interactiveVoiceResponseSystems",
    ] {
        value[list].as_array_mut().unwrap().push(Value::Null);
    }

    let read = CallReport::from_json(&value.to_string()).unwrap();

    assert_eq!(read, report("report_answered"));
}
