//! The MCP endpoint as a person's Claude calls it: JSON-RPC posts to `/mcp`, with a stand-in
//! GoTo that answers with the recorded calls of the GoTo SDK's fixtures (2026-09-30, 15:01 to
//! 15:05 UTC). The expected numbers are worked out by hand from those fixtures. The Contact
//! Center tools read the recorded answers of 2026-12-09 (`cc_*`, names and numbers replaced),
//! and their expected numbers are the ones GoTo's admin center exported for that day.

use std::sync::Arc;
use std::sync::atomic::{AtomicI64, Ordering};

use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use chrono::{DateTime, TimeDelta, Utc};
use chrono_tz::Tz;
use goto::{Endpoints, GoToClient, GoToCredentials};
use goto_mcp::server::router;
use goto_mcp::stats::Stats;
use hub_mcp::HttpOptions;
use secrecy::SecretString;
use serde_json::{Value, json};
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{body_partial_json, method, path, path_regex, query_param};
use wiremock::{Mock, MockServer, Respond, ResponseTemplate};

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
    app_with(server, zone, None, "2026-10-01T12:00:00Z")
}

/// The app as it ran when the Contact Center answers were recorded.
fn app_on_2026_12_10(server: &MockServer) -> Router {
    app_with(
        server,
        chrono_tz::America::New_York,
        None,
        "2026-12-10T00:23:52Z",
    )
}

fn app_with(server: &MockServer, zone: Tz, token: Option<&str>, now: &str) -> Router {
    let now: DateTime<Utc> = now.parse().unwrap();
    app_with_clock(server, zone, token, Arc::new(move || now))
}

fn app_with_clock(
    server: &MockServer,
    zone: Tz,
    token: Option<&str>,
    clock: Arc<dyn Fn() -> DateTime<Utc> + Send + Sync>,
) -> Router {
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
    let stats = Stats::new(goto, None, zone, clock);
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
    let app = || app_with(&server, chrono_tz::UTC, Some(TOKEN), "2026-10-01T12:00:00Z");

    let (without, _) = post(app(), None, body.clone()).await;
    let (wrong, _) = post(app(), Some("nope"), body.clone()).await;
    let (right, _) = post(app(), Some(TOKEN), body).await;

    assert_eq!(without, StatusCode::UNAUTHORIZED);
    assert_eq!(wrong, StatusCode::UNAUTHORIZED);
    assert_eq!(right, StatusCode::OK);
}

#[tokio::test]
async fn the_six_tools_are_listed_and_each_only_reads() {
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
        [
            "agent_stats",
            "call_stats",
            "list_calls",
            "phone_directory",
            "queue_callers",
            "queue_stats"
        ]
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
    assert_eq!(answer["complete"], true);
    let notes = answer["notes"].to_string();
    assert!(notes.contains("The queue cache is off"), "{notes}");
    assert!(
        notes.contains("GoTo had no report yet for 1 calls"),
        "{notes}"
    );
}

/// A GoTo whose call reports each take 25 seconds of the clock `seconds` counts, so an ask
/// passes its one-minute budget after one round of reads.
struct SlowReports {
    seconds: Arc<AtomicI64>,
}

impl Respond for SlowReports {
    fn respond(&self, request: &wiremock::Request) -> ResponseTemplate {
        self.seconds.fetch_add(25, Ordering::SeqCst);
        let report = if request.url.path().contains("/abandoned-") {
            "report_queue_abandon"
        } else {
            "report_answered"
        };
        reply(fixture(report))
    }
}

