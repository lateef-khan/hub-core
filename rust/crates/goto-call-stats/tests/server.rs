//! The MCP endpoint as a person's Claude calls it: JSON-RPC posts to `/mcp`, with a stand-in
//! GoTo that answers with the recorded calls of the GoTo SDK's fixtures (2026-09-30, 15:01 to
//! 15:05 UTC). The expected numbers are worked out by hand from those fixtures.

use std::sync::Arc;

use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use chrono::{DateTime, Utc};
use chrono_tz::Tz;
use goto::{Endpoints, GoToClient, GoToCredentials};
use goto_call_stats::server::router;
use goto_call_stats::stats::Stats;
use hub_mcp::HttpOptions;
use secrecy::SecretString;
use serde_json::{Value, json};
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{method, path, path_regex, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const TOKEN: &str = "s3cret";

fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("../goto/tests/fixtures/{name}.json")).unwrap()
}

fn reply(body: impl Into<String>) -> ResponseTemplate {
    ResponseTemplate::new(200).set_body_raw(body.into(), "application/json")
}

async fn goto() -> MockServer {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/oauth/token"))
        .respond_with(reply(fixture("token_swapped")))
        .mount(&server)
        .await;
    server
}

/// The call list answers with `first`, and with `second` for the page marker `first` gives.
async fn mount_calls(server: &MockServer, first: String, second: String) {
    let list = "/call-events-report/v1/report-summaries";
    Mock::given(method("GET"))
        .and(path(list))
        .and(query_param("pageMarker", "page-2"))
        .respond_with(reply(second))
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path(list))
        .respond_with(reply(first))
        .mount(server)
        .await;
}

async fn mount_recorded_calls(server: &MockServer) {
    mount_calls(
        server,
        fixture("report_summaries_page1"),
        fixture("report_summaries_page2"),
    )
    .await;
}

const HOST: &str = "call-stats.example.test";

fn app(server: &MockServer, zone: Tz) -> Router {
    app_with(server, zone, None)
}

fn app_with(server: &MockServer, zone: Tz, token: Option<&str>) -> Router {
    let base = Url::parse(&server.uri()).unwrap();
    let goto = GoToClient::with_endpoints(
        GoToCredentials {
            client_id: "client-id".into(),
            client_secret: SecretString::from("client-secret"),
            pat: SecretString::from("probe-pat"),
            account_key: Some("1234567890123456789".into()),
        },
        Endpoints {
            token: base.join("oauth/token").unwrap(),
            api: base.clone(),
            admin: base.clone(),
            web_calls: base,
        },
    );
    let now: DateTime<Utc> = "2026-10-01T12:00:00Z".parse().unwrap();
    let stats = Stats::new(goto, None, zone, Arc::new(move || now));
    router(
        Arc::new(stats),
        HttpOptions {
            token: token.map(SecretString::from),
            allowed_hosts: vec![HOST.into()],
        },
    )
}

async fn post(app: Router, token: Option<&str>, body: Value) -> (StatusCode, Value) {
    post_to(app, HOST, token, body).await
}

async fn post_to(app: Router, host: &str, token: Option<&str>, body: Value) -> (StatusCode, Value) {
    let mut request = Request::post("/mcp")
        .header("host", host)
        .header("content-type", "application/json")
        .header("accept", "application/json, text/event-stream");
    if let Some(token) = token {
        request = request.header("authorization", format!("Bearer {token}"));
    }
    let response = app
        .oneshot(request.body(Body::from(body.to_string())).unwrap())
        .await
        .unwrap();
    let status = response.status();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    (
        status,
        serde_json::from_slice(&bytes).unwrap_or(Value::Null),
    )
}

/// The structured answer of one tool call.
async fn call(app: Router, tool: &str, arguments: Value) -> Value {
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": tool, "arguments": arguments },
    });
    let (status, answer) = post(app, None, body).await;
    assert_eq!(status, StatusCode::OK);
    answer["result"]["structuredContent"].clone()
}

