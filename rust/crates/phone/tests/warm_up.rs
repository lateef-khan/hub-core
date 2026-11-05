mod support;

use std::collections::BTreeMap;
use std::sync::Arc;
use std::time::Duration;

use open_webui::Error;
use support::{FakeAssistant, Harness, Reply, appends};

const PLAN_NOTE: &str =
    "Plan 1. This replaces every earlier plan.\nAsk whether this is about a CT800.";

fn thinking(delegation: Option<&str>, content: &str) -> (String, Option<String>, String) {
    (
        "session.thinking.append".into(),
        delegation.map(str::to_owned),
        content.into(),
    )
}

fn commentary(delegation: &str, content: &str) -> (String, Option<String>, String) {
    (
        "session.commentary.append".into(),
        Some(delegation.into()),
        content.into(),
    )
}

/// What the backend says to a warm-up: some words and then the plan line.
fn warm_up_reply() -> &'static str {
    "You are probably calling about your CT800.\nPLAN: Ask whether this is about a CT800."
}

fn start_warm_up(call: &Harness) {
    call.call
        .warm_up(&Arc::new(call.assistant.clone()), "+12015550142");
}

#[tokio::test(start_paused = true)]
async fn the_warm_up_is_sent_with_the_callers_number_as_a_hidden_chat_variable() {
    let call = Harness::start(FakeAssistant::default());

    start_warm_up(&call);
    call.settle().await;

    assert_eq!(
        call.assistant.asked_with_variables(),
        [(
            "chat-k1".to_owned(),
            "Warm-up: the call has started.".to_owned(),
            BTreeMap::from([("caller_number".to_owned(), "+12015550142".to_owned())]),
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn the_first_question_does_not_wait_behind_a_slow_warm_up() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::slow(warm_up_reply(), Duration::from_secs(10)),
        Reply::text("It is in stock."),
    ]);
    let mut call = Harness::start(assistant);
    start_warm_up(&call);
    call.settle().await;

    call.caller_says("Is the x80-console in stock?");
    call.delegates("d1");
    call.settle().await;

    // The warm-up has 10 seconds to go, and the question is already answered.
    assert_eq!(
        appends(&call.sent()),
        [
            thinking(Some("d1"), "The backend is working on it. No answer yet."),
            commentary("d1", "It is in stock."),
        ]
    );
    assert_eq!(call.assistant.most_asks_at_once(), 2);
}

// Open WebUI builds the model's history by following each message's parent, so a question placed
// under the warm-up's unfinished reply would show the model an empty answer.
#[tokio::test(start_paused = true)]
async fn questions_after_a_late_warm_up_go_under_each_other_and_never_under_the_warm_up() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::slow(warm_up_reply(), Duration::from_secs(10)),
        Reply::text("It is in stock."),
        Reply::text("It ships today."),
    ]);
    let mut call = Harness::start(assistant);
    start_warm_up(&call);
    call.settle().await;
    call.caller_says("Is the x80-console in stock?");
    call.delegates("d1");
    call.settle().await;

    // The warm-up reply is written at 10 seconds, after the first answer.
    tokio::time::sleep(Duration::from_secs(12)).await;
    call.voice_says("It is in stock.");
    call.caller_says("When does it ship?");
    call.delegates("d2");
    call.settle().await;

    assert_eq!(
        call.assistant.asked_after(),
        [
            ("Warm-up: the call has started.".to_owned(), None),
            ("Is the x80-console in stock?".to_owned(), None),
            (
                "When does it ship?".to_owned(),
                Some("reply to: Is the x80-console in stock?".to_owned())
            ),
        ]
    );
    assert_eq!(
        appends(&call.sent()),
        [
            thinking(Some("d1"), "The backend is working on it. No answer yet."),
            commentary("d1", "It is in stock."),
            thinking(Some("d2"), "The backend is working on it. No answer yet."),
            commentary("d2", "It ships today."),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn a_question_after_a_finished_warm_up_goes_under_its_reply() {
    let assistant = FakeAssistant::default().script(vec![Reply::text(warm_up_reply())]);
    let call = Harness::start(assistant);
    start_warm_up(&call);
    call.settle().await;

    call.caller_says("Is the x80-console in stock?");
    call.delegates("d1");
    call.settle().await;

    assert_eq!(
        call.assistant.asked_after()[1],
        (
            "Is the x80-console in stock?".to_owned(),
            Some("reply to: Warm-up: the call has started.".to_owned())
        )
    );
}

#[tokio::test(start_paused = true)]
async fn a_question_that_comes_with_the_warm_up_uses_the_same_chat() {
    let call = Harness::start(FakeAssistant::default());

    start_warm_up(&call);
    call.caller_says("Is the x80-console in stock?");
    call.delegates("d1");
    call.settle().await;

    assert_eq!(call.assistant.opened(), ["call:k1"]);
    let chats: Vec<_> = call
        .assistant
        .asked()
        .into_iter()
        .map(|(chat, _)| chat)
        .collect();
    assert_eq!(chats, ["chat-k1", "chat-k1"]);
}

#[tokio::test(start_paused = true)]
async fn the_warm_up_reply_goes_to_the_voice_as_a_plan_and_its_words_are_not_said() {
    let assistant = FakeAssistant::default().script(vec![Reply::text(warm_up_reply())]);
    let mut call = Harness::start(assistant);

    start_warm_up(&call);
    call.settle().await;

    assert_eq!(appends(&call.sent()), [thinking(None, PLAN_NOTE)]);
}

#[tokio::test(start_paused = true)]
async fn a_warm_up_reply_with_no_plan_line_tells_the_voice_nothing() {
    let assistant =
        FakeAssistant::default().script(vec![Reply::text("The caller has one CT800 on file.")]);
    let mut call = Harness::start(assistant);

    start_warm_up(&call);
    call.settle().await;

    assert_eq!(appends(&call.sent()), []);
}

#[tokio::test(start_paused = true)]
async fn the_plan_is_dropped_when_a_question_is_already_being_answered() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::slow(warm_up_reply(), Duration::from_secs(5)),
        Reply::slow("It is in stock.", Duration::from_secs(20)),
    ]);
    let mut call = Harness::start(assistant);
    start_warm_up(&call);
    call.settle().await;
    call.caller_says("Is the x80-console in stock?");
    call.delegates("d1");
    call.settle().await;

    // The warm-up reply comes at 5 seconds, the answer at 20.
    tokio::time::sleep(Duration::from_secs(30)).await;

    assert_eq!(
        appends(&call.sent()),
        [
            thinking(Some("d1"), "The backend is working on it. No answer yet."),
            commentary("d1", "It is in stock."),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn a_warm_up_that_comes_after_its_time_limit_gives_the_voice_nothing() {
    let assistant = FakeAssistant::default()
        .script(vec![Reply::slow(warm_up_reply(), Duration::from_secs(20))]);
    let mut call = Harness::start(assistant);

    start_warm_up(&call);
    tokio::time::sleep(Duration::from_secs(25)).await;

    assert_eq!(appends(&call.sent()), []);
}

#[tokio::test(start_paused = true)]
async fn a_failed_warm_up_leaves_the_call_as_it_was() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::failing(Error::Timeout),
        Reply::text("It is in stock."),
    ]);
    let mut call = Harness::start(assistant);

    start_warm_up(&call);
    call.settle().await;
    call.caller_says("Is the x80-console in stock?");
    call.delegates("d1");
    call.settle().await;

    assert_eq!(
        appends(&call.sent()),
        [
            thinking(Some("d1"), "The backend is working on it. No answer yet."),
            commentary("d1", "It is in stock."),
        ]
    );
}