/// 12 inbound calls on 2026-09-30: 4 whose report says the caller left Sales, and 8 that
/// Service - Premium answered.
async fn mount_twelve_queue_calls(server: &MockServer, seconds: &Arc<AtomicI64>) {
    let mut page: Value = serde_json::from_str(&fixture("report_summaries_page1")).unwrap();
    let inbound = page["items"][0].clone();
    let items: Vec<Value> = (0..12)
        .map(|n| {
            let mut item = inbound.clone();
            let kind = if n % 3 == 0 { "abandoned" } else { "answered" };
            item["conversationSpaceId"] = json!(format!("{kind}-{n:02}"));
            item["callCreated"] = json!(format!("2026-09-30T15:{n:02}:00Z"));
            item
        })
        .collect();
    page["items"] = json!(items);
    page["nextPageMarker"] = Value::Null;
    mount_calls(server, page.to_string(), String::new()).await;
    Mock::given(method("GET"))
        .and(path_regex("^/call-events-report/v1/reports/"))
        .respond_with(SlowReports {
            seconds: seconds.clone(),
        })
        .mount(server)
        .await;
}

/// The app with a clock that stands at 2026-10-01 12:00 UTC plus `seconds`.
fn app_on_moving_clock(server: &MockServer, seconds: &Arc<AtomicI64>) -> Router {
    let start: DateTime<Utc> = "2026-10-01T12:00:00Z".parse().unwrap();
    let seconds = seconds.clone();
    app_with_clock(
        server,
        chrono_tz::UTC,
        None,
        Arc::new(move || start + TimeDelta::seconds(seconds.load(Ordering::SeqCst))),
    )
}

/// `(queue, offered, answered, abandoned, other_left)` of each row.
fn queue_counts(rows: &Value) -> Vec<(String, u64, u64, u64, u64)> {
    rows.as_array()
        .unwrap()
        .iter()
        .map(|row| {
            let count = |field: &str| row[field].as_u64().unwrap();
            (
                row["queue"].as_str().unwrap().to_owned(),
                count("offered"),
                count("answered"),
                count("abandoned"),
                count("other_left"),
            )
        })
        .collect()
}

#[tokio::test]
async fn queue_stats_answers_in_parts_that_add_up_to_every_call() {
    let server = goto().await;
    let seconds = Arc::new(AtomicI64::new(0));
    mount_twelve_queue_calls(&server, &seconds).await;
    let ask = json!({ "from": "2026-09-30", "to": "2026-09-30" });

    let mut parts = vec![
        call(
            app_on_moving_clock(&server, &seconds),
            "queue_stats",
            ask.clone(),
        )
        .await,
    ];
    while parts.last().unwrap()["complete"] == false {
        let mut next = ask.clone();
        next["cursor"] = parts.last().unwrap()["next_cursor"].clone();
        parts.push(call(app_on_moving_clock(&server, &seconds), "queue_stats", next).await);
    }

    assert_eq!(parts.len(), 3);
    let first = parts[0]["notes"][0].as_str().unwrap();
    let cursor = parts[0]["next_cursor"].as_str().unwrap();
    assert_eq!(
        first,
        format!(
            "Partial: 5 of 12 calls counted. Call queue_stats again with cursor={cursor} to continue."
        )
    );
    let mut sums: Vec<(String, u64, u64, u64, u64)> = Vec::new();
    for part in &parts {
        for (queue, offered, answered, abandoned, other_left) in queue_counts(&part["rows"]) {
            match sums.iter_mut().find(|sum| sum.0 == queue) {
                Some(sum) => {
                    sum.1 += offered;
                    sum.2 += answered;
                    sum.3 += abandoned;
                    sum.4 += other_left;
                }
                None => sums.push((queue, offered, answered, abandoned, other_left)),
            }
        }
    }
    sums.sort();
    let every_call = [
        ("Sales".to_owned(), 4, 0, 4, 0),
        ("Service - Premium".to_owned(), 8, 8, 0, 0),
    ];
    assert_eq!(sums, every_call);
    let whole = call(app(&server, chrono_tz::UTC), "queue_stats", ask).await;
    assert_eq!(whole["complete"], true);
    assert_eq!(queue_counts(&whole["rows"]), every_call);
}

