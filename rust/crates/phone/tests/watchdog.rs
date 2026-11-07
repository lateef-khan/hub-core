mod support;

use std::time::Duration;

use phone::desk::DeskMessage;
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
async fn the_call_is_hung_up_six_seconds_after_the_voice_says_goodbye_and_counts_as_the_ais_end() {
    let mut call = Harness::start(FakeAssistant::default());
    call.voice_says("Thanks for calling, have a great day!");

    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.leg.hang_ups(), 0);
    tokio::time::sleep(Duration::from_secs(3)).await;

    assert_eq!(call.leg.hang_ups(), 1);
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert!(ended_note(&call.desk_messages()).ends_with("the AI ended the call."));
}

const STILL_THERE: &str = "Are you still there?";
const QUIET_GOODBYE: &str = "I can't hear anyone, so I'll end the call now. Goodbye.";

fn commentary(content: &str) -> (String, Option<String>, String) {
    ("session.commentary.append".into(), None, content.into())
}

/// The voice takes the append that said `content` and reads it out.
fn voice_reads(call: &Harness, frames: &[serde_json::Value], content: &str) {
    let id = frames
        .iter()
        .find(|frame| frame["content"] == content)
        .unwrap_or_else(|| panic!("no append said {content:?}"))["event_id"]
        .as_str()
        .unwrap()
        .to_owned();
    call.events
        .try_send(phone::live::LiveEvent::Appended { event_id: id })
        .unwrap();
    call.voice_says(content);
}

#[tokio::test(start_paused = true)]
async fn a_line_that_goes_silent_is_asked_once_whether_anyone_is_there() {
    let mut call = Harness::start(FakeAssistant::default());

    tokio::time::sleep(Duration::from_secs(29)).await;
    assert_eq!(appends(&call.sent()), []);
    tokio::time::sleep(Duration::from_secs(3)).await;
    assert_eq!(appends(&call.sent()), [commentary(STILL_THERE)]);
    // The voice does not take it up; the question is not asked again.
    tokio::time::sleep(Duration::from_secs(20)).await;

    assert_eq!(appends(&call.sent()), []);
    assert_eq!(call.leg.hang_ups(), 0);
}

#[tokio::test(start_paused = true)]
async fn a_line_that_stays_silent_hears_a_goodbye_before_the_hang_up() {
    let mut call = Harness::start(FakeAssistant::default());

    tokio::time::sleep(Duration::from_secs(31)).await;
    let asked = call.sent();
    voice_reads(&call, &asked, STILL_THERE);
    // Thirty seconds after the question, with nobody answering: about a minute in all.
    tokio::time::sleep(Duration::from_secs(29)).await;
    assert_eq!(call.leg.hang_ups(), 0);
    tokio::time::sleep(Duration::from_secs(3)).await;
    let goodbye = call.sent();
    assert_eq!(appends(&goodbye), [commentary(QUIET_GOODBYE)]);
    assert_eq!(call.leg.hang_ups(), 0, "the voice has not said it yet");
    voice_reads(&call, &goodbye, QUIET_GOODBYE);
    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(call.leg.hang_ups(), 1);
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert!(ended_note(&call.desk_messages()).ends_with("the line went quiet."));
}

#[tokio::test(start_paused = true)]
async fn a_caller_who_answers_the_question_starts_the_silence_over() {
    let mut call = Harness::start(FakeAssistant::default());
    tokio::time::sleep(Duration::from_secs(31)).await;
    let asked = call.sent();
    voice_reads(&call, &asked, STILL_THERE);

    tokio::time::sleep(Duration::from_secs(5)).await;
    call.caller_says("Yes, I'm here.");
    tokio::time::sleep(Duration::from_secs(1)).await;
    call.voice_says("Great, how can I help?");
    // Past a minute into the call, but not 30 s after the last words.
    tokio::time::sleep(Duration::from_secs(28)).await;
    assert_eq!(appends(&call.sent()), []);
    assert_eq!(call.leg.hang_ups(), 0);
    tokio::time::sleep(Duration::from_secs(4)).await;

    assert_eq!(appends(&call.sent()), [commentary(STILL_THERE)]);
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

// The voice's line in the recorded call 13: "okay." and nothing handed over.
#[tokio::test(start_paused = true)]
async fn a_bare_okay_with_no_delegation_is_asked_of_the_backend_itself() {
    let assistant = FakeAssistant::default().script(vec![Reply::text("Is the plug in?")]);
    let mut call = Harness::start(assistant);
    call.caller_says("Hey, my console's blank");
    call.voice_says("okay.");

    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(
        call.assistant.questions(),
        [
            "Hey, my console's blank\n\n(The voice told the caller \"okay.\" but did not hand this to you. Do what the caller asked.)"
        ]
    );
    assert_eq!(
        appends(&call.sent()),
        [(
            "session.commentary.append".to_owned(),
            None,
            "Is the plug in?".to_owned()
        )]
    );
}

// The voice's line in the recorded call 14.
#[tokio::test(start_paused = true)]
async fn a_look_up_promise_with_no_delegation_is_asked_of_the_backend_itself() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("It's a CT800.");
    call.voice_says("Mm-hmm. Okay, thanks. I'll go ahead and look up that model.");

    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(call.assistant.questions().len(), 1);
}

