mod support;

use std::time::Duration;

use open_webui::Error;
use phone::desk::DeskMessage;
use phone::live::LiveEvent;
use phone::phone_file::TransferLine;
use support::{FakeAssistant, Harness, Reply, appends};
use tokio::time::Instant;

const COULD_NOT_ANSWER: &str =
    "The backend could not answer. Say sorry, and ask the caller to try again.";
const ONE_MOMENT: &str = "The backend is slow. Tell the caller in one short sentence that you need a moment more. Do not ask them to repeat.";
const PUTTING_THROUGH: &str = "The backend cannot answer right now. Tell the caller in one short sentence that you are putting them through to a person on our team now.";

// What 11-10 gave: Open WebUI passes on the provider's text only.
fn rate_limited() -> Reply {
    Reply::failing(Error::ModelFailed(
        "Token rate limit exceeded, please try again later.".into(),
    ))
}

fn api_error(status: u16) -> Reply {
    Reply::failing(Error::Api {
        status,
        body: "no".into(),
    })
}

fn voice_lines(call: &mut Harness) -> Vec<String> {
    appends(&call.sent())
        .into_iter()
        .filter(|(kind, _, _)| kind == "session.commentary.append")
        .map(|(_, _, line)| line)
        .collect()
}

fn operator() -> TransferLine {
    TransferLine {
        department: "operator".into(),
        extension: "1107".into(),
    }
}

async fn asks(assistant: FakeAssistant, words: &str) -> Harness {
    let call = Harness::start(assistant);
    call.call.set_failure_transfer(operator());
    call.caller_says(words);
    call.delegates("item_1");
    call.settle().await;
    call
}

#[tokio::test(start_paused = true)]
async fn a_fast_failure_is_asked_again_after_a_moment_and_the_caller_hears_one_hold_line() {
    let assistant =
        FakeAssistant::default().script(vec![rate_limited(), Reply::text("It is in stock.")]);
    let began = Instant::now();
    let mut call = asks(assistant, "Is the console in stock?").await;

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(voice_lines(&mut call), [ONE_MOMENT, "It is in stock."]);
    assert_eq!(call.assistant.asked_agents(), [None, None]);
    // The pause is 2 s, so the second ask is not at once (it is not a tight loop).
    assert!(began.elapsed() >= Duration::from_secs(2));
}

#[tokio::test(start_paused = true)]
async fn a_timeout_is_not_asked_of_the_same_model_again_but_of_the_fallbacks() {
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a"])
        .script(vec![
            Reply::failing(Error::Timeout),
            Reply::text("It is in stock."),
        ]);
    let mut call = asks(assistant, "Is the console in stock?").await;

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(
        call.assistant.asked_agents(),
        [None, Some("phone-fallback-a".to_owned())]
    );
    assert_eq!(voice_lines(&mut call), [ONE_MOMENT, "It is in stock."]);
}

// A failure that comes near the end of the wait (the model ran tools, then failed, or the saved
// reply named the error after the wait ran out) costs the caller as much as a timeout.
#[tokio::test(start_paused = true)]
async fn a_late_failure_is_not_asked_of_the_same_model_again_but_of_the_fallbacks() {
    let failing_late = Reply {
        delay: Duration::from_secs(20),
        ..rate_limited()
    };
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a"])
        .script(vec![failing_late, Reply::text("It is in stock.")]);
    let began = Instant::now();
    let mut call = asks(assistant, "Is the console in stock?").await;

    tokio::time::sleep(Duration::from_secs(21)).await;

    assert_eq!(
        call.assistant.asked_agents(),
        [None, Some("phone-fallback-a".to_owned())]
    );
    assert_eq!(voice_lines(&mut call), [ONE_MOMENT, "It is in stock."]);
    assert!(began.elapsed() < Duration::from_secs(22));
}

#[tokio::test(start_paused = true)]
async fn the_fallbacks_are_asked_in_order_until_one_answers() {
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a", "phone-fallback-b", "phone-fallback-c"])
        .script(vec![
            rate_limited(),
            rate_limited(),
            rate_limited(),
            api_error(404),
            Reply::text("It is in stock."),
        ]);
    let mut call = asks(assistant, "Is the console in stock?").await;

    tokio::time::sleep(Duration::from_secs(10)).await;

    assert_eq!(
        call.assistant.asked_agents(),
        [
            None,
            None,
            Some("phone-fallback-a".to_owned()),
            Some("phone-fallback-b".to_owned()),
            Some("phone-fallback-c".to_owned()),
        ]
    );
    // The retry already said the hold line, so the fallbacks say none.
    assert_eq!(voice_lines(&mut call), [ONE_MOMENT, "It is in stock."]);
    assert!(!call.call.is_ending());
}

#[tokio::test(start_paused = true)]
async fn the_fallbacks_share_one_time_budget() {
    let slow = Reply::slow("late", Duration::from_secs(100));
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a", "phone-fallback-b"])
        .script(vec![rate_limited(), rate_limited(), slow]);
    let call = asks(assistant, "Is the console in stock?").await;

    // 2 s of pause, then at most 30 s for all of the fallbacks together.
    tokio::time::sleep(Duration::from_secs(40)).await;

    assert_eq!(
        call.assistant.asked_agents(),
        [None, None, Some("phone-fallback-a".to_owned())]
    );
    assert!(call.call.is_ending());
}