#[tokio::test]
async fn a_queue_stats_cursor_given_with_another_ask_is_refused() {
    let server = goto().await;
    let seconds = Arc::new(AtomicI64::new(0));
    mount_twelve_queue_calls(&server, &seconds).await;
    let first = call(
        app_on_moving_clock(&server, &seconds),
        "queue_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30" }),
    )
    .await;
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": "queue_stats", "arguments": {
            "from": "2026-09-30", "to": "2026-09-30", "queue": "Sales", "cursor": first["next_cursor"],
        } },
    });

    let (_, answer) = post(app(&server, chrono_tz::UTC), None, body).await;

    assert_eq!(
        answer["error"]["message"],
        "This cursor belongs to another ask. Give the same from, to, group_by and queue as the ask that gave it, or leave cursor out to start again."
    );
}

#[tokio::test]
async fn a_queue_named_with_spaces_around_it_matches_and_shows_without_them() {
    let server = goto().await;
    mount_recorded_calls(&server).await;
    let report = fixture("report_answered").replace(
        r#""queueName": "Service - Premium""#,
        r#""queueName": "Service - Premium ""#,
    );
    Mock::given(method("GET"))
        .and(path_regex("^/call-events-report/v1/reports/"))
        .respond_with(reply(report))
        .mount(&server)
        .await;

    let answer = call(
        app(&server, chrono_tz::UTC),
        "queue_stats",
        json!({ "from": "2026-09-30", "to": "2026-09-30", "queue": "service - premium" }),
    )
    .await;

    assert_eq!(answer["rows"][0]["queue"], "Service - Premium");
    assert_eq!(answer["rows"][0]["offered"], 4);
}

#[tokio::test]
async fn queue_stats_declares_its_cursor_and_the_shape_of_its_answer() {
    let server = goto().await;
    let body = json!({ "jsonrpc": "2.0", "id": 1, "method": "tools/list" });

    let (_, answer) = post(app(&server, chrono_tz::UTC), None, body).await;

    let tool = answer["result"]["tools"]
        .as_array()
        .unwrap()
        .iter()
        .find(|tool| tool["name"] == "queue_stats")
        .unwrap();
    assert_eq!(
        tool["inputSchema"]["properties"]["cursor"]["type"],
        json!(["string", "null"])
    );
    let answer_fields = &tool["outputSchema"]["properties"];
    assert_eq!(answer_fields["complete"]["type"], "boolean");
    assert_eq!(
        answer_fields["next_cursor"]["type"],
        json!(["string", "null"])
    );
    assert_eq!(answer_fields["rows"]["type"], "array");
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

const DAY_START: &str = "2026-12-09T05:00:00.000Z";
const DAY_END: &str = "2026-12-10T05:00:00.000Z";

fn contact_center_path(report: &str) -> String {
    format!("/contact-center-analytics/v1/accounts/1234567890123456789/{report}")
}

/// The queue visits of 2026-12-09, in two pages.
async fn mount_queue_callers(server: &MockServer) {
    let recorded: Value = serde_json::from_str(&fixture("cc_queue_callers")).unwrap();
    let items = recorded["items"].as_array().unwrap();
    let range = json!({ "startTime": DAY_START, "endTime": DAY_END });
    Mock::given(method("POST"))
        .and(path(contact_center_path("queue-caller-details")))
        .and(body_partial_json(json!({ "pageMarker": "page-2" })))
        .and(body_partial_json(&range))
        .respond_with(reply(json!({ "items": items[50..] }).to_string()))
        .expect(1)
        .mount(server)
        .await;
    Mock::given(method("POST"))
        .and(path(contact_center_path("queue-caller-details")))
        .and(body_partial_json(&range))
        .respond_with(reply(
            json!({ "items": items[..50], "nextPageMarker": "page-2" }).to_string(),
        ))
        .expect(1)
        .mount(server)
        .await;
}

async fn mount_agent_statuses(server: &MockServer) {
    Mock::given(method("POST"))
        .and(path(contact_center_path("agent-statuses")))
        .and(body_partial_json(
            json!({ "startTime": DAY_START, "endTime": DAY_END }),
        ))
        .respond_with(reply(fixture("cc_agent_statuses")))
        .expect(1)
        .mount(server)
        .await;
}

async fn mount_queue_call_reports(server: &MockServer) {
    let reports: Value = serde_json::from_str(&fixture("cc_call_reports")).unwrap();
    for (id, report) in reports.as_object().unwrap() {
        Mock::given(method("GET"))
            .and(path(format!("/call-events-report/v1/reports/{id}")))
            .respond_with(reply(report.to_string()))
            .expect(1)
            .mount(server)
            .await;
    }
}

fn row<'a>(answer: &'a Value, key: &str, name: &str) -> &'a Value {
    answer["rows"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row[key] == name)
        .unwrap_or_else(|| panic!("no row {name} in {answer}"))
}