#[tokio::test]
async fn only_a_call_on_the_access_host_gets_in() {
    let server = goto().await;
    let body = json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" });

    let (on_access_host, _) = post_to(app(&server, chrono_tz::UTC), HOST, None, body.clone()).await;
    let (on_hub_host, _) =
        post_to(app(&server, chrono_tz::UTC), "hub.example.test", None, body).await;

    assert_eq!(on_access_host, StatusCode::OK);
    assert_eq!(on_hub_host, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn when_a_token_is_set_only_a_caller_with_it_gets_in() {
    let server = goto().await;
    let body = json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" });
    let app = || app_with(&server, chrono_tz::UTC, Some(TOKEN));

    let (without, _) = post(app(), None, body.clone()).await;
    let (wrong, _) = post(app(), Some("nope"), body.clone()).await;
    let (right, _) = post(app(), Some(TOKEN), body).await;

    assert_eq!(without, StatusCode::UNAUTHORIZED);
    assert_eq!(wrong, StatusCode::UNAUTHORIZED);
    assert_eq!(right, StatusCode::OK);
}

#[tokio::test]
async fn the_four_tools_are_listed_and_each_only_reads() {
    let server = goto().await;
    let body = json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" });

    let (_, answer) = post(app(&server, chrono_tz::UTC), Some(TOKEN), body).await;

    let tools = answer["result"]["tools"].as_array().unwrap();
    let mut names: Vec<&str> = tools
        .iter()
        .map(|tool| tool["name"].as_str().unwrap())
        .collect();
    names.sort_unstable();
    assert_eq!(
        names,
        ["call_stats", "list_calls", "phone_directory", "queue_stats"]
    );
    for tool in tools {
        assert_eq!(
            tool["annotations"]["readOnlyHint"], true,
            "{}",
            tool["name"]
        );
        assert_eq!(
            tool["annotations"]["destructiveHint"], false,
            "{}",
            tool["name"]
        );
    }
}

#[tokio::test]
async fn call_stats_counts_the_recorded_calls() {
    let server = goto().await;
    mount_recorded_calls(&server).await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "call_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30" }),
    )
    .await;

    assert_eq!(
        answer["totals"],
        json!({
            "calls": 6, "inbound": 4, "outbound": 2,
            "answered": 4, "missed": 0, "voicemail": 0, "abandoned_in_queue": 0,
            "other_unanswered": 0, "answer_rate": 1.0,
            "talk_seconds_total": 3014, "talk_seconds_avg": 602.8, "talk_seconds_max": 1918,
        })
    );
    assert_eq!(answer["rows"], json!([]));
}

#[tokio::test]
async fn an_inbound_call_no_staff_line_took_is_counted_by_its_outcome() {
    let mut page: Value = serde_json::from_str(&fixture("report_summaries_page1")).unwrap();
    let taken = page["items"][0].clone();
    let mut items = vec![];
    for (id, outcome, staff) in [
        ("missed", "MISSED", false),
        ("voicemail", "VOICEMAIL", false),
        ("queue", "LEFT_QUEUE", false),
        ("unknown", "UNKNOWN", false),
        ("answered-then-voicemail", "VOICEMAIL", true),
    ] {
        let mut item = taken.clone();
        item["conversationSpaceId"] = json!(id);
        item["callerOutcome"] = json!(outcome);
        if !staff {
            item["participants"] = json!([]);
        }
        items.push(item);
    }
    page["items"] = json!(items);
    page["nextPageMarker"] = Value::Null;
    let server = goto().await;
    mount_calls(&server, page.to_string(), String::new()).await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "call_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30" }),
    )
    .await;

    let totals = &answer["totals"];
    assert_eq!(totals["inbound"], 5);
    assert_eq!(totals["answered"], 1);
    assert_eq!(totals["missed"], 1);
    assert_eq!(totals["voicemail"], 1);
    assert_eq!(totals["abandoned_in_queue"], 1);
    assert_eq!(totals["other_unanswered"], 1);
    assert_eq!(totals["answer_rate"], 0.2);
    assert_eq!(totals["talk_seconds_total"], 280);
}

