use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

use base64::Engine;
use tokio::sync::mpsc::UnboundedReceiver;
use tokio::time::{Instant, MissedTickBehavior, interval};

use super::utils::frames::next_frame;
use crate::call::{Call, EndReason};
use crate::live::{ClientEvent, Outbox};

/// The next line plays once the voice has been quiet this long and no question is open.
const QUIET: Duration = Duration::from_millis(2500);

/// Time for a delegation to start after the last line.
const GRACE: Duration = Duration::from_secs(4);

/// A call that nobody hangs up is ended this long after the script is done.
const SCRIPT_DONE_AFTER: Duration = Duration::from_secs(120);

/// The lines are 24 kHz 16-bit mono PCM.
const BYTES_PER_SECOND: u64 = 48_000;

/// How long a line of audio plays, counted in integers, which hold any length exactly.
fn play_time(audio: &[u8]) -> Duration {
    Duration::from_micros(audio.len() as u64 * 1_000_000 / BYTES_PER_SECOND)
}

/// A line of the script: its name and its audio.
pub type Line = (String, Vec<u8>);

/// Streams the caller's audio in real time: the queued line, else silence.
pub async fn stream_audio(call: Arc<Call>, outbox: Outbox, mut lines: UnboundedReceiver<Line>) {
    let mut pending: Vec<u8> = Vec::new();
    let mut ticker = interval(Duration::from_millis(20));
    ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
    while !call.is_closed() {
        ticker.tick().await;
        if pending.is_empty()
            && let Ok((name, audio)) = lines.try_recv()
        {
            tracing::info!(
                call = call.key,
                line = name,
                seconds = play_time(&audio).as_secs_f32(),
                "the caller speaks"
            );
            pending = audio;
        }
        let frame = next_frame(&mut pending);
        let audio = base64::engine::general_purpose::STANDARD.encode(frame);
        if !outbox.send_untracked(&ClientEvent::InputAudioAppend { audio }) {
            return;
        }
    }
}

/// Plays the script. A line plays once the line before it has finished, at least `GRACE` has
/// passed (time for a delegation to start), the voice has spoken since and gone quiet for
/// `QUIET`, and no question to the model is open.
pub async fn play_script(
    call: Arc<Call>,
    lines: tokio::sync::mpsc::UnboundedSender<Line>,
    script: Vec<String>,
    audio_dir: &Path,
) {
    let mut line_ended = Instant::now();
    for name in script {
        loop {
            tokio::time::sleep(Duration::from_millis(200)).await;
            if call.is_closed() {
                return;
            }
            let ready = line_ended.elapsed() >= GRACE
                && call.voice_has_spoken()
                && call.open_asks() == 0
                && call.voice_quiet_for() >= QUIET
                && !call.is_ending();
            if ready {
                break;
            }
        }
        let Ok(audio) = std::fs::read(audio_dir.join(format!("{name}.pcm"))) else {
            tracing::warn!(
                call = call.key,
                line = name,
                "the script names a line with no audio file"
            );
            return;
        };
        let length = play_time(&audio);
        let _ = lines.send((name, audio));
        tokio::time::sleep(length).await;
        line_ended = Instant::now();
        call.clear_voice_spoke();
    }
    // After the last line the watchdog hangs up a quiet call; this ends the test if it does not.
    tokio::time::sleep(SCRIPT_DONE_AFTER).await;
    if !call.is_closed() {
        call.hang_up(EndReason::Other);
    }
}
