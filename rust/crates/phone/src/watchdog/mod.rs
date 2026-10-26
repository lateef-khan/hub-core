//! Hangs up a call nobody is talking on, and asks the backend itself when the voice promised a
//! transfer and never handed the call over.

mod utils;

use std::sync::Arc;
use std::time::Duration;

use crate::assistant::Assistant;
use crate::call::{Call, EndReason};
use utils::goodbye::said_goodbye;
use utils::promise::promises_transfer;

/// Silence that ends a call: right after the voice said goodbye, and in general.
const QUIET_AFTER_GOODBYE: Duration = Duration::from_secs(6);
const QUIET_ENDS_CALL: Duration = Duration::from_secs(60);

/// Quiet after a promise with no delegation before the program asks the backend itself.
const QUIET_AFTER_PROMISE: Duration = Duration::from_secs(3);

/// What the watchdog looks at, every half second.
pub(crate) fn tick<A: Assistant>(call: &Arc<Call>, assistant: &Arc<A>) {
    if call.is_closed() || call.is_ending() {
        return;
    }
    // A line that has gone quiet is over: post it, and let the goodbye check read it.
    call.flush_if_quiet();
    if call.open_asks() > 0 {
        return;
    }

    let (quiet, line, asked) = {
        let state = call.state();
        (
            state.last_voice.elapsed().min(state.last_caller.elapsed()),
            state.last_agent_line.clone(),
            state.asked,
        )
    };

    if !asked && quiet >= QUIET_AFTER_PROMISE && promises_transfer(&line) {
        let words = {
            let mut state = call.state();
            let words = std::mem::take(&mut state.caller_words).trim().to_owned();
            if !words.is_empty() {
                state.asked = true;
                state.open_asks += 1;
            }
            words
        };
        if !words.is_empty() {
            tracing::info!(
                call = call.key,
                line,
                "the voice promised a transfer and asked nothing"
            );
            let question = format!(
                "{words}\n\n(The voice told the caller \"{line}\" but did not hand this to you. Do what the caller asked.)"
            );
            let (call, assistant) = (call.clone(), assistant.clone());
            tokio::spawn(async move {
                call.delegate(&assistant, None, question).await;
            });
            return;
        }
    }

    let goodbye = said_goodbye(&line);
    if (goodbye && quiet >= QUIET_AFTER_GOODBYE) || quiet >= QUIET_ENDS_CALL {
        call.hang_up(EndReason::WentQuiet);
    }
}
