use super::{Ledger, Line, Speaker};

fn caller(text: &str) -> Line {
    Line {
        speaker: Speaker::Caller,
        text: text.to_owned(),
    }
}

fn agent(text: &str) -> Line {
    Line {
        speaker: Speaker::Agent,
        text: text.to_owned(),
    }
}

#[test]
fn backchannel_does_not_split_caller() {
    let mut ledger = Ledger::new();
    let mut lines = Vec::new();
    lines.extend(ledger.hear(Speaker::Caller, "Hi the console on my"));
    lines.extend(ledger.hear(Speaker::Agent, "Mm."));
    lines.extend(ledger.hear(Speaker::Caller, "x80 stopped"));
    lines.extend(ledger.flush());

    assert_eq!(lines, vec![caller("Hi the console on my x80 stopped")]);
}

#[test]
fn a_caller_line_waits_for_the_voice_to_say_more_than_a_backchannel() {
    let mut ledger = Ledger::new();
    let mut lines = Vec::new();
    lines.extend(ledger.hear(Speaker::Caller, "my console is dead"));
    lines.extend(ledger.hear(Speaker::Agent, "I am sorry to hear that."));
    lines.extend(ledger.hear(Speaker::Caller, "thanks"));

    assert_eq!(
        lines,
        vec![
            caller("my console is dead"),
            agent("I am sorry to hear that.")
        ]
    );
}

#[test]
fn words_of_one_line_join_and_the_edges_are_trimmed() {
    let mut ledger = Ledger::new();
    ledger.hear(Speaker::Agent, " Hello,");
    ledger.hear(Speaker::Agent, " how can I help? ");

    assert_eq!(ledger.flush(), vec![agent("Hello, how can I help?")]);
}

#[test]
fn a_short_agent_line_with_no_caller_line_held_is_kept() {
    let mut ledger = Ledger::new();
    ledger.hear(Speaker::Agent, "Okay.");
    let lines = ledger.hear(Speaker::Caller, "yes");

    assert_eq!(lines, vec![agent("Okay.")]);
}

#[test]
fn flushing_with_nothing_said_gives_nothing() {
    assert_eq!(Ledger::new().flush(), vec![]);
}
