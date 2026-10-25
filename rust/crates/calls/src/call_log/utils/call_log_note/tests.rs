use std::path::Path;

use chrono::{DateTime, TimeDelta, Utc};
use chrono_tz::{America::Chicago, Tz};
use goto::models::{CallReport, ReportStaff};

use super::{is_worth_logging, marker, source_id, write};

fn read(name: &str) -> CallReport {
    let fixtures = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures");
    let shared = Path::new(env!("CARGO_MANIFEST_DIR")).join("../goto/tests/fixtures");
    let file = [fixtures, shared]
        .into_iter()
        .map(|folder| folder.join(format!("{name}.json")))
        .find(|file| file.exists())
        .unwrap();
    CallReport::read(&serde_json::from_str(&std::fs::read_to_string(file).unwrap()).unwrap())
        .unwrap()
}

fn note(name: &str, brand: Option<&str>) -> String {
    write(&read(name), brand, Chicago)
}

fn staff(name: &str, extension: &str) -> ReportStaff {
    ReportStaff {
        name: name.into(),
        extension: extension.into(),
        first_ringing: None,
        first_connected: None,
    }
}

#[test]
fn an_answered_call() {
    assert_eq!(
        note("report_answered", Some("Acme")),
        "📞 Inbound call · Answered by Test Person 8625 (8625)\n\
         Line: Acme +1 202-555-0101 → Service - Premium\n\
         Caller ID: PROBE CALLER, +1 201-555-0100\n\
         Thu Sep 24, 2026, 12:47 PM CDT · waited 0:44 · talked 6:14\n\
         GoTo call 84dcee04-ba4d-33c5-b00b-c0e57599fa69"
    );
}

#[test]
fn a_transfer_names_everyone_who_answered_in_order() {
    assert_eq!(
        note("report_transfer", Some("Acme")),
        "📞 Inbound call · Answered by Test Person 8648 (8648), then Test Person 8614 (8614)\n\
         Line: Acme +1 202-555-0100 → Service - Problems\n\
         Caller ID: PLACEHOLDER ST, +1 201-555-0100\n\
         Wed Sep 30, 2026, 1:38 PM CDT · waited 0:29 · talked 5:50\n\
         GoTo call d51fe878-4589-3812-b625-6895cdbd83be"
    );
}

#[test]
fn an_answered_call_that_ended_in_voicemail() {
    assert_eq!(
        note("report_answered_then_voicemail", Some("Acme")),
        "📞 Inbound call · Answered by Test Person 8633 (8633) · then voicemail\n\
         Line: Acme +1 202-555-0132 → Operator\n\
         Caller ID: PROBE CALLER, +1 201-555-0100\n\
         Wed Sep 30, 2026, 10:52 AM CDT · waited 0:49 · talked 1:21\n\
         GoTo call b6ad7073-be3a-31d5-a956-777109126542"
    );
}

#[test]
fn a_caller_who_hung_up_in_the_queue() {
    assert_eq!(
        note("report_queue_abandon", Some("Acme")),
        "📞 Inbound call · Caller hung up in queue · rang Test Person 8623 (8623), Test Person 8629 (8629), Test Person 8617 (8617)\n\
         Line: Acme +1 202-555-0101 → Sales\n\
         Caller ID: PROBE CALLER, +1 201-555-0100\n\
         Fri Sep 25, 2026, 11:43 AM CDT\n\
         GoTo call 7d880ac4-8751-387f-8d36-a25e657237cd"
    );
}

#[test]
fn a_missed_call() {
    assert_eq!(
        note("report_missed", Some("Acme")),
        "📞 Inbound call · Missed · rang Test Person 8615 (8615)\n\
         Line: Acme +1 202-555-0132\n\
         Caller ID: PROBE CALLER, +1 201-555-0100\n\
         Mon Sep 28, 2026, 11:29 AM CDT\n\
         GoTo call 2c0be098-e3ea-3416-a589-4c0c4ccc4477"
    );
}

#[test]
fn a_voicemail_nobody_answered() {
    // No call went to voicemail without a staff answer first, so the missed call stands in
    // with its voicemail box marked as having taken a message.
    let mut missed = read("report_missed");
    missed.voicemail = true;

    assert!(
        write(&missed, Some("Acme"), Chicago)
            .starts_with("📞 Inbound call · Voicemail · rang Test Person 8615 (8615)\n")
    );
}

#[test]
fn an_answered_outbound_call() {
    assert_eq!(
        note("report_outbound_answered", Some("Acme")),
        "📞 Outbound call by Test Person 0019 (0019) · Answered\n\
         Line: Acme +1 202-555-0132\n\
         Wed Sep 30, 2026, 1:07 PM CDT · talked 4:17\n\
         GoTo call 02085621-dc03-3ebe-99d2-01f363be5dd4"
    );
}

#[test]
fn an_outbound_call_is_by_the_staff_who_rang_not_by_one_who_never_did() {
    let mut outbound = read("report_outbound_answered");
    outbound.staff.insert(0, staff("Test Person 0001", "0001"));

    assert!(
        write(&outbound, Some("Acme"), Chicago)
            .starts_with("📞 Outbound call by Test Person 0019 (0019) · Answered\n")
    );
}

