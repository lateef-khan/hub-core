use std::sync::LazyLock;

use regex::Regex;

static PROMISE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\b(put(ting)? you through|connect(ing)? you|transfer(ring)? you|pass(ing)? you (on|over)|get(ting)? you (to )?(someone|a person|our team))\b",
    )
    .expect("the promise pattern is valid")
});

/// The line's last sentence promises a transfer, and is not a question ("shall I put you
/// through?"). GPT-Live sometimes promises one and never hands the call to the backend.
pub fn promises_transfer(line: &str) -> bool {
    let line = line.trim();
    let last = line
        .trim_end_matches(['.', '!', '?'])
        .rfind(['.', '!', '?'])
        .map_or(line, |end| &line[end + 1..])
        .trim();
    PROMISE.is_match(last) && !last.ends_with('?')
}

#[cfg(test)]
mod tests {
    use super::promises_transfer;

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
}
