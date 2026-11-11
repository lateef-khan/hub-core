mod support;

use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::http::Request;
use chatwoot::ChatwootClient;
use phone::app::{App, AppOptions};
use phone::sip::OpenAiVoice;
use phone::tools;
use secrecy::SecretString;
use serde_json::{Value, json};
use support::{FakeAssistant, Harness, Reply, appends};
use tower::ServiceExt;
use url::Url;

/// A served call, `k1`, and the tools the backend calls on it.
async fn start(assistant: FakeAssistant) -> (Harness, Router) {
    let call = Harness::start(assistant.with_chat("call:k1", "chat-k1"));
    let chatwoot = || {
        ChatwootClient::new(
            Url::parse("http://127.0.0.1:9").unwrap(),
            2,
            SecretString::from("x"),
            None,
        )
    };
    let app = App::new(
        call.assistant.clone(),
        Arc::new(OpenAiVoice::new(SecretString::from("sk"))),
        None,
        chatwoot(),
        AppOptions {
            bot: chatwoot(),
            phone: support::departments("sip-refer"),
            instructions: String::new(),
            greeting: String::new(),
            fallback_number: "+12015550100".into(),
            tracker: tokio_util::task::TaskTracker::new(),
        },
        "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        Arc::new(|| "2026-10-26T15:00:00Z".parse().unwrap()),
    )
    .unwrap();
    app.add_call(call.call.clone()).await;
    (call, tools::router(app))
}

async fn plan(router: &Router, text: &str) -> Value {
    let response = router
        .clone()
        .oneshot(
            Request::post("/tool")
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({ "chat_id": "chat-k1", "name": "plan", "args": { "text": text } })
                        .to_string(),
                ))
                .unwrap(),
        )
        .await
        .unwrap();
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    serde_json::from_slice::<Value>(&bytes).unwrap()["result"].clone()
}

fn thinking(content: &str) -> (String, Option<String>, String) {
    ("session.thinking.append".into(), None, content.into())
}

