mod support;

use std::time::Duration;

use open_webui::Error;
use open_webui::models::ChatRef;
use serde::Deserialize;
use serde_json::{Value, json};
use support::{FakeOpenWebUi, Finish, TOKEN, client, fixture};

const WAIT: Duration = Duration::from_secs(5);

#[derive(Deserialize)]
struct Record {
    chat: Chat,
}

#[derive(Deserialize)]
struct Chat {
    history: History,
}

#[derive(Deserialize)]
struct History {
    messages: std::collections::BTreeMap<String, Value>,
}

/// The reply Open WebUI v0.12.3 saved after a tool call (recorded): its text, its output items
/// and `done`.
fn recorded_reply() -> Value {
    let record: Record = serde_json::from_str(&fixture("saved_chat_tool_answer")).unwrap();
    let reply = record
        .chat
        .history
        .messages
        .into_values()
        .find(|message| message["role"] == "assistant")
        .unwrap();
    json!({ "content": reply["content"], "output": reply["output"] })
}

const RECORDED_ANSWER: &str = "TOOL SAID {\n  \"result\": \"the bin for bolts is B-17\"\n}";

fn chat() -> ChatRef {
    ChatRef {
        id: "chat-1".into(),
    }
}

async fn open_webui(finish: Finish) -> FakeOpenWebUi {
    FakeOpenWebUi::start(&fixture("chat_after_one_turn"), finish).await
}

#[tokio::test]
async fn an_api_key_gets_the_answer_saved_in_the_chat() {
    let owui = open_webui(Finish::WithTheRequest(recorded_reply())).await;

    let answer = client(&owui.server)
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", WAIT)
        .await
        .unwrap();

    assert_eq!(answer.text, RECORDED_ANSWER);
    // The request names the chat and the reply, and no socket session: with one, Open WebUI
    // answers on the user's socket room, which an API key never joins.
    let asked = owui.asked.lock().unwrap().clone();
    assert_eq!(asked.len(), 1);
    assert_eq!(asked[0]["chat_id"], "chat-1");
    assert_eq!(asked[0]["model"], "guest");
    assert!(asked[0].get("session_id").is_none(), "{}", asked[0]);
    assert!(
        TOKEN.starts_with("sk-"),
        "the stand-in checks an API key, as the hub signs in with"
    );
}

#[tokio::test]
async fn the_question_and_the_answer_stay_in_the_saved_chat() {
    let owui = open_webui(Finish::WithTheRequest(recorded_reply())).await;
    let client = client(&owui.server);

    client
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", WAIT)
        .await
        .unwrap();
    client
        .completions()
        .ask(&chat(), "guest", "And in black?", WAIT)
        .await
        .unwrap();

    let turns = owui.saved_turns();
    let said: Vec<(&str, &str)> = turns
        .iter()
        .map(|(role, content)| (role.as_str(), content.as_str()))
        .collect();
    assert_eq!(
        said,
        [
            ("user", "Do you have a console for the X100 machine?"),
            (
                "assistant",
                "What year is your X100? The console part and price can differ by year."
            ),
            ("user", "It's a 2021."),
            ("assistant", RECORDED_ANSWER),
            ("user", "And in black?"),
            ("assistant", RECORDED_ANSWER),
        ]
    );
}

#[tokio::test]
async fn a_reply_that_is_finished_after_the_request_is_waited_for() {
    let owui = open_webui(Finish::OnTheSecondRead(recorded_reply())).await;

    let answer = client(&owui.server)
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", WAIT)
        .await
        .unwrap();

    assert_eq!(answer.text, RECORDED_ANSWER);
}

// Open WebUI saves a model's failure on the reply as `error: {content}`.
#[tokio::test]
async fn a_failed_model_is_an_error_with_its_reason() {
    let owui = open_webui(Finish::WithTheRequest(
        json!({ "error": { "content": "Model not found" } }),
    ))
    .await;

    let error = client(&owui.server)
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", WAIT)
        .await
        .unwrap_err();

    assert!(
        matches!(&error, Error::ModelFailed(reason) if reason == "Model not found"),
        "got {error:?}"
    );
}

#[tokio::test]
async fn a_request_that_outlasts_the_wait_times_out() {
    let owui = FakeOpenWebUi::start_slow(
        &fixture("chat_after_one_turn"),
        Finish::Never,
        Duration::from_secs(30),
    )
    .await;

    let error = client(&owui.server)
        .completions()
        .ask(&chat(), "guest", "It's a 2021.", Duration::from_millis(400))
        .await
        .unwrap_err();

    assert!(matches!(error, Error::Timeout), "got {error:?}");
}