// The recorded call 2: the voice asked, the caller said "No", and the voice never answered.
#[tokio::test(start_paused = true)]
async fn a_caller_who_answered_the_voice_and_got_no_reply_is_asked_of_the_backend_itself() {
    let call = Harness::start(FakeAssistant::default());
    call.voice_says("Does that message appear on your console?");
    tokio::time::sleep(Duration::from_secs(5)).await;
    call.caller_says("No");

    tokio::time::sleep(Duration::from_secs(3)).await;
    assert!(call.assistant.questions().is_empty(), "not yet");
    tokio::time::sleep(Duration::from_secs(3)).await;

    assert_eq!(
        call.assistant.questions(),
        [
            "No\n\n(The voice told the caller \"Does that message appear on your console?\" but did not hand this to you. Do what the caller asked.)"
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn a_question_the_caller_has_not_answered_is_left_to_the_caller() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("Hi");
    tokio::time::sleep(Duration::from_secs(5)).await;
    call.voice_says("Hello, how can I help with your machine?");

    tokio::time::sleep(Duration::from_secs(20)).await;

    assert!(call.assistant.questions().is_empty());
}

#[tokio::test(start_paused = true)]
async fn a_goodbye_after_the_callers_last_words_is_not_asked_of_the_backend() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("That's all, thanks.");
    tokio::time::sleep(Duration::from_secs(5)).await;
    call.voice_says("You're welcome, have a great day!");

    tokio::time::sleep(Duration::from_secs(10)).await;

    assert!(call.assistant.questions().is_empty());
    assert_eq!(call.leg.hang_ups(), 1);
}

#[tokio::test(start_paused = true)]
async fn nothing_is_asked_of_the_backend_while_it_still_works_on_an_answer() {
    let assistant =
        FakeAssistant::default().script(vec![Reply::slow("Here it is.", Duration::from_secs(40))]);
    let call = Harness::start(assistant);
    call.caller_says("Look it up, please.");
    call.delegates("item_1");
    tokio::time::sleep(Duration::from_secs(1)).await;
    call.caller_says("And the price too.");
    call.voice_says("okay.");

    tokio::time::sleep(Duration::from_secs(20)).await;

    assert_eq!(call.assistant.questions(), ["Look it up, please."]);
}

#[tokio::test(start_paused = true)]
async fn a_caller_who_only_says_thanks_is_not_asked_of_the_backend_after_the_voices_okay() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("Okay, thanks.");
    call.voice_says("Sure!");

    tokio::time::sleep(Duration::from_secs(10)).await;

    assert!(call.assistant.questions().is_empty());
}

#[tokio::test(start_paused = true)]
async fn a_caller_who_thanks_the_voice_for_its_own_answer_is_not_asked_of_the_backend() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("What are your hours?");
    tokio::time::sleep(Duration::from_secs(1)).await;
    call.voice_says("We're open 9 to 5.");
    tokio::time::sleep(Duration::from_secs(2)).await;
    call.caller_says("Okay, thanks.");

    tokio::time::sleep(Duration::from_secs(10)).await;

    assert!(call.assistant.questions().is_empty());
}

#[tokio::test(start_paused = true)]
async fn the_backend_is_asked_only_the_callers_last_turn_not_what_the_voice_already_answered() {
    let call = Harness::start(FakeAssistant::default());
    call.caller_says("What are your hours?");
    tokio::time::sleep(Duration::from_secs(1)).await;
    call.voice_says("We're open 9 to 5.");
    tokio::time::sleep(Duration::from_secs(2)).await;
    call.caller_says("Can I order a part?");
    tokio::time::sleep(Duration::from_secs(1)).await;
    call.voice_says("Let me check that.");

    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(
        call.assistant.questions(),
        [
            "Can I order a part?\n\n(The voice told the caller \"Let me check that.\" but did not hand this to you. Do what the caller asked.)"
        ]
    );
}
