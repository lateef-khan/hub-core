mod support;

use std::time::Duration;

use sideband::desk::DeskMessage;
use support::{FakeAssistant, Harness, Reply, appends};

fn ended_note(messages: &[DeskMessage]) -> String {
    messages
        .iter()
        .find_map(|message| match message {
            DeskMessage::Ended(note) => Some(note.clone()),
            _ => None,
        })
        .expect("an end note")
}

#[tokio::test(start_paused = true)]
async fn the_call_is_hung_up_six_seconds_after_the_voice_says_goodbye() {
    let mut call = Harness::start(FakeAssistant::default());
    call.voice_says("Thanks for calling, have a great day!");

    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.leg.hang_ups(), 0);
    tokio::time::sleep(Duration::from_secs(3)).await;

    assert_eq!(call.leg.hang_ups(), 1);
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert!(ended_note(&call.desk_messages()).ends_with("the line went quiet."));
}

#[tokio::test(start_paused = true)]
async fn a_call_nobody_speaks_on_is_hung_up_after_a_minute() {
    let call = Harness::start(FakeAssistant::default());

    tokio::time::sleep(Duration::from_secs(58)).await;
    assert_eq!(call.leg.hang_ups(), 0);
    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(call.leg.hang_ups(), 1);
}

#[tokio::test(start_paused = true)]
async fn nothing_is_hung_up_while_the_model_is_working() {
    let assistant =
        FakeAssistant::default().script(vec![Reply::slow("Here it is.", Duration::from_secs(100))]);
    let call = Harness::start(assistant);
    call.caller_says("Look it up, please.");
    call.delegates("item_1");

    tokio::time::sleep(Duration::from_secs(90)).await;

    assert_eq!(call.leg.hang_ups(), 0);
}

#[tokio::test(start_paused = true)]
async fn a_voice_that_keeps_talking_is_not_hung_up_on() {
    let call = Harness::start(FakeAssistant::default());

    for _ in 0..30 {
        call.voice_says("And another thing. ");
        tokio::time::sleep(Duration::from_secs(5)).await;
    }

    assert_eq!(call.leg.hang_ups(), 0);
}

// A recorded scripted call: the voice said "sure! I'll put you through." and handed nothing over.
#[tokio::test(start_paused = true)]
async fn a_promised_transfer_with_no_delegation_is_asked_of_the_backend_itself() {
    let assistant = FakeAssistant::default().script(vec![Reply::text("Putting you through now.")]);
    let mut call = Harness::start(assistant);
    call.caller_says("Yes, please put me through to a person.");
    call.voice_says("sure! I'll put you through.");

    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(
        call.assistant.questions(),
        [
            "Yes, please put me through to a person.\n\n(The voice told the caller \"sure! I'll put you through.\" but did not hand this to you. Do what the caller asked.)"
        ]
    );
    // The answer is plain commentary: it answers no delegation.
    assert_eq!(
        appends(&call.sent()),
        [(
            "session.commentary.append".to_owned(),
            None,
            "Putting you through now.".to_owned()
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn the_backend_is_asked_only_once_for_one_promise() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("Please put me through.");
    call.voice_says("Sure, I'll put you through.");

    tokio::time::sleep(Duration::from_secs(20)).await;

    assert_eq!(call.assistant.questions().len(), 1);
}

#[tokio::test(start_paused = true)]
async fn a_promise_the_voice_made_as_a_question_is_left_alone() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("What does the console cost?");
    call.voice_says("The console is $40 and in stock. Would you like me to put you through?");

    tokio::time::sleep(Duration::from_secs(10)).await;

    assert!(call.assistant.questions().is_empty());
}

#[tokio::test(start_paused = true)]
async fn a_promise_when_the_caller_said_nothing_new_is_left_alone() {
    let call = Harness::start(FakeAssistant::default());
    call.voice_says("Sure, I'll put you through.");

    tokio::time::sleep(Duration::from_secs(10)).await;

    assert!(call.assistant.questions().is_empty());
}
