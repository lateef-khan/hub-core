use std::sync::LazyLock;

use regex::Regex;

static PROMISE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\b(put(ting)? you through|connect(ing)? you|transfer(ring)? you|pass(ing)? you (on|over)|get(ting)? you (to )?(someone|a person|our team))\b",
    )
    .expect("the promise pattern is valid")
});

static LOOKUP: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\b(let me (go ahead and )?(check|look|see|find|pull|search|get)|i'?ll (go ahead and )?(check|look|find|pull|search|get)|i will (go ahead and )?(check|look|find|pull|search|get)|(looking|checking|searching)( that| it| this)? (up|on)|one moment|just a moment|give me a (moment|second|sec))\b",
    )
    .expect("the look-up pattern is valid")
});

/// A line made only of an acknowledgement: the voice said "okay" and nothing else.
static ACKNOWLEDGEMENT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)^(\W*(ok(ay)?|alright|all right|sure|got it|mm+(-?hm+)?|uh-?huh|right|i see|one moment|just a moment|hold on|one second))+\W*$",
    )
    .expect("the acknowledgement pattern is valid")
});

/// The line's last sentence, which is where a promise or a question is.
fn last_sentence(line: &str) -> &str {
    let line = line.trim();
    line.trim_end_matches(['.', '!', '?'])
        .rfind(['.', '!', '?'])
        .map_or(line, |end| &line[end + 1..])
        .trim()
}

/// The line's last sentence promises a transfer, and is not a question ("shall I put you
/// through?"). GPT-Live sometimes promises one and never hands the call to the backend.
pub fn promises_transfer(line: &str) -> bool {
    let last = last_sentence(line);
    PROMISE.is_match(last) && !last.ends_with('?')
}

/// The line's last sentence promises a look-up ("let me check", "I'll look that up"), and is
/// not a question.
pub fn promises_lookup(line: &str) -> bool {
    let last = last_sentence(line);
    LOOKUP.is_match(last) && !last.ends_with('?')
}

/// The line's last sentence is a question to the caller.
pub fn asks_question(line: &str) -> bool {
    last_sentence(line).ends_with('?')
}

/// The voice only acknowledged the caller ("okay.", "mm-hm") and said nothing more.
pub fn only_acknowledges(line: &str) -> bool {
    ACKNOWLEDGEMENT.is_match(line.trim())
}

#[cfg(test)]
mod tests {
    use super::{only_acknowledges, promises_lookup, promises_transfer};

    // The voice's own lines of the scripted calls.
    #[test]
    fn promise_last_sentence_not_question() {
        assert!(promises_transfer("sure! I'll put you through."));
        assert!(!promises_transfer(
            "The console is $40 and in stock. Would you like me to put you through?"
        ));
        assert!(!promises_transfer("I'll connect you. Anything else first?"));
    }

    #[test]
    fn the_other_ways_to_promise() {
        for line in [
            "One moment, I am transferring you.",
            "I will pass you over to the team.",
            "Let me get you to someone who can help.",
        ] {
            assert!(promises_transfer(line), "{line}");
        }
    }

    #[test]
    fn a_line_with_no_promise_is_not_one() {
        assert!(!promises_transfer("The console is in stock."));
        assert!(!promises_transfer(""));
    }

    // The voice's own lines in the recorded calls where it promised a look-up and handed
    // nothing over.
    #[test]
    fn a_look_up_promise_is_one() {
        for line in [
            "Mm-hmm. Okay, thanks. I'll go ahead and look up that model.",
            "Let me check that for you.",
            "I'm looking that up now.",
            "One moment.",
        ] {
            assert!(promises_lookup(line), "{line}");
        }
    }

    #[test]
    fn a_look_up_offered_as_a_question_or_not_promised_is_not_one() {
        assert!(!promises_lookup("Would you like me to look that up?"));
        assert!(!promises_lookup("The console is in stock."));
        assert!(!promises_lookup(""));
    }

    // The voice's line in the recorded calls where it said only "okay."
    #[test]
    fn a_bare_acknowledgement_is_one() {
        for line in ["okay.", "Okay.", "Mm-hmm.", "Okay, got it.", "Sure!"] {
            assert!(only_acknowledges(line), "{line}");
        }
    }

    #[test]
    fn a_line_with_more_than_an_acknowledgement_is_not_one() {
        assert!(!only_acknowledges("Okay. What model is it?"));
        assert!(!only_acknowledges("The console is in stock."));
        assert!(!only_acknowledges(""));
    }
}