#[tokio::test]
async fn per_user_a_call_counts_for_each_staff_line_in_it() {
    let server = goto().await;
    mount_recorded_calls(&server).await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "call_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30", "group_by": "user" }),
    )
    .await;

    let rows: Vec<(String, u64, u64)> = answer["rows"]
        .as_array()
        .unwrap()
        .iter()
        .map(|row| {
            (
                row["group"].as_str().unwrap().to_owned(),
                row["calls"].as_u64().unwrap(),
                row["talk_seconds_total"].as_u64().unwrap(),
            )
        })
        .collect();
    assert_eq!(
        rows,
        [
            ("Test Person 0008 (0008)".into(), 1, 18),
            ("Test Person 8613 (8613)".into(), 2, 2200),
            ("Test Person 8625 (8625)".into(), 1, 280),
            ("Test Person 8629 (8629)".into(), 1, 516),
            ("Test Person 8631 (8631)".into(), 1, 516),
            ("Test Person 8636 (8636)".into(), 2, 282),
        ]
    );
}

#[tokio::test]
async fn hours_are_in_the_company_time_zone() {
    let server = goto().await;
    mount_recorded_calls(&server).await;

    let answer = call(
        app(&server, chrono_tz::America::Chicago),
        "call_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30", "group_by": "hour" }),
    )
    .await;

    assert_eq!(answer["rows"][0]["group"], "10:00");
    assert_eq!(answer["rows"][0]["calls"], 6);
    assert_eq!(answer["rows"].as_array().unwrap().len(), 1);
}

#[tokio::test]
async fn list_calls_shows_only_the_last_four_digits_of_the_party_outside() {
    let server = goto().await;
    mount_recorded_calls(&server).await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "list_calls",
        json!({ "from": "2026-09-30", "to": "2026-09-30", "limit": 3 }),
    )
    .await;

    let calls = answer["calls"].as_array().unwrap();
    assert_eq!(calls[0]["id"], "702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f");
    assert_eq!(calls[0]["started"], "2026-09-30T15:04:30.185+00:00");
    assert_eq!(calls[0]["outcome"], "answered");
    assert_eq!(calls[0]["outside_number_masked"], "•••0100");
    assert_eq!(calls[0]["company_line"], "+12025550132");
    assert_eq!(calls[0]["talk_seconds"], 280);
    assert_eq!(
        calls[0]["staff"],
        json!([{ "name": "Test Person 8625", "extension": "8625" }])
    );
    assert_eq!(calls[2]["direction"], "outbound");
    assert_eq!(calls[2]["outcome"], "connected");
    assert_eq!(calls[2]["outside_number_masked"], "•••0102");
    assert_eq!(answer["matching"], 6);
    assert_eq!(answer["next_cursor"], "3");
    let text = answer.to_string();
    for full in [
        "+12015550100",
        "+12015550101",
        "+12015550102",
        "PROBE CALLER",
    ] {
        assert!(!text.contains(full), "{full} is in the answer");
    }
}

#[tokio::test]
async fn queue_stats_reads_each_inbound_calls_report_without_the_cache() {
    let server = goto().await;
    mount_recorded_calls(&server).await;
    for (id, report) in [
        (
            "702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f",
            Some("report_queue_abandon"),
        ),
        (
            "c877ee77-0a08-37cf-873a-7ea644e35398",
            Some("report_answered"),
        ),
        (
            "2597f380-a5b5-3023-9a3c-10eea86df80f",
            Some("report_answered"),
        ),
        ("310d5126-4983-3288-b054-a5412f03b37b", None),
    ] {
        let answer = match report {
            Some(report) => reply(fixture(report)),
            None => ResponseTemplate::new(404),
        };
        Mock::given(method("GET"))
            .and(path(format!("/call-events-report/v1/reports/{id}")))
            .respond_with(answer)
            .expect(1)
            .mount(&server)
            .await;
    }
    Mock::given(method("GET"))
        .and(path_regex("^/call-events-report/v1/reports/"))
        .respond_with(ResponseTemplate::new(500))
        .expect(0)
        .mount(&server)
        .await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "queue_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30" }),
    )
    .await;

    assert_eq!(
        answer["rows"],
        json!([
            {
                "queue": "Sales", "period": null,
                "offered": 1, "answered": 0, "abandoned": 1, "other_left": 0,
                "answer_rate": 0.0, "wait_seconds_avg": 47.0, "wait_seconds_max": 47.0,
            },
            {
                "queue": "Service - Premium", "period": null,
                "offered": 2, "answered": 2, "abandoned": 0, "other_left": 0,
                "answer_rate": 1.0, "wait_seconds_avg": 10.3, "wait_seconds_max": 10.3,
            },
        ])
    );
    let notes = answer["notes"].to_string();
    assert!(notes.contains("The queue cache is off"), "{notes}");
    assert!(
        notes.contains("GoTo had no report yet for 1 calls"),
        "{notes}"
    );
}

