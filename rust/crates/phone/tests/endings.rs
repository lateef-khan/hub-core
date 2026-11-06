mod support;

use std::time::Duration;

use phone::call::{ALREADY_ENDING, CALL_ENDS, CONNECTING};
use phone::desk::DeskMessage;
use phone::live::LiveEvent;
use phone::phone_file::TransferLine;
use serde_json::Value;
use support::{FakeAssistant, Harness, Reply, appends};

// Said while the office is open, or when its hours cannot be read.
const TRANSFER_FAILED: &str = "Sorry, I couldn't reach the team just now. Goodbye.";
// Said only while the office is closed.
const TRANSFER_FAILED_CLOSED: &str =
    "Sorry, I couldn't reach the team just now. Please call back during office hours. Goodbye.";

fn sales() -> TransferLine {
    TransferLine {
        department: "sales".into(),
        extension: "1101".into(),
    }
}

/// The id of the append that said `content`.
fn event_id_of(frames: &[Value], content: &str) -> String {
    frames
        .iter()
        .find(|frame| frame["content"] == content)
        .unwrap_or_else(|| panic!("no append said {content:?}"))["event_id"]
        .as_str()
        .unwrap()
        .to_owned()
}

fn ended_notes(messages: &[DeskMessage]) -> Vec<String> {
    messages
        .iter()
        .filter_map(|message| match message {
            DeskMessage::Ended(note) => Some(note.clone()),
            _ => None,
        })
        .collect()
}

/// A call whose model is making `answer` to the caller's `words` for a second. The model's tool
/// call (the transfer, the end) comes in that second; the voice reads the answer after it.
async fn asking(answer: &str, words: &str) -> Harness {
    let assistant =
        FakeAssistant::default().script(vec![Reply::slow(answer, Duration::from_secs(1))]);
    let call = Harness::start(assistant);
    call.caller_says(words);
    call.delegates("item_1");
    call.settle().await;
    call
}

/// Waits for the answer and gives the id of its append.
async fn answer_id(call: &mut Harness, answer: &str) -> String {
    tokio::time::sleep(Duration::from_secs(2)).await;
    event_id_of(&call.sent(), answer)
}

fn voice_takes(call: &Harness, event_id: &str) {
    call.events
        .try_send(LiveEvent::Appended {
            event_id: event_id.into(),
        })
        .unwrap();
}

#[tokio::test(start_paused = true)]
async fn a_transfer_runs_once_the_voice_has_read_the_answer_and_gone_quiet() {
    let assistant = FakeAssistant::default().script(vec![Reply::slow(
        "Connecting you now.",
        Duration::from_secs(1),
    )]);
    let mut call = Harness::start(assistant);
    call.leg.session_closes_on_transfer(call.events.clone());
    call.caller_says("Put me through to sales.");
    call.delegates("item_1");
    // The model's tool call comes while its answer is being made.
    call.settle().await;
    assert_eq!(
        call.call
            .request_transfer(&sales(), "The console is dead.")
            .await,
        CONNECTING
    );
    tokio::time::sleep(Duration::from_secs(2)).await;
    let id = event_id_of(&call.sent(), "Connecting you now.");

    // The voice has not taken the answer: nothing is transferred yet.
    tokio::time::sleep(Duration::from_secs(10)).await;
    assert!(call.leg.transfers().is_empty());

    voice_takes(&call, &id);
    call.voice_says("Connecting you now.");
    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(call.leg.transfers(), ["1101"]);
    // A transferred call is never hung up by the program: the session ends by itself.
    assert_eq!(call.leg.hang_ups(), 0);
    let messages = call.desk_messages();
    assert!(messages.contains(&DeskMessage::Transfer {
        department: "sales".into(),
        summary: "The console is dead.".into()
    }));
    let notes = ended_notes(&messages);
    assert_eq!(notes.len(), 1);
    assert!(
        notes[0].ends_with("handed to the phone system; the hub cannot see if anyone answered."),
        "{}",
        notes[0]
    );
}