#[test]
fn an_outbound_call_where_no_staff_has_a_time_is_by_the_first_staff_listed() {
    let mut outbound = read("report_outbound_answered");
    outbound.staff = vec![
        staff("Test Person 0001", "0001"),
        staff("Test Person 0002", "0002"),
    ];

    assert!(
        write(&outbound, Some("Acme"), Chicago)
            .starts_with("📞 Outbound call by Test Person 0001 (0001) · Answered\n")
    );
}

#[test]
fn an_outbound_call_with_no_staff_at_all_has_no_caller() {
    let mut outbound = read("report_outbound_answered");
    outbound.staff.clear();

    assert!(write(&outbound, Some("Acme"), Chicago).starts_with("📞 Outbound call · Answered\n"));
}

#[test]
fn an_unanswered_outbound_call_with_no_staff_at_all_has_no_caller() {
    let mut outbound = read("report_outbound_no_answer");
    outbound.staff.clear();

    assert!(write(&outbound, Some("Acme"), Chicago).starts_with("📞 Outbound call · No answer\n"));
}

#[test]
fn a_missed_call_that_rang_nobody_names_nobody() {
    let mut missed = read("report_missed");
    missed.staff.clear();

    assert!(write(&missed, Some("Acme"), Chicago).starts_with("📞 Inbound call · Missed\nLine:"));
}

#[test]
fn an_unanswered_outbound_call() {
    assert_eq!(
        note("report_outbound_no_answer", Some("Acme")),
        "📞 Outbound call by Test Person 0014 (0014) · No answer\n\
         Line: Acme +1 202-555-0132\n\
         Wed Sep 30, 2026, 12:24 PM CDT\n\
         GoTo call b4e8e87f-7916-3ec6-9054-57bb8fbbfc98"
    );
}

#[test]
fn a_line_with_no_brand_shows_its_number_only() {
    assert!(note("report_missed", None).contains("\nLine: +1 202-555-0132\n"));
}

#[test]
fn a_call_that_reached_staff_is_logged() {
    for name in [
        "report_answered",
        "report_transfer",
        "report_queue_abandon",
        "report_missed",
        "report_outbound_answered",
        "report_outbound_no_answer",
    ] {
        assert!(is_worth_logging(&read(name)), "{name}");
    }
}

#[test]
fn a_call_that_hung_up_in_the_menu_a_staff_to_staff_call_and_a_hidden_number_are_not_logged() {
    for name in [
        "report_menu_hangup",
        "report_staff_to_staff",
        "report_anonymous",
    ] {
        assert!(!is_worth_logging(&read(name)), "{name}");
    }
}

#[test]
fn the_note_is_found_again_by_the_call_id() {
    let id = "84dcee04-ba4d-33c5-b00b-c0e57599fa69";

    assert_eq!(source_id(id), "goto:84dcee04-ba4d-33c5-b00b-c0e57599fa69");
    assert!(note("report_answered", Some("Acme")).ends_with(&marker(id)));
}

#[test]
fn any_report_can_be_written_whether_or_not_it_is_worth_logging() {
    for name in [
        "report_anonymous",
        "report_menu_hangup",
        "report_staff_to_staff",
        "report_answered_then_voicemail",
    ] {
        let report = read(name);
        assert!(
            write(&report, None, Chicago).ends_with(&format!("\nGoTo call {}", report.id)),
            "{name}"
        );
    }
}

fn shifted(report: &CallReport, shift: TimeDelta) -> CallReport {
    let mut moved = report.clone();
    moved.created += shift;
    moved.ended += shift;
    if let Some(outside) = &mut moved.outside {
        outside.first_connected = outside.first_connected.map(|at| at + shift);
    }
    for person in &mut moved.staff {
        person.first_ringing = person.first_ringing.map(|at| at + shift);
        person.first_connected = person.first_connected.map(|at| at + shift);
    }
    moved
}

#[test]
fn a_call_in_january_shows_central_standard_time() {
    let answered = read("report_answered");
    let january: DateTime<Utc> = "2026-01-14T17:47:45.765Z".parse().unwrap();

    let note = write(
        &shifted(&answered, january - answered.created),
        None,
        Chicago,
    );

    assert!(note.contains("\nWed Jan 14, 2026, 11:47 AM CST · waited 0:44 · talked 6:14\n"));
}

#[test]
fn the_zone_comes_from_the_setting() {
    let note = write(&read("report_answered"), None, Tz::UTC);

    assert!(note.contains("\nThu Sep 24, 2026, 5:47 PM UTC · waited 0:44 · talked 6:14\n"));
}

fn talked_for(span: TimeDelta) -> String {
    let mut answered = read("report_answered");
    let connected = answered
        .staff
        .iter()
        .filter_map(|person| person.first_connected)
        .min()
        .unwrap();
    answered.ended = connected + span;
    write(&answered, None, Chicago)
}

#[test]
fn a_call_over_an_hour_shows_hours_minutes_and_seconds_of_talk_time() {
    assert!(talked_for(TimeDelta::seconds(3600 + 2 * 60 + 5)).contains(" · talked 1:02:05\n"));
}

#[test]
fn a_call_over_a_day_shows_total_hours_not_a_wrapped_one() {
    assert!(talked_for(TimeDelta::seconds(25 * 3600 + 5)).contains(" · talked 25:00:05\n"));
}
