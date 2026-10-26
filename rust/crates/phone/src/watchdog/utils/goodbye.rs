use std::sync::LazyLock;

use regex::Regex;

static GOODBYE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\b(good ?bye|bye|take care|have a (great|good|nice|wonderful) (day|one|evening|night|weekend))\b",
    )
    .expect("the goodbye pattern is valid")
});

/// The voice said goodbye. GPT-Live does not always hand a goodbye to the backend, so the
/// watchdog hangs up soon after one.
pub fn said_goodbye(line: &str) -> bool {
    GOODBYE.is_match(line)
}

#[cfg(test)]
mod tests {
    use super::said_goodbye;

    #[test]
    fn goodbye_matches() {
        assert!(said_goodbye("Thanks for calling, have a great day!"));
        assert!(said_goodbye("Bye-bye now"));
        assert!(!said_goodbye("by the way"));
    }

    #[test]
    fn the_usual_ways_to_say_it() {
        for line in [
            "Goodbye!",
            "Good bye.",
            "Take care.",
            "Have a nice evening.",
        ] {
            assert!(said_goodbye(line), "{line}");
        }
    }

    #[test]
    fn a_word_that_only_holds_bye_is_not_a_goodbye() {
        assert!(!said_goodbye("The bypass part is in stock."));
    }
}