// From the trace of the test call: on a sip-refer line the phone side took the refer and the caller
// left at once, but the session stayed up; the old code waited 20 s and then spoke the failure.
#[tokio::test(start_paused = true)]
async fn a_sip_refer_transfer_the_phone_side_took_hangs_up_the_session_without_a_failure_line() {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    call.leg.stays_up_on_transfer();
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);
    call.sent();

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(call.leg.transfers(), ["1101"]);
    assert_eq!(call.leg.hang_ups(), 1);
    // Long past the point where a goto-mode call would be marked failed.
    tokio::time::sleep(Duration::from_secs(30)).await;
    assert!(appends(&call.sent()).is_empty());
    assert_eq!(call.leg.hang_ups(), 1);
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;
    let notes = ended_notes(&call.desk_messages());
    assert_eq!(notes.len(), 1);
    assert!(
        notes[0].ends_with("handed to the phone system; the hub cannot see if anyone answered."),
        "{}",
        notes[0]
    );
}

#[tokio::test(start_paused = true)]
async fn a_sip_refer_transfer_the_phone_side_refuses_still_speaks_failure() {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    call.leg.stays_up_on_transfer();
    *call.leg.transfer_refused.lock().unwrap() = Some("the voice refused the refer".into());
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);
    call.sent();

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(
        appends(&call.sent()),
        [(
            "session.commentary.append".to_owned(),
            None,
            TRANSFER_FAILED.to_owned()
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn a_caller_who_hangs_up_before_the_transfer_is_not_put_through() {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);
    call.voice_says("Connecting you now.");

    // The caller hangs up while the voice is still talking.
    call.closes();
    tokio::time::sleep(Duration::from_secs(30)).await;

    assert!(call.leg.transfers().is_empty());
    assert_eq!(call.leg.hang_ups(), 0);
    assert!(appends(&call.sent()).is_empty());
    let notes = ended_notes(&call.desk_messages());
    assert_eq!(notes.len(), 1);
    assert!(notes[0].ends_with("the caller hung up."), "{}", notes[0]);
}

#[tokio::test(start_paused = true)]
async fn transfer_wait_expires_speaks_failure() {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    // The phone side takes the request, but the session stays up.
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);
    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.leg.transfers(), ["1101"]);
    call.sent();

    tokio::time::sleep(Duration::from_secs(21)).await;

    let frames = call.sent();
    assert_eq!(
        appends(&frames),
        [(
            "session.commentary.append".to_owned(),
            None,
            TRANSFER_FAILED.to_owned()
        )]
    );
    // The voice reads it, goes quiet, and the program hangs up.
    voice_takes(&call, &event_id_of(&frames, TRANSFER_FAILED));
    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.leg.hang_ups(), 1);
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;
    let notes = ended_notes(&call.desk_messages());
    assert_eq!(notes.len(), 1);
    assert!(notes[0].ends_with("the transfer failed."), "{}", notes[0]);
}

#[tokio::test(start_paused = true)]
async fn a_transfer_the_phone_side_refuses_speaks_failure_at_once() {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    *call.leg.transfer_refused.lock().unwrap() = Some("GoTo answered 409".into());
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);

    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(
        appends(&call.sent())
            .into_iter()
            .map(|(_, _, content)| content)
            .collect::<Vec<_>>(),
        [TRANSFER_FAILED]
    );
}

#[tokio::test(start_paused = true)]
async fn the_call_ends_when_the_model_ends_it_and_the_voice_is_quiet() {
    let mut call = asking("Goodbye!", "That's all, thanks.").await;
    assert_eq!(call.call.request_end(), CALL_ENDS);
    let id = answer_id(&mut call, "Goodbye!").await;

    voice_takes(&call, &id);
    call.voice_says("Goodbye!");
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert_eq!(call.leg.hang_ups(), 0, "the voice is still talking");
    tokio::time::sleep(Duration::from_secs(5)).await;

    assert_eq!(call.leg.hang_ups(), 1);
    assert!(call.leg.transfers().is_empty());
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;
    let notes = ended_notes(&call.desk_messages());
    assert_eq!(notes.len(), 1);
    assert!(notes[0].ends_with("the AI ended the call."), "{}", notes[0]);
}

#[tokio::test(start_paused = true)]
async fn a_call_that_is_ending_refuses_a_second_ending() {
    let call = Harness::start(FakeAssistant::default());

    assert_eq!(call.call.request_end(), CALL_ENDS);

    assert_eq!(call.call.request_end(), ALREADY_ENDING);
    assert_eq!(
        call.call.request_transfer(&sales(), "x").await,
        ALREADY_ENDING
    );
}