/// Each field of `expected` is the same in `actual`; the board has no column for the others.
fn assert_fields(actual: &Value, expected: &Value) {
    for (field, value) in expected.as_object().unwrap() {
        assert_eq!(&actual[field], value, "{field} of {actual}");
    }
}

#[tokio::test]
async fn queue_callers_per_queue_are_the_numbers_of_goto_s_board() {
    let server = goto().await;
    mount_queue_callers(&server).await;

    let answer = call(
        app_on_2026_12_10(&server),
        "queue_callers",
        json!({ "from": "2026-12-09", "to": "2026-12-09" }),
    )
    .await;

    let board = [
        (
            "Support - Registration",
            json!({
                "calls": 58, "handled": 57, "handled_percent": 98.28, "abandoned": 1,
                "abandoned_percent": 1.72, "talk_seconds_avg": 556, "speed_of_answer_seconds_avg": 42,
                "wait_for_answer_seconds_max": 319, "time_to_abandon_seconds_avg": 5,
                "wait_before_abandon_seconds_max": 5, "wait_seconds_avg": 41,
                "agent_ring_seconds_avg": 7, "call_seconds_avg": 598, "service_level_met_percent": 66.67,
            }),
        ),
        (
            "Support - Premium",
            json!({
                "calls": 22, "handled": 22, "handled_percent": 100.0, "abandoned": 0,
                "talk_seconds_avg": 559, "speed_of_answer_seconds_avg": 19,
                "wait_for_answer_seconds_max": 242, "wait_seconds_avg": 19, "agent_ring_seconds_avg": 7,
                "call_seconds_avg": 577, "service_level_met_percent": 90.91,
            }),
        ),
        (
            "Sales",
            json!({
                "calls": 4, "handled": 3, "handled_percent": 75.0, "abandoned": 1,
                "abandoned_percent": 25.0, "speed_of_answer_seconds_avg": 10,
                "wait_for_answer_seconds_max": 12, "time_to_abandon_seconds_avg": 34,
                "wait_before_abandon_seconds_max": 34, "wait_seconds_avg": 16,
                "agent_ring_seconds_avg": 9, "call_seconds_avg": 349, "service_level_met_percent": 100.0,
            }),
        ),
        (
            "Support - Problems",
            json!({
                "calls": 1, "handled": 1, "talk_seconds_total": 291, "talk_seconds_avg": 291,
                "speed_of_answer_seconds_avg": 6, "wait_seconds_avg": 6, "agent_ring_seconds_avg": 5,
                "call_seconds_avg": 297, "service_level_met_percent": 100.0,
            }),
        ),
        (
            "Operator",
            json!({
                "calls": 6, "handled": 0, "handled_percent": 0.0, "abandoned": 4,
                "abandoned_percent": 66.67, "time_to_abandon_seconds_avg": 56,
                "wait_before_abandon_seconds_max": 98, "wait_seconds_avg": 78, "outflowed_system": 2,
                "service_level_met_percent": null,
            }),
        ),
        (
            "Support - Partner",
            json!({
                "calls": 1, "handled": 1, "talk_seconds_total": 685, "speed_of_answer_seconds_avg": 26,
                "wait_seconds_avg": 26, "agent_ring_seconds_avg": 5, "call_seconds_avg": 711,
                "service_level_met_percent": 0.0,
            }),
        ),
        (
            "Brand - Customer Service",
            json!({
                "calls": 2, "handled": 0, "abandoned": 0, "outflowed_system": 2,
            }),
        ),
    ];
    for (queue, numbers) in &board {
        assert_fields(row(&answer, "group", queue), numbers);
    }
    assert_eq!(answer["rows"].as_array().unwrap().len(), board.len());
    assert_eq!(answer["totals"]["calls"], 94);
}