#[tokio::test]
async fn a_call_counts_once_and_only_in_the_range_it_started_in() {
    let mut page: Value = serde_json::from_str(&fixture("report_summaries_page1")).unwrap();
    let taken = page["items"][0].clone();
    let mut before = taken.clone();
    before["conversationSpaceId"] = json!("started-the-day-before");
    before["callCreated"] = json!("2026-09-29T23:55:00Z");
    let mut inside = taken;
    inside["conversationSpaceId"] = json!("listed-twice");
    page["items"] = json!([before, inside.clone(), inside]);
    page["nextPageMarker"] = Value::Null;
    let server = goto().await;
    mount_calls(&server, page.to_string(), String::new()).await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "call_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30" }),
    )
    .await;

    assert_eq!(answer["totals"]["calls"], 1);
}

#[tokio::test]
async fn a_blank_user_filter_counts_every_call() {
    let server = goto().await;
    mount_recorded_calls(&server).await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "call_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30", "user": "  " }),
    )
    .await;

    assert_eq!(answer["totals"]["calls"], 6);
}

#[tokio::test]
async fn a_report_goto_sends_in_a_shape_it_cannot_read_leaves_out_only_that_call() {
    let server = goto().await;
    mount_recorded_calls(&server).await;
    Mock::given(method("GET"))
        .and(path(
            "/call-events-report/v1/reports/702e4d82-c7e6-30a0-90f0-ce7eaf8f9b4f",
        ))
        .respond_with(reply("{}"))
        .mount(&server)
        .await;
    Mock::given(method("GET"))
        .and(path_regex("^/call-events-report/v1/reports/"))
        .respond_with(reply(fixture("report_answered")))
        .mount(&server)
        .await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "queue_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30", "queue": " " }),
    )
    .await;

    assert_eq!(answer["rows"][0]["queue"], "Service - Premium");
    assert_eq!(answer["rows"][0]["offered"], 3);
    let notes = answer["notes"].to_string();
    assert!(notes.contains("could not be read for 1 calls"), "{notes}");
}

#[tokio::test]
async fn a_call_list_goto_sends_in_a_shape_it_cannot_read_gives_one_plain_error() {
    let server = goto().await;
    mount_calls(&server, r#"{"items": 12015550100}"#.into(), String::new()).await;
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": "call_stats", "arguments": { "from": "2026-09-30", "to": "2026-09-30" } },
    });

    let (_, answer) = post(app(&server, chrono_tz::UTC), Some(TOKEN), body).await;

    assert_eq!(
        answer["error"]["message"],
        "GoTo did not answer. Try again later."
    );
}

#[tokio::test]
async fn a_range_longer_than_92_days_is_refused_with_what_to_do() {
    let server = goto().await;
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": "call_stats", "arguments": { "from": "2026-01-01", "to": "2026-09-30" } },
    });

    let (_, answer) = post(app(&server, chrono_tz::UTC), Some(TOKEN), body).await;

    assert_eq!(
        answer["error"]["message"],
        "The range may be at most 92 days. Ask for it in parts."
    );
}

#[tokio::test]
async fn a_range_before_the_history_names_the_first_whole_day_left() {
    let server = goto().await;
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": "call_stats", "arguments": { "from": "2025-09-01", "to": "2025-09-02" } },
    });

    let (_, answer) = post(app(&server, chrono_tz::UTC), Some(TOKEN), body).await;

    assert_eq!(
        answer["error"]["message"],
        "GoTo keeps calls for 13 months, so from must be on or after 2025-09-02."
    );
}
