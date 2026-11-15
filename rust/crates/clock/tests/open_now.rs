use axum::body::Body;
use axum::http::{Request, StatusCode};
use serde_json::{Value, json};
use tower::ServiceExt;

async fn post(body: &Value) -> (StatusCode, Value) {
    let response = clock::router()
        .oneshot(
            Request::post("/open_now")
                .header("content-type", "application/json")
                .body(Body::from(body.to_string()))
                .unwrap(),
        )
        .await
        .unwrap();
    let status = response.status();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    (status, serde_json::from_slice(&bytes).unwrap())
}

// 2026-11-26 is Thanksgiving. 16:00Z is 10:00 in Chicago.
#[tokio::test]
async fn a_schedule_gets_the_answer_for_the_time() {
    let (status, answer) = post(&json!({
        "time_zone": "America/Chicago",
        "week": { "mon": "09:00-17:00", "tue": "09:00-17:00", "wed": "09:00-17:00",
                  "thu": "09:00-17:00", "fri": "09:00-17:00" },
        "closed": [{ "date": "2026-11-26", "name": "Thanksgiving" }],
        "now": "2026-11-26T16:00:00Z",
    }))
    .await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        answer,
        json!({
            "open": false,
            "time_zone": "America/Chicago",
            "now": "Thursday 10:00",
            "today": "closed (Thanksgiving)",
            "next_opening": "Friday 2026-11-27 09:00",
        })
    );
}

// With no `now` the answer is for the real clock; only what does not depend on the time is checked.
#[tokio::test]
async fn without_a_time_the_answer_is_for_the_real_clock() {
    let (status, answer) = post(&json!({
        "time_zone": "Asia/Tokyo",
        "week": { "mon": "09:00-17:00" },
        "closed": [],
    }))
    .await;

    assert_eq!(status, StatusCode::OK);
    assert_eq!(answer["time_zone"], "Asia/Tokyo");
}

#[tokio::test]
async fn a_mistake_in_the_schedule_is_a_422_that_says_what_to_fix() {
    let cases = [
        (
            json!({ "time_zone": "Mars/Olympus", "closed": [] }),
            "Mars/Olympus",
        ),
        (json!({ "closed": [] }), "time_zone"),
        (
            json!({ "time_zone": "America/Chicago", "week": { "mon": "09:00-17:00" } }),
            "closed",
        ),
        (
            json!({ "time_zone": "America/Chicago", "week": { "monday": "09:00-17:00" }, "closed": [] }),
            "monday",
        ),
        (
            json!({ "time_zone": "America/Chicago", "week": { "mon": "17:00-09:00" }, "closed": [] }),
            "closes before it opens",
        ),
        (
            json!({ "time_zone": "America/Chicago", "week": { "mon": "all day" }, "closed": [] }),
            "all day",
        ),
        (
            json!({ "time_zone": "America/Chicago", "closed": ["2026-13-45"] }),
            "2026-13-45",
        ),
    ];
    for (body, expected) in cases {
        let (status, answer) = post(&body).await;

        assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{body}");
        let error = answer["error"].as_str().unwrap();
        assert!(error.contains(expected), "{body}: {error}");
    }
}
