use futures_util::{SinkExt, StreamExt};
use tokio::sync::mpsc::{self, UnboundedReceiver};
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::tungstenite::client::IntoClientRequest;

use super::{LiveError, LiveEvent, Outbox};

/// An open live session: what the program sends, and what the session says.
#[derive(Debug)]
pub struct Connection {
    pub outbox: Outbox,
    /// Ends when the session closes or the socket drops.
    pub events: UnboundedReceiver<LiveEvent>,
}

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

    let (frames, mut outgoing) = mpsc::unbounded_channel::<String>();
    tokio::spawn(async move {
        while let Some(frame) = outgoing.recv().await {
            if write.send(Message::text(frame)).await.is_err() {
                break;
            }
        }
        let _ = write.close().await;
    });

    let (incoming, events) = mpsc::unbounded_channel();
    tokio::spawn(async move {
        while let Some(Ok(frame)) = read.next().await {
            let Message::Text(text) = frame else { continue };
            if let Some(event) = LiveEvent::parse(text.as_str())
                && incoming.send(event).is_err()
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
