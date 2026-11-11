use std::time::Duration;

use super::courtesy::is_courtesy;
use super::goodbye::said_goodbye;
use super::promise::{asks_question, only_acknowledges, promises_lookup, promises_transfer};

/// The voice promised something or only said "okay": its words show it means to hand over.
const AFTER_PROMISE: Duration = Duration::from_secs(3);

/// The caller spoke last and the voice has not answered at all.
const AFTER_CALLER: Duration = Duration::from_secs(4);

/// How long both sides must be quiet before the program asks the backend itself, when the caller's
/// words were never handed over. None when the voice's last line is no reason to ask: it said
/// goodbye, or it asked the caller something and waits for the answer.
///
/// `caller_turn` is the caller's last turn, and `caller_spoke_last` is that it came after the
/// voice's last line. A caller who only said thanks after a statement asked for nothing.
///
/// `handed_over` is that the voice already handed the caller's request to the backend. Its promise
/// ("I'll check that") is then about that ask, which may still be running or may have failed, so a
/// caller who only says thanks after it gives the backend nothing new to do.
pub fn rescue_delay(
    line: &str,
    caller_turn: &str,
    caller_spoke_last: bool,
    handed_over: bool,
) -> Option<Duration> {
    if said_goodbye(line) {
        return None;
    }
    if handed_over && is_courtesy(caller_turn) && !asks_question(line) {
        return None;
    }
    if promises_transfer(line) || promises_lookup(line) {
        return Some(AFTER_PROMISE);
    }
    if is_courtesy(caller_turn) && !asks_question(line) {
        return None;
    }
    if only_acknowledges(line) {
        return Some(AFTER_PROMISE);
    }

    caller_spoke_last.then_some(AFTER_CALLER)
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use super::rescue_delay;

    #[test]
    fn a_promise_or_a_bare_okay_is_asked_of_the_backend_after_three_seconds() {
        for line in ["sure! I'll put you through.", "Okay.", "Let me check that."] {
            assert_eq!(
                rescue_delay(line, "Put me through", false, false),
                Some(Duration::from_secs(3)),
                "{line}"
            );
        }
    }

    #[test]
    fn a_caller_who_spoke_last_is_asked_of_the_backend_after_four_seconds() {
        assert_eq!(
            rescue_delay(
                "Does that message appear on your console?",
                "No",
                true,
                false
            ),
            Some(Duration::from_secs(4))
        );
    }

    #[test]
    fn a_question_the_caller_has_not_answered_is_waited_on() {
        assert_eq!(
            rescue_delay(
                "Does that message appear on your console?",
                "No",
                false,
                false
            ),
            None
        );
    }

    #[test]
    fn a_goodbye_is_never_asked_of_the_backend() {
        assert_eq!(
            rescue_delay("Thanks for calling, have a great day!", "Bye", true, false),
            None
        );
    }

    #[test]
    fn a_courtesy_after_a_statement_asks_for_nothing_but_after_a_question_it_is_an_answer() {
        assert_eq!(
            rescue_delay("It is in stock.", "Okay, thanks.", true, false),
            None
        );
        assert_eq!(rescue_delay("Sure!", "Okay, thanks.", true, false), None);
        assert_eq!(
            rescue_delay("Shall I look it up?", "Yes", true, false),
            Some(Duration::from_secs(4))
        );
    }

    // 2026-11-10: the voice handed the question over and promised "I'll check that"; the caller
    // said "Thank you very much" while the backend failed. Asking the backend with those thanks
    // made it end the call.
    const PROMISE: &str = "Okay. I'll check that and I'll get back to you in a moment.";

    #[test]
    fn thanks_after_a_promise_that_was_handed_over_asks_for_nothing() {
        assert_eq!(
            rescue_delay(PROMISE, "Thank you very much", true, true),
            None
        );
        // Without a handover the promise is still unmet, so it is asked.
        assert_eq!(
            rescue_delay(PROMISE, "Thank you very much", true, false),
            Some(Duration::from_secs(3))
        );
    }

    #[test]
    fn a_new_request_after_a_handed_over_promise_is_still_asked() {
        assert_eq!(
            rescue_delay(PROMISE, "Thanks, and put me through", true, true),
            Some(Duration::from_secs(3))
        );
    }

    #[test]
    fn a_yes_to_a_question_after_a_handover_is_an_answer_and_is_asked() {
        assert_eq!(
            rescue_delay("Shall I look it up?", "Yes", true, true),
            Some(Duration::from_secs(4))
        );
    }
}