#[tokio::test]
async fn queue_callers_per_hour_are_the_board_grouped_by_date() {
    let server = goto().await;
    mount_queue_callers(&server).await;

    let answer = call(
        app_on_2026_12_10(&server),
        "queue_callers",
        json!({ "from": "2026-12-09", "to": "2026-12-09", "group_by": "hour" }),
    )
    .await;

    assert_fields(
        row(&answer, "group", "2026-12-09 12:00"),
        &json!({
            "calls": 18, "handled": 16, "abandoned": 1, "outflowed_system": 1,
            "speed_of_answer_seconds_avg": 69, "wait_for_answer_seconds_max": 319,
            "time_to_abandon_seconds_avg": 98, "wait_seconds_avg": 73, "agent_ring_seconds_avg": 6,
            "call_seconds_avg": 731, "service_level_met_percent": 62.5,
        }),
    );
    assert_fields(
        row(&answer, "group", "2026-12-09 16:00"),
        &json!({
            "calls": 6, "handled": 6, "speed_of_answer_seconds_avg": 7,
            "wait_for_answer_seconds_max": 17, "wait_seconds_avg": 7, "agent_ring_seconds_avg": 6,
            "call_seconds_avg": 283, "service_level_met_percent": 100.0,
        }),
    );
}

#[tokio::test]
async fn listed_callers_show_only_the_last_four_digits_and_never_a_name() {
    let server = goto().await;
    mount_queue_callers(&server).await;

    let answer = call(
        app_on_2026_12_10(&server),
        "queue_callers",
        json!({ "from": "2026-12-09", "to": "2026-12-09", "list_callers": true, "limit": 2 }),
    )
    .await;

    assert_eq!(
        answer["callers"][0],
        json!({
            "call_id": "ee096cab-12b9-5b68-89a0-c06285eecc3a",
            "started": "2026-12-09T17:57:31.781-05:00",
            "queue": "Operator",
            "outcome": "abandoned",
            "left_queue_reason": "ABANDON",
            "agent": null,
            "wait_seconds": 80,
            "agent_ring_seconds": 0,
            "talk_seconds": 0,
            "call_seconds": 80,
            "service_level_met": null,
            "company_line": "+18005550100",
            "callback_requested": false,
            "caller_number_masked": "•••4313",
        })
    );
    assert_eq!(answer["callers"][1]["agent"], "Blake Rivera");
    assert_eq!(answer["matching_callers"], 94);
    assert_eq!(answer["next_cursor"], "2");
    let text = answer.to_string();
    assert!(
        !text.contains("CALLER NAME"),
        "a caller-id name is in the answer"
    );
    assert!(
        !text.contains("+1202555"),
        "a full caller number is in the answer"
    );
}

