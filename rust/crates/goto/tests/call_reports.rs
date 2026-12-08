mod support;

use chrono::{DateTime, Utc};
use goto::SummaryFilters;
use goto::models::{
    CallDirection, CallerOutcome, ConversationScope, ParticipantType, ReportSummary,
};
use support::{ACCOUNT_KEY, client, fixture, fixture_json, json_reply, mount_token};
use wiremock::matchers::{method, path, path_regex, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

fn at(utc: &str) -> DateTime<Utc> {
    utc.parse().unwrap()
}

fn summary(id: &str, may_be_logged: bool) -> ReportSummary {
    ReportSummary {
        id: id.into(),
        may_be_logged,
    }
}

async fn mount_window(server: &MockServer, marker: Option<&str>, fixture_name: &str) {
    let mock = Mock::given(method("GET"))
        .and(path("/call-events-report/v1/report-summaries"))
        .and(query_param("accountKey", ACCOUNT_KEY))
        .and(query_param("startTime", "2026-09-30T15:00:00.000Z"))
        .and(query_param("endTime", "2026-09-30T15:05:00.000Z"))
        .and(query_param("pageSize", "1000"));
    match marker {
        Some(marker) => mock.and(query_param("pageMarker", marker)),
        None => mock,
    }
    .respond_with(json_reply(200, fixture(fixture_name)))
    .expect(1)
    .mount(server)
    .await;
}

#[tokio::test]
async fn window_of_calls_is_listed_with_the_next_page_marker() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    mount_window(&server, None, "report_summaries_page1").await;

    let page = client(&server)
        .call_reports()
        .summaries_page(at("2026-09-30T15:00:00Z"), at("2026-09-30T15:05:00Z"), None)
        .await
        .unwrap();

    assert_eq!(
        page.calls,
        [
            summary("702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f", true),
            summary("c877ee77-0a08-37cf-873a-7ea644e35398", true),
            summary("371a4e39-5919-3ff1-9ccd-12c647413bd7", true),
        ]
    );
    assert_eq!(page.next_page_marker.as_deref(), Some("page-2"));
}

#[tokio::test]
async fn next_page_is_read_with_its_marker() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    mount_window(&server, Some("page-2"), "report_summaries_page2").await;

    let page = client(&server)
        .call_reports()
        .summaries_page(
            at("2026-09-30T15:00:00Z"),
            at("2026-09-30T15:05:00Z"),
            Some("page-2"),
        )
        .await
        .unwrap();

    assert_eq!(
        page.calls,
        [
            summary("91f717b0-e95b-3be7-8f10-cd7c00462961", false),
            summary("2597f380-a5b5-3023-9a3c-10eea86df80f", true),
            summary("310d5126-4983-3288-b054-a5412f03b37b", true),
        ]
    );
    assert_eq!(page.next_page_marker, None);
}

#[tokio::test]
async fn list_summaries_walks_every_page() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    // The marked request also fits the unmarked mock, so it is mounted first.
    mount_window(&server, Some("page-2"), "report_summaries_page2").await;
    mount_window(&server, None, "report_summaries_page1").await;

    let calls = client(&server)
        .call_reports()
        .list_summaries(at("2026-09-30T15:00:00Z"), at("2026-09-30T15:05:00Z"))
        .await
        .unwrap();

    assert_eq!(calls.len(), 6);
}

#[tokio::test]
async fn list_reads_the_full_report_of_every_call() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    mount_window(&server, None, "report_summaries_page2").await;
    Mock::given(method("GET"))
        .and(path_regex("^/call-events-report/v1/reports/[^/]+$"))
        .respond_with(json_reply(200, fixture("report_outbound_answered")))
        .expect(3)
        .mount(&server)
        .await;

    let reports = client(&server)
        .call_reports()
        .list(at("2026-09-30T15:00:00Z"), at("2026-09-30T15:05:00Z"))
        .await
        .unwrap();

    assert_eq!(reports.len(), 3);
}

#[tokio::test]
async fn one_report_is_read_by_its_call_id() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path(
            "/call-events-report/v1/reports/d51fe878-4589-3812-b625-6895cdbd83be",
        ))
        .respond_with(json_reply(200, fixture("report_transfer")))
        .expect(1)
        .mount(&server)
        .await;

    let report = client(&server)
        .call_reports()
        .get("d51fe878-4589-3812-b625-6895cdbd83be")
        .await
        .unwrap();

    assert_eq!(report.unwrap().id, "d51fe878-4589-3812-b625-6895cdbd83be");
}

#[tokio::test]
async fn report_goto_does_not_have_yet_reads_as_none() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/call-events-report/v1/reports/not-ended-yet"))
        .respond_with(ResponseTemplate::new(404))
        .mount(&server)
        .await;

    let report = client(&server)
        .call_reports()
        .get("not-ended-yet")
        .await
        .unwrap();

    assert!(report.is_none());
}