#[tokio::test(start_paused = true)]
async fn hang_up_mid_delegation_deletes_chat_and_writes_one_end_note() {
    let assistant =
        FakeAssistant::default().script(vec![Reply::slow("Too late.", Duration::from_secs(60))]);
    let mut call = Harness::start(assistant);
    call.caller_says("Is it in stock?");
    call.delegates("item_1");
    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.assistant.questions(), ["Is it in stock?"]);

    // The caller hangs up while the model works.
    call.closes();
    tokio::time::sleep(Duration::from_secs(90)).await;

    assert_eq!(call.assistant.deleted(), ["chat-k1"]);
    let messages = call.desk_messages();
    assert_eq!(
        ended_notes(&messages),
        ["📞 AI phone call ended after 5 s: the caller hung up."]
    );
    // The answer is for nobody now.
    assert!(
        appends(&call.sent())
            .iter()
            .all(|(kind, _, _)| kind != "session.commentary.append")
    );
}

async fn failed_transfer_line_when(office: Option<bool>) -> Vec<String> {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    call.office.set(office);
    *call.leg.transfer_refused.lock().unwrap() = Some("the phone side said no".into());
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);

    tokio::time::sleep(Duration::from_secs(5)).await;

    appends(&call.sent())
        .into_iter()
        .map(|(_, _, content)| content)
        .collect()
}

// The office was open when the model asked for the transfer, so a failure then is not a reason to
// call back in office hours.
#[tokio::test(start_paused = true)]
async fn a_failed_transfer_during_office_hours_does_not_tell_the_caller_to_call_in_office_hours() {
    assert_eq!(
        failed_transfer_line_when(Some(true)).await,
        [TRANSFER_FAILED]
    );
}

#[tokio::test(start_paused = true)]
async fn a_failed_transfer_while_the_office_is_closed_asks_the_caller_to_call_back_in_office_hours()
{
    assert_eq!(
        failed_transfer_line_when(Some(false)).await,
        [TRANSFER_FAILED_CLOSED]
    );
}

#[tokio::test(start_paused = true)]
async fn a_failed_transfer_with_unreadable_hours_says_nothing_about_office_hours() {
    assert_eq!(failed_transfer_line_when(None).await, [TRANSFER_FAILED]);
}

/// A call whose refer is sent and not answered for 10 seconds. `refused` makes the phone side
/// refuse it in the end.
async fn refer_in_flight(refused: Option<&str>) -> Harness {
    let mut call = asking("Connecting you now.", "Put me through.").await;
    *call.leg.transfer_takes.lock().unwrap() = Duration::from_secs(10);
    *call.leg.transfer_refused.lock().unwrap() = refused.map(str::to_owned);
    call.call.request_transfer(&sales(), "x").await;
    let id = answer_id(&mut call, "Connecting you now.").await;
    voice_takes(&call, &id);
    call.voice_says("Connecting you now.");
    tokio::time::sleep(Duration::from_secs(5)).await;
    assert_eq!(call.leg.transfers(), ["1101"]);
    call
}

#[tokio::test(start_paused = true)]
async fn a_session_that_closes_before_the_refer_is_answered_is_noted_as_transferred() {
    let mut call = refer_in_flight(None).await;

    // The phone side ends the session as it takes the transfer, before its answer is back.
    call.closes();
    tokio::time::sleep(Duration::from_secs(30)).await;

    let notes = ended_notes(&call.desk_messages());
    assert_eq!(notes.len(), 1);
    assert!(
        notes[0].ends_with("handed to the phone system; the hub cannot see if anyone answered."),
        "{}",
        notes[0]
    );
}

#[tokio::test(start_paused = true)]
async fn a_caller_who_hangs_up_while_a_refused_refer_is_in_flight_is_noted_as_hung_up() {
    let mut call = refer_in_flight(Some("486 Busy Here")).await;

    call.closes();
    tokio::time::sleep(Duration::from_secs(30)).await;

    let notes = ended_notes(&call.desk_messages());
    assert_eq!(notes.len(), 1);
    assert!(notes[0].ends_with("the caller hung up."), "{}", notes[0]);
}
