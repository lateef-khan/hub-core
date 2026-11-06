mod support;

use std::time::Duration;

use open_webui::Error;
use phone::call::EndReason;
use phone::desk::DeskMessage;
use phone::ledger::Speaker;
use support::{FakeAssistant, Harness, Reply, appends};

const COULD_NOT_ANSWER: &str =
    "The backend could not answer. Say sorry, and ask the caller to try again.";

fn commentary(delegation: &str, content: &str) -> (String, Option<String>, String) {
    (
        "session.commentary.append".into(),
        Some(delegation.into()),
        content.into(),
    )
}

fn thinking(delegation: Option<&str>, content: &str) -> (String, Option<String>, String) {
    (
        "session.thinking.append".into(),
        delegation.map(str::to_owned),
        content.into(),
    )
}

/// What the voice is told the moment it hands a question over.
fn working(delegation: &str) -> (String, Option<String>, String) {
    thinking(
        Some(delegation),
        "The backend is working on it. No answer yet.",
    )
}

#[tokio::test(start_paused = true)]
async fn the_greeting_belongs_to_no_delegation() {
    let mut call = Harness::start(FakeAssistant::default());

    call.call.greet("Thanks for calling.");
    call.settle().await;

    assert_eq!(
        appends(&call.sent()),
        [(
            "session.commentary.append".to_owned(),
            None,
            "Thanks for calling.".to_owned()
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn a_delegation_asks_with_the_callers_words_and_reads_the_answer() {
    let assistant = FakeAssistant::default().script(vec![Reply::text("It is in stock.")]);
    let mut call = Harness::start(assistant);

    call.caller_says("Is the x80-console ");
    call.caller_says("in stock? ");
    call.delegates("item_1");
    call.settle().await;

    assert_eq!(call.assistant.questions(), ["Is the x80-console in stock?"]);
    assert_eq!(
        appends(&call.sent()),
        [working("item_1"), commentary("item_1", "It is in stock.")]
    );
    assert_eq!(call.assistant.opened(), ["call:k1"]);
}

#[tokio::test(start_paused = true)]
async fn the_next_question_holds_only_the_words_since_the_last_one() {
    let mut call = Harness::start(FakeAssistant::default());

    call.caller_says("How much is it?");
    call.delegates("item_1");
    call.settle().await;
    call.caller_says("And in black?");
    call.delegates("item_2");
    call.settle().await;

    assert_eq!(
        call.assistant.questions(),
        ["How much is it?", "And in black?"]
    );
    // Both questions went to the one chat the call made.
    assert_eq!(call.assistant.opened(), ["call:k1"]);
    assert_eq!(appends(&call.sent()).len(), 4);
}

// The live-delegation guide: send the thinking note as soon as the delegation is created.
#[tokio::test(start_paused = true)]
async fn the_voice_is_told_the_backend_works_before_any_tool_starts_or_the_answer_comes() {
    let assistant = FakeAssistant::default().script(vec![Reply::slow(
        "It is in stock.",
        Duration::from_secs(30),
    )]);
    let mut call = Harness::start(assistant);

    call.caller_says("Is it in stock?");
    call.delegates("item_1");
    call.settle().await;

    assert_eq!(appends(&call.sent()), [working("item_1")]);
}

#[tokio::test(start_paused = true)]
async fn no_new_words_is_not_asked_again() {
    let mut call = Harness::start(FakeAssistant::default());

    call.delegates("item_1");
    call.settle().await;

    assert!(call.assistant.questions().is_empty());
    assert_eq!(
        appends(&call.sent()),
        [thinking(
            Some("item_1"),
            "The caller said nothing new since the last answer."
        )]
    );
}

// A tool that did not come back ok is told to staff in a private note; one that did is not.
#[tokio::test(start_paused = true)]
async fn a_backend_tool_that_failed_is_told_to_staff() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::text("Done.")
            .with_tools(vec!["find_model", "search_parts"])
            .with_failed_tools(vec!["search_parts"]),
    ]);
    let mut call = Harness::start(assistant);

    call.caller_says("A part for my x80, please.");
    call.delegates("item_1");
    call.settle().await;

    let notes: Vec<DeskMessage> = call
        .desk_messages()
        .into_iter()
        .filter(|message| matches!(message, DeskMessage::Note(_)))
        .collect();
    assert_eq!(
        notes,
        [DeskMessage::Note(
            "⚠ The backend tool search_parts did not finish ok (0 ms).".into()
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn each_tool_the_backend_runs_is_told_to_the_voice() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::text("Done.").with_tools(vec!["find_model", "search_parts"]),
    ]);
    let mut call = Harness::start(assistant);

    call.caller_says("A part for my x80, please.");
    call.delegates("item_1");
    call.settle().await;

    assert_eq!(
        appends(&call.sent()),
        [
            working("item_1"),
            thinking(
                Some("item_1"),
                "The backend is running the tool find_model. No answer yet."
            ),
            thinking(
                Some("item_1"),
                "The backend is running the tool search_parts. No answer yet."
            ),
            commentary("item_1", "Done."),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn a_failed_ask_tells_the_voice_to_say_sorry() {
    let assistant = FakeAssistant::default().script(vec![Reply::failing(Error::Timeout)]);
    let mut call = Harness::start(assistant);

    call.caller_says("Hello?");
    call.delegates("item_1");
    call.settle().await;

    assert_eq!(
        appends(&call.sent()),
        [working("item_1"), commentary("item_1", COULD_NOT_ANSWER)]
    );
}

#[tokio::test(start_paused = true)]
async fn a_long_answer_goes_in_pieces_of_at_most_1500_characters() {
    let sentence = "This is one sentence of the answer.";
    let answer = vec![sentence; 90].join(" ");
    let assistant = FakeAssistant::default().script(vec![Reply::text(&answer)]);
    let mut call = Harness::start(assistant);

    call.caller_says("Tell me everything.");
    call.delegates("item_1");
    call.settle().await;

    let pieces: Vec<_> = appends(&call.sent())
        .into_iter()
        .filter(|(kind, _, _)| kind == "session.commentary.append")
        .collect();
    assert_eq!(pieces.len(), 3);
    for (_, delegation, content) in &pieces {
        assert_eq!(delegation.as_deref(), Some("item_1"));
        assert!(content.chars().count() <= 1500);
    }
}

#[tokio::test(start_paused = true)]
async fn two_questions_are_asked_one_at_a_time_in_order() {
    let assistant = FakeAssistant::default().script(vec![
        Reply::slow("first answer", Duration::from_secs(5)),
        Reply::text("second answer"),
    ]);
    let mut call = Harness::start(assistant);

    call.caller_says("one");
    call.delegates("item_1");
    call.settle().await;
    call.caller_says("two");
    call.delegates("item_2");
    tokio::time::sleep(Duration::from_secs(6)).await;

    assert_eq!(call.assistant.most_asks_at_once(), 1);
    assert_eq!(
        appends(&call.sent()),
        [
            working("item_1"),
            working("item_2"),
            commentary("item_1", "first answer"),
            commentary("item_2", "second answer"),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn lines_reach_the_desk_in_the_order_they_were_said() {
    let mut call = Harness::start(FakeAssistant::default());

    call.caller_says("Hi, my console is dead.");
    call.voice_says("I am sorry to hear that.");
    call.settle().await;
    call.caller_says("Thanks");
    call.settle().await;

    assert_eq!(
        call.desk_messages(),
        [
            DeskMessage::Line(Speaker::Caller, "Hi, my console is dead.".into()),
            DeskMessage::Line(Speaker::Agent, "I am sorry to hear that.".into()),
        ]
    );
}

#[tokio::test(start_paused = true)]
async fn a_line_that_goes_quiet_is_closed_after_a_second_and_a_half() {
    let mut call = Harness::start(FakeAssistant::default());

    call.voice_says("Thanks for calling, how can I help?");
    call.settle().await;
    assert!(call.desk_messages().is_empty());

    tokio::time::sleep(Duration::from_millis(2100)).await;

    assert_eq!(
        call.desk_messages(),
        [DeskMessage::Line(
            Speaker::Agent,
            "Thanks for calling, how can I help?".into()
        )]
    );
}

#[tokio::test(start_paused = true)]
async fn the_session_closing_writes_the_end_note_once_and_deletes_the_chat() {
    let mut call = Harness::start(FakeAssistant::default());
    call.caller_says("Hello");
    call.delegates("item_1");
    call.settle().await;
    // The caller speaks again halfway, so the watchdog has no silence to end the call for.
    tokio::time::sleep(Duration::from_secs(40)).await;
    call.caller_says("Hello again.");
    tokio::time::sleep(Duration::from_secs(35)).await;

    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;

    let messages = call.desk_messages();
    let ends: Vec<_> = messages
        .iter()
        .filter(|message| matches!(message, DeskMessage::Ended(_)))
        .collect();
    assert_eq!(
        ends,
        [&DeskMessage::Ended(
            "📞 AI phone call ended after 1 min 15 s: the caller hung up.".into()
        )]
    );
    assert_eq!(call.assistant.deleted(), ["chat-k1"]);
}

#[tokio::test(start_paused = true)]
async fn a_call_that_asked_nothing_has_no_chat_to_delete() {
    let call = Harness::start(FakeAssistant::default());
    let assistant = call.assistant.clone();

    call.end().await;

    assert!(assistant.deleted().is_empty());
}

#[tokio::test(start_paused = true)]
async fn hanging_up_twice_keeps_the_first_reason() {
    let mut call = Harness::start(FakeAssistant::default());

    call.call.hang_up(EndReason::WentQuiet);
    call.call.hang_up(EndReason::AiEnded);
    call.settle().await;
    call.closes();
    tokio::time::sleep(Duration::from_secs(1)).await;

    assert_eq!(call.leg.hang_ups(), 2);
    let ended = call
        .desk_messages()
        .into_iter()
        .find_map(|message| match message {
            DeskMessage::Ended(note) => Some(note),
            _ => None,
        })
        .unwrap();
    assert!(ended.ends_with("the line went quiet."), "{ended}");
}

#[tokio::test(start_paused = true)]
async fn a_hang_up_the_phone_side_keeps_refusing_still_ends_the_call() {
    let assistant = FakeAssistant::default().script(vec![Reply::text("Yes.")]);
    let mut call = Harness::start(assistant);
    *call.leg.refused.lock().unwrap() = Some("OpenAI answered 502".into());
    call.caller_says("Is it in stock?");
    call.delegates("item_1");
    tokio::time::sleep(Duration::from_secs(1)).await;

    call.call.hang_up(EndReason::WentQuiet);
    tokio::time::sleep(Duration::from_secs(30)).await;

    assert_eq!(call.leg.hang_ups(), 3);
    assert!(call.served.is_finished());
    assert_eq!(call.assistant.deleted(), ["chat-k1"]);
    let notes: Vec<_> = call
        .desk_messages()
        .into_iter()
        .filter_map(|message| match message {
            DeskMessage::Ended(note) => Some(note),
            _ => None,
        })
        .collect();
    assert_eq!(notes.len(), 1);
    assert!(notes[0].ends_with("the line went quiet."), "{}", notes[0]);
}

#[tokio::test(start_paused = true)]
async fn quiet_after_waits_for_the_voice_to_take_the_append_and_go_quiet() {
    let call = Harness::start(FakeAssistant::default());
    let id = call.call.greet("Goodbye.");
    let waiting = {
        let call = call.call.clone();
        tokio::spawn(async move { call.quiet_after(&id).await })
    };

    // The voice has not taken the append: still waiting after a long while.
    tokio::time::sleep(Duration::from_secs(4)).await;
    assert!(!waiting.is_finished());

    call.events
        .try_send(phone::live::LiveEvent::Appended {
            event_id: "c1".into(),
        })
        .unwrap();
    call.voice_says("Goodbye.");
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert!(!waiting.is_finished(), "the voice spoke a second ago");

    tokio::time::sleep(Duration::from_secs(3)).await;
    assert!(waiting.is_finished());
}
