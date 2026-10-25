mod routes;
mod utils;

use secrecy::SecretString;
use std::sync::Arc;
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use tokio::net::TcpStream;
use tokio::task::JoinHandle;
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::{MaybeTlsStream, WebSocketStream, connect_async};
use url::Url;

use crate::Error;
use routes::Routes;
use utils::packet::{self, Packet};

pub(crate) use routes::Subscription;

type Stream = WebSocketStream<MaybeTlsStream<TcpStream>>;

const OPEN_WITHIN: Duration = Duration::from_secs(10);

/// One socket.io connection to Open WebUI, joined with the token. A background task answers
/// pings and hands each `events` message to whoever waits on its chat.
#[derive(Debug)]
pub(crate) struct Socket {
    sid: String,
    routes: Arc<Routes>,
    task: JoinHandle<()>,
}

impl Socket {
    pub(crate) async fn connect(base: &Url, token: &SecretString) -> Result<Self, Error> {
        let url = socket_url(base)?;
        let (mut stream, sid, ping_window) = timeout(OPEN_WITHIN, open(url.as_str(), token))
            .await
            .map_err(|_| Error::Socket("no answer to the connect".into()))??;
        let routes = Arc::new(Routes::default());
        let task = tokio::spawn({
            let routes = routes.clone();
            async move {
                run(&mut stream, &routes, ping_window).await;
                routes.close();
                let _ = stream.close(None).await;
            }
        });
        Ok(Self { sid, routes, task })
    }

    /// The session id a completion request names, so Open WebUI sends the answer here.
    pub(crate) fn sid(&self) -> &str {
        &self.sid
    }

    pub(crate) fn is_closed(&self) -> bool {
        self.routes.is_closed()
    }

    pub(crate) fn subscribe(&self, chat_id: &str) -> Result<Subscription, Error> {
        self.routes.subscribe(chat_id)
    }
}

impl Drop for Socket {
    fn drop(&mut self) {
        self.task.abort();
        self.routes.close();
    }
}

/// `ws(s)://host/ws/socket.io/?EIO=4&transport=websocket`
fn socket_url(base: &Url) -> Result<Url, Error> {
    let mut url = base.clone();
    let scheme = match base.scheme() {
        "http" | "ws" => "ws",
        "https" | "wss" => "wss",
        other => return Err(Error::Socket(format!("cannot use the {other} scheme"))),
    };
    url.set_scheme(scheme)
        .map_err(|()| Error::Socket("cannot use this address".into()))?;
    if let Ok(mut path) = url.path_segments_mut() {
        path.pop_if_empty().extend(["ws", "socket.io", ""]);
    }
    url.query_pairs_mut()
        .append_pair("EIO", "4")
        .append_pair("transport", "websocket");
    Ok(url)
}

/// Opens the websocket and runs the handshake: open packet, connect with the token, connect
/// reply. Returns the stream, the sid, and how long the server may stay silent.
async fn open(url: &str, token: &SecretString) -> Result<(Stream, String, Duration), Error> {
    let (mut stream, _) = connect_async(url)
        .await
        .map_err(|error| Error::Socket(error.to_string()))?;
    let mut ping_window = Duration::from_secs(45);
    loop {
        let Some(frame) = stream.next().await else {
            return Err(Error::Socket("closed during the handshake".into()));
        };
        let frame = frame.map_err(|error| Error::Socket(error.to_string()))?;
        let Message::Text(text) = frame else { continue };
        match packet::parse(text.as_str()) {
            Packet::Open {
                ping_interval,
                ping_timeout,
            } => {
                ping_window = ping_interval + ping_timeout;
                send(&mut stream, packet::connect_frame(token)).await?;
            }
            Packet::Ping => send(&mut stream, packet::PONG.into()).await?,
            Packet::Connected { sid } => return Ok((stream, sid, ping_window)),
            Packet::Refused(message) => return Err(Error::Socket(message)),
            Packet::Close | Packet::Disconnected => {
                return Err(Error::Socket("closed during the handshake".into()));
            }
            Packet::Event { .. } | Packet::Other => {}
        }
    }
}

async fn send(stream: &mut Stream, frame: String) -> Result<(), Error> {
    stream
        .send(Message::text(frame))
        .await
        .map_err(|error| Error::Socket(error.to_string()))
}

/// Reads until the socket ends. A server that stays silent past its own ping window counts as
/// gone, so a half-open connection does not hold an ask until its wait runs out.
async fn run(stream: &mut Stream, routes: &Routes, ping_window: Duration) {
    loop {
        let frame = match timeout(ping_window, stream.next()).await {
            Ok(Some(Ok(frame))) => frame,
            _ => return,
        };
        match frame {
            Message::Text(text) => match packet::parse(text.as_str()) {
                Packet::Ping => {
                    if stream.send(Message::text(packet::PONG)).await.is_err() {
                        return;
                    }
                }
                Packet::Event { name, payload } if name == "events" => {
                    if let Some(chat_id) = payload["chat_id"].as_str() {
                        routes.deliver(chat_id, payload.clone());
                    }
                }
                Packet::Close | Packet::Disconnected | Packet::Refused(_) => return,
                _ => {}
            },
            Message::Close(_) => return,
            _ => {}
        }
    }
}
