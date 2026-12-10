//! GoTo's Contact Center Analytics and the line legs of a call report, against recorded answers
//! of 2026-12-09 with names, numbers and ids replaced. The expected values are the ones GoTo's
//! admin center exported for that day.

mod support;

use chrono::{DateTime, Duration, Utc};
use goto::models::{
    AgentSuperstate, CallReport, LineLeg, QueueCallOutcome, QueueCallerParty, QueueRef,
    ServiceLevelMet,
};
use serde_json::{Value, json};
use support::{ACCOUNT_KEY, client, fixture, fixture_json, json_reply, mount_token};
use wiremock::matchers::{body_json, method, path};
use wiremock::{Mock, MockServer};

fn at(utc: &str) -> DateTime<Utc> {
    utc.parse().unwrap()
}

fn report_path(report: &str) -> String {
    format!("/contact-center-analytics/v1/accounts/{ACCOUNT_KEY}/{report}")
}

#[tokio::test]
async fn queue_visits_of_a_day_are_read_with_a_post_of_the_utc_range() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    Mock::given(method("POST"))
        .and(path(report_path("queue-caller-details")))
        .and(body_json(json!({
            "startTime": "2026-12-09T05:00:00.000Z",
            "endTime": "2026-12-10T05:00:00.000Z",
            "pageSize": 500,
        })))
        .respond_with(json_reply(200, fixture("cc_queue_callers")))
        .expect(1)
        .mount(&server)
        .await;

    let page = client(&server)
        .contact_center()
        .queue_callers_page(at("2026-12-09T05:00:00Z"), at("2026-12-10T05:00:00Z"), None)
        .await
        .unwrap();

    assert_eq!(page.items.len(), 94);
    assert_eq!(page.next_page_marker, None);
    let first = &page.items[0];
    assert_eq!(first.start_time, Some(at("2026-12-09T14:09:49.656Z")));
    assert_eq!(
        first.conversation_space_ids,
        ["7fca6e99-1e04-5f8f-9122-c9498a3c0321"]
    );
    assert_eq!(first.call_outcome, Some(QueueCallOutcome::Handled));
    assert_eq!(first.left_queue_reason.as_deref(), Some("ANSWERED"));
    assert_eq!(first.wait_time, Some(40));
    assert_eq!(first.agent_ring_time, Some(4));
    assert_eq!(first.talk_duration, Some(846));
    assert_eq!(first.met_service_level, Some(ServiceLevelMet::No));
    assert_eq!(
        first.caller,
        Some(QueueCallerParty {
            number: Some("+12025557710".into())
        })
    );
    assert_eq!(
        first.queue,
        Some(QueueRef {
            id: Some("bf7c902d-4087-52a2-b3ef-a777179b723c".into()),
            name: Some("Support - Registration".into()),
        })
    );
    assert_eq!(
        first.agent.as_ref().and_then(|agent| agent.name.as_deref()),
        Some("Devon Hart (on Devon Hart)")
    );
}

#[tokio::test]
async fn a_later_page_of_agent_states_is_asked_for_by_its_marker() {
    let server = MockServer::start().await;
    mount_token(&server).await;
    let mut first_day = fixture_json("cc_agent_statuses");
    first_day["nextPageMarker"] = Value::from("day-2");
    Mock::given(method("POST"))
        .and(path(report_path("agent-statuses")))
        .and(body_json(json!({
            "startTime": "2026-12-09T05:00:00.000Z",
            "endTime": "2026-12-11T05:00:00.000Z",
            "pageSize": 24,
            "pageMarker": "day-2",
        })))
        .respond_with(json_reply(200, first_day.to_string()))
        .expect(1)
        .mount(&server)
        .await;

    let page = client(&server)
        .contact_center()
        .agent_statuses_page(
            at("2026-12-09T05:00:00Z"),
            at("2026-12-11T05:00:00Z"),
            Some("day-2"),
        )
        .await
        .unwrap();

    assert_eq!(page.items.len(), 1230);
    assert_eq!(page.next_page_marker.as_deref(), Some("day-2"));
    let first = &page.items[0];
    assert_eq!(first.superstate, Some(AgentSuperstate::Available));
    assert_eq!(first.start_time, Some(at("2026-12-09T15:47:08.379Z")));
    assert_eq!(first.end_time, Some(at("2026-12-09T16:24:08.261Z")));
    assert_eq!(first.duration, Some(2_219_882));
}

#[test]
fn each_ring_of_a_line_is_its_own_leg_with_when_it_stopped() {
    let reports = fixture_json("cc_call_reports");
    let report =
        CallReport::from_json(&reports["780b13d9-53f2-540b-81fa-6eaf426ea328"].to_string())
            .unwrap();

    let leg = |name: &str, extension: &str, rang: &str, millis: i64| LineLeg {
        name: name.into(),
        extension: extension.into(),
        ringing: Some(at(rang)),
        connected: None,
        ended: at(rang) + Duration::milliseconds(millis),
    };
    assert_eq!(
        report.lines[..3],
        [
            leg("Casey Morgan", "7123", "2026-12-09T18:10:15.456Z", 30_006),
            leg("Parker Lane", "7129", "2026-12-09T18:10:15.459Z", 30_004),
            leg("Harper Quinn", "7117", "2026-12-09T18:10:15.461Z", 30_002),
        ]
    );
    assert_eq!(report.lines.len(), 6);
}
