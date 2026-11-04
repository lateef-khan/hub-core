use std::sync::LazyLock;

use regex::Regex;

static COURTESY: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)^(\W*(thanks?( you| so much| a lot)?|thank you( so much| very much)?|bye(-bye)?|goodbye|that'?s all|that is all|no thanks?|all good|great|perfect|awesome|cool|appreciate it|ok(ay)?|alright|all right|got it|sure|yes|yeah|mm+(-?hm+)?|uh-?huh|right))+\W*$",
    )
    .expect("the courtesy pattern is valid")
});

/// The caller said only a courtesy or an agreement ("okay, thanks"), which asks for nothing. Said
/// after a question of the voice's, the same words are an answer.
pub fn is_courtesy(words: &str) -> bool {
    COURTESY.is_match(words.trim())
}

#[cfg(test)]
mod tests {
    use super::is_courtesy;

    #[test]
    fn thanks_and_agreement_are_courtesy() {
        for words in [
            "Okay, thanks.",
            "Thank you so much!",
            "That's all, thanks. Bye.",
            "Mm-hmm",
            "yeah",
        ] {
            assert!(is_courtesy(words), "{words}");
        }
    }

    #[test]
    fn words_that_ask_for_something_are_not() {
        for words in [
            "Hey, my console's blank",
            "Okay, what about the price?",
            "486",
            "",
        ] {
            assert!(!is_courtesy(words), "{words}");
        }
    }
}