#[tokio::test(start_paused = true)]
async fn when_every_ask_fails_the_call_is_put_through_to_a_person() {
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a"])
        .script(vec![rate_limited(), rate_limited(), rate_limited()]);
    let mut call = asks(assistant, "My console is blank.").await;
    call.leg.session_closes_on_transfer(call.events.clone());

    tokio::time::sleep(Duration::from_secs(5)).await;
    let frames = call.sent();
    let told = frames
        .iter()
        .find(|frame| frame["content"] == PUTTING_THROUGH)
        .expect("the voice is told it is putting the caller through");
    // The voice reads the line, and the call is put through once it is quiet.
    call.events
        .try_send(LiveEvent::Appended {
            event_id: told["event_id"].as_str().unwrap().into(),
        })
        .unwrap();
    call.voice_says("One moment, I am putting you through.");
    tokio::time::sleep(Duration::from_secs(10)).await;

    assert_eq!(call.leg.transfers(), ["1107"]);
    let notes = call.desk_messages();
    assert!(notes.iter().any(|message| matches!(message,
        DeskMessage::Transfer { department, summary }
            if department == "operator"
                && summary.contains("Token rate limit exceeded, please try again later.")
                && summary.contains("My console is blank."))));
}

#[tokio::test(start_paused = true)]
async fn an_ask_that_cannot_get_better_goes_to_a_person_at_once() {
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a"])
        .script(vec![api_error(401)]);
    let mut call = asks(assistant, "My console is blank.").await;

    tokio::time::sleep(Duration::from_secs(3)).await;

    assert_eq!(call.assistant.asked_agents(), [None]);
    assert_eq!(voice_lines(&mut call), [PUTTING_THROUGH]);
    assert!(call.call.is_ending());
}

#[tokio::test(start_paused = true)]
async fn a_closed_office_gets_the_sorry_line_and_no_transfer() {
    let assistant = FakeAssistant::default().script(vec![rate_limited(), rate_limited()]);
    let call = Harness::start(assistant);
    call.call.set_failure_transfer(operator());
    call.office.set(Some(false));
    call.caller_says("My console is blank.");
    call.delegates("item_1");
    call.settle().await;

    tokio::time::sleep(Duration::from_secs(10)).await;
    let mut call = call;

    assert_eq!(voice_lines(&mut call), [ONE_MOMENT, COULD_NOT_ANSWER]);
    assert!(!call.call.is_ending());
    assert!(call.leg.transfers().is_empty());
}

// The call can start ending while the office hours are checked: nobody is put through then.
#[tokio::test(start_paused = true)]
async fn a_call_that_starts_ending_during_the_office_check_gets_the_sorry_line_and_no_transfer() {
    let assistant = FakeAssistant::default().script(vec![api_error(401)]);
    let call = Harness::start(assistant);
    call.call.set_failure_transfer(operator());
    call.office.answer_after(Duration::from_secs(5));
    call.caller_says("My console is blank.");
    call.delegates("item_1");
    call.settle().await;

    tokio::time::sleep(Duration::from_secs(1)).await;
    call.call.request_end();
    tokio::time::sleep(Duration::from_secs(10)).await;
    let mut call = call;

    assert_eq!(voice_lines(&mut call), [COULD_NOT_ANSWER]);
    assert!(call.leg.transfers().is_empty());
    assert!(
        !call
            .desk_messages()
            .iter()
            .any(|message| matches!(message, DeskMessage::Transfer { .. }))
    );
}

// The model may have run `end_call` or the transfer before it failed: a retry would answer a
// call that is already ending.
#[tokio::test(start_paused = true)]
async fn a_call_that_is_ending_is_not_asked_again() {
    let failing_late = Reply {
        delay: Duration::from_secs(1),
        ..rate_limited()
    };
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a"])
        .script(vec![failing_late]);
    let mut call = asks(assistant, "Thank you, goodbye.").await;

    call.call.request_end();
    tokio::time::sleep(Duration::from_secs(10)).await;

    assert_eq!(call.assistant.asked_agents(), [None]);
    assert_eq!(voice_lines(&mut call), [COULD_NOT_ANSWER]);
}

// The watchdog does nothing while a question is open, so it cannot step in during the steps.
#[tokio::test(start_paused = true)]
async fn the_question_stays_open_while_the_steps_run() {
    let assistant = FakeAssistant::default()
        .with_fallbacks(&["phone-fallback-a"])
        .script(vec![rate_limited(), Reply::text("It is in stock.")]);
    let call = asks(assistant, "Is the console in stock?").await;

    // Past the first failure, inside the 2 s pause.
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert_eq!(call.call.open_asks(), 1);

    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.call.open_asks(), 0);
    assert!(!call.call.is_ending());
}