#[tokio::test]
async fn an_item_that_cannot_be_read_is_skipped_and_the_rest_of_the_page_kept() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    let mut page = fixture_json("report_summaries_page1");
    page["items"][1]["conversationSpaceId"] = serde_json::json!(42);
    Mock::given(method("GET"))
        .and(path("/call-events-report/v1/report-summaries"))
        .respond_with(json_reply(200, page.to_string()))
        .mount(&server)
        .await;

    let page = client(&server)
        .call_reports()
        .summaries_page(at("2026-09-30T15:00:00Z"), at("2026-09-30T15:05:00Z"), None)
        .await
        .unwrap();

    assert_eq!(
        page.calls,
        [
            summary("702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f", true),
            summary("371a4e39-5919-3ff1-9ccd-12c647413bd7", true),
        ]
    );
    assert_eq!(page.next_page_marker.as_deref(), Some("page-2"));
}

#[tokio::test]
async fn each_call_of_the_list_is_read_with_its_times_outcome_line_and_staff() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    mount_window(&server, None, "report_summaries_page1").await;

    let page = client(&server)
        .call_reports()
        .summary_items_page(
            at("2026-09-30T15:00:00Z"),
            at("2026-09-30T15:05:00Z"),
            &SummaryFilters::default(),
            None,
        )
        .await
        .unwrap();

    let inbound = &page.items[0];
    assert_eq!(inbound.call_created, Some(at("2026-09-30T15:04:30.185Z")));
    assert_eq!(inbound.call_answered, Some(at("2026-09-30T15:04:30.484Z")));
    assert_eq!(inbound.call_ended, Some(at("2026-09-30T15:09:10.933Z")));
    assert_eq!(inbound.direction, Some(CallDirection::Inbound));
    assert_eq!(inbound.caller_outcome, Some(CallerOutcome::LeftDialPlan));
    assert_eq!(inbound.call_initiator.as_deref(), Some("DIRECT"));
    let caller = inbound.caller.as_ref().unwrap();
    assert_eq!(caller.number.as_deref(), Some("+12015550100"));
    assert!(matches!(&caller.kind, ParticipantType::PhoneNumber(line)
        if line.number.as_deref() == Some("+12025550132")));
    let staff = &inbound.participants[0];
    assert_eq!(staff.name.as_deref(), Some("Test Person 8625"));
    assert_eq!(staff.number.as_deref(), Some("8625"));
    assert!(matches!(&staff.kind, ParticipantType::Line(line)
        if line.user_key.as_deref() == Some("2029402004371069196")));

    let outbound = &page.items[2];
    assert_eq!(outbound.direction, Some(CallDirection::Outbound));
    assert_eq!(outbound.caller_outcome, Some(CallerOutcome::Normal));
    assert_eq!(
        outbound.participants[0].number.as_deref(),
        Some("+12015550102")
    );
    assert_eq!(page.next_page_marker.as_deref(), Some("page-2"));
}

#[tokio::test]
async fn the_list_is_narrowed_by_scope_and_by_caller_outcome() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path("/call-events-report/v1/report-summaries"))
        .and(query_param("conversationScope", "EXTERNAL"))
        .and(query_param("conversationCallerOutcome", "MISSED"))
        .respond_with(json_reply(200, fixture("report_summaries_page2")))
        .expect(1)
        .mount(&server)
        .await;

    let page = client(&server)
        .call_reports()
        .summary_items_page(
            at("2026-09-30T15:00:00Z"),
            at("2026-09-30T15:05:00Z"),
            &SummaryFilters {
                scope: Some(ConversationScope::External),
                caller_outcomes: vec![CallerOutcome::Missed],
            },
            None,
        )
        .await
        .unwrap();

    assert_eq!(page.items.len(), 3);
    assert_eq!(page.next_page_marker, None);
}

#[tokio::test]
async fn a_report_keeps_every_queue_with_how_long_the_caller_waited() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("GET"))
        .and(path_regex("^/call-events-report/v1/reports/[^/]+$"))
        .respond_with(json_reply(200, fixture("report_queue_abandon")))
        .mount(&server)
        .await;

    let report = client(&server)
        .call_reports()
        .get("queued")
        .await
        .unwrap()
        .unwrap();

    assert_eq!(report.queues.len(), 1);
    let queue = &report.queues[0];
    assert_eq!(
        queue.queue_id.as_deref(),
        Some("2fe22a57-512f-4631-8924-a9118f64be56")
    );
    assert_eq!(queue.queue_name.as_deref(), Some("Sales"));
    assert_eq!(queue.left_queue_reason.as_deref(), Some("ABANDON"));
    assert_eq!(queue.caller_wait_duration, Some(47032));
}
