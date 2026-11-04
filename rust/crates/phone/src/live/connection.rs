use futures_util::{SinkExt, StreamExt};
use tokio::sync::mpsc::{self, Receiver};
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::tungstenite::client::IntoClientRequest;

use super::utils::event_type::event_type;
use super::{LiveError, LiveEvent, Outbox};

/// An open live session: what the program sends, and what the session says.
#[derive(Debug)]
pub struct Connection {
    pub outbox: Outbox,
    /// Ends when the session closes or the socket drops.
    pub events: Receiver<LiveEvent>,
}

/// Frames waiting for the socket. A stalled socket fills this, and then the outbox drops frames
/// rather than hold a whole call of them.
const OUTBOX_LIMIT: usize = 256;

/// Events waiting for the call. When the call falls behind, the reader stops reading, so the
/// socket slows the session down instead of memory filling up. Nothing the call does waits on the
/// reader, so this cannot block the call.
const EVENT_LIMIT: usize = 256;

/// Opens the session's WebSocket at `url` and signs in with `key`. Two tasks carry the frames,
/// one each way, so nothing in the call waits on the socket.
pub async fn connect(url: &str, key: &str) -> Result<Connection, LiveError> {
    let mut request = url
        .into_client_request()
        .map_err(|error| LiveError::Request(error.to_string()))?;
    let bearer = format!("Bearer {key}")
        .parse()
        .map_err(|_| LiveError::Request("the key holds characters a header cannot".into()))?;
    request.headers_mut().insert("Authorization", bearer);
    let (socket, _) = tokio_tungstenite::connect_async(request).await?;
    let (mut write, mut read) = socket.split();

    let (frames, mut outgoing) = mpsc::channel::<String>(OUTBOX_LIMIT);
    tokio::spawn(async move {
        while let Some(frame) = outgoing.recv().await {
            if write.send(Message::text(frame)).await.is_err() {
                break;
            }
        }
        let _ = write.close().await;
    });

    let (incoming, events) = mpsc::channel(EVENT_LIMIT);
    tokio::spawn(async move {
        while let Some(Ok(frame)) = read.next().await {
            let Message::Text(text) = frame else { continue };
            log_event_type(text.as_str());
            if let Some(event) = LiveEvent::parse(text.as_str())
                && incoming.send(event).await.is_err()
            {
                break;
            }
        }
    });

    Ok(Connection {
        outbox: Outbox::new(frames),
        events,
    })
}

/// Logs what kind of event the session sent, never what it holds, so a missing delegation can be
/// told from one that came in a shape the program does not read. The audio frames are left out:
/// there are dozens a second.
fn log_event_type(frame: &str) {
    if !tracing::enabled!(tracing::Level::DEBUG) {
        return;
    }
    if let Some(kind) = event_type(frame)
        && !kind.ends_with("audio.delta")
    {
        tracing::debug!(kind, "live event");
    }
}