#[tokio::test]
async fn agent_stats_are_the_numbers_of_goto_s_agent_performance_board() {
    let server = goto().await;
    mount_agent_statuses(&server).await;
    mount_queue_callers(&server).await;
    mount_queue_call_reports(&server).await;

    let answer = call(
        app_on_2026_12_10(&server),
        "agent_stats",
        json!({ "from": "2026-12-09", "to": "2026-12-09" }),
    )
    .await;

    assert_fields(
        row(&answer, "agent", "Avery Stone"),
        &json!({
            "queues": 4, "logged_in_seconds": 32817, "available_seconds": 20269,
            "working_seconds": 8331, "paused_seconds": 4216, "total_utilized_seconds": 28601,
            "utilization_percent": 87.15, "occupancy_percent": 29.13, "handled_calls": 15,
            "talk_and_hold_seconds": 6976, "wrap_up_seconds": 1350, "handle_seconds": 8326,
            "handle_seconds_avg": 555, "missed_rings": 1, "missed_ring_percent": 6.25,
            "missed_ring_seconds_avg": 35,
            "pauses": [
                { "reason": "Follow Up Work", "count": 1, "seconds": 495 },
                { "reason": "Meal", "count": 1, "seconds": 3720 },
            ],
        }),
    );
    assert_fields(
        row(&answer, "agent", "Emery Brooks"),
        &json!({
            "logged_in_seconds": 32465, "available_seconds": 17684, "working_seconds": 8921,
            "paused_seconds": 5860, "total_utilized_seconds": 26605, "utilization_percent": 81.95,
            "occupancy_percent": 33.53, "handled_calls": 10, "talk_and_hold_seconds": 8017,
            "wrap_up_seconds": 900, "handle_seconds": 8917, "handle_seconds_avg": 891,
            "missed_rings": 5, "missed_ring_percent": 33.33, "missed_ring_seconds_avg": 32,
            "pauses": [
                { "reason": "Break", "count": 2, "seconds": 1855 },
                { "reason": "Follow Up Work", "count": 2, "seconds": 404 },
                { "reason": "Meal", "count": 1, "seconds": 3600 },
            ],
        }),
    );
    assert_fields(
        row(&answer, "agent", "Devon Hart"),
        &json!({
            "logged_in_seconds": 32324, "available_seconds": 18544, "working_seconds": 8766,
            "paused_seconds": 5013, "utilization_percent": 84.49, "occupancy_percent": 32.1,
            "handled_calls": 15, "missed_rings": 0, "missed_ring_percent": 0.0,
        }),
    );
    assert_fields(
        row(&answer, "agent", "Morgan Blake"),
        &json!({
            "handled_calls": 0, "missed_rings": 11, "missed_ring_percent": 100.0,
            "missed_ring_seconds_avg": 30,
        }),
    );
    assert_fields(
        row(&answer, "agent", "Kendall Price"),
        &json!({ "handled_calls": 15, "missed_rings": 1, "missed_ring_percent": 6.25, "missed_ring_seconds_avg": 0 }),
    );
    assert_eq!(answer["rows"].as_array().unwrap().len(), 10);
}

#[tokio::test]
async fn a_key_without_the_contact_center_scopes_is_told_which_it_needs() {
    let server = goto().await;
    Mock::given(method("POST"))
        .and(path(contact_center_path("queue-caller-details")))
        .respond_with(
            ResponseTemplate::new(403)
                .set_body_raw(r#"{"errorCode":"AUTHN_INVALID_SCOPE"}"#, "application/json"),
        )
        .mount(&server)
        .await;
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": "queue_callers", "arguments": { "from": "2026-12-09", "to": "2026-12-09" } },
    });

    let (_, answer) = post(app_on_2026_12_10(&server), None, body).await;

    let message = answer["error"]["message"].as_str().unwrap();
    assert!(message.contains("queue-caller.v1.read"), "{message}");
    assert!(
        message.contains("cc-analytics.v1.agent-status.read"),
        "{message}"
    );
}

#[tokio::test]
async fn agent_stats_of_more_than_14_days_is_refused_with_what_to_do() {
    let server = goto().await;
    let body = json!({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": { "name": "agent_stats", "arguments": { "from": "2026-11-01", "to": "2026-11-30" } },
    });

    let (_, answer) = post(app_on_2026_12_10(&server), None, body).await;

    assert_eq!(
        answer["error"]["message"],
        "The range may be at most 14 days. Ask for it in parts."
    );
}
