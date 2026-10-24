use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use serde_json::json;
use tokio::sync::mpsc;

use super::DirectLeg;
use super::play::{play_script, stream_audio};
use crate::app::App;
use crate::assistant::Assistant;
use crate::live::{LiveEvent, connect};

const LIVE_SESSIONS: &str = "wss://api.openai.com/v1/live/sessions";

/// What a scripted call needs besides the program.
#[derive(Debug, Clone)]
pub struct CallerOptions {
    /// OpenAI's key.
    pub openai_key: String,
    /// The folder of the `.pcm` lines (PCM16, 24 kHz, mono).
    pub audio_dir: PathBuf,
    /// The number the call is written under in Chatwoot.
    pub number: String,
    /// What the voice is told to be.
    pub instructions: String,
}

/// Opens a direct session, plays `script` into it, and serves the call to its end.
pub async fn run_scripted_call<A: Assistant>(
    app: &Arc<App<A>>,
    key: String,
    script: Vec<String>,
    options: &CallerOptions,
) -> Result<(), String> {
    let mut connection = connect(LIVE_SESSIONS, &options.openai_key)
        .await
        .map_err(|error| error.to_string())?;
    connection.outbox.send(json!({ "type": "session.start", "session": {
        "model": "gpt-live-1",
        "instructions": options.instructions,
        "audio": { "format": { "type": "audio/pcm", "rate": 24000 }, "output": { "voice": "marin" } },
        "delegation": { "type": "client" },
    }}));

    tokio::time::timeout(Duration::from_secs(30), async {
        while let Some(event) = connection.events.recv().await {
            match event {
                LiveEvent::Started => return Ok(()),
                LiveEvent::Error(error) => {
                    return Err(format!("the session refused to start: {error}"));
                }
                _ => {}
            }
        }
        Err("the session closed before it started".to_owned())
    })
    .await
    .map_err(|_| "the session did not start in 30 seconds".to_owned())??;

    let outbox = connection.outbox.clone();
    let audio_dir = options.audio_dir.clone();
    app.serve_call(
        key,
        options.number.clone(),
        connection,
        Arc::new(DirectLeg {
            outbox: outbox.clone(),
        }),
        move |call| {
            let (lines, queued) = mpsc::unbounded_channel();
            tokio::spawn(stream_audio(call.clone(), outbox, queued));
            let call = call.clone();
            tokio::spawn(async move { play_script(call, lines, script, &audio_dir).await });
        },
    )
    .await;
    Ok(())
}
