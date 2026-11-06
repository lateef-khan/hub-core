use std::time::Duration;

use crate::call::EndReason;

/// The private note at the end of a call.
pub fn ended_note(length: Duration, reason: EndReason) -> String {
    format!(
        "📞 AI phone call ended after {}: {}.",
        length_text(length),
        why(reason)
    )
}

/// Whole seconds, rounded; a minute or more is told in minutes and seconds.
fn length_text(length: Duration) -> String {
    let seconds = length.as_secs_f64().round() as u64;
    if seconds < 60 {
        format!("{seconds} s")
    } else {
        format!("{} min {} s", seconds / 60, seconds % 60)
    }
}

fn why(reason: EndReason) -> &'static str {
    match reason {
        EndReason::AiEnded => "the AI ended the call",
        EndReason::TransferFailed => "the transfer failed",
        EndReason::Transferred => {
            "handed to the phone system; the hub cannot see if anyone answered"
        }
        EndReason::CallerHungUp => "the caller hung up",
        EndReason::WentQuiet => "the line went quiet",
        EndReason::Other => "it ended",
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use super::ended_note;
    use crate::call::EndReason;

    #[test]
    fn ended_note_texts() {
        assert_eq!(
            ended_note(Duration::from_secs(59), EndReason::WentQuiet),
            "📞 AI phone call ended after 59 s: the line went quiet."
        );
        assert_eq!(
            ended_note(Duration::from_secs(75), EndReason::Transferred),
            "📞 AI phone call ended after 1 min 15 s: handed to the phone system; the hub cannot see if anyone answered."
        );
    }

    // The length is rounded, not cut: 125.6 s is 2 min 6 s.
    #[test]
    fn a_length_is_rounded_to_the_second() {
        assert_eq!(
            ended_note(Duration::from_secs_f64(125.6), EndReason::CallerHungUp),
            "📞 AI phone call ended after 2 min 6 s: the caller hung up."
        );
    }

    #[test]
    fn every_other_reason_has_its_own_words() {
        let note = |reason| ended_note(Duration::from_secs(8), reason);

        assert_eq!(
            note(EndReason::AiEnded),
            "📞 AI phone call ended after 8 s: the AI ended the call."
        );
        assert_eq!(
            note(EndReason::TransferFailed),
            "📞 AI phone call ended after 8 s: the transfer failed."
        );
        assert_eq!(
            note(EndReason::Other),
            "📞 AI phone call ended after 8 s: it ended."
        );
    }
}