// A plan that lands while the backend works is spoken before the answer.
#[tokio::test(start_paused = true)]
async fn a_plan_sent_while_the_backend_works_reaches_the_voice_after_the_answer() {
    let assistant = FakeAssistant::default()
        .script(vec![Reply::slow("It is in stock.", Duration::from_secs(5))]);
    let (mut call, router) = start(assistant).await;
    call.settle().await;

    call.caller_says("Is the console in stock?");
    call.delegates("item_1");
    call.settle().await;
    let answer = plan(&router, "Ask which color they want.").await;
    call.settle().await;
    let before_answer = appends(&call.sent());
    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(answer, "The plan is sent to the voice.");
    // Only the note that the backend works: the plan waits for the answer.
    assert_eq!(
        before_answer,
        [(
            "session.thinking.append".to_owned(),
            Some("item_1".to_owned()),
            "The backend is working on it. No answer yet.".to_owned()
        )]
    );
    assert_eq!(
        appends(&call.sent()),
        [
            (
                "session.commentary.append".to_owned(),
                Some("item_1".to_owned()),
                "It is in stock.".to_owned()
            ),
            thinking("Plan 1. This replaces every earlier plan.\nAsk which color they want."),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn only_the_newest_plan_from_a_long_answer_is_sent() {
    let assistant = FakeAssistant::default()
        .script(vec![Reply::slow("It is in stock.", Duration::from_secs(5))]);
    let (mut call, router) = start(assistant).await;
    call.settle().await;

    call.caller_says("Is the console in stock?");
    call.delegates("item_1");
    call.settle().await;
    plan(&router, "Ask which year.").await;
    plan(&router, "Ask for the serial number.").await;
    tokio::time::sleep(Duration::from_secs(6)).await;

    let sent = appends(&call.sent());
    assert_eq!(
        sent.last(),
        Some(&thinking(
            "Plan 2. This replaces every earlier plan.\nAsk for the serial number."
        ))
    );
    // The note that the backend works, the answer, and the one plan.
    assert_eq!(sent.len(), 3, "{sent:?}");
}

#[tokio::test(start_paused = true)]
async fn a_plan_with_no_open_question_goes_at_once() {
    let (mut call, router) = start(FakeAssistant::default()).await;
    call.settle().await;

    plan(&router, "Ask for the model.").await;
    call.settle().await;

    assert_eq!(
        appends(&call.sent()),
        [thinking(
            "Plan 1. This replaces every earlier plan.\nAsk for the model."
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn a_plan_over_1000_characters_is_refused_and_not_sent() {
    let (mut call, router) = start(FakeAssistant::default()).await;
    call.settle().await;

    let answer = plan(&router, &"a".repeat(1001)).await;
    call.settle().await;

    assert_eq!(
        answer,
        "The tool failed: the plan has 1001 characters; a plan holds at most 1000, so send a shorter one"
    );
    assert_eq!(appends(&call.sent()), []);
}

// A failed answer still frees the plan held for it.
#[tokio::test(start_paused = true)]
async fn a_plan_held_for_a_failed_answer_is_still_sent() {
    let assistant = FakeAssistant::default().script(vec![Reply {
        delay: Duration::from_secs(5),
        ..Reply::failing(open_webui::Error::Api {
            // Not a status the program asks again after: a 5xx would be tried a second time.
            status: 400,
            body: "bad request".into(),
        })
    }]);
    let (mut call, router) = start(assistant).await;
    call.settle().await;

    call.caller_says("Is the console in stock?");
    call.delegates("item_1");
    call.settle().await;
    plan(&router, "Ask which year.").await;
    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(
        appends(&call.sent()).last(),
        Some(&thinking(
            "Plan 1. This replaces every earlier plan.\nAsk which year."
        ))
    );
}

fn commentary(delegation: &str, content: &str) -> (String, Option<String>, String) {
    (
        "session.commentary.append".into(),
        Some(delegation.into()),
        content.into(),
    )
}

// The model ends its reply with a plan line; the voice reads the answer and gets the plan as a
// note, as it does a plan from the plan tool.
#[tokio::test(start_paused = true)]
async fn a_plan_line_at_the_end_of_the_answer_is_cut_off_and_sent_as_the_plan() {
    let assistant = FakeAssistant::default().script(vec![Reply::text(
        "It is in stock.\nPLAN: Ask which color they want.",
    )]);
    let (mut call, _router) = start(assistant).await;
    call.settle().await;

    call.caller_says("Is the console in stock?");
    call.delegates("item_1");
    call.settle().await;

    assert_eq!(
        appends(&call.sent()),
        [
            (
                "session.thinking.append".to_owned(),
                Some("item_1".to_owned()),
                "The backend is working on it. No answer yet.".to_owned()
            ),
            commentary("item_1", "It is in stock."),
            thinking("Plan 1. This replaces every earlier plan.\nAsk which color they want."),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn an_answer_with_no_plan_line_sends_no_plan() {
    let assistant = FakeAssistant::default().script(vec![Reply::text("It is in stock.")]);
    let (mut call, _router) = start(assistant).await;
    call.settle().await;

    call.caller_says("Is the console in stock?");
    call.delegates("item_1");
    call.settle().await;

    let sent = appends(&call.sent());
    assert_eq!(sent.len(), 2, "{sent:?}");
    assert_eq!(sent[1], commentary("item_1", "It is in stock."));
}

// A plan in an answer is held while another question waits, like any plan.
#[tokio::test(start_paused = true)]
async fn a_plan_in_an_answer_waits_for_the_next_question_in_line() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::text("First.\nPLAN: Ask which year."),
        Reply::slow("Second.", Duration::from_secs(5)),
    ]);
    let (mut call, _router) = start(assistant).await;
    call.settle().await;

    call.caller_says("one");
    call.delegates("item_1");
    call.caller_says("two");
    call.delegates("item_2");
    call.settle().await;
    let early: Vec<_> = appends(&call.sent())
        .into_iter()
        .filter(|(_, _, content)| content.starts_with("Plan"))
        .collect();
    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(early, []);
    assert_eq!(
        appends(&call.sent()).last(),
        Some(&thinking(
            "Plan 1. This replaces every earlier plan.\nAsk which year."
        ))
    );
}
