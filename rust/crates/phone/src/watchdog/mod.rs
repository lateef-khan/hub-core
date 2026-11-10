//! Watches a call nobody is talking on. It asks the backend itself when the voice never handed
//! over what the caller said, asks a silent line whether anyone is there, and says goodbye before
//! it hangs up.

pub(crate) mod utils;

use std::sync::Arc;
use std::time::Duration;

use crate::assistant::Assistant;
use crate::call::{Call, EndReason};
use utils::goodbye::said_goodbye;
use utils::rescue_delay::rescue_delay;

/// Silence that ends a call right after the voice said goodbye.
const QUIET_AFTER_GOODBYE: Duration = Duration::from_secs(6);

/// A silent line is asked once whether anyone is there, and it is said goodbye to after the same
/// time again, so a call nobody speaks on ends after about a minute.
const QUIET_BEFORE_ASKING: Duration = Duration::from_secs(30);
const QUIET_AFTER_ASKING: Duration = Duration::from_secs(30);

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

    let (quiet, line, caller_turn, asked, caller_spoke_last, handed_over, nudged_at) = {
        let state = call.state();
        (
            state.last_voice.elapsed().min(state.last_caller.elapsed()),
            state.last_agent_line.clone(),
            state.caller_turn.clone(),
            state.asked,
            state.last_caller > state.last_voice,
            state.handed_over,
            state.nudged_at,
        )
    };

    if !asked
        && rescue_delay(&line, &caller_turn, caller_spoke_last, handed_over)
            .is_some_and(|delay| quiet >= delay)
        && ask_backend_for_the_voice(call, assistant, &line)
    {
        return;
    }

    // The voice often says goodbye without handing it to the backend, so no `end_call` comes;
    // the caller going quiet after it is still the AI ending the call.
    if said_goodbye(&line) && quiet >= QUIET_AFTER_GOODBYE {
        call.hang_up(EndReason::AiEnded);
        return;
    }

    match nudged_at {
        None if quiet >= QUIET_BEFORE_ASKING => call.ask_if_still_there(),
        Some(asked_at)
            if asked_at.elapsed() >= QUIET_AFTER_ASKING && quiet >= QUIET_AFTER_ASKING =>
        {
            call.say_goodbye_and_hang_up();
        }
        _ => {}
    }
}

/// Sends the caller's last turn, never handed over, to the backend, the way a delegation
/// would. False when the caller said nothing new.
fn ask_backend_for_the_voice<A: Assistant>(
    call: &Arc<Call>,
    assistant: &Arc<A>,
    line: &str,
) -> bool {
    let words = {
        let mut state = call.state();
        let words = std::mem::take(&mut state.caller_turn).trim().to_owned();
        if !words.is_empty() {
            state.caller_words.clear();
            state.asked = true;
            state.handed_over = false;
            state.open_asks += 1;
        }
        words
    };
    if words.is_empty() {
        return false;
    }

    tracing::info!(
        call = call.key,
        line,
        "the voice did not hand the caller's words over; the backend is asked"
    );
    let question = if line.is_empty() {
        words
    } else {
        format!(
            "{words}\n\n(The voice told the caller \"{line}\" but did not hand this to you. Do what the caller asked.)"
        )
    };
    let (call, assistant) = (call.clone(), assistant.clone());
    tokio::spawn(async move {
        call.delegate(&assistant, None, question).await;
    });

    true
}
